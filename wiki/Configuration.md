# Configuration

Set variables in `.env` locally. In production they live in one AWS Secrets Manager secret (`agentic-chatbot/env`), not in GitHub secrets.

| Variable | Needed for | Required |
|---|---|---|
| `ANTHROPIC_API_KEY` | Claude Haiku 5.5 | Yes |
| `TAVILY_API_KEY` | Web search | For search |
| `OPENWEATHER_API_KEY` | Weather | For weather |
| `VOYAGE_API_KEY` | PDF embeddings | For PDF Q&A |
| `ALPHAVANTAGE_API_KEY` | Stock quotes | For quotes |
| `DATA_DIR` | Folder for `chatbot.db`, `faiss/` indexes and traces (default `.`; Docker `/app/data`) | Optional |
| `ONLINE_EVAL_DB` | Path of the online evaluation trace database (default `$DATA_DIR/online_traces.db`) | Optional |
| `LANGSMITH_TRACING` | `true` enables tracing | Optional |
| `LANGSMITH_ENDPOINT` | `https://api.smith.langchain.com` | Optional |
| `LANGSMITH_API_KEY` | LangSmith | Optional |
| `LANGSMITH_PROJECT` | Project name, e.g. `agentic-chatbot-project` | Optional |

`deploy/deploy.sh` fails (and keeps the old container) if `ANTHROPIC_API_KEY`, `TAVILY_API_KEY`, `OPENWEATHER_API_KEY`, `VOYAGE_API_KEY` or `ALPHAVANTAGE_API_KEY` is missing from the secret.

## Code settings (`middleware.py`)
| Setting | Value |
|---|---|
| Model | `claude-haiku-5-5` |
| Embeddings | `voyage-3.5` |
| Search | Tavily, 5 results, advanced depth |
| Chunking | 1000 characters, 200 overlap |
| Retrieval | similarity, top 4 |
| Checkpoint file | `$DATA_DIR/chatbot.db` |
| Vector store folder | `$DATA_DIR/faiss/<hashed scope>/` |

## Security
See [Security](Security). Never commit `.env`; rotate any key that has been exposed in code, logs or chat.
