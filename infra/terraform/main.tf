# Agentic Chatbot on AWS: one EC2 instance in a private subnet behind an HTTPS ALB, state on an encrypted EBS volume
# with daily snapshots, deploys through SSM (no SSH, no self-hosted runner), images in ECR, secrets in Secrets Manager,
# GitHub Actions authenticated by OIDC with a least-privilege role (replaces the IAM user + AmazonEC2FullAccess).
#
# STATUS: template. Syntax-checked only; never applied to a real account. Run `terraform plan` and read it first.
terraform {
  required_version = ">= 1.6"
  required_providers { aws = { source = "hashicorp/aws", version = "~> 5.0" } }
}
provider "aws" { region = var.region }

variable "region" { default = "us-east-1" }
variable "name" { default = "agentic-chatbot" }
variable "github_repo" { description = "owner/repo allowed to deploy, e.g. imranr979-lab/Agentic-Chatbot" }
variable "certificate_arn" { description = "ACM certificate for the HTTPS listener" }
variable "instance_type" { default = "t3.small" }
variable "data_volume_gb" { default = 20 }

data "aws_availability_zones" "az" {}

module "vpc" {
  source             = "terraform-aws-modules/vpc/aws"
  version            = "~> 5.0"
  name               = var.name
  cidr               = "10.40.0.0/16"
  azs                = slice(data.aws_availability_zones.az.names, 0, 2)
  private_subnets    = ["10.40.1.0/24", "10.40.2.0/24"]
  public_subnets     = ["10.40.101.0/24", "10.40.102.0/24"]
  enable_nat_gateway = true
  single_nat_gateway = true
}

# ---------------------------------------------------------------- registry and secrets
resource "aws_ecr_repository" "app" {
  name                 = var.name
  image_tag_mutability = "IMMUTABLE"
  image_scanning_configuration { scan_on_push = true }
}
resource "aws_ecr_lifecycle_policy" "app" {
  repository = aws_ecr_repository.app.name
  policy = jsonencode({ rules = [{
    rulePriority = 1
    description  = "keep the last 20 images"
    selection    = { tagStatus = "any", countType = "imageCountMoreThan", countNumber = 20 }
    action       = { type = "expire" }
  }] })
}

# One JSON secret holding every key the app needs. Terraform creates the container only; set the value out-of-band:
#   aws secretsmanager put-secret-value --secret-id agentic-chatbot/env --secret-string file://env.json
# (env.json: {"ANTHROPIC_API_KEY": "...", "TAVILY_API_KEY": "...", ...}; delete the file afterwards)
resource "aws_secretsmanager_secret" "env" { name = "${var.name}/env" }

# ---------------------------------------------------------------- instance role (what the server itself may do)
data "aws_iam_policy_document" "ec2_trust" {
  statement {
    actions = ["sts:AssumeRole"]
    principals {
      type        = "Service"
      identifiers = ["ec2.amazonaws.com"]
    }
  }
}
resource "aws_iam_role" "instance" {
  name               = "${var.name}-instance"
  assume_role_policy = data.aws_iam_policy_document.ec2_trust.json
}
resource "aws_iam_role_policy_attachment" "ssm_core" {
  role       = aws_iam_role.instance.name
  policy_arn = "arn:aws:iam::aws:policy/AmazonSSMManagedInstanceCore"
}
data "aws_iam_policy_document" "instance_perms" {
  statement {
    actions   = ["ecr:GetAuthorizationToken"]
    resources = ["*"]
  }
  statement {
    actions   = ["ecr:BatchGetImage", "ecr:GetDownloadUrlForLayer", "ecr:BatchCheckLayerAvailability"]
    resources = [aws_ecr_repository.app.arn]
  }
  statement {
    actions   = ["secretsmanager:GetSecretValue"]
    resources = [aws_secretsmanager_secret.env.arn]
  }
}
resource "aws_iam_role_policy" "instance" {
  role   = aws_iam_role.instance.id
  policy = data.aws_iam_policy_document.instance_perms.json
}
resource "aws_iam_instance_profile" "instance" {
  name = "${var.name}-instance"
  role = aws_iam_role.instance.name
}

