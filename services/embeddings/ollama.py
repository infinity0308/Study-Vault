import json
import logging
from typing import Any, List, Optional
from .base import EmbeddingProvider

try:
    import httpx
except ImportError:
    httpx = None

try:
    import urllib.request
    import urllib.error
except ImportError:
    urllib = None

logger = logging.getLogger(__name__)


def _get_setting(name: str, default: Any = None) -> Any:
    """Safely retrieve Django setting without failing if unconfigured."""
    try:
        from django.conf import settings
        if getattr(settings, "configured", False):
            return getattr(settings, name, default)
    except Exception:
        pass
    return default


class OllamaEmbeddingProvider(EmbeddingProvider):
    """
    Local or Remote Ollama Embedding Provider.
    Supports modern `/api/embed` (batched) and falls back to `/api/embeddings`.
    """

    def __init__(
        self,
        base_url: Optional[str] = None,
        model_name: Optional[str] = None,
        dimension: Optional[int] = None,
        api_key: Optional[str] = None,
        timeout: Optional[float] = None,
    ):
        raw_url = (
            base_url
            or _get_setting("OLLAMA_EMBEDDING_BASE_URL")
            or _get_setting("OLLAMA_BASE_URL")
            or "http://localhost:11434"
        )
        self.base_url = raw_url.rstrip("/")

        self.model_name = (
            model_name
            or _get_setting("OLLAMA_EMBEDDING_MODEL")
            or _get_setting("EMBEDDING_MODEL")
            or "nomic-embed-text"
        )
        self.dimension = (
            dimension
            if dimension is not None
            else _get_setting("EMBEDDING_DIMENSION", 768)
        )
        self.api_key = (
            api_key
            if api_key is not None
            else (_get_setting("OLLAMA_EMBEDDING_API_KEY") or _get_setting("OLLAMA_API_KEY", ""))
        )
        self.timeout = float(
            timeout
            if timeout is not None
            else _get_setting("OLLAMA_TIMEOUT", 120.0)
        )

    def _headers(self) -> dict[str, str]:
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        return headers

    def _send_post(self, path: str, payload: dict) -> tuple[int, dict]:
        """Send a POST request to Ollama using httpx if available, else urllib."""
        url = f"{self.base_url}{path}"
        headers = self._headers()

        if httpx is not None:
            try:
                with httpx.Client(timeout=self.timeout) as client:
                    resp = client.post(url, json=payload, headers=headers)
                    try:
                        data = resp.json()
                    except Exception:
                        data = {"error": resp.text}
                    return resp.status_code, data
            except httpx.ConnectError as e:
                logger.critical(
                    "Cannot connect to Ollama embedding service at %s. "
                    "Ensure Ollama is running and accessible: %s",
                    self.base_url,
                    e,
                )
                raise ConnectionError(
                    f"Could not connect to Ollama embedding service at {self.base_url}. "
                    "Ensure Ollama is running (e.g. 'ollama serve') or verify OLLAMA_EMBEDDING_BASE_URL."
                ) from e
            except httpx.TimeoutException as e:
                logger.critical(
                    "Ollama embedding request timed out after %.1f seconds at %s",
                    self.timeout,
                    url,
                )
                raise TimeoutError(f"Ollama embedding request timed out at {url}") from e

        # Standard library fallback
        data_bytes = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(url, data=data_bytes, headers=headers, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                body = resp.read().decode("utf-8")
                return resp.status, json.loads(body)
        except urllib.error.HTTPError as e:
            err_body = {}
            try:
                err_body = json.loads(e.read().decode("utf-8"))
            except Exception:
                pass
            return e.code, err_body
        except urllib.error.URLError as e:
            logger.critical(
                "Cannot connect to Ollama embedding service at %s: %s",
                self.base_url,
                e,
            )
            raise ConnectionError(
                f"Could not connect to Ollama embedding service at {self.base_url}. "
                "Ensure Ollama is running or verify OLLAMA_EMBEDDING_BASE_URL."
            ) from e

    def embed_texts(self, texts: List[str]) -> List[List[float]]:
        if not texts:
            return []

        embeddings: List[List[float]] = []
        batch_size = 32

        for i in range(0, len(texts), batch_size):
            batch = texts[i : i + batch_size]
            status_code, data = self._send_post(
                "/api/embed",
                {"model": self.model_name, "input": batch},
            )

            # Modern Ollama /api/embed
            if status_code == 200 and "embeddings" in data:
                batch_vectors = data["embeddings"]
                for vec in batch_vectors:
                    if len(vec) != self.dimension:
                        logger.warning(
                            "Ollama embedding dimension mismatch: model returned %d, "
                            "expected EMBEDDING_DIMENSION=%d. Update .env EMBEDDING_DIMENSION.",
                            len(vec),
                            self.dimension,
                        )
                    embeddings.append(vec)
                continue

            # Fallback to legacy /api/embeddings for older Ollama versions if 404
            if status_code == 404:
                logger.info(
                    "Endpoint /api/embed returned 404; falling back to legacy /api/embeddings."
                )
                for single_text in batch:
                    leg_status, leg_data = self._send_post(
                        "/api/embeddings",
                        {"model": self.model_name, "prompt": single_text},
                    )
                    if leg_status == 200 and "embedding" in leg_data:
                        vec = leg_data["embedding"]
                        if len(vec) != self.dimension:
                            logger.warning(
                                "Ollama embedding dimension mismatch: model returned %d, "
                                "expected EMBEDDING_DIMENSION=%d.",
                                len(vec),
                                self.dimension,
                            )
                        embeddings.append(vec)
                    else:
                        err_msg = leg_data.get("error", f"HTTP {leg_status}")
                        if "not found" in str(err_msg).lower():
                            logger.critical(
                                "Ollama embedding model '%s' not found. Run 'ollama pull %s'.",
                                self.model_name,
                                self.model_name,
                            )
                        raise ValueError(f"Ollama legacy embedding failed: {err_msg}")
                continue

            # Handle errors from /api/embed
            err_msg = data.get("error", f"HTTP {status_code}")
            if "not found" in str(err_msg).lower():
                logger.critical(
                    "Ollama model '%s' was not found at %s. Please run 'ollama pull %s'.",
                    self.model_name,
                    self.base_url,
                    self.model_name,
                )
            raise ValueError(f"Ollama embedding failed ({status_code}): {err_msg}")

        return embeddings
