# RAG over PDFs

Attach a PDF in the chat box and ask questions about it.

## Pipeline (`ingest_rag_document`, `get_retriever`, `rag_tool`)
1. The upload is written to a temporary file and loaded with `PyPDFLoader` (one document per page).
2. `RecursiveCharacterTextSplitter` makes chunks of **1000 characters with 200 overlap**.
3. `VoyageAIEmbeddings` (model `voyage-3.5`) embeds the chunks and **FAISS** stores them in `faiss_db/`.
4. `rag_tool` loads the index, runs a **similarity search for the top 4 chunks**, and returns each with its source file and page.
5. The model is told to retrieve before answering PDF questions and not to invent content.

## Things to know
- The index is **global**. A new upload overwrites the previous one for every conversation.
- `faiss_db/` lives on disk next to the app. In Docker it is lost on redeploy unless you mount a volume.
- `FAISS.load_local(..., allow_dangerous_deserialization=True)` is required by LangChain for pickled indexes. Only load indexes your own app created.
- Needs `VOYAGE_API_KEY`. Scanned PDFs without a text layer yield no text.

## Ideas to extend
Per-thread or per-user indexes, multiple documents with metadata filters, citations with page numbers in the answer, and a reranker.
