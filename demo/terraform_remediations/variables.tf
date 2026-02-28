variable "aws_region" {
  type    = string
  default = "us-east-1"
}

variable "instance_type" {
  description = "EC2 instance type for the ASG"
  type        = string
  default     = "t3.micro"
}

variable "ami_id" {
  description = "AMI ID for the launch template (Amazon Linux 2023)"
  type        = string
  default     = "ami-0c02fb55956c7d316"
}
