terraform {
  required_version = ">= 1.5"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.0"
    }
  }
}

provider "aws" {
  region = var.aws_region
}

data "aws_vpc" "default" {
  default = true
}

data "aws_subnets" "default" {
  filter {
    name   = "vpc-id"
    values = [data.aws_vpc.default.id]
  }
}

# Deliberately misconfigured: max_size is 1, so the ASG can't scale out
# when CPU is high. The agent should propose increasing max_size.

resource "aws_launch_template" "demo" {
  name_prefix   = "demo-"
  image_id      = var.ami_id
  instance_type = var.instance_type

  tag_specifications {
    resource_type = "instance"
    tags = {
      Name = "demo-asg-instance"
    }
  }
}

resource "aws_autoscaling_group" "demo" {
  name                = "demo-asg"
  desired_capacity    = 1
  min_size            = 1
  max_size            = 1  # BUG: can't scale out — agent should fix this
  vpc_zone_identifier = data.aws_subnets.default.ids

  launch_template {
    id      = aws_launch_template.demo.id
    version = "$Latest"
  }

  tag {
    key                 = "Name"
    value               = "demo-asg"
    propagate_at_launch = true
  }
}

resource "aws_cloudwatch_metric_alarm" "high_cpu" {
  alarm_name          = "demo-high-cpu"
  comparison_operator = "GreaterThanThreshold"
  evaluation_periods  = 3
  metric_name         = "CPUUtilization"
  namespace           = "AWS/EC2"
  period              = 300
  statistic           = "Average"
  threshold           = 80
  alarm_description   = "CPU utilization alarm for demo ASG"
  treat_missing_data  = "notBreaching"

  dimensions = {
    AutoScalingGroupName = aws_autoscaling_group.demo.name
  }
}
