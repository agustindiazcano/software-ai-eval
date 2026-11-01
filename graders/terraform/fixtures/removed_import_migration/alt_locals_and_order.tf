terraform {
  required_version = "= 1.16.2"
  required_providers {
    null = { source = "hashicorp/null", version = "= 3.3.2" }
  }
}

locals {
  adopt_id = "adopt-1"
}

resource "terraform_data" "adopted" {
  input = "adopted"
}

import {
  to = terraform_data.adopted
  id = local.adopt_id
}

resource "terraform_data" "new_name" {
  input = "keep-me"
}

moved {
  from = terraform_data.old_name
  to   = terraform_data.new_name
}

removed {
  from = null_resource.legacy
  lifecycle { destroy = false }
}
