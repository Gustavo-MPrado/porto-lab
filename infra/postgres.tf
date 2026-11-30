resource "aws_db_subnet_group" "pg" {
  name       = "${var.project}-pg"
  subnet_ids = aws_subnet.private[*].id
}

resource "random_password" "pg" {
  length  = 24
  special = false
}

resource "aws_db_instance" "pg" {
  identifier     = "${var.project}-pg"
  engine         = "postgres"
  engine_version = "17"
  instance_class = "db.t4g.micro" # Free Tier; em produção: Aurora PostgreSQL

  allocated_storage = 20
  storage_type      = "gp3"
  storage_encrypted = true

  db_name  = "lab"
  username = "lab"
  password = random_password.pg.result

  db_subnet_group_name   = aws_db_subnet_group.pg.name
  vpc_security_group_ids = [aws_security_group.data.id]
  publicly_accessible    = false

  multi_az                = false # lab; em produção: true
  backup_retention_period = 0     # lab; em produção: conforme política de retenção
  skip_final_snapshot     = true
  deletion_protection     = false
  apply_immediately       = true
}