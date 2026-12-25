from typing import Any
from .base import EmbeddingProvider
from .google import GoogleGenAIEmbeddingProvider
from .mock import DeterministicEmbeddingProvider
from .ollama import OllamaEmbeddingProvider
from .huggingface import HuggingFaceEmbeddingProvider

try:
    from django.conf import settings
except ImportError:
    settings = None


def _get_setting(name: str, default: Any = None) -> Any:
    if settings is not None and getattr(settings, "configured", False):
        return getattr(settings, name, default)
    return default


def get_embedding_provider() -> EmbeddingProvider:
    """
    Returns the configured EmbeddingProvider based on EMBEDDING_PROVIDER in settings:
      - 'ollama': Local or remote Ollama embedding model (e.g., nomic-embed-text)
      - 'google_genai' / 'google': Google GenAI embedding model (gemini-embedding-001)
      - 'huggingface' / 'hf': Hugging Face Inference Providers router (OpenAI-compatible)
      - 'mock': Deterministic mock embeddings for testing and offline development
    """
    provider = str(_get_setting("EMBEDDING_PROVIDER", "")).lower()

    if provider in ("huggingface", "hugging_face", "hf", "huggingface_router"):
        return HuggingFaceEmbeddingProvider()

    if provider in ("ollama", "local_ollama"):
        return OllamaEmbeddingProvider()

    if provider in ("google_genai", "google", "gemini"):
        api_key = _get_setting("GEMMA_API_KEY", "") or _get_setting("GOOGLE_API_KEY", "")
        if api_key and api_key != "mock" and not api_key.startswith("test-"):
            return GoogleGenAIEmbeddingProvider()
        return DeterministicEmbeddingProvider(dimension=_get_setting("EMBEDDING_DIMENSION", 768))

    if provider in ("mock", "deterministic", "test"):
        return DeterministicEmbeddingProvider(dimension=_get_setting("EMBEDDING_DIMENSION", 768))

    # Auto-detection / backward compatibility:
    api_key = _get_setting("GEMMA_API_KEY", "") or _get_setting("GOOGLE_API_KEY", "")
    if api_key and api_key != "mock" and not api_key.startswith("test-"):
        return GoogleGenAIEmbeddingProvider()

    return DeterministicEmbeddingProvider(dimension=_get_setting("EMBEDDING_DIMENSION", 768))


__all__ = [
    "EmbeddingProvider",
    "GoogleGenAIEmbeddingProvider",
    "DeterministicEmbeddingProvider",
    "OllamaEmbeddingProvider",
    "HuggingFaceEmbeddingProvider",
    "get_embedding_provider",
]
