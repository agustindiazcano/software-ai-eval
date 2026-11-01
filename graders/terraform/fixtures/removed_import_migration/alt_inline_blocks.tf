terraform {
  required_version = "= 1.16.2"
  required_providers {
    null = { source = "hashicorp/null", version = "= 3.3.2" }
  }
}

resource "terraform_data" "new_name" { input = "keep-me" }
resource "terraform_data" "adopted" { input = "adopted" }

moved {
  to   = terraform_data.new_name
  from = terraform_data.old_name
}

import {
  id = "adopt-1"
  to = terraform_data.adopted
}

removed {
  lifecycle {
    destroy = false
  }
  from = null_resource.legacy
}
