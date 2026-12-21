terraform {
  required_version = "~> 1.12.5"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 6.0"
    }
    archive = {
      source  = "hashicorp/archive"
      version = "~> 2.7"
    }
  }

  # The bucket is created by claude-deploy-role.cfn.yaml (see README.md).
  backend "s3" {
    bucket       = "shelly-weather-plug-tofu-state-${var.account_id}"
    key          = "shelly-weather-plug/terraform.tfstate"
    region       = var.region
    encrypt      = true
    use_lockfile = true
  }
}

provider "aws" {
  region              = var.region
  allowed_account_ids = [var.account_id]

  default_tags {
    tags = {
      Project   = local.name
      ManagedBy = "opentofu"
      Repo      = "shelly-temp-mcs/infra"
    }
  }
}
