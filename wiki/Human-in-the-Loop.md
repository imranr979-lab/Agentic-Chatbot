# Human in the Loop

Stock purchases never run without a human decision.

```mermaid
sequenceDiagram
    participant U as User
    participant UI as Streamlit
    participant G as LangGraph
    U->>UI: "Buy 5 shares of TSLA"
    UI->>G: stream(messages, thread_id)
    G->>G: purchase_stock calls interrupt()
    G-->>UI: paused, checkpoint saved
    UI->>U: Approve / Reject
    U->>UI: Approve
    UI->>G: stream(Command(resume="yes"), same thread_id)
    G-->>UI: order placed, final answer streams
```

## How it works
- `purchase_stock(symbol, quantity)` calls `interrupt("Approve buying N shares of SYMBOL? (yes/no)")`. The graph stops and the state is saved by `SqliteSaver`.
- The UI reads the pending interrupt from the checkpoint (`get_pending_interrupt`) and stores it in `st.session_state["pending_hitl"]`.
- **Approve** resumes with `Command(resume="yes")`; **Reject** resumes with `Command(resume="no")`. The same `thread_id` must be used to resume.
- `yes` returns `{"status": "success", ...}`; anything else returns `{"status": "cancelled", ...}`. Either way Claude then writes the final answer.

## Why it is reliable
- The pending approval is read back from the checkpoint, so it **reappears after a browser refresh or after switching conversations**.
- The chat input is blocked while an approval is pending, with a prompt to use the buttons.

## Notes
The purchase is a simulation. For a real brokerage integration, add authentication, limits and an audit log before connecting it.
