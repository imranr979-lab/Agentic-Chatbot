# Agentic-Chatbot-APP-CICD-Deployment-with-Github-Actions-on-AWS

## Deployment Description

1. Build a Docker image of the source code
2. Push the Docker image to Docker Hub
3. Launch an EC2 instance on AWS
4. Pull the Docker image from Docker Hub onto the EC2 instance
5. Run the Docker image on EC2 (Streamlit app on port 8501)

## Setup Steps

### 1. Log in to the AWS Console

### 2. Create an IAM user for deployment

Attach the following policy:

- `AmazonEC2FullAccess`

### 3. Create an EC2 instance (Ubuntu)

### 4. Install Docker on the EC2 instance

Optional:

```bash
sudo apt-get update -y
sudo apt-get upgrade
```

Required:

```bash
curl -fsSL https://get.docker.com -o get-docker.sh
sudo sh get-docker.sh
sudo usermod -aG docker ubuntu
newgrp docker
```

### 5. Open port 8501

In the EC2 instance's Security Group, add an inbound rule allowing TCP port **8501** (Streamlit).

### 6. Configure EC2 as a self-hosted runner

In your GitHub repository: `Settings > Actions > Runners > New self-hosted runner`.
Choose the OS (Linux), then run the commands shown on the EC2 instance one by one.

### 7. Set up GitHub secrets

Go to `Settings > Secrets and variables > Actions` and add:

| Secret | Example / Placeholder value |
|---|---|
| `REGISTRY` | `docker.io` |
| `DOCKER_USERNAME` | your Docker Hub username |
| `DOCKER_PASSWORD` | your Docker Hub password or access token |
| `IMAGE_NAME` | `agentic-chatbot` |
| `AWS_ACCESS_KEY_ID` | your AWS access key ID |
| `AWS_SECRET_ACCESS_KEY` | your AWS secret access key |
| `AWS_REGION` | `us-east-1` |
| `ANTHROPIC_API_KEY` | your Anthropic API key |
| `TAVILY_API_KEY` | your Tavily API key |
| `OPENWEATHER_API_KEY` | your OpenWeather API key |
| `LANGSMITH_TRACING` | `true` |
| `LANGSMITH_ENDPOINT` | `https://api.smith.langchain.com` |
| `LANGSMITH_API_KEY` | your LangSmith API key |
| `LANGSMITH_PROJECT` | `agentic-chatbot-project` |

> **Security note:** Values above are placeholders. Never commit real keys. Keep `.env` in both `.gitignore` and `.dockerignore`, and rotate any key that has ever been exposed.
