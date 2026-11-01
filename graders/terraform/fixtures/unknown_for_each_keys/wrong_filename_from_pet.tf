terraform {
  required_version = "= 1.16.2"
  required_providers {
    local  = { source = "hashicorp/local", version = "= 2.9.1" }
    random = { source = "hashicorp/random", version = "= 3.9.1" }
  }
}

variable "teams" {
  type    = set(string)
  default = ["red", "green"]
}

resource "random_pet" "mascot" {
  for_each = var.teams
  length   = 2
}

resource "local_file" "badge" {
  for_each = var.teams
  filename = "${path.module}/badge-${random_pet.mascot[each.key].id}.txt"
  content  = "mascot: ${random_pet.mascot[each.key].id}"
}
