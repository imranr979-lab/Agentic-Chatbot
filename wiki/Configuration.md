# Configuration

Set variables in `.env` locally, or as GitHub secrets for deployment.

| Variable | Needed for | Required |
|---|---|---|
| `ANTHROPIC_API_KEY` | Claude Haiku 5.5 | Yes |
| `TAVILY_API_KEY` | Web search | For search |
| `OPENWEATHER_API_KEY` | Weather | For weather |
| `VOYAGE_API_KEY` | PDF embeddings | For PDF Q&A |
| `ONLINE_EVAL_DB` | Path of the online evaluation trace database (default `evaluation/online_traces.db`) | Optional |
| `LANGSMITH_TRACING` | `true` enables tracing | Optional |
| `LANGSMITH_ENDPOINT` | `https://api.smith.langchain.com` | Optional |
| `LANGSMITH_API_KEY` | LangSmith | Optional |
| `LANGSMITH_PROJECT` | Project name, e.g. `agentic-chatbot-project` | Optional |

The deploy job currently fails if any of the application secrets above (including the LangSmith ones) is empty.

## Code settings (`middleware.py`)
| Setting | Value |
|---|---|
| Model | `claude-haiku-5-5` |
| Embeddings | `voyage-3.5` |
| Search | Tavily, 5 results, advanced depth |
| Chunking | 1000 characters, 200 overlap |
| Retrieval | similarity, top 4 |
| Checkpoint file | `chatbot.db` |
| Vector store folder | `faiss_db` |

## Security
Never commit `.env`. Keep it in `.gitignore` and `.dockerignore`. Rotate any key that has been exposed in code, logs or chat.
