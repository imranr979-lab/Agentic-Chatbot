# Security

## Known incident: an Alpha Vantage API key was committed and is still in git history

* The key was added in commit `7c84725` (hard-coded in the `get_stock_price` URL) and removed from the code in `771f423`.
  Removing it from the latest code does **not** remove it from history, forks, clones, caches or pull-request refs.
* The key itself is intentionally not reproduced in this repository or its documentation.

### What to do (in this order)
1. **Revoke / rotate the key now** at Alpha Vantage and create a new one. Treat the old value as public: this is the
   only step that actually ends the exposure.
2. Put the new key only in AWS Secrets Manager (`agentic-chatbot/env`, see `infra/terraform/main.tf`), never in code.
3. Optional but recommended: rewrite history so scanners and casual readers stop finding it:
   `scripts/purge_secret_from_history.sh` (uses `git filter-repo`, reads the old key from an environment variable).
   Force-pushing changes every commit id from the affected point on; collaborators must re-clone, and open PRs and forks
   may still hold the old objects. Ask GitHub Support to purge cached views if the repository was public.
4. Keep `gitleaks` on: CI scans the **full history** on every push (`.github/workflows/cicd.yaml`, config `.gitleaks.toml`);
   `pre-commit install` adds the same check locally.

## Controls in this repository
| Risk | Control |
|---|---|
| Secrets in code or images | Secrets Manager on the server; `.env` and databases in `.gitignore` and `.dockerignore`; gitleaks in CI and pre-commit |
| Over-broad CI credentials | GitHub OIDC role limited to one ECR repo, one SSM document, one instance, only from the `production` environment. No IAM user, no `AmazonEC2FullAccess`, no long-lived AWS keys |
| Self-hosted runner on the prod host | Removed: deploy runs through AWS SSM; no SSH port is open |
| One PDF index shared by all users | Per-owner indexes (`rag_store.py`): signed-in user id, else the chat thread; tested in `tests/test_rag_store.py` |
| State lost on redeploy | Encrypted EBS volume mounted at `/data`, daily snapshots (14 kept) |
| Container hardening | Non-root user, `--cap-drop ALL`, `no-new-privileges`, health check |

## Residual risks (be honest about these)
* Without Streamlit sign-in (OIDC), isolation is per chat thread, not per person: a user who loses their browser session
  loses access to their own PDF, and the app has no authentication or rate limiting. Configure Streamlit's `[auth]` OIDC
  provider for real per-user isolation.
* `FAISS.load_local(..., allow_dangerous_deserialization=True)` unpickles index files. It only opens directories this app
  wrote, but anyone with write access to `/data` could achieve code execution. Keep the volume private.
* The Terraform and the deploy script were never applied to a real AWS account by the author of this change.

Report vulnerabilities privately to the repository owner.
