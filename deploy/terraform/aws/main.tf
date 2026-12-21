provider "aws" {
  region = var.region

  default_tags {
    tags = {
      project = "product-search-ranker"
    }
  }

  # The kill switch's restore writes this tag on the search function; it is not drift.
  ignore_tags {
    keys = ["psr-last-restore"]
  }
}

locals {
  budget_stop_percent = 80 # actual spend above this stops the function and blocks the restore
}

resource "aws_s3_bucket" "data" {
  bucket_prefix = "${var.name}-"
}

resource "aws_s3_bucket_versioning" "data" {
  bucket = aws_s3_bucket.data.id

  versioning_configuration {
    status = "Enabled"
  }
}

# Daily publishes keep every old version; expire them so storage stays inside the budget.
resource "aws_s3_bucket_lifecycle_configuration" "data" {
  bucket = aws_s3_bucket.data.id

  rule {
    id     = "expire-old-versions"
    status = "Enabled"
    filter {}

    noncurrent_version_expiration {
      noncurrent_days = 30
    }
  }
}

resource "aws_s3_bucket_public_access_block" "data" {
  bucket = aws_s3_bucket.data.id

  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_ecr_repository" "lambda" {
  name = var.name

  image_scanning_configuration {
    scan_on_push = true
  }
}

# Storage is billed per GB; only the newest images are ever deployed.
resource "aws_ecr_lifecycle_policy" "lambda" {
  repository = aws_ecr_repository.lambda.name

  policy = jsonencode({
    rules = [{
      rulePriority = 1
      description  = "keep the last 3 images"
      selection = {
        tagStatus   = "any"
        countType   = "imageCountMoreThan"
        countNumber = 3
      }
      action = { type = "expire" }
    }]
  })
}

resource "aws_cloudwatch_log_group" "lambda" {
  name              = "/aws/lambda/${var.name}"
  retention_in_days = 7
}

data "aws_iam_policy_document" "lambda_assume" {
  statement {
    actions = ["sts:AssumeRole"]

    principals {
      type        = "Service"
      identifiers = ["lambda.amazonaws.com"]
    }
  }
}

# The image carries the model and index, so the function reads nothing from S3 (decision D11).
data "aws_iam_policy_document" "lambda" {
  statement {
    actions   = ["logs:CreateLogStream", "logs:PutLogEvents"]
    resources = ["${aws_cloudwatch_log_group.lambda.arn}:*"]
  }
}

resource "aws_iam_role" "lambda" {
  name               = "${var.name}-lambda"
  assume_role_policy = data.aws_iam_policy_document.lambda_assume.json
}

resource "aws_iam_role_policy" "lambda" {
  name   = "${var.name}-lambda"
  role   = aws_iam_role.lambda.id
  policy = data.aws_iam_policy_document.lambda.json
}

resource "aws_lambda_function" "search" {
  function_name = var.name
  role          = aws_iam_role.lambda.arn
  package_type  = "Image"
  image_uri     = var.image_uri
  memory_size   = var.memory_mb
  timeout       = 120 # two calls on a fresh image took about 111 s (60 s timeout, then 51.5 s)
  # Caps what a public URL can be made to cost; -1 removes the cap (see the variable).
  reserved_concurrent_executions = var.reserved_concurrency

  environment {
    variables = {
      PSR_LOAD_AT_INIT  = var.load_at_init ? "1" : "0"
      PSR_CROSS_ENCODER = var.cross_encoder ? "1" : "0"
    }
  }

  # Lambda would otherwise create the log group itself, without the retention.
  depends_on = [aws_cloudwatch_log_group.lambda]
}

# With authorization_type NONE the provider also adds the lambda:InvokeFunctionUrl and
# lambda:InvokeFunction (InvokedViaFunctionUrl) permissions for principal "*", so no
# aws_lambda_permission is declared here.
resource "aws_lambda_function_url" "search" {
  function_name = aws_lambda_function.search.function_name
  # No CORS: the page is served from this URL, so other sites' scripts cannot read the API.
  authorization_type = "NONE"
}

resource "aws_budgets_budget" "monthly" {
  name         = "${var.name}-monthly"
  budget_type  = "COST"
  limit_amount = tostring(var.budget_limit_usd)
  limit_unit   = "USD"
  time_unit    = "MONTHLY"
  # Budgets may check that it can publish to the topic when the notification is created.
  depends_on = [aws_sns_topic_policy.kill_switch]

  notification {
    comparison_operator        = "GREATER_THAN"
    threshold                  = local.budget_stop_percent
    threshold_type             = "PERCENTAGE"
    notification_type          = "ACTUAL"
    subscriber_email_addresses = [var.budget_email]
    subscriber_sns_topic_arns  = [aws_sns_topic.kill_switch.arn] # stops the search function
  }

  notification {
    comparison_operator        = "GREATER_THAN"
    threshold                  = 100
    threshold_type             = "PERCENTAGE"
    notification_type          = "FORECASTED"
    subscriber_email_addresses = [var.budget_email]
  }
}

