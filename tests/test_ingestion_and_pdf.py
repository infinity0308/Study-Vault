import uuid
import pytest
from services.pdf.extractor import PDFExtractor, PDFChunker, ScannedPDFError, PDFExtractionError
from services.vector_store.qdrant import QdrantVectorStore
from qdrant_client import QdrantClient


def create_sample_pdf(text: str = "Photosynthesis converts solar light into chemical energy.") -> bytes:
    import pymupdf
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((50, 72), text)
    data = doc.tobytes()
    doc.close()
    return data


def create_blank_pdf() -> bytes:
    import pymupdf
    doc = pymupdf.open()
    doc.new_page()  # Page with zero text
    data = doc.tobytes()
    doc.close()
    return data


def test_pdf_extraction_and_scanned_detection():
    # 1. Valid PDF with text
    valid_bytes = create_sample_pdf("Cellular respiration is the set of metabolic reactions that convert energy from nutrients into ATP.")
    pages = PDFExtractor.extract_pages(valid_bytes)
    assert len(pages) == 1
    assert pages[0][0] == 1
    assert "Cellular respiration" in pages[0][1]

    # 2. Blank PDF without extractable text raises ScannedPDFError
    blank_bytes = create_blank_pdf()
    with pytest.raises(ScannedPDFError):
        PDFExtractor.extract_pages(blank_bytes)


def test_pdf_chunking():
    chunker = PDFChunker(target_chars=100, overlap_chars=20)
    pages = [(1, "Paragraph one about mitochondria.\n\nParagraph two about adenosine triphosphate.")]
    chunks = chunker.chunk_pages(pages, document_id=str(uuid.uuid4()), owner_id=str(uuid.uuid4()))
    assert len(chunks) >= 1
    for c in chunks:
        assert c["page"] == 1
        assert "id" in c
        assert len(c["text"]) > 0


def test_qdrant_in_memory_indexing_and_search():
    client = QdrantClient(":memory:")
    vs = QdrantVectorStore(client=client, dimension=4, collection_name="test_col")
    vs.ensure_collection()

    owner_1 = str(uuid.uuid4())
    owner_2 = str(uuid.uuid4())
    doc_1 = str(uuid.uuid4())
    doc_2 = str(uuid.uuid4())

    pts = [
        {
            "id": str(uuid.uuid4()),
            "vector": [1.0, 0.0, 0.0, 0.0],
            "payload": {
                "owner_id": owner_1,
                "document_id": doc_1,
                "chunk_id": str(uuid.uuid4()),
                "page": 1,
                "text": "Cell theory states all organisms are composed of cells.",
            },
        },
        {
            "id": str(uuid.uuid4()),
            "vector": [0.0, 1.0, 0.0, 0.0],
            "payload": {
                "owner_id": owner_2,
                "document_id": doc_2,
                "chunk_id": str(uuid.uuid4()),
                "page": 5,
                "text": "Thermodynamics first law: energy conservation.",
            },
        },
    ]

    vs.upsert_points(pts)

    # Search strictly scoped to owner_1
    hits = vs.search(query_vector=[1.0, 0.0, 0.0, 0.0], owner_id=owner_1, top_k=5)
    assert len(hits) == 1
    assert hits[0]["payload"]["owner_id"] == owner_1
    assert "Cell theory" in hits[0]["payload"]["text"]

    # Delete doc_1
    vs.delete_by_document(owner_id=owner_1, document_id=doc_1)
    hits_after = vs.search(query_vector=[1.0, 0.0, 0.0, 0.0], owner_id=owner_1, top_k=5)
    assert len(hits_after) == 0


def test_chunk_ids_are_deterministic():
    chunker = PDFChunker(target_chars=100, overlap_chars=20)
    pages = [(1, "Paragraph one about mitochondria.\n\nParagraph two about adenosine triphosphate.")]
    doc_id = str(uuid.uuid4())
    owner_id = str(uuid.uuid4())

    first = chunker.chunk_pages(pages, document_id=doc_id, owner_id=owner_id)
    second = chunker.chunk_pages(pages, document_id=doc_id, owner_id=owner_id)
    other_doc = chunker.chunk_pages(pages, document_id=str(uuid.uuid4()), owner_id=owner_id)

    assert [c["id"] for c in first] == [c["id"] for c in second]
    assert [c["id"] for c in first] != [c["id"] for c in other_doc]
    for c in first:
        uuid.UUID(c["id"])  # valid UUIDs (uuid5)


