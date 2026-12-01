from datetime import datetime, timezone
from io import BytesIO
import logging
from typing import Any

from fastapi import APIRouter, BackgroundTasks, Depends, File, HTTPException, UploadFile
from bson import ObjectId
from bson.errors import InvalidId
from gridfs import GridFSBucket
from gridfs.errors import NoFile
from pydantic import BaseModel, ConfigDict, Field
from pymongo.errors import PyMongoError
from pypdf import PdfReader

from app.database import database
from app.routes.auth import require_admin
from app.services.knowledge import (
    KnowledgeUnavailable,
    chunk_text,
    document_hash,
    get_chroma_collection,
    get_embedding_model,
    retrieve_chunks,
)

router = APIRouter(prefix="/admin/knowledge", dependencies=[Depends(require_admin)])
logger = logging.getLogger(__name__)
pdf_bucket = GridFSBucket(database, bucket_name="knowledge_pdfs")
MAX_PDF_SIZE = 20 * 1024 * 1024
EMBEDDING_BATCH_SIZE = 64


class KnowledgeSearchRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    query: str = Field(min_length=1, max_length=1000)


def _extract_pdf_pages(content: bytes) -> tuple[PdfReader, list[tuple[int, str]]]:
    try:
        reader = PdfReader(BytesIO(content))
        pages = [
            (number, page.extract_text() or "")
            for number, page in enumerate(reader.pages, start=1)
        ]
    except Exception as exc:
        raise HTTPException(status_code=422, detail="The PDF could not be read.") from exc
    text_by_page = [(number, text) for number, text in pages if text.strip()]
    if not text_by_page:
        raise HTTPException(status_code=422, detail="The PDF contains no extractable text.")
    return reader, text_by_page


def _index_document(
    document_id: str,
    filename: str,
    text_by_page: list[tuple[int, str]],
    replace: bool = False,
) -> int:
    model = get_embedding_model()
    collection = get_chroma_collection()
    if replace:
        collection.delete(where={"document_id": document_id})
    chunks = []
    for page_number, page_text in text_by_page:
        for chunk_number, chunk in enumerate(chunk_text(page_text)):
            chunks.append(
                (
                    f"{document_id}:{page_number}:{chunk_number}",
                    chunk,
                    {
                        "document_id": document_id,
                        "document_name": filename,
                        "page_number": page_number,
                        "chunk_id": f"{document_id}:{page_number}:{chunk_number}",
                    },
                )
            )
    if not chunks:
        raise RuntimeError("The PDF contained no indexable text chunks.")
    for start in range(0, len(chunks), EMBEDDING_BATCH_SIZE):
        batch = chunks[start:start + EMBEDDING_BATCH_SIZE]
        vectors = model.encode(
            [chunk for _, chunk, _ in batch],
            batch_size=32,
            normalize_embeddings=True,
            show_progress_bar=False,
        )
        collection.add(
            ids=[chunk_id for chunk_id, _, _ in batch],
            embeddings=vectors.tolist(),
            documents=[chunk for _, chunk, _ in batch],
            metadatas=[metadata for _, _, metadata in batch],
        )
    result = database.knowledge_documents.update_one(
        {"_id": ObjectId(document_id)},
        {
            "$set": {
                "status": "indexed",
                "chunk_count": len(chunks),
                "error": None,
                "updated_at": datetime.now(timezone.utc).isoformat(),
            }
        },
    )
    if not result.matched_count:
        raise RuntimeError("Knowledge document metadata could not be updated.")
    return len(chunks)


def _index_uploaded_document(
    document_id: str,
    filename: str,
    text_by_page: list[tuple[int, str]],
) -> None:
    try:
        _index_document(document_id, filename, text_by_page)
    except Exception:
        logger.exception("Knowledge indexing failed for document %s.", document_id)
        try:
            result = database.knowledge_documents.update_one(
                {"_id": ObjectId(document_id)},
                {
                    "$set": {
                        "status": "failed",
                        "error": "Indexing unavailable",
                        "updated_at": datetime.now(timezone.utc).isoformat(),
                    }
                },
            )
            if not result.matched_count:
                logger.error("Could not mark knowledge document %s as failed.", document_id)
        except PyMongoError:
            logger.exception("Could not persist failed indexing status for document %s.", document_id)


