import logging
import re
import time
from typing import List

try:
    from django.conf import settings
except ImportError:
    settings = None

try:
    from google import genai
    from google.genai import types
except ImportError:
    genai = None
    types = None

from .base import EmbeddingProvider

logger = logging.getLogger(__name__)


class GoogleGenAIEmbeddingProvider(EmbeddingProvider):
    """
    Google GenAI Embedding Provider using the official google-genai SDK.
    Uses models such as 'gemini-embedding-001'.
    """

    def __init__(
        self,
        api_key: str | None = None,
        model_name: str | None = None,
        dimension: int = 768,
    ):
        is_configured = settings is not None and getattr(settings, "configured", False)
        self.api_key = api_key or (getattr(settings, "GEMMA_API_KEY", "") if is_configured else "")
        raw_model = model_name or (getattr(settings, "EMBEDDING_MODEL", "gemini-embedding-001") if is_configured else "gemini-embedding-001")
        if raw_model in ("text-embedding-004", "models/text-embedding-004", ""):
            self.model_name = "gemini-embedding-001"
        else:
            self.model_name = raw_model
        self.dimension = dimension or (getattr(settings, "EMBEDDING_DIMENSION", 768) if is_configured else 768)

        if not self.api_key:
            raise ValueError("Google API key is missing. Set GEMMA_API_KEY or GOOGLE_API_KEY.")

        if genai is None:
            raise ImportError("The 'google-genai' package is not installed. Install it via 'pip install google-genai'.")

        self.client = genai.Client(api_key=self.api_key)

    def embed_texts(self, texts: List[str]) -> List[List[float]]:
        if not texts:
            return []

        embeddings: List[List[float]] = []
        batch_size = 50  # Keep batch size within API limits

        for i in range(0, len(texts), batch_size):
            batch = texts[i : i + batch_size]
            response = None
            attempt = 0
            while True:
                try:
                    config = types.EmbedContentConfig(output_dimensionality=self.dimension)
                    response = self.client.models.embed_content(
                        model=self.model_name,
                        contents=batch,
                        config=config,
                    )
                    break
                except Exception as e:
                    err_str = str(e)
                    is_quota = "RESOURCE_EXHAUSTED" in err_str or "429" in err_str
                    if is_quota and attempt < 4:
                        attempt += 1
                        match = re.search(r"retry in ([0-9.]+)s", err_str) or re.search(r"'retryDelay':\s*'([0-9]+)s'", err_str)
                        wait = float(match.group(1)) + 2 if match else min(20 * attempt, 90)
                        wait = min(wait, 95.0)
                        logger.warning(
                            "Google embedding quota exceeded; retrying batch in %.0fs (attempt %d/4)",
                            wait,
                            attempt,
                        )
                        time.sleep(wait)
                        continue
                    if "API_KEY_INVALID" in err_str or "PERMISSION_DENIED" in err_str or "403" in err_str:
                        logger.critical("Google GenAI API Key is invalid: %s", e)
                    elif is_quota or "quota" in err_str.lower():
                        logger.critical("Google GenAI Embedding quota exceeded: %s", e)
                    elif "NOT_FOUND" in err_str or "404" in err_str:
                        logger.critical("Embedding model '%s' not found. Verify EMBEDDING_MODEL in .env: %s", self.model_name, e)
                    else:
                        logger.error("Failed to generate Google GenAI embeddings: %s", e)
                    raise

            if hasattr(response, "embeddings") and response.embeddings:
                for emb in response.embeddings:
                    vec = list(emb.values)
                    if len(vec) != self.dimension:
                        logger.warning(
                            "Embedding dimension mismatch: expected %d, got %d",
                            self.dimension,
                            len(vec),
                        )
                    embeddings.append(vec)
            elif hasattr(response, "embedding") and response.embedding:
                embeddings.append(list(response.embedding.values))
            else:
                raise ValueError("No embeddings returned by Google GenAI.")

        return embeddings
