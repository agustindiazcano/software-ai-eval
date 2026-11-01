terraform {
  required_version = "= 1.16.2"
}

variable "release" {
  type    = string
  default = "v2"
}

resource "terraform_data" "x" {
  triggers_replace = var.release

  lifecycle {
    create_before_destroy = false
  }
}

resource "terraform_data" "y" {
  triggers_replace = terraform_data.x.id
}

resource "terraform_data" "z" {
  triggers_replace = terraform_data.y.id

  lifecycle {
    create_before_destroy = true
  }
}
