import sys
from io import BytesIO
from types import SimpleNamespace

import pytest
from bson import ObjectId

from app.routes import knowledge as knowledge_routes
from app.services import knowledge


def test_embedding_model_is_reused(monkeypatch):
    calls = []

    class FakeSentenceTransformer:
        def __init__(self, model_name):
            calls.append(model_name)

    monkeypatch.setitem(
        sys.modules,
        "sentence_transformers",
        SimpleNamespace(SentenceTransformer=FakeSentenceTransformer),
    )
    knowledge.get_embedding_model.cache_clear()
    try:
        first = knowledge.get_embedding_model()
        second = knowledge.get_embedding_model()
    finally:
        knowledge.get_embedding_model.cache_clear()

    assert first is second
    assert calls == ["sentence-transformers/all-MiniLM-L6-v2"]


def test_retrieval_returns_only_relevant_sources_with_similarity_scores(monkeypatch):
    class FakeModel:
        def encode(self, query, normalize_embeddings):
            assert query == "refund policy"
            assert normalize_embeddings is True
            return type("EncodedVector", (), {"tolist": lambda _: [0.1, 0.2]})()

    class FakeCollection:
        def query(self, query_embeddings, n_results):
            assert query_embeddings == [[0.1, 0.2]]
            assert n_results == 5
            return {
                "documents": [["Relevant policy", "Unrelated content"]],
                "metadatas": [[{"page_number": 2}, {"page_number": 9}]],
                "distances": [[0.2, 1.8]],
            }

    monkeypatch.setattr(knowledge, "get_embedding_model", lambda: FakeModel())
    monkeypatch.setattr(knowledge, "get_chroma_collection", lambda: FakeCollection())

    matches = knowledge.retrieve_chunks("refund policy", limit=5)

    assert len(matches) == 1
    assert matches[0]["text"] == "Relevant policy"
    assert matches[0]["source"]["page_number"] == 2
    assert matches[0]["similarity"] == 0.9


def test_retrieval_failure_is_explicit(monkeypatch):
    def fail():
        raise RuntimeError("model unavailable")

    monkeypatch.setattr(knowledge, "get_embedding_model", fail)

    with pytest.raises(knowledge.KnowledgeUnavailable):
        knowledge.retrieve_chunks("refund policy")


def test_document_indexing_encodes_and_stores_chunks_in_batches(monkeypatch):
    encode_batches = []
    stored_batches = []

    class FakeVectors(list):
        def tolist(self):
            return list(self)

    class FakeModel:
        def encode(self, chunks, **options):
            assert options == {
                "batch_size": 32,
                "normalize_embeddings": True,
                "show_progress_bar": False,
            }
            encode_batches.append(chunks)
            return FakeVectors([[len(chunk), 1.0] for chunk in chunks])

    class FakeCollection:
        def add(self, **batch):
            stored_batches.append(batch)

    class FakeDocuments:
        def update_one(self, query, update):
            assert update["$set"]["status"] == "indexed"
            return SimpleNamespace(matched_count=1)

    monkeypatch.setattr(knowledge_routes, "get_embedding_model", FakeModel)
    monkeypatch.setattr(knowledge_routes, "get_chroma_collection", FakeCollection)
    monkeypatch.setattr(knowledge_routes, "EMBEDDING_BATCH_SIZE", 2)
    monkeypatch.setattr(
        knowledge_routes,
        "database",
        SimpleNamespace(knowledge_documents=FakeDocuments()),
    )

    document_id = ObjectId()
    count = knowledge_routes._index_document(str(document_id), "policy.pdf", [(3, "x" * 2500)])

    assert count == 3
    assert [len(batch) for batch in encode_batches] == [2, 1]
    assert [len(batch["ids"]) for batch in stored_batches] == [2, 1]
    assert all(meta["page_number"] == 3 for batch in stored_batches for meta in batch["metadatas"])


def test_upload_returns_while_indexing_is_queued(monkeypatch):
    class FakeDocuments:
        def find_one(self, query):
            return None

        def insert_one(self, document):
            return SimpleNamespace(inserted_id="document-id")

    class FakeBucket:
        def upload_from_stream(self, filename, content, metadata):
            assert filename == "policy.pdf"
            assert content.read() == b"pdf bytes"
            return "gridfs-id"

    class FakeBackgroundTasks:
        def __init__(self):
            self.tasks = []

        def add_task(self, function, *args):
            self.tasks.append((function, args))

    background_tasks = FakeBackgroundTasks()
    monkeypatch.setattr(
        knowledge_routes,
        "database",
        SimpleNamespace(knowledge_documents=FakeDocuments()),
    )
    monkeypatch.setattr(knowledge_routes, "pdf_bucket", FakeBucket())
    monkeypatch.setattr(
        knowledge_routes,
        "_extract_pdf_pages",
        lambda content: (SimpleNamespace(pages=[object()]), [(1, "policy text")]),
    )

    result = knowledge_routes.upload_document(
        background_tasks,
        SimpleNamespace(filename="policy.pdf", file=BytesIO(b"pdf bytes")),
        current_user={"id": "admin-id"},
    )

    assert result["status"] == "processing"
    assert result["document_id"] == "document-id"
    assert len(background_tasks.tasks) == 1
    assert background_tasks.tasks[0][0] is knowledge_routes._index_uploaded_document
