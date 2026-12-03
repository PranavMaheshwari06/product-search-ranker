provider "aws" {
  region = var.region

  default_tags {
    tags = {
      project = "product-search-ranker"
    }
  }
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

data "aws_iam_policy_document" "lambda" {
  statement {
    actions   = ["logs:CreateLogStream", "logs:PutLogEvents"]
    resources = ["${aws_cloudwatch_log_group.lambda.arn}:*"]
  }

  statement {
    actions   = ["s3:GetObject"]
    resources = ["${aws_s3_bucket.data.arn}/*"]
  }

  statement {
    actions   = ["s3:ListBucket"]
    resources = [aws_s3_bucket.data.arn]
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
  memory_size   = 3008
  timeout       = 60
  # Caps what a public URL can be made to cost; -1 removes the cap (see the variable).
  reserved_concurrent_executions = var.reserved_concurrency

  environment {
    variables = {
      PSR_BUCKET = aws_s3_bucket.data.bucket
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

  notification {
    comparison_operator        = "GREATER_THAN"
    threshold                  = 80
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
# budget data arrives hours late, so two triggers stop the function: the budget's actual-spend
# notification and an hourly compute alarm. `terraform apply` restores the concurrency.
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
    actions   = ["lambda:PutFunctionConcurrency"]
    resources = [aws_lambda_function.search.arn]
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
    variables = { TARGET_FUNCTION = aws_lambda_function.search.function_name }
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

resource "aws_sns_topic_subscription" "kill_switch" {
  topic_arn = aws_sns_topic.kill_switch.arn
  protocol  = "lambda"
  endpoint  = aws_lambda_function.kill_switch.arn
}
