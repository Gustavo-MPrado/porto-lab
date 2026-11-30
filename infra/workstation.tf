# AMI mais recente do Amazon Linux 2023, publicada pela AWS no Parameter Store
data "aws_ssm_parameter" "al2023" {
  name = "/aws/service/ami-amazon-linux-latest/al2023-ami-kernel-default-x86_64"
}

resource "aws_key_pair" "lab" {
  key_name   = "${var.project}-key"
  public_key = file(pathexpand(var.ssh_public_key_path))
}

# ---------- IAM: quem o EC2 "é" ----------
data "aws_iam_policy_document" "ec2_trust" {
  statement {
    actions = ["sts:AssumeRole"]
    principals {
      type        = "Service"
      identifiers = ["ec2.amazonaws.com"]
    }
  }
}

resource "aws_iam_role" "workstation" {
  name               = "${var.project}-workstation"
  assume_role_policy = data.aws_iam_policy_document.ec2_trust.json
}

# Permissão mínima para chamar o Bedrock (LLM e embeddings)
data "aws_iam_policy_document" "bedrock" {
  statement {
    actions   = ["bedrock:InvokeModel", "bedrock:InvokeModelWithResponseStream"]
    resources = ["*"] # em produção: restringir aos ARNs dos modelos e perfis usados
  }
}

resource "aws_iam_role_policy" "bedrock" {
  name   = "bedrock-invoke"
  role   = aws_iam_role.workstation.id
  policy = data.aws_iam_policy_document.bedrock.json
}

# Session Manager: acesso de emergência sem SSH
resource "aws_iam_role_policy_attachment" "ssm" {
  role       = aws_iam_role.workstation.name
  policy_arn = "arn:aws:iam::aws:policy/AmazonSSMManagedInstanceCore"
}

resource "aws_iam_instance_profile" "workstation" {
  name = "${var.project}-workstation"
  role = aws_iam_role.workstation.name
}

# ---------- A instância ----------
resource "aws_instance" "workstation" {
  ami                    = nonsensitive(data.aws_ssm_parameter.al2023.value)
  instance_type          = var.workstation_type
  subnet_id              = aws_subnet.public[0].id
  vpc_security_group_ids = [aws_security_group.workstation.id]
  key_name               = aws_key_pair.lab.key_name
  iam_instance_profile   = aws_iam_instance_profile.workstation.name

  metadata_options {
    http_tokens = "required" # IMDSv2 obrigatório
  }

  root_block_device {
    volume_size = 30
    volume_type = "gp3"
    encrypted   = true
  }

  user_data = <<-EOF
    #!/bin/bash
    dnf install -y git tmux htop jq
    dnf install -y postgresql16 || dnf install -y postgresql15 || true
    dnf install -y valkey || dnf install -y redis6 || true
    sudo -u ec2-user bash -c 'curl -LsSf https://astral.sh/uv/install.sh | sh'
  EOF

  tags = { Name = "${var.project}-workstation" }
}