# Kill switch. Reserved concurrency limits how fast the public URL can spend, not the total, and
# budget data arrives hours late, so three triggers stop the function: the budget's actual-spend
# notification, a 5-minute and an hourly compute alarm (the errors and throttles alarms publish
# to the same topic). A compute alarm back to OK restores it (see kill_switch.py for the guards);
# `terraform apply` also restores the concurrency.
data "aws_caller_identity" "current" {}

resource "aws_sns_topic" "kill_switch" {
  name = "${var.name}-kill-switch"
}

data "aws_iam_policy_document" "kill_switch_topic" {
  statement {
    actions   = ["sns:Publish"]
    resources = [aws_sns_topic.kill_switch.arn]

    principals {
      type        = "Service"
      identifiers = ["budgets.amazonaws.com", "cloudwatch.amazonaws.com"]
    }

    condition {
      test     = "StringEquals"
      variable = "aws:SourceAccount"
      values   = [data.aws_caller_identity.current.account_id]
    }
  }
}

resource "aws_sns_topic_policy" "kill_switch" {
  arn    = aws_sns_topic.kill_switch.arn
  policy = data.aws_iam_policy_document.kill_switch_topic.json
}

resource "aws_cloudwatch_metric_alarm" "compute" {
  alarm_name          = "${var.name}-compute-per-hour"
  alarm_description   = "Search function busy longer than expected for a demo: stop it."
  namespace           = "AWS/Lambda"
  metric_name         = "Duration"
  dimensions          = { FunctionName = aws_lambda_function.search.function_name }
  statistic           = "Sum"
  period              = 3600
  evaluation_periods  = 1
  threshold           = var.max_compute_seconds_per_hour * 1000 # Duration is in ms
  comparison_operator = "GreaterThanThreshold"
  treat_missing_data  = "notBreaching"
  alarm_actions       = [aws_sns_topic.kill_switch.arn]
}

# The hourly alarm bounds slow overuse; a flood at the 10-run account limit costs about 1.76 USD
# an hour, so this one stops it within minutes.
resource "aws_cloudwatch_metric_alarm" "compute_fast" {
  alarm_name          = "${var.name}-compute-per-5min"
  alarm_description   = "Search function flooded: stop it."
  namespace           = "AWS/Lambda"
  metric_name         = "Duration"
  dimensions          = { FunctionName = aws_lambda_function.search.function_name }
  statistic           = "Sum"
  period              = 300
  evaluation_periods  = 1
  threshold           = var.max_compute_seconds_per_5min * 1000
  comparison_operator = "GreaterThanThreshold"
  treat_missing_data  = "notBreaching"
  alarm_actions       = [aws_sns_topic.kill_switch.arn]
}

data "archive_file" "kill_switch" {
  type        = "zip"
  source_file = "${path.module}/kill_switch.py"
  output_path = "${path.module}/.build/kill_switch.zip"
}

resource "aws_cloudwatch_log_group" "kill_switch" {
  name              = "/aws/lambda/${var.name}-kill-switch"
  retention_in_days = 30
}

data "aws_iam_policy_document" "kill_switch" {
  statement {
    actions = [
      "lambda:PutFunctionConcurrency",
      "lambda:GetFunctionConcurrency",
      "lambda:DeleteFunctionConcurrency",
      "lambda:ListTags",
      "lambda:TagResource",
    ]
    resources = [aws_lambda_function.search.arn]
  }

  statement {
    actions   = ["cloudwatch:DescribeAlarms"]
    resources = local.compute_alarm_arns
  }

  statement {
    actions   = ["budgets:ViewBudget"]
    resources = [aws_budgets_budget.monthly.arn]
  }

  statement {
    actions   = ["logs:CreateLogStream", "logs:PutLogEvents"]
    resources = ["${aws_cloudwatch_log_group.kill_switch.arn}:*"]
  }
}

resource "aws_iam_role" "kill_switch" {
  name               = "${var.name}-kill-switch"
  assume_role_policy = data.aws_iam_policy_document.lambda_assume.json
}

resource "aws_iam_role_policy" "kill_switch" {
  name   = "${var.name}-kill-switch"
  role   = aws_iam_role.kill_switch.id
  policy = data.aws_iam_policy_document.kill_switch.json
}

