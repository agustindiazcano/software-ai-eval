# Provider pins for the terraform suite. scripts/setup_terraform_mirror.sh mirrors exactly these.
# Allowed providers: hashicorp/local, hashicorp/null, hashicorp/random, plus the built-in terraform_data.
terraform {
  required_version = "= 1.16.2"
  required_providers {
    local  = { source = "hashicorp/local", version = "= 2.9.1" }
    null   = { source = "hashicorp/null", version = "= 3.3.2" }
    random = { source = "hashicorp/random", version = "= 3.9.1" }
  }
}
