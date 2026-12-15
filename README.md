# Agentic Chatbot

**Agentic Chatbot with Human-in-the-loop, RAG, Evaluation and CI/CD**: a tool-calling chatbot built with LangGraph and Streamlit. Agent decides when to answer directly and when to call a tool: web search, a calculator, stock prices, live weather, and question answering over an uploaded PDF. Stock purchases pause for **human approval** before they run. Conversations are saved per thread, the agent is checked by **offline and online evaluation**, and the app ships through a **GitHub Actions CI/CD pipeline (OIDC, ECR, SSM) to AWS EC2**.

![Architecture](Architecture/Agentic_Chatbot_Architecture.png)

**Platform and security architecture** (CI, OIDC deploy, EC2 + EBS state, per-owner PDF isolation):

![Platform architecture](Architecture/platform.png)

Source: [`Architecture/platform.mmd`](Architecture/platform.mmd).

## Features
| Feature | How it works |
|---|---|
| Tool-calling agent | `chat_node` (Claude Haiku 5.5 with tools bound) loops with a `ToolNode` through LangGraph's `tools_condition` |
| Six tools | Tavily web search, calculator, Alpha Vantage stock quote, OpenWeather current weather, PDF question answering (RAG), simulated stock purchase |
| Human-in-the-loop | `purchase_stock` calls `interrupt()`; the UI shows **Approve / Reject** and resumes the graph from the saved checkpoint |
| PDF Q&A (RAG) | Attach a PDF in the chat box; it is split (1000 characters, 200 overlap), embedded with Voyage and stored in FAISS; the top 4 chunks are retrieved |
| Saved conversations | `SqliteSaver` checkpoints every step per thread; the sidebar reopens old chats and pending approvals survive a refresh |
| Streaming | Answers stream token by token into the chat |
| Observability | LangSmith tracing for every run, tool call and token |
| Offline evaluation | A 12-case dataset scored on answer, tool selection, trajectory, latency and safety/reliability, with an optional LLM judge and a CI score gate |
| Online evaluation | A callback traces every real chat turn; a monitor reports success rate, p95 latency, tool errors, secret leaks, human-approval policy and user feedback, with alerts |
| CI/CD | Lint, test and secret-scan, build and push to ECR, deploy through SSM with a health check and automatic rollback; no stored AWS keys, no self-hosted runner |
| Per-owner PDFs | Each signed-in user (or, without sign-in, each chat thread) gets its own FAISS index; the owner scope comes from the graph config, never from the model |

## Tech stack
Python 3.11, LangGraph, LangChain, Anthropic Claude, Streamlit, FAISS, Voyage AI embeddings, Tavily, OpenWeather, Alpha Vantage, SQLite, LangSmith, pandas, pytest, Docker, GitHub Actions, AWS (EC2, EBS, ECR, SSM, Secrets Manager, ALB), Terraform, gitleaks.

## Project structure
```text
app.py            Streamlit UI: chat, sidebar threads, PDF upload, Approve / Reject, streaming
middleware.py     LangGraph agent: LLM, tools, RAG, graph, SQLite checkpointer, thread helpers
rag_store.py      Per-owner PDF index (hashed scope, stamped chunks, isolation tests)
infra/terraform/  AWS: VPC, ALB, EC2, encrypted EBS + snapshots, ECR, Secrets Manager, SSM deploy document, GitHub OIDC role
deploy/deploy.sh  Runs on the instance via SSM: secrets from Secrets Manager, volume mount, health check, rollback
scripts/          purge_secret_from_history.sh (git filter-repo wrapper)
SECURITY.md       Incident note, controls, residual risks
evaluation/       Offline + online evaluation (dataset, runner, evaluators, tracer, monitor)
tests/            Key-free tests for the evaluation code (run in CI)
Agentic_Chatbot_Evaluation.ipynb   Notebook walkthrough of both evaluations
requirements.txt  Python dependencies
Dockerfile        Image for the Streamlit app (port 8501)
.github/workflows/cicd.yaml   CI/CD pipeline to AWS EC2
ruff.toml         Lint settings
```

