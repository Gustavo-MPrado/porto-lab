resource "aws_security_group" "workstation" {
  name        = "${var.project}-workstation"
  description = "EC2 de trabalho: SSH apenas do meu IP"
  vpc_id      = aws_vpc.main.id

  ingress {
    description = "SSH"
    from_port   = 22
    to_port     = 22
    protocol    = "tcp"
    cidr_blocks = ["${var.my_ip}/32"]
  }

  egress {
    from_port   = 0
    to_port     = 0
    protocol    = "-1"
    cidr_blocks = ["0.0.0.0/0"] # sai para Bedrock, pip, GitHub
  }
}

resource "aws_security_group" "data" {
  name        = "${var.project}-data"
  description = "Bancos: aceitam apenas a workstation"
  vpc_id      = aws_vpc.main.id

  ingress {
    description     = "Valkey"
    from_port       = 6379
    to_port         = 6379
    protocol        = "tcp"
    security_groups = [aws_security_group.workstation.id]
  }

  ingress {
    description     = "PostgreSQL"
    from_port       = 5432
    to_port         = 5432
    protocol        = "tcp"
    security_groups = [aws_security_group.workstation.id]
  }

  ingress {
    description     = "OpenSearch HTTPS"
    from_port       = 443
    to_port         = 443
    protocol        = "tcp"
    security_groups = [aws_security_group.workstation.id]
  }
}