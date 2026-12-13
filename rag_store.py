"""Per-owner PDF index storage: fixes the old single shared `faiss_db` (every user could retrieve every PDF).

Isolation model
    scope  = authenticated user id when the app has one (Streamlit OIDC `st.user`), otherwise the chat thread id.
    index  = DATA_DIR/faiss/<sha256(scope)[:24]>/            (hashed: no user names or ids on disk, no path tricks)

* A PDF uploaded in one scope is invisible to every other scope: retrieval opens ONLY that scope's directory.
* Scope strings are validated/hashed, so a crafted thread id cannot traverse out of DATA_DIR.
* Every chunk is stamped with `scope_hash` metadata so a bug or a manual copy of index files can be detected
  (`retrieve` drops any chunk whose stamp does not match the caller).
* FAISS indexes are loaded with `allow_dangerous_deserialization=True` (pickle). That is only acceptable because
  the loader opens a directory this process wrote itself, never user-supplied files. Keep DATA_DIR private.

Heavy imports (FAISS, PDF loader) are lazy, so the pure functions can be unit-tested without them.
"""
from __future__ import annotations

import hashlib
import os
import re
import shutil
from pathlib import Path

DATA_DIR = Path(os.getenv("DATA_DIR", "."))
_SCOPE_RE = re.compile(r"^[A-Za-z0-9@._:\-]{1,128}$")
MAX_PDF_BYTES = int(os.getenv("MAX_PDF_BYTES", str(20 * 1024 * 1024)))


def scope_hash(scope: str) -> str:
    if not isinstance(scope, str) or not _SCOPE_RE.match(scope):
        raise ValueError("invalid scope")
    return hashlib.sha256(scope.encode()).hexdigest()[:24]


def index_dir(scope: str, base: Path | None = None) -> Path:
    root = (base or DATA_DIR) / "faiss"
    path = (root / scope_hash(scope)).resolve()
    if root.resolve() not in path.parents:                    # belt and braces; hashing already prevents this
        raise ValueError("index path escapes DATA_DIR")
    return path


def has_index(scope: str, base: Path | None = None) -> bool:
    return (index_dir(scope, base) / "index.faiss").exists()


def delete_index(scope: str, base: Path | None = None) -> None:
    shutil.rmtree(index_dir(scope, base), ignore_errors=True)


def ingest_pdf(file_path: str, scope: str, embeddings, base: Path | None = None) -> int:
    """Chunk, embed and save a PDF into THIS scope's index (appending to it). Returns the number of chunks."""
    if os.path.getsize(file_path) > MAX_PDF_BYTES:
        raise ValueError(f"PDF larger than {MAX_PDF_BYTES // (1024 * 1024)} MB")
    from langchain_community.document_loaders import PyPDFLoader
    from langchain_text_splitters import RecursiveCharacterTextSplitter

    stamp = scope_hash(scope)
    docs = PyPDFLoader(file_path).load()
    chunks = RecursiveCharacterTextSplitter(chunk_size=1000, chunk_overlap=200).split_documents(docs)
    for c in chunks:
        c.metadata["scope_hash"] = stamp
    if not chunks:
        raise ValueError("no extractable text in the PDF")
    return add_documents(chunks, scope, embeddings, base)


def add_documents(chunks, scope: str, embeddings, base: Path | None = None) -> int:
    from langchain_community.vectorstores import FAISS

    path = index_dir(scope, base)
    stamp = scope_hash(scope)
    for c in chunks:
        c.metadata["scope_hash"] = stamp
    if has_index(scope, base):
        store = FAISS.load_local(str(path), embeddings, allow_dangerous_deserialization=True)
        store.add_documents(chunks)
    else:
        store = FAISS.from_documents(chunks, embeddings)
    path.mkdir(parents=True, exist_ok=True)
    store.save_local(str(path))
    return len(chunks)


def retrieve(query: str, scope: str, embeddings, k: int = 4, base: Path | None = None):
    """Top-k chunks from THIS scope only. No index for the scope means no results (never another scope's)."""
    if not has_index(scope, base):
        return []
    from langchain_community.vectorstores import FAISS

    store = FAISS.load_local(str(index_dir(scope, base)), embeddings, allow_dangerous_deserialization=True)
    stamp = scope_hash(scope)
    return [d for d in store.similarity_search(query, k=k) if d.metadata.get("scope_hash") == stamp]