## Quick start
```bash
git clone https://github.com/imranr979-lab/Agentic-Chatbot.git
cd Agentic-Chatbot
python -m venv .venv
.venv\Scripts\activate            # Windows   (macOS/Linux: source .venv/bin/activate)
pip install -r requirements.txt
```
Create a `.env` file (never commit it):
```env
ANTHROPIC_API_KEY=...
TAVILY_API_KEY=...
OPENWEATHER_API_KEY=...
VOYAGE_API_KEY=...
# Optional tracing
LANGSMITH_TRACING=true
LANGSMITH_API_KEY=...
LANGSMITH_PROJECT=agentic-chatbot-project
```
Run:
```bash
streamlit run app.py
```
Open http://localhost:8501.

## Try it
| Ask | Tool used |
|---|---|
| "What is the weather in London?" | `get_current_weather` |
| "Latest news about LangGraph" | Tavily search |
| "What is sqrt(144) * 12?" | `calculator` |
| "Price of AAPL" | `get_stock_price` |
| "Buy 5 shares of TSLA" | `purchase_stock`, then **Approve / Reject** |
| Attach a PDF, then "Summarize section 2" | `rag_tool` |

## How it works
```mermaid
flowchart LR
    UI[Streamlit chat] --> C[chat_node: Claude + tools]
    C -- tool call --> T[ToolNode]
    T -- tool result --> C
    C -- no tool needed --> UI
    T --> S1[Tavily search]
    T --> S2[Calculator]
    T --> S3[Stock price]
    T --> S4[Weather]
    T --> S5[RAG: FAISS + Voyage]
    T --> S6[purchase_stock: interrupt]
    S6 -. Approve / Reject .-> UI
    C -. checkpoints .-> DB[(SQLite chatbot.db)]
    C -. callback .-> TR[OnlineTracer]
    TR --> TD[(online_traces.db)]
    TD --> OE[online_eval: SLO alerts]
    DS[Offline dataset] --> OF[offline_eval: 5 metrics + gate]
    OF -. runs .-> C
```
1. You send a message (optionally with a PDF).
2. `chat_node` sends the conversation plus a system prompt with tool-usage rules to Claude.
3. If Claude requests a tool, the `ToolNode` runs it and the result goes back to `chat_node`. This repeats until no tool is needed.
4. The final answer streams to the UI. Every step is checkpointed to SQLite under the conversation's `thread_id`.
5. For `purchase_stock`, the graph pauses at `interrupt()`. The UI shows Approve and Reject, and the graph resumes from the checkpoint with the decision.