resource "aws_lambda_function" "kill_switch" {
  function_name    = "${var.name}-kill-switch"
  role             = aws_iam_role.kill_switch.arn
  runtime          = "python3.12"
  handler          = "kill_switch.handler"
  filename         = data.archive_file.kill_switch.output_path
  source_code_hash = data.archive_file.kill_switch.output_base64sha256
  timeout          = 30

  environment {
    variables = {
      TARGET_FUNCTION     = aws_lambda_function.search.function_name
      TARGET_ARN          = aws_lambda_function.search.arn
      RESTORE_CONCURRENCY = tostring(var.reserved_concurrency)
      ALARM_NAMES = join(",", [
        aws_cloudwatch_metric_alarm.compute.alarm_name,
        aws_cloudwatch_metric_alarm.compute_fast.alarm_name,
      ])
      BUDGET_NAME         = aws_budgets_budget.monthly.name
      BUDGET_STOP_PERCENT = tostring(local.budget_stop_percent)
    }
  }

  depends_on = [aws_cloudwatch_log_group.kill_switch]
}

resource "aws_lambda_permission" "kill_switch_sns" {
  statement_id  = "sns"
  action        = "lambda:InvokeFunction"
  function_name = aws_lambda_function.kill_switch.function_name
  principal     = "sns.amazonaws.com"
  source_arn    = aws_sns_topic.kill_switch.arn
}

# Automatic restore (decision D9b): either compute alarm back to OK invokes the kill switch, which
# restores only when both are OK, the budget stop has not fired and the last restore is over an
# hour old. A second trip within the hour stays stopped until the next alarm change or an apply.
locals {
  compute_alarm_arns = [
    aws_cloudwatch_metric_alarm.compute.arn,
    aws_cloudwatch_metric_alarm.compute_fast.arn,
  ]
}

resource "aws_cloudwatch_event_rule" "restore" {
  name        = "${var.name}-restore"
  description = "A compute alarm returned to OK: let the kill switch restore the search function."
  event_pattern = jsonencode({
    source        = ["aws.cloudwatch"]
    "detail-type" = ["CloudWatch Alarm State Change"]
    resources     = local.compute_alarm_arns
    detail        = { state = { value = ["OK"] } }
  })
}

resource "aws_cloudwatch_event_target" "restore" {
  rule = aws_cloudwatch_event_rule.restore.name
  arn  = aws_lambda_function.kill_switch.arn
}

resource "aws_lambda_permission" "kill_switch_events" {
  statement_id  = "events"
  action        = "lambda:InvokeFunction"
  function_name = aws_lambda_function.kill_switch.function_name
  principal     = "events.amazonaws.com"
  source_arn    = aws_cloudwatch_event_rule.restore.arn
}

resource "aws_sns_topic_subscription" "kill_switch" {
  topic_arn = aws_sns_topic.kill_switch.arn
  protocol  = "lambda"
  endpoint  = aws_lambda_function.kill_switch.arn
}

# Every trigger also reaches a person, so a kill that failed is not silent. AWS sends a
# confirmation mail first; the subscription is pending until it is confirmed.
resource "aws_sns_topic_subscription" "kill_switch_email" {
  topic_arn = aws_sns_topic.kill_switch.arn
  protocol  = "email"
  endpoint  = var.budget_email
}

# SNS gives up after Lambda's two async retries, and an alarm that stays in ALARM does not
# notify again, so a failed kill publishes once more: a fresh kill attempt plus an email.
resource "aws_cloudwatch_metric_alarm" "kill_switch_errors" {
  alarm_name          = "${var.name}-kill-switch-errors"
  alarm_description   = "The kill switch failed: try again and tell the operator."
  namespace           = "AWS/Lambda"
  metric_name         = "Errors"
  dimensions          = { FunctionName = aws_lambda_function.kill_switch.function_name }
  statistic           = "Sum"
  period              = 300
  evaluation_periods  = 1
  threshold           = 0
  comparison_operator = "GreaterThanThreshold"
  treat_missing_data  = "notBreaching"
  alarm_actions       = [aws_sns_topic.kill_switch.arn]
}

# With a 10-run account quota nothing can be reserved for the kill switch, so a flood can
# throttle it; throttles are not Errors, so they get their own alarm (the email reaches a person).
resource "aws_cloudwatch_metric_alarm" "kill_switch_throttles" {
  alarm_name          = "${var.name}-kill-switch-throttles"
  alarm_description   = "The kill switch was throttled: check psr and stop it by hand (disable the ${var.name}-restore rule first, or an alarm back to OK restores it)."
  namespace           = "AWS/Lambda"
  metric_name         = "Throttles"
  dimensions          = { FunctionName = aws_lambda_function.kill_switch.function_name }
  statistic           = "Sum"
  period              = 300
  evaluation_periods  = 1
  threshold           = 0
  comparison_operator = "GreaterThanThreshold"
  treat_missing_data  = "notBreaching"
  alarm_actions       = [aws_sns_topic.kill_switch.arn]
}
