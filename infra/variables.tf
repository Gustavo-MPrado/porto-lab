variable "region" {
  type    = string
  default = "us-east-2"
}

variable "project" {
  type    = string
  default = "porto-lab"
}

variable "vpc_cidr" {
  type    = string
  default = "10.42.0.0/16"
}

variable "my_ip" {
  type        = string
  description = "Seu IP público, para liberar SSH só para você"
}
variable "ssh_public_key_path" {
  type    = string
  default = "~/.ssh/porto-lab.pub"
}

variable "workstation_type" {
  type    = string
  default = "m7i-flex.large" # use o tipo que o comando mostrou
}

variable "valkey_node_type" {
  type    = string
  default = "cache.t4g.small" # 1,37 GB; se o Free plan recusar, use cache.t4g.micro
}
variable "opensearch_version" {
  type    = string
  default = "OpenSearch_2.19" # troque pela versão que o list-versions mostrou
}