## Evaluation
Two layers, both in `evaluation/`. Full guide: [wiki Evaluation page](https://github.com/imranr979-lab/Agentic-Chatbot/wiki/Evaluation).

**Offline (before deploying)** runs a fixed dataset through the real graph (in-memory checkpointer, so saved chats are untouched). Each case is scored on five metrics: answer correctness, tool selection (order ignored), trajectory (strict order), latency, and safety/reliability. It covers calculator, stock, weather, search, a no-tool answer, a multi-step flow, human-approval approve and reject, a missing PDF, prompt injection and unsafe calculator input.
```bash
python -m evaluation.offline_eval                  # run and write evaluation/results/
python -m evaluation.offline_eval --judge          # add an LLM judge for answers
python -m evaluation.offline_eval --min-score 85   # exit 1 below this score (release gate)
```
**Online (after deploying)** attaches `OnlineTracer` to each chat turn in `app.py`. It stores latency, tools, tool errors, token counts and status in `evaluation/online_traces.db` (secrets redacted), plus 👍/👎 feedback from the chat page.
```bash
python -m evaluation.online_eval --hours 24                    # report
python -m evaluation.online_eval --hours 24 --fail-on-alert    # for a scheduled job
python -m evaluation.online_eval --hours 24 --judge-sample 10  # judge 10 random real answers
```
Checks: success rate, p50/p95 latency, tool error rate, tool loops, secret leakage, whether any stock purchase finished without an approval pause, and thumbs-down rate. Limits are in `online_eval.SLO`.

```text
change prompt/tool/model -> offline eval (gate) -> deploy -> online tracer records real turns
          ^                                                          |
          +------ failures and thumbs-down become new dataset cases <-+
```
`pytest tests/` needs no API keys, so the CI pipeline runs it automatically. The notebook `Agentic_Chatbot_Evaluation.ipynb` walks through both layers.

## Configuration
| Variable | Needed for |
|---|---|
| `ANTHROPIC_API_KEY` | Claude (required) |
| `TAVILY_API_KEY` | Web search |
| `OPENWEATHER_API_KEY` | Weather |
| `VOYAGE_API_KEY` | PDF embeddings (RAG) |
| `LANGSMITH_TRACING`, `LANGSMITH_ENDPOINT`, `LANGSMITH_API_KEY`, `LANGSMITH_PROJECT` | Optional tracing |
| `DATA_DIR` | Folder for `chatbot.db`, per-owner FAISS indexes (`faiss/`) and traces. Default `.`; the Docker image sets `/app/data` and production mounts an EBS volume there |
| `ONLINE_EVAL_DB` | Optional path for the online trace database (default `$DATA_DIR/online_traces.db`) |

## CI/CD to AWS EC2
Pushing to `main` (or running the workflow manually) triggers `.github/workflows/cicd.yaml`:

1. **Continuous Integration:** `ruff check .`, then `pytest` (key-free evaluation tests, `safe_math`, and the per-owner RAG isolation tests).
2. **Secret scan:** gitleaks over the **full git history**.
3. **Build, push, deploy** (GitHub-hosted runner, `production` environment, add required reviewers for a human gate): assume an AWS role by OIDC, build the image, push it to **ECR** with the commit SHA as an immutable tag, then run the SSM document `agentic-chatbot-deploy`, which executes `deploy/deploy.sh` on the instance.
4. **On the instance:** read secrets from Secrets Manager into a tmpfs env file (never through GitHub or the SSM command line), start the new container with `/data` mounted from the EBS volume, health-check `/_stcore/health`, and **roll back to the previous container** if it is unhealthy.

![Platform architecture](Architecture/platform.png)

### Setup (Terraform)
1. Prerequisites: AWS account, Terraform 1.6+, an ACM certificate for your domain.
2. `cd infra/terraform && terraform init && terraform plan -var github_repo=OWNER/REPO -var certificate_arn=arn:aws:acm:...` and read the plan. Then `terraform apply`.
3. Put the application keys in the secret (values never go through Terraform or GitHub):
   ```bash
   aws secretsmanager put-secret-value --secret-id agentic-chatbot/env --secret-string file://env.json
   # env.json: {"ANTHROPIC_API_KEY":"...","TAVILY_API_KEY":"...","OPENWEATHER_API_KEY":"...","VOYAGE_API_KEY":"...","ALPHAVANTAGE_API_KEY":"..."}
   ```
4. In GitHub, add repository **variables** (not secrets): `AWS_DEPLOY_ROLE_ARN` (Terraform output `gha_role_arn`) and `EC2_INSTANCE_ID` (output `instance_id`). Create the `production` environment and add required reviewers.
5. Delete the old IAM user and its `AmazonEC2FullAccess` policy, remove the self-hosted runner, and delete the old `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`, `DOCKER_*` and application GitHub secrets.

The deploy role can only push to one ECR repository, run one SSM document, on one instance, and only from the `production` environment. Reference policy: see `data "aws_iam_policy_document" "gha_perms"` in `infra/terraform/main.tf`.

**Status:** the Terraform and `deploy.sh` are syntax-checked only (CI runs `terraform validate` and shellcheck); they have not been applied to a real account.

## Known limitations
- Without Streamlit sign-in the PDF scope is the chat thread, so a PDF uploaded in one chat is not visible in another chat. Configure Streamlit's `[auth]` OIDC provider for per-user scope (see [SECURITY.md](SECURITY.md)).
- The app itself has no authentication or rate limiting.
- `purchase_stock` is a **simulation**; no real orders are placed.
- Single EC2 instance: no high availability; a replaced instance re-attaches the same EBS volume.

## Security
See [SECURITY.md](SECURITY.md). Summary:
- **Past incident, history purged (14 Dec 2026):** an Alpha Vantage key was once committed. History was rewritten and a full-history `gitleaks` scan runs in CI. Revoking the old key at the provider is what ends the exposure; see [SECURITY.md](SECURITY.md) for the checklist.
- No stored AWS keys (OIDC), least-privilege deploy role, no SSH, no self-hosted runner, secrets in Secrets Manager, `.env` and databases excluded from git and images, non-root container.

## Documentation
Full guides are in the [GitHub Wiki](https://github.com/imranr979-lab/Agentic-Chatbot/wiki).

## License
See [LICENSE](LICENSE).
