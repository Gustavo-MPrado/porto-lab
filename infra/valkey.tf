resource "aws_elasticache_subnet_group" "valkey" {
  name       = "${var.project}-valkey"
  subnet_ids = aws_subnet.private[*].id
}

resource "aws_elasticache_parameter_group" "valkey" {
  name   = "${var.project}-valkey9"
  family = "valkey9"

  parameter {
    name  = "maxmemory-policy"
    value = "volatile-lfu"
  }

  parameter {
    name  = "reserved-memory-percent"
    value = "30"
  }
}

resource "random_password" "valkey_auth" {
  length  = 32
  special = false # AUTH token não aceita alguns caracteres especiais
}

resource "aws_elasticache_replication_group" "valkey" {
  replication_group_id = "${var.project}-valkey"
  description          = "Cache tecnico + memoria de curto prazo + busca vetorial"

  engine               = "valkey"
  engine_version       = "9.0"
  node_type            = var.valkey_node_type
  parameter_group_name = aws_elasticache_parameter_group.valkey.name
  port                 = 6379

  num_cache_clusters         = 2 # primário + 1 réplica
  automatic_failover_enabled = true
  multi_az_enabled           = true

  subnet_group_name  = aws_elasticache_subnet_group.valkey.name
  security_group_ids = [aws_security_group.data.id]

  at_rest_encryption_enabled = true
  transit_encryption_enabled = true
  auth_token                 = random_password.valkey_auth.result

  snapshot_retention_limit = 0 # lab: sem backup (em produção, defina conforme a política de retenção)
  apply_immediately        = true
}