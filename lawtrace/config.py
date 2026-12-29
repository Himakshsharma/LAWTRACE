"""Settings, read from Streamlit secrets first, then environment variables / .env."""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = Path(__file__).resolve().parent / "data"
PROCESSED_DIR = ROOT / "data" / "processed"
RAW_DIR = ROOT / "data" / "raw"
ASSETS_DIR = ROOT / "assets"


def _load_dotenv() -> None:
    env = ROOT / ".env"
    if not env.exists():
        return
    for line in env.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


def _get(name: str, default: str = "") -> str:
    try:  # Streamlit Cloud secrets
        import streamlit as st

        if name in st.secrets:
            return str(st.secrets[name])
    except Exception:
        pass
    return os.environ.get(name, default)


@dataclass(frozen=True)
class Settings:
    llm_provider: str        # "auto" | "gemini" | "groq" | "openrouter" | "openai" | "ollama" | "free" | "offline"
    gemini_api_key: str
    gemini_model: str
    groq_api_key: str
    openrouter_api_key: str
    openai_api_key: str
    llm_model: str           # model for OpenAI-compatible providers (optional)
    llm_base_url: str        # custom OpenAI-compatible endpoint (optional)
    ollama_url: str
    ollama_model: str
    free_ai: bool            # use free keyless AI services when no key is set (FREE_AI=false turns this off)
    web_fallback: bool       # answer general questions from Wikipedia when no AI engine is connected
    use_dense: bool          # sentence-transformers embeddings (needs extra install)
    dense_model: str
    use_cross_encoder: bool
    reranker_model: str


def get_settings() -> Settings:
    _load_dotenv()
    return Settings(
        llm_provider=_get("LLM_PROVIDER", "auto").lower(),
        gemini_api_key=_get("GEMINI_API_KEY"),
        gemini_model=_get("GEMINI_MODEL", "gemini-flash-latest"),
        groq_api_key=_get("GROQ_API_KEY"),
        openrouter_api_key=_get("OPENROUTER_API_KEY"),
        openai_api_key=_get("OPENAI_API_KEY"),
        llm_model=_get("LLM_MODEL"),
        llm_base_url=_get("LLM_BASE_URL"),
        ollama_url=_get("OLLAMA_URL", "http://localhost:11434"),
        ollama_model=_get("OLLAMA_MODEL", "llama3.1"),
        free_ai=_get("FREE_AI", "true").lower() != "false",
        web_fallback=_get("WEB_FALLBACK", "true").lower() != "false",
        use_dense=_get("USE_DENSE_EMBEDDINGS", "false").lower() == "true",
        dense_model=_get("DENSE_MODEL", "BAAI/bge-m3"),
        use_cross_encoder=_get("USE_CROSS_ENCODER", "false").lower() == "true",
        reranker_model=_get("RERANKER_MODEL", "BAAI/bge-reranker-v2-m3"),
    )