# ---------------------------------------------------------------- network
resource "aws_security_group" "alb" {
  name   = "${var.name}-alb"
  vpc_id = module.vpc.vpc_id
  ingress {
    from_port   = 443
    to_port     = 443
    protocol    = "tcp"
    cidr_blocks = ["0.0.0.0/0"]
  }
  egress {
    from_port   = 0
    to_port     = 0
    protocol    = "-1"
    cidr_blocks = ["0.0.0.0/0"]
  }
}
# No SSH rule at all: shell access is through SSM Session Manager. The app port is reachable from the ALB only.
resource "aws_security_group" "instance" {
  name   = "${var.name}-instance"
  vpc_id = module.vpc.vpc_id
  ingress {
    from_port       = 8501
    to_port         = 8501
    protocol        = "tcp"
    security_groups = [aws_security_group.alb.id]
  }
  egress {
    from_port   = 0
    to_port     = 0
    protocol    = "-1"
    cidr_blocks = ["0.0.0.0/0"]
  }
}

# ---------------------------------------------------------------- compute and persistent state
data "aws_ssm_parameter" "al2023" {
  name = "/aws/service/ami-amazon-linux-latest/al2023-ami-kernel-default-x86_64"
}
resource "aws_instance" "app" {
  ami                    = data.aws_ssm_parameter.al2023.value
  instance_type          = var.instance_type
  subnet_id              = module.vpc.private_subnets[0]
  vpc_security_group_ids = [aws_security_group.instance.id]
  iam_instance_profile   = aws_iam_instance_profile.instance.name
  metadata_options {
    http_tokens   = "required" # IMDSv2 only
    http_endpoint = "enabled"
  }
  root_block_device {
    encrypted   = true
    volume_size = 16
  }
  user_data_replace_on_change = false
  user_data                   = <<-EOT
    #!/bin/bash
    set -euxo pipefail
    dnf install -y docker python3
    systemctl enable --now docker
    # Format the data volume once, then mount it at /data by UUID (survives reboots and instance replacement).
    DEV=/dev/nvme1n1; [ -e "$DEV" ] || DEV=/dev/sdf
    blkid "$DEV" || mkfs.ext4 -L chatbotdata "$DEV"
    mkdir -p /data
    grep -q chatbotdata /etc/fstab || echo "LABEL=chatbotdata /data ext4 defaults,nofail 0 2" >> /etc/fstab
    mount -a
    chown 10001:10001 /data
  EOT
  tags                        = { Name = var.name, Backup = "chatbot-data" }
  lifecycle { ignore_changes = [ami] } # AMI drift must not replace the box; patch via SSM Patch Manager
}
resource "aws_ebs_volume" "data" {
  availability_zone = aws_instance.app.availability_zone
  size              = var.data_volume_gb
  type              = "gp3"
  encrypted         = true
  tags              = { Name = "${var.name}-data", Backup = "chatbot-data" }
  lifecycle { prevent_destroy = true } # this volume IS the state (conversations, PDF indexes)
}
resource "aws_volume_attachment" "data" {
  device_name = "/dev/sdf"
  volume_id   = aws_ebs_volume.data.id
  instance_id = aws_instance.app.id
}

# Daily snapshots, keep 14
data "aws_iam_policy_document" "dlm_trust" {
  statement {
    actions = ["sts:AssumeRole"]
    principals {
      type        = "Service"
      identifiers = ["dlm.amazonaws.com"]
    }
  }
}
resource "aws_iam_role" "dlm" {
  name               = "${var.name}-dlm"
  assume_role_policy = data.aws_iam_policy_document.dlm_trust.json
}
resource "aws_iam_role_policy_attachment" "dlm" {
  role       = aws_iam_role.dlm.name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AWSDataLifecycleManagerServiceRole"
}
resource "aws_dlm_lifecycle_policy" "data" {
  description        = "${var.name} data volume daily snapshots"
  execution_role_arn = aws_iam_role.dlm.arn
  state              = "ENABLED"
  policy_details {
    resource_types = ["VOLUME"]
    target_tags    = { Backup = "chatbot-data" }
    schedule {
      name = "daily"
      create_rule {
        interval      = 24
        interval_unit = "HOURS"
        times         = ["03:00"]
      }
      retain_rule { count = 14 }
      copy_tags = true
    }
  }
}

