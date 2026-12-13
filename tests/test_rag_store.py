"""Tenancy tests for the per-owner PDF index. Uses a deterministic fake embedding: no API keys, no network."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import rag_store  # noqa: E402


def test_scope_validation_and_hashing():
    assert rag_store.scope_hash("user:alice@example.com") != rag_store.scope_hash("user:bob@example.com")
    for bad in ["", "../etc/passwd", "a/b", "a b", "x" * 200, None]:
        with pytest.raises(ValueError):
            rag_store.scope_hash(bad)


def test_index_dir_never_escapes_base(tmp_path):
    p = rag_store.index_dir("thread-123", tmp_path)
    assert (tmp_path / "faiss").resolve() in p.parents
    assert "thread-123" not in str(p)               # ids are hashed on disk


faiss = pytest.importorskip("faiss")
pytest.importorskip("langchain_community")


@pytest.fixture
def emb():
    from langchain_core.embeddings import DeterministicFakeEmbedding
    return DeterministicFakeEmbedding(size=64)


def _doc(text):
    from langchain_core.documents import Document
    return Document(page_content=text, metadata={"source": "test.pdf", "page": 0})


def test_owner_cannot_retrieve_another_owners_pdf(tmp_path, emb):
    rag_store.add_documents([_doc("Alice's salary is 100000 dollars")], "user:alice", emb, tmp_path)
    rag_store.add_documents([_doc("Bob's favourite colour is green")], "user:bob", emb, tmp_path)

    alice = rag_store.retrieve("salary", "user:alice", emb, base=tmp_path)
    bob = rag_store.retrieve("salary", "user:bob", emb, base=tmp_path)
    assert alice and all("Alice" in d.page_content for d in alice)
    assert bob and all("Alice" not in d.page_content for d in bob)


def test_scope_without_index_gets_nothing(tmp_path, emb):
    rag_store.add_documents([_doc("secret plan")], "user:alice", emb, tmp_path)
    assert rag_store.retrieve("secret plan", "thread-new", emb, base=tmp_path) == []
    assert not rag_store.has_index("thread-new", tmp_path)


def test_appending_second_pdf_to_same_scope(tmp_path, emb):
    rag_store.add_documents([_doc("first document")], "t1", emb, tmp_path)
    rag_store.add_documents([_doc("second document")], "t1", emb, tmp_path)
    texts = {d.page_content for d in rag_store.retrieve("document", "t1", emb, k=4, base=tmp_path)}
    assert texts == {"first document", "second document"}


def test_copied_index_with_wrong_stamp_is_filtered(tmp_path, emb):
    """Defence in depth: if index files are copied into another scope's folder, chunks carry the wrong stamp."""
    import shutil
    rag_store.add_documents([_doc("alice private")], "user:alice", emb, tmp_path)
    shutil.copytree(rag_store.index_dir("user:alice", tmp_path), rag_store.index_dir("user:mallory", tmp_path))
    assert rag_store.retrieve("alice private", "user:mallory", emb, base=tmp_path) == []


def test_delete_index(tmp_path, emb):
    rag_store.add_documents([_doc("x")], "t1", emb, tmp_path)
    rag_store.delete_index("t1", tmp_path)
    assert not rag_store.has_index("t1", tmp_path)
