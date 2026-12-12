"""Índice léxico ligero para recuperar fragmentos de cada tienda.

No descarga modelos de embeddings ni requiere un proceso de inferencia local.
El catálogo de cada tienda se conserva aislado en su propio directorio.
"""

import hashlib
import json
import logging
import math
import os
import pickle
from collections import Counter
from pathlib import Path
from typing import List, Optional

from langchain_core.documents import Document
from config import CHUNK_OVERLAP, CHUNK_SIZE, INDEX_PERSIST_DIR, SUPPORTED_EXTENSIONS
from utils.text_normalize import expand_query, normalize, tokenize

logger = logging.getLogger(__name__)


def _is_store_contact_phone_query(query: str) -> bool:
    tokens = set(tokenize(query))
    device_terms = {
        "celular", "smartphone", "movil", "modelo", "producto", "comprar",
        "precio", "disponible", "venden", "catalogo",
    }
    return "telefono" in tokens and not tokens.intersection(device_terms)


class KeywordIndexManager:
    """Mantiene documentos y una búsqueda TF-IDF léxica en memoria."""

    SCHEMA_VERSION = 2

    def __init__(
        self,
        persist_directory: str = INDEX_PERSIST_DIR,
        collection_name: str = "amershop_docs",
    ):
        self.persist_directory = persist_directory
        self.collection_name = collection_name
        self.docs_path = os.path.join(persist_directory, f"{collection_name}_docs.pkl")
        self.store_config_path = os.path.join(
            persist_directory, f"{collection_name}_config.json"
        )
        self._store_config = {
            "schema_version": self.SCHEMA_VERSION,
            "chunk_size": CHUNK_SIZE,
            "chunk_overlap": CHUNK_OVERLAP,
            "strategy": "tfidf-lexical",
        }
        self._source_fingerprint: Optional[str] = None
        self._all_documents: List[Document] = []
        self._document_tokens: list[Counter] = []
        self._document_frequency: Counter = Counter()
        os.makedirs(persist_directory, exist_ok=True)
        self._load_existing()
        self._rebuild_search_cache()

    def _load_existing(self) -> None:
        """Carga solo índices creados por esta versión del formato léxico."""
        try:
            with open(self.store_config_path, "r", encoding="utf-8") as stream:
                manifest = json.load(stream)
            if manifest.get("settings") != self._store_config:
                logger.info("El formato del índice cambió; se reconstruirá desde los documentos.")
                return
            with open(self.docs_path, "rb") as stream:
                documents = pickle.load(stream)
            if not isinstance(documents, list) or not all(
                isinstance(document, Document) for document in documents
            ):
                logger.warning("El índice léxico guardado no tiene un formato válido.")
                return
            self._all_documents = documents
            self._source_fingerprint = manifest.get("source_fingerprint")
            logger.info("Índice léxico cargado: %s fragmentos.", len(documents))
        except FileNotFoundError:
            return
        except (OSError, pickle.PickleError, EOFError, json.JSONDecodeError, AttributeError) as exc:
            logger.warning("No se pudo leer el índice léxico: %s", exc)

    def _rebuild_search_cache(self) -> None:
        self._document_tokens = [Counter(tokenize(doc.page_content)) for doc in self._all_documents]
        self._document_frequency = Counter(
            token for counts in self._document_tokens for token in counts.keys()
        )

    @staticmethod
    def _split_document(document: Document) -> list[Document]:
        text = document.page_content.strip()
        if not text:
            return []
        if len(text) <= CHUNK_SIZE:
            return [document]

        chunks = []
        start = 0
        while start < len(text):
            end = min(start + CHUNK_SIZE, len(text))
            if end < len(text):
                boundary = text.rfind(" ", start + int(CHUNK_SIZE * 0.7), end)
                if boundary > start:
                    end = boundary
            content = text[start:end].strip()
            if content:
                chunks.append(Document(page_content=content, metadata=dict(document.metadata)))
            start = end if end >= len(text) else max(start + 1, end - CHUNK_OVERLAP)
        return chunks

    def _save(self) -> None:
        """Persiste fragmentos, ajustes y la huella de los documentos fuente."""
        docs_tmp = Path(f"{self.docs_path}.tmp")
        config_tmp = Path(f"{self.store_config_path}.tmp")
        try:
            with docs_tmp.open("wb") as stream:
                pickle.dump(self._all_documents, stream, protocol=pickle.HIGHEST_PROTOCOL)
            with config_tmp.open("w", encoding="utf-8") as stream:
                json.dump({
                    "settings": self._store_config,
                    "source_fingerprint": self._source_fingerprint,
                }, stream, ensure_ascii=False)
            docs_tmp.replace(self.docs_path)
            config_tmp.replace(self.store_config_path)
        except OSError:
            docs_tmp.unlink(missing_ok=True)
            config_tmp.unlink(missing_ok=True)
            logger.exception("No se pudo guardar el índice léxico.")

    def index_documents(self, documents: List[Document]) -> int:
        chunks = [chunk for document in documents for chunk in self._split_document(document)]
        self._all_documents = chunks
        self._rebuild_search_cache()
        self._save()
        logger.info("Índice léxico listo: %s fragmentos.", len(chunks))
        return len(chunks)

    def search(self, query: str, k: int = 4) -> List[Document]:
        """Busca rápidamente por términos normalizados, singular y sinónimos."""
        if not self._all_documents or k <= 0:
            return []
        query_tokens = set(tokenize(expand_query(query)))
        if not query_tokens:
            return []

        document_count = len(self._all_documents)
        scored = []
        for position, counts in enumerate(self._document_tokens):
            score = 0.0
            for token in query_tokens:
                frequency = counts.get(token, 0)
                if frequency:
                    inverse_frequency = math.log1p(
                        document_count / (1 + self._document_frequency[token])
                    )
                    score += (1 + math.log(frequency)) * inverse_frequency
            if score:
                scored.append((score, position))

        scored.sort(key=lambda pair: pair[0], reverse=True)
        results = [self._all_documents[position] for _, position in scored[:k]]
        if _is_store_contact_phone_query(query):
            official = next((
                doc for doc in self._all_documents
                if doc.metadata.get("source") == "datos_oficiales.md"
                and "telefono:" in normalize(doc.page_content)
            ), None)
            if official is not None:
                results = [official] + [doc for doc in results if doc is not official]
        return results[:k]

    def get_document_count(self) -> int:
        return len(self._all_documents)

    def get_indexed_sources(self) -> List[str]:
        return sorted({
            str(doc.metadata["source"])
            for doc in self._all_documents
            if doc.metadata and doc.metadata.get("source")
        })

    def clear_store(self) -> None:
        self._all_documents = []
        self._document_tokens = []
        self._document_frequency.clear()
        self._source_fingerprint = None
        for path in (Path(self.docs_path), Path(self.store_config_path)):
            path.unlink(missing_ok=True)

    @staticmethod
    def _fingerprint_directory(directory: str) -> str:
        root = Path(directory)
        digest = hashlib.sha256()
        files = sorted(
            (path for path in root.rglob("*")
             if path.is_file() and path.suffix.lower() in SUPPORTED_EXTENSIONS),
            key=lambda path: path.relative_to(root).as_posix(),
        )
        for path in files:
            digest.update(path.relative_to(root).as_posix().encode("utf-8"))
            with path.open("rb") as stream:
                for block in iter(lambda: stream.read(65536), b""):
                    digest.update(block)
        return digest.hexdigest()

    def has_current_sources(self, directory: str) -> bool:
        if self._source_fingerprint is None or not os.path.isdir(directory):
            return False
        return self._source_fingerprint == self._fingerprint_directory(directory)

    def reindex_from_directory(self, directory: str) -> int:
        if not os.path.isdir(directory):
            logger.error("El directorio de documentos no existe: %s", directory)
            return 0
        from loaders.multi_loader import load_all_documents

        documents = load_all_documents(directory)
        self.clear_store()
        self._source_fingerprint = self._fingerprint_directory(directory)
        return self.index_documents(documents)
