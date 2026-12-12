# Agentic Chatbot

**Agentic Chatbot with Human-in-the-loop, RAG, Evaluation and CI/CD**: a tool-calling chatbot built with LangGraph and Streamlit. Claude decides when to answer directly and when to call a tool: web search, a calculator, stock prices, live weather, and question answering over an uploaded PDF. Stock purchases pause for **human approval** before they run. Conversations are saved per thread, the agent is checked by **offline and online evaluation**, and the app ships through a **GitHub Actions CI/CD pipeline to AWS EC2**.

![Architecture](Architecture/Agentic_Chatbot_Architecture.png)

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
| CI/CD | Lint and test, build and push a Docker image, deploy to EC2 with a health check and automatic rollback |

## Tech stack
Python 3.11, LangGraph, LangChain, Anthropic Claude, Streamlit, FAISS, Voyage AI embeddings, Tavily, OpenWeather, Alpha Vantage, SQLite, LangSmith, pandas, pytest, Docker, GitHub Actions, AWS EC2.

## Project structure
```text
app.py            Streamlit UI: chat, sidebar threads, PDF upload, Approve / Reject, streaming
middleware.py     LangGraph agent: LLM, tools, RAG, graph, SQLite checkpointer, thread helpers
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
| `ONLINE_EVAL_DB` | Optional path for the online trace database (default `evaluation/online_traces.db`) |

## CI/CD to AWS EC2
Pushing to `main` (or running the workflow manually) triggers `.github/workflows/cicd.yaml`:

1. **Continuous Integration:** install dependencies, `ruff check .`, then `pytest` (includes the key-free evaluation tests).
2. **Build and push:** Docker Buildx builds the image and pushes it to Docker Hub with the tags `main` and the commit SHA.
3. **Deploy:** a self-hosted runner on the EC2 instance pulls the image, validates the required secrets, keeps the old container as a fallback, runs the new one on port 8501 with keys passed as environment variables, and checks container status and `/_stcore/health`.
4. **Rollback:** if any step fails, the previous container is restored.

### Setup
1. Create an AWS IAM user with `AmazonEC2FullAccess`, and an Ubuntu EC2 instance.
2. Install Docker on the instance:
   ```bash
   curl -fsSL https://get.docker.com -o get-docker.sh
   sudo sh get-docker.sh
   sudo usermod -aG docker ubuntu
   newgrp docker
   ```
3. Open inbound TCP **8501** in the instance's security group.
4. Register the EC2 instance as a self-hosted runner: GitHub repo, Settings, Actions, Runners, New self-hosted runner (Linux).
5. Add these repository secrets (Settings, Secrets and variables, Actions):

| Secret | Value |
|---|---|
| `DOCKER_USERNAME`, `DOCKER_PASSWORD` | Docker Hub login (use an access token) |
| `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`, `AWS_REGION` | AWS credentials, for example `us-east-1` |
| `ANTHROPIC_API_KEY`, `TAVILY_API_KEY`, `OPENWEATHER_API_KEY`, `VOYAGE_API_KEY` | Application keys |
| `LANGSMITH_TRACING`, `LANGSMITH_ENDPOINT`, `LANGSMITH_API_KEY`, `LANGSMITH_PROJECT` | Tracing (`true`, `https://api.smith.langchain.com`, your key, project name) |

The deploy step fails early if any of these application secrets is empty.

## Known limitations
- The online trace database (`evaluation/online_traces.db`) lives inside the container too; set `ONLINE_EVAL_DB` to a mounted path to keep it.
- Conversation history (`chatbot.db`) and the PDF index (`faiss_db/`) live **inside the container**, so a redeploy starts empty unless you mount a volume (for example `-v /home/ubuntu/chatbot-data:/app/data` and point the paths there).
- There is **one shared PDF index**: uploading a new PDF replaces the previous one for all conversations.
- `purchase_stock` is a **simulation**; no real orders are placed.
- See the [wiki Troubleshooting page](https://github.com/imranr979-lab/Agentic-Chatbot/wiki/Troubleshooting) for code issues worth fixing before sharing this publicly (a hard-coded stock API key, the calculator's `eval`, and a Dockerfile typo).

## Security
- Never commit `.env` or API keys. Keep `.env` in `.gitignore` and `.dockerignore`, and rotate any key that was ever exposed.
- Use a Docker Hub access token instead of your password.
- Restrict the EC2 security group to the ports you need.

## Documentation
Full guides are in the [GitHub Wiki](https://github.com/imranr979-lab/Agentic-Chatbot/wiki).

## License
See [LICENSE](LICENSE).
