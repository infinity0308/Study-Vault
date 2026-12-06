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


class OpenAIAnswerProvider(AnswerProvider):
    """
    OpenAI and OpenAI-compatible Answer Provider (e.g., OpenAI, Groq, OpenRouter, Together AI).
    Uses standard `/chat/completions` REST endpoint.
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
            else _get_setting("OPENAI_API_KEY", "")
        )
        raw_url = (
            base_url
            or _get_setting("OPENAI_BASE_URL")
            or "https://api.openai.com/v1"
        )
        self.base_url = raw_url.rstrip("/")
        self.model_name = (
            model_name
            or _get_setting("OPENAI_MODEL")
            or "gpt-4o-mini"
        )
        self.temperature = float(
            temperature
            if temperature is not None
            else _get_setting("OPENAI_TEMPERATURE", 0.2)
        )
        self.timeout = float(
            timeout
            if timeout is not None
            else _get_setting("OPENAI_TIMEOUT", 60.0)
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
                logger.critical("Cannot connect to OpenAI-compatible LLM service at %s: %s", self.base_url, e)
                raise ConnectionError(f"Could not connect to OpenAI-compatible LLM service at {self.base_url}") from e
            except httpx.TimeoutException as e:
                logger.critical("OpenAI-compatible LLM request timed out at %s", url)
                raise TimeoutError(f"OpenAI LLM generation timed out at {url}") from e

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
            logger.critical("Cannot connect to OpenAI-compatible LLM service at %s: %s", self.base_url, e)
            raise ConnectionError(f"Could not connect to OpenAI-compatible LLM service at {self.base_url}") from e

    def generate_answer(self, *, question: str, context: str) -> str:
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
        }

        status_code, data = self._send_post("/chat/completions", payload)

        if status_code == 200 and "choices" in data and len(data["choices"]) > 0:
            content = data["choices"][0].get("message", {}).get("content", "").strip()
            if content:
                return content
            return "The uploaded study notes do not contain sufficient information to answer this question."

        err_msg = data.get("error", f"HTTP {status_code}")
        logger.error("OpenAI-compatible generation failed: %s", err_msg)
        raise ValueError(f"OpenAI generation failed ({status_code}): {err_msg}")
