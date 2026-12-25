import json
import logging
from typing import Any, Optional
from .base import AnswerProvider
from .mock import GROUNDED_SYSTEM_INSTRUCTION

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


class HuggingFaceAnswerProvider(AnswerProvider):
    """
    Hugging Face Answer Provider using the Inference Providers router's
    OpenAI-compatible `/chat/completions` endpoint
    (https://router.huggingface.co/v1). Requires a token with the
    "Make calls to Inference Providers" permission (HF_TOKEN).
    """

    def __init__(
        self,
        api_key: Optional[str] = None,
        base_url: Optional[str] = None,
        model_name: Optional[str] = None,
        temperature: Optional[float] = None,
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
            or _get_setting("HF_LLM_MODEL")
            or _get_setting("HUGGINGFACE_MODEL")
            or "meta-llama/Llama-3.1-8B-Instruct"
        )
        self.temperature = float(
            temperature
            if temperature is not None
            else _get_setting("HF_TEMPERATURE", 0.2)
        )
        self.timeout = float(
            timeout
            if timeout is not None
            else _get_setting("HF_TIMEOUT", 120.0)
        )

    def _headers(self) -> dict[str, str]:
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self.api_key}",
        }
        return headers

    def _send_post(self, path: str, payload: dict) -> tuple[int, dict]:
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
                logger.critical("Hugging Face request timed out at %s", url)
                raise TimeoutError(f"Hugging Face generation timed out at {url}") from e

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

    def generate_answer(self, *, question: str, context: str) -> str:
        if not self.api_key:
            raise ValueError(
                "Hugging Face API token is missing. Set HF_TOKEN in .env "
                "(token with 'Make calls to Inference Providers' permission)."
            )

        user_content = (
            f"--- BEGIN STUDY EXCERPTS (UNTRUSTED DATA) ---\n"
            f"{context}\n"
            f"--- END STUDY EXCERPTS ---\n\n"
            f"User Question: {question}\n\n"
            f"Answer:"
        )

        payload = {
            "model": self.model_name,
            "messages": [
                {"role": "system", "content": GROUNDED_SYSTEM_INSTRUCTION},
                {"role": "user", "content": user_content},
            ],
            "temperature": self.temperature,
            "max_tokens": 1024,
        }

        status_code, data = self._send_post("/chat/completions", payload)

        if status_code == 200 and isinstance(data, dict) and "choices" in data and len(data["choices"]) > 0:
            content = data["choices"][0].get("message", {}).get("content", "").strip()
            if content:
                return content
            return "The uploaded study notes do not contain sufficient information to answer this question."

        err_msg = _error_message(data, f"HTTP {status_code}")
        if status_code == 402:
            logger.error(
                "Hugging Face Inference Providers returned 402 (billing/credits). "
                "Add a payment method or credits at https://huggingface.co/settings/billing/payment"
            )
        elif status_code == 400 and "not supported" in err_msg:
            logger.error(
                "Hugging Face model '%s' is not supported by any enabled provider. "
                "Check HF_LLM_MODEL in .env against https://router.huggingface.co/v1/models",
                self.model_name,
            )
        logger.error("Hugging Face generation failed: %s", err_msg)
        raise ValueError(f"Hugging Face generation failed ({status_code}): {err_msg}")
