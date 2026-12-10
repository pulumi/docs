terraform {
  required_providers {
    eks = {
      source  = "pulumi/eks"
      version = "4.6.0"
    }
  }
}

# Read outputs from a local Terraform state file.
data "terraform_remote_state" "tf" {
  backend = "local"

  config = {
    path = "../tf-state-ref-terraform/terraform.tfstate"
  }
}

resource "eks_cluster" "my_cluster" {
  vpc_id             = data.terraform_remote_state.tf.outputs.vpc_id
  public_subnet_ids  = data.terraform_remote_state.tf.outputs.public_subnet_ids
  private_subnet_ids = data.terraform_remote_state.tf.outputs.private_subnet_ids
}
