terraform {
  required_version = ">= 1.5"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.0"
    }
  }

  # Configure your state backend here. The agent needs read/write access to
  # this state in order to plan and apply changes.
  #
  # backend "s3" {
  #   bucket = "your-state-bucket"
  #   key    = "remediations/terraform.tfstate"
  #   region = "us-east-1"
  # }
}

provider "aws" {
  region = var.aws_region
}

variable "aws_region" {
  type    = string
  default = "us-east-1"
}

# --- Place your infrastructure resources below ---
# The Bedrock agent will plan and apply changes against these resources.
