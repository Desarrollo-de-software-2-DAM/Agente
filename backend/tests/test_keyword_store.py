"""Pruebas del índice léxico ligero, sin servicios externos."""

from pathlib import Path

from langchain_core.documents import Document

from retrieval.keyword_store import KeywordIndexManager


def test_keyword_index_search_and_sources(tmp_path):
    manager = KeywordIndexManager(str(tmp_path), "shop")
    docs = [
        Document(
            page_content="La tienda atiende de lunes a viernes.",
            metadata={"source": "horario.md"},
        ),
        Document(
            page_content="Laptop ligera con pantalla de 15 pulgadas.",
            metadata={"source": "catalogo.md"},
        ),
    ]

    assert manager.index_documents(docs) == 2
    assert manager.search("¿Qué portátiles tienen?", k=1)[0].metadata["source"] == "catalogo.md"
    assert manager.get_indexed_sources() == ["catalogo.md", "horario.md"]


def test_keyword_index_persists_without_embedding_model(tmp_path):
    manager = KeywordIndexManager(str(tmp_path), "shop")
    manager.index_documents([
        Document(
            page_content="El horario es hasta las seis.", metadata={"source": "faq.md"}
        )
    ])

    reloaded = KeywordIndexManager(str(tmp_path), "shop")

    assert reloaded.get_document_count() == 1
    assert reloaded.search("horario", k=1)[0].metadata["source"] == "faq.md"
    assert not list(Path(tmp_path).glob("*.faiss"))


def test_fingerprint_detects_source_changes(tmp_path):
    root = tmp_path / "documents"
    root.mkdir()
    source = root / "faq.md"
    source.write_text("horario original", encoding="utf-8")
    manager = KeywordIndexManager(str(tmp_path / "index"), "shop")
    manager._source_fingerprint = manager._fingerprint_directory(str(root))
    assert manager.has_current_sources(str(root))

    source.write_text("horario actualizado", encoding="utf-8")
    assert not manager.has_current_sources(str(root))


def test_reindex_replaces_previous_documents(tmp_path):
    root = tmp_path / "documents"
    root.mkdir()
    (root / "faq.md").write_text("El horario termina a las seis.", encoding="utf-8")
    manager = KeywordIndexManager(str(tmp_path / "index"), "shop")
    manager.index_documents([
        Document(
            page_content="contenido anterior", metadata={"source": "old.md"}
        )
    ])

    assert manager.reindex_from_directory(str(root)) == 1
    assert manager.get_indexed_sources() == ["faq.md"]
    assert manager.has_current_sources(str(root))
