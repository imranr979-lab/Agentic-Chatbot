# Troubleshooting

## Problems and fixes
| Symptom | Cause | Fix |
|---|---|---|
| `ModuleNotFoundError` or install fails | Wrong Python or missing venv | Use Python 3.11 in a fresh virtual environment |
| PDF questions fail or say no index | No PDF uploaded yet, or `VOYAGE_API_KEY` missing | Attach a PDF first; set `VOYAGE_API_KEY` |
| "Weather API key is missing / invalid" | Key not set or not yet active | Set `OPENWEATHER_API_KEY`; new keys can take a while to activate |
| Search returns nothing | `TAVILY_API_KEY` missing | Set the key |
| Approve / Reject does not appear | Run did not reach `interrupt()` | Ask clearly to buy a stock with a symbol and quantity |
| Conversations gone after deploy | `/data` is not mounted | Use `deploy/deploy.sh` (mounts the EBS volume at `/app/data`, `DATA_DIR`); check `df -h /data` on the instance |
| Deploy fails with "required secret X is missing" | The Secrets Manager secret `agentic-chatbot/env` lacks a key | `aws secretsmanager put-secret-value ...` with all keys (see README) |
| `ruff check .` fails in CI | Lint errors (rules E, F, I) | Run `ruff check . --fix` locally |
| Page not reachable | ALB target unhealthy or certificate missing | Check the target group health in the console; the instance only accepts 8501 from the ALB (no direct access by design) |
| Cannot SSH | There is no SSH by design | Use SSM Session Manager: `aws ssm start-session --target <instance-id>` |
| Deploy job: `AccessDenied` on `ssm:SendCommand` | Job did not run in the `production` environment, or wrong role/instance variables | The OIDC trust only allows `repo:OWNER/REPO:environment:production`; check `AWS_DEPLOY_ROLE_ARN` and `EC2_INSTANCE_ID` |
| "No PDF has been uploaded in this conversation" | PDF indexes are per owner; without sign-in the owner is the chat thread | Upload the PDF in the same chat, or enable Streamlit sign-in |
| gitleaks fails the build | A secret-looking value is in the tree or history | Revoke it, remove it, and see `SECURITY.md` (history rewrite is optional) |

## Status of earlier known issues
These were listed here as open; the current code and repository fix them:
| Earlier issue | Status |
|---|---|
| Hard-coded Alpha Vantage key in `get_stock_price` | **Fixed**: the code reads `ALPHAVANTAGE_API_KEY`, and the git history was purged on 14 Dec 2026 and verified clean with `gitleaks`. Revoking the old key at the provider is tracked in [SECURITY.md](https://github.com/imranr979-lab/Agentic-Chatbot/blob/main/SECURITY.md) |
| `eval` in the calculator | **Fixed**: `safe_math.py` uses an `ast` allow-list parser with tests |
| Dockerfile `pio` typo | **Fixed** (`pip`) |
| Generated files in git | **Fixed**: `.gitignore` and `.dockerignore` now exclude `.env`, databases, `faiss*/`, `.idea/` (the earlier `.dockerignore` listed only virtualenvs, so `.env` could be copied into an image) |
| `VOYAGE_API_KEY` missing from the secrets list | **Fixed** (all keys are now in the Secrets Manager secret) |
| Single shared PDF index | **Fixed**: per-owner indexes (`rag_store.py`) |
| State inside the container | **Fixed**: EBS volume at `/data`, daily snapshots |
| `AmazonEC2FullAccess`, Docker Hub, self-hosted runner | **Replaced**: OIDC role with least privilege, ECR, SSM deploy |
