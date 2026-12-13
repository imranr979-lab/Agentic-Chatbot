# Architecture

![Architecture](https://raw.githubusercontent.com/imranr979-lab/Agentic-Chatbot/main/Architecture/Agentic_Chatbot_Architecture.png)

## Platform and security architecture
![Platform architecture](https://raw.githubusercontent.com/imranr979-lab/Agentic-Chatbot/main/Architecture/platform.png)

See [CI/CD on AWS](CI-CD-on-AWS) and [Security](Security).

## Graph (`middleware.py`)
```mermaid
flowchart LR
    S((START)) --> C[chat_node]
    C -- tools_condition: tool call --> T[tools: ToolNode]
    C -- no tool call --> E((END))
    T --> C
```
| Part | Details |
|---|---|
| State | `ChatState` with one field, `messages`, merged by `add_messages` |
| `chat_node` | Prepends a system prompt with tool-usage rules, then calls `llm_with_tools` (Claude Haiku 5.5 with the six tools bound) |
| `tools` | Prebuilt `ToolNode` that executes the requested tool and returns a `ToolMessage` |
| Routing | `tools_condition` sends the flow to `tools` when the model asked for a tool, otherwise the run ends |
| Checkpointer | `SqliteSaver` on `$DATA_DIR/chatbot.db`, one thread per conversation |
| RAG scope | `rag_scope` in the run config selects the caller's own PDF index |

## Evaluation layer (`evaluation/`)
```mermaid
flowchart LR
    subgraph Offline
      D[dataset.py] --> R[runner.py: real graph, MemorySaver] --> E[evaluators.py] --> SC[scorecard + --min-score gate]
    end
    subgraph Online
      L[live chat turn] --> T[OnlineTracer callback] --> DB[(online_traces.db)] --> M[online_eval: SLO alerts]
    end
    M -. failures become cases .-> D
```
The offline path recompiles the project's graph with an in-memory checkpointer, so it never touches `chatbot.db`. The online path is a LangChain callback attached to the run config in `app.py`; it never raises into the chat. See [Evaluation](Evaluation).

## Request flow
1. The user sends a message in Streamlit (optionally attaching a PDF, which is indexed first).
2. `chatbot.stream(..., stream_mode="messages")` runs the graph with the conversation's `thread_id`. The UI shows only the AI text chunks.
3. Tool calls loop between `chat_node` and `tools` until the model has a final answer.
4. After streaming, the UI inspects the checkpoint for a pending interrupt. If `purchase_stock` paused the graph, Approve and Reject buttons appear.
5. `OnlineTracer` (attached to the run config) records the turn: latency, tools, tool errors, tokens and whether it paused for approval.
6. `get_all_threads()` lists saved threads for the sidebar and `load_conversation()` reloads a thread's messages.

## UI behavior (`app.py`)
- 👍/👎 buttons under the last answer store feedback against the latest trace.
- Session state holds `thread_id`, `message_history`, `chat_threads` and `pending_hitl`.
- A new chat creates a fresh UUID thread. Switching threads reloads messages from the checkpoint and re-syncs any pending approval, so it survives a refresh.
- The chat input accepts PDF files (`accept_file=True`, `file_type=["pdf"]`).

## Design notes
- The model decides tool use from the tool docstrings and the system prompt, so there is no hard-coded routing.
- Persisting state in SQLite makes human approval resumable across reruns.
- The graph is deliberately small (two nodes); behavior comes from the tools and the checkpointer.