def test_qdrant_existing_chunk_ids():
    client = QdrantClient(":memory:")
    vs = QdrantVectorStore(client=client, dimension=2, collection_name=f"test_existing_{uuid.uuid4().hex[:8]}")
    vs.ensure_collection()

    doc_1 = str(uuid.uuid4())
    doc_2 = str(uuid.uuid4())
    id_1, id_2 = str(uuid.uuid4()), str(uuid.uuid4())
    vs.upsert_points([
        {"id": id_1, "vector": [1.0, 0.0], "payload": {"owner_id": "o1", "document_id": doc_1, "chunk_id": id_1, "page": 1, "text": "one"}},
        {"id": id_2, "vector": [0.0, 1.0], "payload": {"owner_id": "o1", "document_id": doc_2, "chunk_id": id_2, "page": 1, "text": "two"}},
    ])

    assert vs.existing_chunk_ids(doc_1) == {id_1}
    assert vs.existing_chunk_ids(doc_2) == {id_2}
    assert vs.existing_chunk_ids(str(uuid.uuid4())) == set()


@pytest.mark.django_db
def test_ingestion_resume_skips_indexed_chunks(monkeypatch):
    from django.contrib.auth import get_user_model
    from apps.ingestion import tasks as ingestion_tasks
    from apps.library.models import Document

    user = get_user_model().objects.create_user(username="resume_user", password="password123")
    import pymupdf
    paragraph = " ".join(["Mitochondria produce ATP through oxidative phosphorylation."] * 3)
    _doc = pymupdf.open()
    for _ in range(3):
        _page = _doc.new_page()
        _page.insert_textbox(pymupdf.Rect(50, 50, 550, 790), "\n\n".join([paragraph] * 7), fontsize=11)
    pdf_bytes = _doc.tobytes()
    _doc.close()
    doc = Document.objects.create(
        owner=user, title="Resume Doc", original_filename="resume.pdf",
        object_key="unused-resume-key", status=Document.Status.QUEUED,
    )

    # Expected chunks with the small chunker the task will be patched to use.
    pages = PDFExtractor.extract_pages(pdf_bytes)
    expected = PDFChunker(target_chars=200, overlap_chars=20).chunk_pages(
        pages, document_id=str(doc.id), owner_id=str(user.id)
    )
    assert len(expected) >= 3

    embedded_texts = []
    upserted_points = []

    class FakeEmbeddingProvider:
        model_name = "fake"

        def embed_texts(self, texts):
            embedded_texts.extend(texts)
            return [[0.1] * 768 for _ in texts]

    class FakeVectorStore:
        def existing_chunk_ids(self, document_id):
            return {expected[0]["id"]}

        def upsert_points(self, points):
            upserted_points.extend(points)

    monkeypatch.setattr(ingestion_tasks, "PDFChunker", lambda *a, **k: PDFChunker(target_chars=200, overlap_chars=20))
    monkeypatch.setattr(ingestion_tasks, "get_storage_service", lambda: type("S", (), {"download_file": lambda self, key: pdf_bytes})())
    monkeypatch.setattr(ingestion_tasks, "get_embedding_provider", lambda: FakeEmbeddingProvider())
    monkeypatch.setattr(ingestion_tasks, "get_vector_store_service", lambda: FakeVectorStore())

    result = ingestion_tasks.process_document_task(str(doc.id))

    assert result["status"] == "SUCCESS"
    assert embedded_texts == [c["text"] for c in expected[1:]]
    assert [p["id"] for p in upserted_points] == [c["id"] for c in expected[1:]]
    doc.refresh_from_db()
    assert doc.status == Document.Status.READY
    assert doc.chunk_count == len(expected)
