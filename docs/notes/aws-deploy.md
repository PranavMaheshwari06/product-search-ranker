# AWS deploy

## Problem
The demo API had only run on a laptop and in a local Lambda emulator. Putting it on a public URL
raises three questions that a laptop cannot answer: does the container start and answer on AWS,
how fast is it there, and what stops a public URL from spending money nobody planned for. The
budget is 10 EUR a month for the whole project (set as 10 USD, because AWS Budgets takes USD), and the deploy was done by someone new to AWS, so
each step below says what the service is, what was run, what came back, and what it costs.
Every number is in `reports/aws_live.json`; the command outputs are in `logs/l3_*.log` (not
committed).

## Options considered
- An EC2 server or a container service (ECS) running all the time: simple to reason about, but
  they cost money every hour even with no visitors. Lambda costs nothing while idle.
- API Gateway in front of Lambda: more control (rate limits, keys), but one more service to pay
  for and configure. A Lambda function URL is a free HTTPS address that calls the function
  directly; it has no rate limit of its own, which is why the kill switch exists.
- Long-lived access keys on the laptop: simple, but a leaked key is a leaked account. IAM Identity
  Center (single sign-on) gives short-lived credentials instead.
- Terraform state in S3: needed for several operators; here one person on one machine, so the
  state stays local and is copied out of the repo after each apply.

## Decision
Terraform creates everything in two stages: storage and alerts first, so the image has somewhere
to go, then the function. Every plan was shown and approved before it was applied.

### 0. Signing in (IAM Identity Center)
Identity Center is AWS's single sign-on: you log in through a browser and the command-line tool
gets credentials that expire after a few hours. No key is stored.

```bash
aws sso login --profile psr --use-device-code
aws sts get-caller-identity --profile psr
```

