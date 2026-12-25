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


def _error_message(data: Any, default: str) -> str:
    """Normalize router error payloads (string or OpenAI-style dict)."""
    if isinstance(data, dict):
        err = data.get("error", default)
        if isinstance(err, dict):
            return str(err.get("message") or err.get("error") or default)
        return str(err)
    return str(data) if data else default


class HuggingFaceEmbeddingProvider(EmbeddingProvider):
    """
    Hugging Face Embedding Provider using the Inference Providers router's
    OpenAI-compatible `/embeddings` endpoint
    (https://router.huggingface.co/v1). Requires a token with the
    "Make calls to Inference Providers" permission (HF_TOKEN).
    """

    def __init__(
        self,
        api_key: Optional[str] = None,
        base_url: Optional[str] = None,
        model_name: Optional[str] = None,
        dimension: Optional[int] = None,
        timeout: Optional[float] = None,
    ):
        self.api_key = (
            api_key
            if api_key is not None
            else (_get_setting("HUGGINGFACE_API_KEY", "") or _get_setting("HF_TOKEN", ""))
        )
        raw_url = (
            base_url
            or _get_setting("HUGGINGFACE_BASE_URL")
            or _get_setting("HF_BASE_URL")
            or "https://router.huggingface.co/v1"
        )
        self.base_url = raw_url.rstrip("/")
        self.model_name = (
            model_name
            or _get_setting("HF_EMBEDDING_MODEL")
            or _get_setting("HUGGINGFACE_EMBEDDING_MODEL")
            or "sentence-transformers/all-MiniLM-L6-v2"
        )
        self.dimension = (
            dimension
            if dimension is not None
            else _get_setting("EMBEDDING_DIMENSION", 384)
        )
        self.timeout = float(
            timeout
            if timeout is not None
            else _get_setting("HF_EMBEDDING_TIMEOUT", _get_setting("HF_TIMEOUT", 60.0))
        )

    def _headers(self) -> dict[str, str]:
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self.api_key}",
        }
        return headers

    def _send_post(self, path: str, payload: dict) -> tuple[int, dict]:
        """Send a POST request to the HF router using httpx if available, else urllib."""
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
                logger.critical("Cannot connect to Hugging Face router at %s: %s", self.base_url, e)
                raise ConnectionError(f"Could not connect to Hugging Face router at {self.base_url}") from e
            except httpx.TimeoutException as e:
                logger.critical("Hugging Face embedding request timed out at %s", url)
                raise TimeoutError(f"Hugging Face embedding request timed out at {url}") from e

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
            logger.critical("Cannot connect to Hugging Face router at %s: %s", self.base_url, e)
            raise ConnectionError(f"Could not connect to Hugging Face router at {self.base_url}") from e

    def embed_texts(self, texts: List[str]) -> List[List[float]]:
        if not texts:
            return []

        if not self.api_key:
            raise ValueError(
                "Hugging Face API token is missing. Set HF_TOKEN in .env "
                "(token with 'Make calls to Inference Providers' permission)."
            )

        embeddings: List[List[float]] = []
        batch_size = 32

        for i in range(0, len(texts), batch_size):
            batch = texts[i : i + batch_size]
            status_code, data = self._send_post(
                "/embeddings",
                {"model": self.model_name, "input": batch},
            )

            if status_code == 200 and isinstance(data, dict) and "data" in data:
                items = sorted(data["data"], key=lambda item: item.get("index", 0))
                if len(items) != len(batch):
                    raise ValueError(
                        f"Hugging Face embedding failed: expected {len(batch)} vectors, got {len(items)}"
                    )
                for item in items:
                    vec = item.get("embedding", [])
                    if len(vec) != self.dimension:
                        logger.warning(
                            "Hugging Face embedding dimension mismatch: model returned %d, "
                            "expected EMBEDDING_DIMENSION=%d. Update .env EMBEDDING_DIMENSION.",
                            len(vec),
                            self.dimension,
                        )
                    embeddings.append(vec)
                continue

            err_msg = _error_message(data, f"HTTP {status_code}")
            if status_code == 402:
                logger.error(
                    "Hugging Face Inference Providers returned 402 (billing/credits). "
                    "Add a payment method or credits at https://huggingface.co/settings/billing/payment"
                )
            elif status_code == 400 and "not supported" in err_msg:
                logger.error(
                    "Hugging Face embedding model '%s' is not supported by any enabled provider. "
                    "Check HF_EMBEDDING_MODEL in .env.",
                    self.model_name,
                )
            raise ValueError(f"Hugging Face embedding failed ({status_code}): {err_msg}")

        return embeddings
