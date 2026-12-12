"""Agente RAG con generación Gemini y recuperación local ligera."""

import logging
import re
import time
from typing import Any, Dict, Iterator, Optional

from langchain_core.output_parsers import StrOutputParser
from langchain_core.prompts import ChatPromptTemplate, MessagesPlaceholder

from config import (
    GEMINI_MAX_OUTPUT_TOKENS,
    GEMINI_TIMEOUT_SECONDS,
    GOOGLE_API_KEY,
    LLM_MODEL_AGENT,
    LLM_PROVIDER,
    MAX_CHAT_HISTORY_MESSAGES,
    SEARCH_K,
    STORE_NAME,
    build_system_prompt,
)
from utils.text_normalize import normalize

logger = logging.getLogger(__name__)

NO_DOCUMENTS_ANSWER = (
    "No encontré información sobre este tema en los documentos disponibles. "
    "Te sugiero consultar con el área correspondiente."
)
SERVICE_BUSY_ANSWER = "Gemini no está disponible ahora. Inténtalo de nuevo en un momento."
TIMEOUT_ANSWER = "Gemini tardó más del límite configurado. Inténtalo de nuevo con una pregunta más corta."
_GREETING_WORDS = {
    "buenas", "buenos", "dia", "dias", "hola", "hey", "noches", "saludos", "tardes"
}
_GREETING_STARTS = {"buenas", "buenos", "hola", "hey", "saludos"}


def _is_greeting(question: str) -> bool:
    words = set(re.findall(r"[a-z]+", normalize(question)))
    return bool(words) and words.issubset(_GREETING_WORDS) and bool(
        words.intersection(_GREETING_STARTS)
    )


def create_llm_instance():
    """Crea el cliente de Gemini sin descargar modelos en la VPS."""
    if LLM_PROVIDER != "gemini":
        raise ValueError("El único proveedor habilitado es Gemini (LLM_PROVIDER=gemini).")
    if not GOOGLE_API_KEY:
        raise ValueError("Configura GOOGLE_API_KEY en el archivo .env para iniciar Gemini.")

    from langchain_google_genai import ChatGoogleGenerativeAI

    return ChatGoogleGenerativeAI(
        model=LLM_MODEL_AGENT,
        api_key=GOOGLE_API_KEY,
        max_output_tokens=GEMINI_MAX_OUTPUT_TOKENS,
        thinking_level="minimal",
        timeout=GEMINI_TIMEOUT_SECONDS,
        # Google GenAI interprets max_retries=0 as its default retry policy.
        # One attempt avoids exponential backoff adding minutes to a failed turn.
        max_retries=1,
    )


def _user_error(exc: Exception) -> str:
    message = str(exc).casefold()
    if "timeout" in message or "timed out" in message:
        return TIMEOUT_ANSWER
    if any(term in message for term in ("429", "503", "unavailable", "resource_exhausted")):
        return SERVICE_BUSY_ANSWER
    if "api key" in message or "api_key" in message:
        return "Gemini no está configurado. Revisa GOOGLE_API_KEY en el archivo .env."
    return "No pude generar la respuesta. Inténtalo de nuevo en un momento."


class RAGAgent:
    """Agente para una tienda; usa su índice aislado y Gemini Flash-Lite."""

    def __init__(
        self,
        vector_store_manager,
        llm=None,
        store_name: Optional[str] = None,
        currency: str = "COP",
    ):
        self.vector_store_manager = vector_store_manager
        self.llm = llm if llm is not None else create_llm_instance()
        self.store_name = store_name or STORE_NAME
        system_message_content = f"""{build_system_prompt(self.store_name, currency)}

Contexto de los documentos oficiales:
{{context}}"""
        self.prompt = ChatPromptTemplate.from_messages([
            ("system", system_message_content),
            MessagesPlaceholder(variable_name="chat_history", optional=True),
            ("human", "{question}"),
        ])
        self.chain = self.prompt | self.llm | StrOutputParser()

    def _prepare(self, question: str, chat_history: Optional[list]):
        history = (chat_history or [])[-max(0, MAX_CHAT_HISTORY_MESSAGES):]
        if MAX_CHAT_HISTORY_MESSAGES <= 0:
            history = []
        started = time.perf_counter()
        relevant_docs = (
            self.vector_store_manager.search(question, k=SEARCH_K)
            if self.vector_store_manager is not None else []
        )
        retrieval_seconds = time.perf_counter() - started
        sources = list(dict.fromkeys(
            doc.metadata.get("source", "desconocido") for doc in relevant_docs
        ))
        context = "\n\n".join(
            f"Fuente: {doc.metadata.get('source', 'desconocido')}\nContenido: {doc.page_content}"
            for doc in relevant_docs
        )
        return history, relevant_docs, sources, context, retrieval_seconds, started

    def _empty_answer(self, question: str) -> str:
        if _is_greeting(question):
            return f"¡Hola! Soy el asistente virtual de {self.store_name}. ¿En qué puedo ayudarte?"
        return NO_DOCUMENTS_ANSWER

    def query(self, question: str, chat_history: Optional[list] = None) -> Dict[str, Any]:
        history, docs, sources, context, retrieval, started = self._prepare(question, chat_history)
        if not docs:
            answer = self._empty_answer(question)
            logger.info("RAG sin documentos: búsqueda=%.3fs total=%.3fs", retrieval, time.perf_counter()-started)
            return {"answer": answer, "sources": [], "context_docs": []}

        try:
            generation = time.perf_counter()
            answer = self.chain.invoke({
                "context": context,
                "question": question,
                "chat_history": history,
            })
            logger.info(
                "RAG Gemini: búsqueda=%.3fs generación=%.3fs total=%.3fs docs=%d entrada=%d salida=%d",
                retrieval, time.perf_counter()-generation, time.perf_counter()-started,
                len(docs), len(context), len(answer),
            )
            return {"answer": answer, "sources": sources, "context_docs": docs}
        except Exception as exc:
            logger.exception("Falló la generación Gemini")
            return {"answer": _user_error(exc), "sources": sources, "context_docs": docs}

    def query_stream(
        self, question: str, chat_history: Optional[list] = None
    ) -> Iterator[dict[str, Any]]:
        """Emite fragmentos tan pronto como Gemini los produce."""
        history, docs, sources, context, retrieval, started = self._prepare(question, chat_history)
        yield {"type": "sources", "sources": sources}
        if not docs:
            answer = self._empty_answer(question)
            yield {"type": "token", "text": answer}
            yield {"type": "done"}
            logger.info("RAG stream sin documentos: búsqueda=%.3fs", retrieval)
            return

        generation = time.perf_counter()
        output_chars = 0
        try:
            for part in self.chain.stream({
                "context": context,
                "question": question,
                "chat_history": history,
            }):
                text = str(part)
                if text:
                    output_chars += len(text)
                    yield {"type": "token", "text": text}
            yield {"type": "done"}
            logger.info(
                "RAG Gemini stream: búsqueda=%.3fs generación=%.3fs total=%.3fs docs=%d entrada=%d salida=%d",
                retrieval, time.perf_counter()-generation, time.perf_counter()-started,
                len(docs), len(context), output_chars,
            )
        except Exception as exc:
            logger.exception("Falló el streaming de Gemini")
            yield {"type": "error", "text": _user_error(exc)}
            yield {"type": "done"}
