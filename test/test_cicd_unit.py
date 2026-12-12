import sys
from pathlib import Path

from langchain_core.documents import Document


BACKEND_DIR = Path(__file__).resolve().parents[1] / "backend"
sys.path.insert(0, str(BACKEND_DIR))

from config import build_system_prompt
from scripts.migrate_vps_model import migrate_env_text
from utils.text_normalize import expand_query, keyword_search, normalize, tokenize


def test_normalize_removes_accents_case_and_extra_spaces():
    assert normalize("  PORTÁTILES   Disponibles  ") == "portatiles disponibles"


def test_tokenize_uses_the_same_singular_form():
    assert tokenize("Portátiles y clientes") == ["portatil", "cliente"]


def test_expand_query_adds_laptop_synonyms():
    expanded = expand_query("¿Qué portátiles tienen?")

    assert "laptop" in expanded.lower()
    assert "notebook" in expanded.lower()


def test_keyword_search_returns_the_most_relevant_document():
    documents = [
        Document(page_content="El horario es de lunes a viernes."),
        Document(page_content="La laptop incluye garantía de un año."),
    ]

    results = keyword_search("garantía de laptop", documents, k=1)

    assert results == [documents[1]]


def test_system_prompt_includes_store_currency_and_no_hallucination_rules():
    prompt = build_system_prompt("Casa Nómada", "COP")

    assert "Casa Nómada" in prompt
    assert "COP" in prompt
    assert "No inventes" in prompt


def test_vps_model_migration_updates_only_the_legacy_alias():
    original = "GOOGLE_API_KEY=example\nLLM_MODEL_AGENT=gemini-1.5-flash\n"

    updated = migrate_env_text(original)

    assert updated == "GOOGLE_API_KEY=example\nLLM_MODEL_AGENT=gemini-3.1-flash-lite\n"


def test_vps_model_migration_keeps_custom_model_and_other_secrets():
    original = "GOOGLE_API_KEY=example\nLLM_MODEL_AGENT=custom-model\n"

    assert migrate_env_text(original) == original


def test_vps_model_migration_rejects_duplicate_model_settings():
    original = "LLM_MODEL_AGENT=gemini-1.5-flash\nLLM_MODEL_AGENT=custom-model\n"

    try:
        migrate_env_text(original)
    except ValueError as exc:
        assert "more than one" in str(exc)
    else:
        raise AssertionError("Duplicate model settings must be rejected")
