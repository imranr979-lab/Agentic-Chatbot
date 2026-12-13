#!/usr/bin/env bash
# Runs ON the EC2 instance through the SSM document "agentic-chatbot-deploy" (see infra/terraform/main.tf).
# Usage: deploy.sh <ecr-image-uri>
#
# * Secrets are read from AWS Secrets Manager with the instance role. They never pass through GitHub or the SSM
#   command line (command parameters are stored in SSM history), and the env file lives on tmpfs with mode 600.
# * Persistent state (SQLite checkpoints, per-owner FAISS indexes, eval traces) lives on the EBS volume mounted at
#   /data and is bind-mounted into the container, so deploys and container restarts do not lose it.
# * Blue/green-lite with automatic rollback: the old container is kept until the new one passes the health check.
set -euo pipefail

IMAGE="${1:?usage: deploy.sh <ecr-image-uri>}"
REGION="${AWS_REGION:-us-east-1}"
SECRET_ID="${SECRET_ID:-agentic-chatbot/env}"
DATA_DIR=/data
NAME=stapp
ENV_FILE=/run/chatbot.env     # /run is tmpfs: never written to disk

REQUIRED="ANTHROPIC_API_KEY TAVILY_API_KEY OPENWEATHER_API_KEY VOYAGE_API_KEY ALPHAVANTAGE_API_KEY"

echo "[deploy] logging in to ECR"
REGISTRY="${IMAGE%%/*}"
aws ecr get-login-password --region "$REGION" | docker login --username AWS --password-stdin "$REGISTRY" >/dev/null

echo "[deploy] reading secrets"
umask 077
aws secretsmanager get-secret-value --region "$REGION" --secret-id "$SECRET_ID" --query SecretString --output text \
  | python3 -c 'import json,sys; [print(f"{k}={v}") for k,v in json.load(sys.stdin).items()]' > "$ENV_FILE"
for name in $REQUIRED; do
  grep -q "^${name}=." "$ENV_FILE" || { echo "[deploy] required secret $name is missing or empty"; rm -f "$ENV_FILE"; exit 1; }
done

mkdir -p "$DATA_DIR"
chown -R 10001:10001 "$DATA_DIR"

echo "[deploy] pulling $IMAGE"
docker pull "$IMAGE" >/dev/null

HAD_PREVIOUS=false
docker rm -f "${NAME}-previous" >/dev/null 2>&1 || true
# NB: no double-curly braces anywhere in this file: SSM would treat them as document parameters.
if [ -n "$(docker ps -aq --filter "name=^${NAME}\$")" ]; then
  docker stop "$NAME" >/dev/null
  docker rename "$NAME" "${NAME}-previous"
  HAD_PREVIOUS=true
fi

echo "[deploy] starting new container"
docker run -d --restart unless-stopped --name "$NAME" -p 8501:8501 \
  --env-file "$ENV_FILE" -e DATA_DIR=/app/data \
  -v "$DATA_DIR:/app/data" \
  --cap-drop ALL --security-opt no-new-privileges \
  "$IMAGE" >/dev/null
rm -f "$ENV_FILE"

healthy=false
for _ in $(seq 1 18); do
  if docker exec "$NAME" python -c "import urllib.request; urllib.request.urlopen('http://localhost:8501/_stcore/health')" >/dev/null 2>&1; then
    healthy=true; break
  fi
  sleep 5
done

if [ "$healthy" = true ]; then
  echo "[deploy] healthy; removing previous container"
  docker rm -f "${NAME}-previous" >/dev/null 2>&1 || true
  docker image prune -f >/dev/null
  echo "[deploy] OK $IMAGE"
  exit 0
fi

echo "[deploy] new container unhealthy; rolling back"
docker logs --tail 80 "$NAME" || true
docker rm -f "$NAME" >/dev/null 2>&1 || true
if [ "$HAD_PREVIOUS" = true ]; then
  docker rename "${NAME}-previous" "$NAME"
  docker start "$NAME" >/dev/null
  echo "[deploy] rolled back to the previous container"
else
  echo "[deploy] no previous container to restore"
fi
exit 1
