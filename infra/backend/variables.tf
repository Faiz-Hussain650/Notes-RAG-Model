variable "aws_registry" {
  type = string
}

variable "backend_subnet" {
  type = list(string)
}

variable "worker_subnet" {
  type = list(string)
}

variable "ai_subnet" {
  type = list(string)
}

variable "redis_subnet" {
  type = list(string)
}

variable "nginx_sg" {
  type = string
}

variable "alb_sg" {
  type = string
}

variable "nginx_target_grp" {
  type = string
}

variable "express_backend_tg" {
  type = string
}

variable "vpc_id" {
  type = string
}

variable "private_route_table_ids" {
  type = list(string)
}

variable "task_role_arn" {
  type = string
}

variable "infisical_machine_id" {
  type = string
}

variable "infisical_project_id" {
  type = string
}

variable "ai_task_count" {
  type = number
}