# ---------------------------------------------------------------- load balancer (HTTPS in front of Streamlit)
resource "aws_lb" "this" {
  name               = var.name
  load_balancer_type = "application"
  subnets            = module.vpc.public_subnets
  security_groups    = [aws_security_group.alb.id]
}
resource "aws_lb_target_group" "app" {
  name        = var.name
  port        = 8501
  protocol    = "HTTP"
  target_type = "instance"
  vpc_id      = module.vpc.vpc_id
  health_check { path = "/_stcore/health" }
  stickiness {
    type    = "lb_cookie"
    enabled = true # Streamlit keeps session state on the server and needs a sticky websocket
  }
}
resource "aws_lb_target_group_attachment" "app" {
  target_group_arn = aws_lb_target_group.app.arn
  target_id        = aws_instance.app.id
}
resource "aws_lb_listener" "https" {
  load_balancer_arn = aws_lb.this.arn
  port              = 443
  protocol          = "HTTPS"
  certificate_arn   = var.certificate_arn
  default_action {
    type             = "forward"
    target_group_arn = aws_lb_target_group.app.arn
  }
}

# ---------------------------------------------------------------- deploy through SSM (the deploy script is the document)
resource "aws_ssm_document" "deploy" {
  name            = "${var.name}-deploy"
  document_type   = "Command"
  document_format = "JSON"
  content = jsonencode({
    schemaVersion = "2.2"
    description   = "Deploy an image from ECR (script: deploy/deploy.sh)"
    parameters    = { ImageUri = { type = "String", allowedPattern = "^[0-9]{12}\\.dkr\\.ecr\\.[a-z0-9-]+\\.amazonaws\\.com/[a-z0-9._/-]+:[A-Za-z0-9._-]+$" } }
    mainSteps = [{
      action = "aws:runShellScript"
      name   = "deploy"
      inputs = { timeoutSeconds = "600", runCommand = [
        "cat > /usr/local/bin/deploy-chatbot <<'SCRIPT'",
        file("${path.module}/../../deploy/deploy.sh"),
        "SCRIPT",
        "chmod 755 /usr/local/bin/deploy-chatbot",
        "AWS_REGION=${var.region} /usr/local/bin/deploy-chatbot '{{ ImageUri }}'",
      ] }
    }]
  })
}

# ---------------------------------------------------------------- GitHub OIDC role (replaces the IAM user and AmazonEC2FullAccess)
resource "aws_iam_openid_connect_provider" "github" {
  url             = "https://token.actions.githubusercontent.com"
  client_id_list  = ["sts.amazonaws.com"]
  thumbprint_list = ["6938fd4d98bab03faadb97b34396831e3780aea1"]
}
data "aws_iam_policy_document" "gha_trust" {
  statement {
    actions = ["sts:AssumeRoleWithWebIdentity"]
    principals {
      type        = "Federated"
      identifiers = [aws_iam_openid_connect_provider.github.arn]
    }
    condition {
      test     = "StringEquals"
      variable = "token.actions.githubusercontent.com:aud"
      values   = ["sts.amazonaws.com"]
    }
    condition {
      test     = "StringEquals"
      variable = "token.actions.githubusercontent.com:sub"
      values   = ["repo:${var.github_repo}:environment:production"] # only the approval-gated environment can deploy
    }
  }
}
resource "aws_iam_role" "gha_deploy" {
  name               = "${var.name}-gha-deploy"
  assume_role_policy = data.aws_iam_policy_document.gha_trust.json
}
data "aws_caller_identity" "me" {}
data "aws_iam_policy_document" "gha_perms" {
  statement { # push images to ONE repository
    actions   = ["ecr:GetAuthorizationToken"]
    resources = ["*"]
  }
  statement {
    actions   = ["ecr:BatchCheckLayerAvailability", "ecr:InitiateLayerUpload", "ecr:UploadLayerPart", "ecr:CompleteLayerUpload", "ecr:PutImage", "ecr:BatchGetImage"]
    resources = [aws_ecr_repository.app.arn]
  }
  statement { # run ONE document on ONE instance
    actions = ["ssm:SendCommand"]
    resources = [
      aws_ssm_document.deploy.arn,
      "arn:aws:ec2:${var.region}:${data.aws_caller_identity.me.account_id}:instance/${aws_instance.app.id}",
    ]
  }
  statement {
    actions   = ["ssm:GetCommandInvocation", "ssm:ListCommandInvocations"]
    resources = ["*"] # these read calls do not support resource-level permissions
  }
}
resource "aws_iam_role_policy" "gha" {
  role   = aws_iam_role.gha_deploy.id
  policy = data.aws_iam_policy_document.gha_perms.json
}

output "gha_role_arn" { value = aws_iam_role.gha_deploy.arn }
output "ecr_url" { value = aws_ecr_repository.app.repository_url }
output "instance_id" { value = aws_instance.app.id }
output "alb_dns" { value = aws_lb.this.dns_name }
