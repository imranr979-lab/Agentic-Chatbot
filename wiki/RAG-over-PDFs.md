# RAG over PDFs

Attach a PDF in the chat box and ask questions about it.

## Pipeline (`ingest_rag_document`, `get_retriever`, `rag_tool`)
1. The upload is written to a temporary file and loaded with `PyPDFLoader` (one document per page).
2. `RecursiveCharacterTextSplitter` makes chunks of **1000 characters with 200 overlap**.
3. `VoyageAIEmbeddings` (model `voyage-3.5`) embeds the chunks and **FAISS** stores them in `$DATA_DIR/faiss/<sha256(scope)>/`, one index per **owner scope**.
4. `rag_tool` opens only the caller's scope, runs a **similarity search for the top 4 chunks**, drops any chunk whose `scope_hash` stamp does not match, and returns each with its source file and page.
5. The model is told to retrieve before answering PDF questions and not to invent content.

## Things to know
- **Owner scope** = the signed-in user (Streamlit OIDC `st.user`), otherwise the chat thread id. The scope is injected from the graph config in `app.py`, not taken from the model's tool arguments, so the model cannot ask for another owner's index.
- Uploading a second PDF in the same scope **appends** to that scope's index; other scopes are untouched. Tests: `tests/test_rag_store.py`.
- Index files live under `DATA_DIR` (EBS volume `/data` in production, so they survive deploys).
- `FAISS.load_local(..., allow_dangerous_deserialization=True)` is required by LangChain for pickled indexes. Only load indexes your own app created.
- Needs `VOYAGE_API_KEY`. Scanned PDFs without a text layer yield no text.

## Ideas to extend
Document-level delete in the UI, multiple documents with metadata filters, citations with page numbers in the answer, and a reranker.

## Design decisions
- Hashing the scope means no user ids on disk and no path traversal from a crafted thread id (tested).
- Chunk-level `scope_hash` stamps are defence in depth against copied index files.
- Trade-off: without sign-in, a PDF uploaded in one chat is not visible in another chat. Sign-in gives per-user sharing across chats.
- Next step if you outgrow FAISS files: pgvector with row-level security (see the design essays in Agent-Blog).
