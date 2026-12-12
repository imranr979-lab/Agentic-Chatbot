# Agentic Chatbot

**Agentic Chatbot with Human-in-the-loop, RAG, Evaluation and CI/CD**: a tool-calling chatbot built with **LangGraph** and **Streamlit**. Claude chooses between answering directly and calling one of six tools. Stock purchases require human approval, conversations are saved per thread, the agent is tested with offline and online evaluation, and the app deploys through **GitHub Actions to AWS EC2**.

![Architecture](https://raw.githubusercontent.com/imranr979-lab/Agentic-Chatbot/main/Architecture/Agentic_Chatbot_Architecture.png)

## At a glance
| | |
|---|---|
| Model | Claude Haiku 5.5 via `langchain-anthropic` |
| Orchestration | LangGraph `StateGraph` with `ToolNode` and `tools_condition` |
| Tools | Tavily search, calculator, Alpha Vantage stock quote, OpenWeather, PDF RAG, stock purchase (HITL) |
| Memory | `SqliteSaver` checkpoints per thread (`chatbot.db`) |
| RAG | PyPDF loader, text splitter (1000 / 200), Voyage embeddings, FAISS, top 4 chunks |
| UI | Streamlit chat with PDF attach, streaming, sidebar threads, Approve / Reject |
| Evaluation | Offline dataset with 5 metrics and a score gate; online tracer and monitor with SLO alerts |
| Ops | LangSmith tracing, Docker, GitHub Actions, self-hosted runner on EC2 |

## Pages
- [Getting Started](Getting-Started): install and run locally
- [Architecture](Architecture): graph, state and request flow
- [Tools](Tools): the six tools and how the model chooses them
- [Human in the Loop](Human-in-the-Loop): the purchase approval flow
- [RAG over PDFs](RAG-over-PDFs): upload, indexing and retrieval
- [Evaluation](Evaluation): offline and online evaluation
- [Configuration](Configuration): environment variables and secrets
- [CI/CD on AWS](CI-CD-on-AWS): pipeline, EC2 setup and rollback
- [Troubleshooting](Troubleshooting): common problems and code issues to fix
