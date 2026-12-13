# CI/CD on AWS

Workflow: `.github/workflows/cicd.yaml`. Triggers: push to `main` (README and wiki-only changes ignored), pull requests (CI and secret scan only), and manual run. One deployment at a time.

```mermaid
flowchart LR
    P[Push to main] --> CI[ruff + pytest]
    P --> GL[gitleaks: full history]
    CI --> B[Build, push to ECR: tag = commit SHA]
    GL --> B
    B --> A{production environment approval}
    A -- OIDC role --> S[SSM Run Command: deploy.sh on the instance]
    S --> R[Run container :8501, /data mounted]
    R --> H{Health check}
    H -- ok --> OK[Remove old container]
    H -- fail --> RB[Roll back to previous container]
```

![Platform architecture](https://raw.githubusercontent.com/imranr979-lab/Agentic-Chatbot/main/Architecture/platform.png)

## Jobs
| Job | Runner | What it does |
|---|---|---|
| Continuous Integration | GitHub-hosted | Python 3.11, dependencies, `ruff check .`, `pytest` (evaluation, safe math, per-owner RAG isolation) |
| Secret scan | GitHub-hosted | gitleaks over the whole history (`.gitleaks.toml` adds a rule for Alpha Vantage URLs) |
| Build, push and deploy | GitHub-hosted, `production` environment | OIDC role, Buildx build, push `ECR/agentic-chatbot:<sha>` (immutable), `aws ssm send-command` with the document `agentic-chatbot-deploy`, fail the job unless the invocation status is `Success` |

## What changed and why
| Before | Now | Why |
|---|---|---|
| IAM user with `AmazonEC2FullAccess` and long-lived keys in GitHub secrets | GitHub OIDC role scoped to one ECR repo, one SSM document, one instance, only from the `production` environment | Blast radius of a leaked or abused credential |
| Docker Hub | ECR with immutable tags, scan on push, lifecycle policy | Same-account registry, no registry password in GitHub |
| Self-hosted runner on the production host | SSM Run Command, GitHub-hosted runner | A runner on the prod box executes any workflow code with host access |
| Keys passed through GitHub secrets to `docker run -e` | Secrets Manager, read on the instance into a tmpfs env file | Secrets never in the CI log path or SSM command history |
| State inside the container | Encrypted EBS at `/data` + daily snapshots (14 kept) | Redeploys keep conversations and PDF indexes |
| Port 8501 open | ALB (HTTPS) only; no SSH; shell via SSM Session Manager | Smaller attack surface |

## One-time setup
See the README section "CI/CD to AWS EC2" (Terraform, `put-secret-value`, repository variables `AWS_DEPLOY_ROLE_ARN` and `EC2_INSTANCE_ID`, `production` environment reviewers). Terraform is in `infra/terraform/main.tf`; `infra.yml` runs `terraform validate` and shellcheck on pull requests.

## Verification and rollback
`deploy/deploy.sh` starts the new container, then polls `http://localhost:8501/_stcore/health` inside it up to 18 times (5 s apart). On failure it removes the new container, restores the previous one and exits non-zero, so the workflow fails.

## Operations
- Logs: `aws ssm start-session --target <instance-id>` then `docker logs stapp`.
- Data: `/data` (EBS). Restore from a snapshot by creating a volume from it and attaching it with Terraform.
- **Status:** the Terraform and deploy script are syntax-checked only; apply to a sandbox account first.
