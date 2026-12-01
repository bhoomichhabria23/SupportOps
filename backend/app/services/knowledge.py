import hashlib
from functools import lru_cache
from pathlib import Path
from typing import Any

from app.config import PROJECT_ROOT


CHROMA_PATH = PROJECT_ROOT / "backend" / "data" / "chroma"
MINIMUM_RETRIEVAL_SIMILARITY = 0.25


class KnowledgeUnavailable(Exception):
    pass


def chunk_text(text: str, chunk_size: int = 1200, overlap: int = 180) -> list[str]:
    cleaned = " ".join(text.replace("\r", " ").split())
    if not cleaned:
        return []
    chunks = []
    start = 0
    while start < len(cleaned):
        chunk = cleaned[start:start + chunk_size].strip()
        if chunk:
            chunks.append(chunk)
        start += chunk_size - overlap
    return chunks


def document_hash(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


@lru_cache(maxsize=1)
def get_embedding_model():
    try:
        from sentence_transformers import SentenceTransformer
        return SentenceTransformer("sentence-transformers/all-MiniLM-L6-v2")
    except Exception as exc:
        raise RuntimeError("Embedding model could not be loaded.") from exc


def get_chroma_collection():
    try:
        import chromadb
        CHROMA_PATH.mkdir(parents=True, exist_ok=True)
        client = chromadb.PersistentClient(path=str(CHROMA_PATH))
        return client.get_or_create_collection("supportops_knowledge")
    except Exception as exc:
        raise RuntimeError("ChromaDB could not be initialized.") from exc


def retrieve_chunks(query: str, limit: int = 5) -> list[dict[str, Any]]:
    try:
        model = get_embedding_model()
        collection = get_chroma_collection()
        vector = model.encode(query, normalize_embeddings=True).tolist()
        result = collection.query(query_embeddings=[vector], n_results=limit)
    except Exception as exc:
        raise KnowledgeUnavailable("Knowledge retrieval is unavailable.") from exc

    matches = []
    documents = result.get("documents", [[]])[0]
    metadatas = result.get("metadatas", [[]])[0]
    distances = result.get("distances", [[]])[0]
    if not (len(documents) == len(metadatas) == len(distances)):
        raise KnowledgeUnavailable("Knowledge retrieval returned inconsistent results.")
    for text, metadata, distance in zip(documents, metadatas, distances):
        similarity = max(0.0, 1.0 - float(distance) / 2.0)
        if similarity >= MINIMUM_RETRIEVAL_SIMILARITY:
            matches.append(
                {
                    "text": text,
                    "source": metadata,
                    "similarity": round(similarity, 4),
                }
            )
    return matches
