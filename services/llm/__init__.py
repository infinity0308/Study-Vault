from typing import Any
from .base import AnswerProvider
from .gemma import GoogleGemmaAnswerProvider
from .mock import MockGemmaAnswerProvider
from .ollama import OllamaAnswerProvider
from .openai import OpenAIAnswerProvider
from .huggingface import HuggingFaceAnswerProvider

try:
    from django.conf import settings
except ImportError:
    settings = None


def _get_setting(name: str, default: Any = None) -> Any:
    if settings is not None and getattr(settings, "configured", False):
        return getattr(settings, name, default)
    return default


def get_answer_provider() -> AnswerProvider:
    """
    Returns the configured AnswerProvider based on LLM_PROVIDER in settings:
      - 'ollama': Local or online Ollama model (e.g. llama3.2, mistral, gemma2)
      - 'google_gemma' / 'google': Google Gemma/Gemini model via Google GenAI SDK
      - 'openai': OpenAI or OpenAI-compatible online model (Groq, OpenRouter, etc.)
      - 'huggingface' / 'hf': Hugging Face Inference Providers router (OpenAI-compatible)
      - 'mock': Mock answer provider for testing and offline development
    """
    provider = str(_get_setting("LLM_PROVIDER", "")).lower()

    if provider in ("huggingface", "hugging_face", "hf", "huggingface_router"):
        return HuggingFaceAnswerProvider()

    if provider in ("ollama", "ollama_online", "ollama_local"):
        return OllamaAnswerProvider()

    if provider in ("openai", "openai_compatible", "groq", "openrouter"):
        return OpenAIAnswerProvider()

    if provider in ("google_gemma", "google", "gemma", "gemini"):
        api_key = _get_setting("GEMMA_API_KEY", "") or _get_setting("GOOGLE_API_KEY", "")
        if api_key and api_key != "mock" and not api_key.startswith("test-"):
            return GoogleGemmaAnswerProvider()
        return MockGemmaAnswerProvider()

    if provider in ("mock", "test"):
        return MockGemmaAnswerProvider()

    # Fallback to Google if API key is provided, else Mock
    api_key = _get_setting("GEMMA_API_KEY", "") or _get_setting("GOOGLE_API_KEY", "")
    if api_key and api_key != "mock" and not api_key.startswith("test-"):
        return GoogleGemmaAnswerProvider()

    return MockGemmaAnswerProvider()


__all__ = [
    "AnswerProvider",
    "GoogleGemmaAnswerProvider",
    "MockGemmaAnswerProvider",
    "OllamaAnswerProvider",
    "OpenAIAnswerProvider",
    "HuggingFaceAnswerProvider",
    "get_answer_provider",
]