What went wrong: the first browser attempt landed on the general AWS sign-in chooser ("Builder
ID" or "root user"), which is not the Identity Center portal, and the CLI kept saying the token
had expired. The device-code login, which prints a link for the portal and a short code, worked.
`get-caller-identity` then showed the `AdministratorAccess` role in the right account. Cost: free.

The same step read the account's Lambda concurrency quota: 10 runs at a time, against an AWS
default of 1000. Lambda keeps part of the quota unreserved, so per its documentation a reservation
fails at 10 (none was attempted). The Service Quotas API refused a request at or below the
default, so a raise needs a support case. The function therefore runs without a reservation and the account limit is the cap.

### 1. Terraform plan and apply, stage 1
Terraform reads the `.tf` files, compares them with what exists, and prints a plan: what it would
create, change or destroy. `apply` of a saved plan does exactly that plan and nothing else.

```bash
terraform -chdir=deploy/terraform/aws plan -out=stage1.tfplan -target=...   # storage and alerts only
terraform -chdir=deploy/terraform/aws apply stage1.tfplan
```

The plan said 10 to add, 0 to destroy, and the apply matched. In this setup the coding assistant may not run
`apply`; the person running the deploy ran each one in a terminal after reading the plan. Cost: the plan is free.

### 2. S3 (object storage)
S3 stores files ("objects") in a bucket. The bucket has versioning on (an overwritten file keeps
its old copy for 30 days) and all four public-access blocks on.

```bash
psr --fixtures publish --target s3://<bucket>/l3-check --dry-run
psr --fixtures publish --target s3://<bucket>/l3-check
aws s3api list-object-versions --bucket <bucket> --prefix l3-check/
```

The real model had never been evaluated as a candidate on this machine, so `publish` refused it
(it only publishes a model with its own fresh metrics, the gate's baseline). The S3 path was
checked with the fixture model under a test prefix instead: 3 files, sizes equal to the local
ones, 2 versions per file after two runs. Cost: a fraction of a cent.

### 3. ECR (container registry) and the image push
ECR stores container images; Lambda can only run images from ECR. The push logs Docker in with a
12-hour token and uploads the layers.

```bash
aws ecr get-login-password | docker login --username AWS --password-stdin <registry>
docker tag psr-lambda:latest <registry>/psr:l3-20261214
docker push <registry>/psr:l3-20261214
```

What went wrong, twice. First, Docker in WSL hands logins to the Windows credential helper, which
failed (`The stub received bad data`); the push used a temporary Docker config without a helper,
deleted after. Second, Docker Desktop pushed an image index (a list holding the linux image and a
small build attestation, a record of how it was built), not a single image. Lambda does not run multi-architecture indexes, so
the function points at the linux image's own digest. The push took 208.6 s for 1,118,261,692
bytes. Cost: about 0.10 to 0.11 USD a month of storage (0.10 USD per GB-month; the range is GiB
versus GB).

### 4. SNS (notifications)
SNS is a message topic: whoever is allowed can publish to it, and every subscriber gets the
message. The kill-switch topic accepts messages only from CloudWatch and Budgets in this account,
and has two subscribers: the kill-switch function and an e-mail address. The e-mail subscriber
stays "PendingConfirmation" until the link in AWS's confirmation mail is clicked; the first click
was on another mail, so it was checked again until AWS reported it confirmed. Cost: free at this
volume.

### 5. AWS Budgets
A budget compares the month's spend with a limit. Here: 10.0 USD a month; actual spend above
80.0% e-mails and publishes to the kill-switch topic, forecast spend above 100.0% e-mails.
`describe-budget` showed the limit and an actual spend of 0.0 USD on the day of the deploy. Budget
data arrives hours late, so it is the slow guard. Cost: free.

### 6. Lambda and the function URL (stage 2)
Lambda runs the container only when a request comes in. The function URL is its public address.
A cold start is the first request on a new container: it starts the container (Init Duration in
the log) and loads the index and model. Each request ends with a REPORT line in the log: its
Duration, the billed time and the memory it used. 502 means the function failed or timed out.

```bash
terraform -chdir=deploy/terraform/aws plan -out=stage2.tfplan
curl --max-time 70 <url>/health
```

The first call on the freshly pushed image failed: 502 after 63.8 s, because the first load of
the index and the query model ran into the 60 s timeout then in force. Startup itself was fast
(Init Duration 3350.6 ms); the time was spent after init, presumably loading the index and the
model (not profiled). The next call finished after 51495.0 ms. Later, a cold start on the same
image took 17131.72 ms.
One reading of this is that Lambda reads a new image's files lazily the first time; that is a
hypothesis from one observation, not a measurement. The timeout was raised to 120 s. Cost: each
cold start is well inside the free tier of 400,000 GB-s a month.

### 7. CloudWatch alarms and the kill switch
CloudWatch collects the function's metrics and logs. Lambda's price is in GB-s (memory in GB times
seconds run); the free tier is the amount AWS does not charge each month. Reserved concurrency is
a cap on how many copies may run at once; 0 blocks every call, which then answers 429. Alarms watch the function's total run time:
more than 150 s in 5 minutes (a flood) or more than 240 s in an hour (slow overuse). Either one
publishes to SNS, and the kill-switch function sets the search function's reserved concurrency
to 0, so every request answers 429 without running anything.

It was tested twice, in two different ways. The two slow first calls above put 114845.6 ms of
Duration into one 5-minute window (60000.0 + 51495.0, plus call 1's 3350.6 ms init, which counted
inside its timeout), more than the threshold of 60 s used then; the 5-minute alarm fired on
these real metrics, concurrency went to
0 and the URL answered 429. Then the hourly alarm was forced:

```bash
aws cloudwatch set-alarm-state --alarm-name psr-compute-per-hour --state-value ALARM --state-reason test
aws cloudwatch set-alarm-state --alarm-name psr-compute-per-hour --state-value OK --state-reason reset
```

The kill-switch log line appeared 7 s after the forced alarm; `/health` and `/search` answered
429. The alarm was set back to OK before the restore: an alarm that stays in ALARM does not notify
again. A review before stage 2 found two gaps, both fixed: the hourly alarm alone could let a
flood run for up to about two hours (at the 10-run limit about 105,750 GB-s, 1.76 USD an hour
once the free tier is used), and the kill switch shares the 10-run pool with the function it
stops, so a throttle alarm on it now e-mails. With the 5-minute alarm a flood costs about 0.15
USD per 5-minute period, and up to about two periods can pass before it stops. If someone stayed just under the hourly threshold all month,
that is 507,600 GB-s, 107,600 GB-s over the free tier, about 1.79 USD. Not exercised: the current thresholds (150 s and 240 s) on real
metrics, the budget-to-kill-switch path, and the errors and throttles alarms. Cost: the alarms
are free (the first ten are).

### 8. IAM (permissions)
IAM roles say what each function may do. The search function may write its own logs and read the
one bucket (granted, not used yet: the function never reads S3). The kill switch may only set the search function's concurrency and write its own
logs. Both public URL permissions are limited to calls that come through the URL. Cost: free.

### 9. Terraform state, restore and tear-down
Terraform remembers what it created in `terraform.tfstate`. It stays out of git and was copied
out of the repo after each apply. A final `terraform plan -detailed-exitcode` after the restore
reported "No changes", so the live setup matches the code. To stop, restore and remove:

```bash
aws lambda put-function-concurrency --function-name psr --reserved-concurrent-executions 0
terraform -chdir=deploy/terraform/aws apply     # restore, after the alarms are OK
terraform -chdir=deploy/terraform/aws destroy   # after emptying the bucket (all versions) and ECR
```

## Evidence
`reports/aws_live.json`: status codes and headers for every path, 18 REPORT lines matched by
request id, warm latency from the laptop, and an `observations` block with the cold starts, both
kill-switch trips, the publish check, the image and the cost arithmetic, each with how it was
taken.

## Limits
- One deploy, one day, one client location; latency was measured with sequential calls only. No
  load test was run.
- The slow first load on a fresh image is one observation; its cause is not proven.
- Budget alert delivery is not measured: AWS has no test alert, and no threshold was crossed.
- `terraform destroy` has not been run.
- The cost figures are arithmetic from list prices, not a bill; the bill is in the Billing
  console and arrives monthly.
- The account limit of 10 concurrent runs is the only concurrency cap until a support case raises
  the quota.
