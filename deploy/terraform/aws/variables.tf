variable "region" {
  type    = string
  default = "eu-central-1"
}

variable "name" {
  description = "Prefix for resource names."
  type        = string
  default     = "psr"
}

variable "image_uri" {
  description = "ECR image for the Lambda function; the image is built and pushed after the repository exists."
  type        = string
}

variable "budget_limit_usd" {
  description = "Monthly cost budget in USD."
  type        = number
}

variable "budget_email" {
  description = "Address that receives the budget alerts."
  type        = string
}

variable "reserved_concurrency" {
  description = "Max concurrent Lambda runs (caps what the public URL can cost); -1 means no reservation. The account quota is 10 (checked 2026-12-18) and AWS keeps 10 unreserved, so any reservation is rejected until a quota increase."
  type        = number
  default     = -1
}

variable "memory_mb" {
  description = "Search function memory (CPU scales with it). 3008 fits the 50,000-product demo (peak 1,844 MB on 2026-12-16); the full catalogue needs about 5 GB: set it from the peak RSS measured in Final."
  type        = number
  default     = 3008
}

variable "cross_encoder" {
  description = "Turn on F6, the cross-encoder that re-scores the top 20 (the image must carry its model). Off unless Final keeps it: it must add under 500 ms p95 on Lambda."
  type        = bool
  default     = false
}

variable "load_at_init" {
  description = "Load the index and e5 in Lambda's init phase instead of the first request. Init is capped at 10 s and a longer one is re-run inside the first request; the load took 21 s on 2026-12-16, so off until Final measures both."
  type        = bool
  default     = false
}

variable "max_compute_seconds_per_5min" {
  description = "Search function run time per 5 minutes above which the kill switch stops it (flood guard). Two calls on a fresh image took about 111 s together (2026-12-14) and a later cold start about 17 s, so 150 s allows a cold start; a flood at the 10-run account limit is stopped after at most about two 5-minute periods, about 0.3 USD."
  type        = number
  default     = 150
}

variable "max_compute_seconds_per_hour" {
  description = "Search function run time per hour above which the kill switch stops it. At 3008 MB, 240 s/h for a whole month is about 507,600 GB-s, about 107,600 GB-s over the Lambda free tier (about 1.79 USD); allows about two cold starts per hour."
  type        = number
  default     = 240
}
