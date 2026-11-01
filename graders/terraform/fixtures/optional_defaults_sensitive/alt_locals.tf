terraform {
  required_version = "= 1.16.2"
}

variable "service" {
  type = object({
    name     = string
    port     = optional(number, 8080)
    replicas = optional(number, 2)
    labels   = optional(map(string), {})
    auth = optional(object({
      user        = string
      password    = string
      ttl_seconds = optional(number, 3600)
    }))
  })
  sensitive = true
}

locals {
  svc      = var.service
  has_auth = local.svc.auth != null
  dsn      = local.has_auth ? format("%s:%s@%s:%d", local.svc.auth.user, local.svc.auth.password, local.svc.name, local.svc.port) : ""
}

output "dsn" {
  value     = local.dsn
  sensitive = true
}

output "label_count" {
  value = nonsensitive(length(local.svc.labels))
}

output "auth_ttl" {
  value = nonsensitive(try(local.svc.auth.ttl_seconds, -1))
}

output "replicas" {
  value = nonsensitive(local.svc.replicas)
}

output "port" {
  value = nonsensitive(local.svc.port)
}
