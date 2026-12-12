# CI/CD on AWS

Workflow: `.github/workflows/cicd.yaml` (Streamlit AWS CI/CD). Triggers: push to `main` (README-only changes ignored) and manual run. Only one deployment runs at a time.

```mermaid
flowchart LR
    P[Push to main] --> CI[CI: ruff + pytest]
    CI --> B[Build and push to Docker Hub]
    B --> D[Self-hosted runner on EC2]
    D --> R[Run container :8501]
    R --> H{Health check}
    H -- ok --> OK[Remove old container]
    H -- fail --> RB[Roll back to previous container]
```

## Jobs
| Job | Runner | What it does |
|---|---|---|
| Continuous Integration | GitHub-hosted | Python 3.11, install dependencies, `ruff check .`, `pytest` (runs the key-free evaluation tests in `tests/`) |
| Build and Push Docker Image | GitHub-hosted | Buildx, login to Docker Hub, push `USER/agentic-chatbot:main` and `:<commit SHA>` (GitHub Actions cache) |
| Deploy to AWS EC2 | self-hosted (the EC2 instance) | Login, validate secrets, pull the commit image, rename the running container `stapp` to `stapp-previous`, run the new one, verify, roll back on failure, prune images |

## One-time setup
1. **IAM user** with `AmazonEC2FullAccess`.
2. **EC2 (Ubuntu)** and install Docker:
   ```bash
   curl -fsSL https://get.docker.com -o get-docker.sh
   sudo sh get-docker.sh
   sudo usermod -aG docker ubuntu
   newgrp docker
   ```
3. **Security group:** inbound TCP 8501.
4. **Self-hosted runner:** repo Settings, Actions, Runners, New self-hosted runner (Linux); run the shown commands on the instance.
5. **Secrets:** `DOCKER_USERNAME`, `DOCKER_PASSWORD` (access token), `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`, `AWS_REGION`, `ANTHROPIC_API_KEY`, `TAVILY_API_KEY`, `OPENWEATHER_API_KEY`, `VOYAGE_API_KEY`, `LANGSMITH_TRACING`, `LANGSMITH_ENDPOINT`, `LANGSMITH_API_KEY`, `LANGSMITH_PROJECT`.

## Verification and rollback
After starting the container the job waits 10 seconds, confirms it is running, then polls `http://localhost:8501/_stcore/health` inside the container up to 12 times. On any failure the new container is removed and the previous one is renamed back and restarted.

## Operations
- The app is at `http://<EC2 public IP>:8501`.
- Logs: `docker logs stapp`.
- **Data persistence:** `chatbot.db` and `faiss_db/` live in the container filesystem, so each deploy starts clean. To keep them, mount a host folder and point the code paths at it.
