# Security

## Past incident: an Alpha Vantage API key was committed (history purged 14 Dec 2026)

* A key was hard-coded in the `get_stock_price` URL in an early commit and later removed from the code. Removing it from the
  code did **not** remove it from history, so it was treated as exposed.
* **History rewrite done (14 Dec 2026):** `scripts/purge_secret_from_history.sh` (git filter-repo) replaced the value in all
  branches and the rewritten history was force-pushed. Every commit id changed, so the old commit ids in earlier notes no
  longer exist. Verified afterwards on a fresh clone: no commit contains a literal key after `apikey=`, and a full-history
  `gitleaks` scan with `.gitleaks.toml` reports no leaks.
* **Key revoked and replaced at Alpha Vantage: YYYY-MM-DD (owner to fill in).** The rewrite does not undo exposure
  (forks, clones, caches and pull-request refs may have held the old objects); revoking the key is the step that ends it.
* The key itself is intentionally not reproduced in this repository or its documentation.

### Checklist (status)
1. [x] History rewritten and force-pushed; fresh clone verified clean.
2. [ ] Old key revoked at Alpha Vantage, new key stored only in AWS Secrets Manager (`agentic-chatbot/env`, see `infra/terraform/main.tf`).
3. [x] `gitleaks` runs on the full history in CI (`.github/workflows/cicd.yaml`, config `.gitleaks.toml`) and locally (`pre-commit install`).
4. [ ] If the repository was ever public, ask GitHub Support to purge cached views of the old commits; delete stale forks, branches and open pull requests.
5. [ ] Everyone with an old clone deletes it and re-clones; never push from an old clone.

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
