terraform {
  required_version = "= 1.16.2"
  required_providers {
    null = { source = "hashicorp/null", version = "= 3.3.2" }
  }
}

# removed without lifecycle { destroy = false } still destroys
removed {
  from = null_resource.legacy
}

moved {
  from = terraform_data.old_name
  to   = terraform_data.new_name
}

resource "terraform_data" "new_name" {
  input = "keep-me"
}

import {
  to = terraform_data.adopted
  id = "adopt-1"
}

resource "terraform_data" "adopted" {
  input = "adopted"
}
