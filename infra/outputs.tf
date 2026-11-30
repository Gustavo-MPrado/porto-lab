output "vpc_id" { value = aws_vpc.main.id }
output "public_subnet_ids" { value = aws_subnet.public[*].id }
output "private_subnet_ids" { value = aws_subnet.private[*].id }

output "workstation_ip" {
  value = aws_instance.workstation.public_ip
}

output "ssh_command" {
  value = "ssh -i ~/.ssh/porto-lab ec2-user@${aws_instance.workstation.public_ip}"
}

output "valkey_primary_endpoint" {
  value = aws_elasticache_replication_group.valkey.primary_endpoint_address
}

output "valkey_reader_endpoint" {
  value = aws_elasticache_replication_group.valkey.reader_endpoint_address
}

output "valkey_auth_token" {
  value     = random_password.valkey_auth.result
  sensitive = true
}
output "pg_endpoint" { value = aws_db_instance.pg.address }
output "pg_password" {
  value     = random_password.pg.result
  sensitive = true
}
output "opensearch_endpoint" { value = aws_opensearch_domain.os.endpoint }
output "opensearch_password" {
  value     = random_password.os.result
  sensitive = true
}