@router.post("/documents", status_code=201)
def upload_document(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    current_user: dict = Depends(require_admin),
) -> dict[str, Any]:
    filename = (file.filename or "").strip()
    if not filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=415, detail="Only PDF documents are supported.")
    content = file.file.read(MAX_PDF_SIZE + 1)
    if len(content) > MAX_PDF_SIZE:
        raise HTTPException(status_code=413, detail="PDF must be 20 MB or smaller.")
    if not content:
        raise HTTPException(status_code=422, detail="The PDF is empty.")

    digest = document_hash(content)
    try:
        existing = database.knowledge_documents.find_one({"sha256": digest})
    except PyMongoError as exc:
        raise HTTPException(status_code=503, detail="Knowledge documents are unavailable.") from exc
    if existing:
        raise HTTPException(status_code=409, detail="This PDF is already indexed.")

    reader, text_by_page = _extract_pdf_pages(content)

    try:
        grid_id = pdf_bucket.upload_from_stream(
            filename,
            BytesIO(content),
            metadata={"uploaded_by": current_user["id"], "sha256": digest},
        )
        document = {
            "name": filename,
            "sha256": digest,
            "size": len(content),
            "status": "processing",
            "gridfs_id": str(grid_id),
            "uploaded_by": current_user["id"],
            "created_at": datetime.now(timezone.utc).isoformat(),
            "page_count": len(reader.pages),
        }
        result = database.knowledge_documents.insert_one(document)
        document_id = str(result.inserted_id)
    except PyMongoError as exc:
        raise HTTPException(status_code=503, detail="Document metadata could not be saved.") from exc

    background_tasks.add_task(
        _index_uploaded_document,
        document_id,
        filename,
        text_by_page,
    )
    return {
        "document_id": document_id,
        "name": filename,
        "size": len(content),
        "page_count": len(reader.pages),
        "status": "processing",
    }


@router.post("/documents/{document_id}/reindex")
def reindex_document(
    document_id: str,
    current_user: dict = Depends(require_admin),
) -> dict[str, Any]:
    try:
        object_id = ObjectId(document_id)
    except (InvalidId, TypeError) as exc:
        raise HTTPException(status_code=404, detail="Document not found.") from exc
    try:
        document = database.knowledge_documents.find_one({"_id": object_id})
        if document is None:
            raise HTTPException(status_code=404, detail="Document not found.")
        if not document.get("gridfs_id"):
            raise HTTPException(status_code=409, detail="The source PDF is unavailable for re-indexing.")
        grid_file = pdf_bucket.open_download_stream(ObjectId(document["gridfs_id"]))
        content = grid_file.read()
        grid_file.close()
        _, text_by_page = _extract_pdf_pages(content)
        database.knowledge_documents.update_one(
            {"_id": object_id},
            {"$set": {"status": "processing", "updated_at": datetime.now(timezone.utc).isoformat()}},
        )
        chunk_count = _index_document(
            document_id,
            document["name"],
            text_by_page,
            replace=True,
        )
    except HTTPException:
        raise
    except NoFile as exc:
        raise HTTPException(status_code=409, detail="The source PDF is missing from storage.") from exc
    except PyMongoError as exc:
        raise HTTPException(status_code=503, detail="Document metadata could not be loaded.") from exc
    except Exception as exc:
        try:
            database.knowledge_documents.update_one(
                {"_id": object_id},
                {"$set": {"status": "failed", "error": "Re-indexing unavailable", "updated_at": datetime.now(timezone.utc).isoformat()}},
            )
        except PyMongoError as metadata_error:
            raise HTTPException(status_code=503, detail="Re-indexing failed and status could not be updated.") from metadata_error
        raise HTTPException(status_code=503, detail="Document could not be re-indexed.") from exc
    return {"document_id": document_id, "status": "indexed", "chunks": chunk_count}


@router.get("/documents")
def list_documents(current_user: dict = Depends(require_admin)) -> dict[str, Any]:
    try:
        documents = list(
            database.knowledge_documents.find(
                {},
                {
                    "_id": 1,
                    "name": 1,
                    "size": 1,
                    "status": 1,
                    "created_at": 1,
                    "page_count": 1,
                    "chunk_count": 1,
                },
            ).sort("created_at", -1)
        )
    except PyMongoError as exc:
        raise HTTPException(status_code=503, detail="Knowledge documents could not be loaded.") from exc
    for document in documents:
        document["_id"] = str(document["_id"])
    return {"documents": documents}


@router.post("/search")
def search_documents(request: KnowledgeSearchRequest, current_user: dict = Depends(require_admin)) -> dict[str, Any]:
    try:
        matches = retrieve_chunks(request.query, limit=5)
    except KnowledgeUnavailable as exc:
        raise HTTPException(status_code=503, detail="Knowledge search is unavailable.") from exc
    return {"matches": matches}


@router.delete("/documents/{document_id}")
def delete_document(document_id: str, current_user: dict = Depends(require_admin)) -> dict[str, str]:
    try:
        object_id = ObjectId(document_id)
    except (InvalidId, TypeError) as exc:
        raise HTTPException(status_code=404, detail="Document not found.") from exc
    try:
        document = database.knowledge_documents.find_one({"_id": object_id})
        if document is None:
            raise HTTPException(status_code=404, detail="Document not found.")
        collection = get_chroma_collection()
        collection.delete(where={"document_id": document_id})
        if document.get("gridfs_id"):
            pdf_bucket.delete(ObjectId(document["gridfs_id"]))
        result = database.knowledge_documents.delete_one({"_id": object_id})
        if not result.deleted_count:
            raise HTTPException(status_code=404, detail="Document not found.")
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=503, detail="Document could not be deleted.") from exc
    return {"status": "deleted"}
