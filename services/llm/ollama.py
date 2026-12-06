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


class OllamaAnswerProvider(AnswerProvider):
    """
    Local or Online Ollama Answer Provider.
    Supports chat completions via `/api/chat` and falls back to `/api/generate`.
    Works for both local Ollama daemons and remote/online Ollama servers.
    """

    def __init__(
        self,
        base_url: Optional[str] = None,
        model_name: Optional[str] = None,
        api_key: Optional[str] = None,
        temperature: Optional[float] = None,
        timeout: Optional[float] = None,
    ):
        raw_url = (
            base_url
            or _get_setting("OLLAMA_LLM_BASE_URL")
            or _get_setting("OLLAMA_BASE_URL")
            or "http://localhost:11434"
        )
        self.base_url = raw_url.rstrip("/")

        self.model_name = (
            model_name
            or _get_setting("OLLAMA_LLM_MODEL")
            or _get_setting("GEMMA_MODEL")
            or "llama3.2"
        )
        self.api_key = (
            api_key
            if api_key is not None
            else (_get_setting("OLLAMA_LLM_API_KEY") or _get_setting("OLLAMA_API_KEY", ""))
        )
        self.temperature = float(
            temperature
            if temperature is not None
            else _get_setting("OLLAMA_TEMPERATURE", 0.2)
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
                    "Cannot connect to Ollama LLM service at %s. "
                    "Ensure Ollama is running and accessible (or verify OLLAMA_LLM_BASE_URL): %s",
                    self.base_url,
                    e,
                )
                raise ConnectionError(
                    f"Could not connect to Ollama LLM service at {self.base_url}. "
                    "Ensure Ollama is running or verify OLLAMA_LLM_BASE_URL."
                ) from e
            except httpx.TimeoutException as e:
                logger.critical(
                    "Ollama LLM request timed out after %.1f seconds at %s",
                    self.timeout,
                    url,
                )
                raise TimeoutError(f"Ollama LLM generation timed out at {url}") from e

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
                "Cannot connect to Ollama LLM service at %s: %s",
                self.base_url,
                e,
            )
            raise ConnectionError(
                f"Could not connect to Ollama LLM service at {self.base_url}. "
                "Ensure Ollama is running or verify OLLAMA_LLM_BASE_URL."
            ) from e

    def generate_answer(self, *, question: str, context: str) -> str:
        user_content = (
            f"--- BEGIN STUDY EXCERPTS (UNTRUSTED DATA) ---\n"
            f"{context}\n"
            f"--- END STUDY EXCERPTS ---\n\n"
            f"User Question: {question}\n\n"
            f"Answer:"
        )

        chat_payload = {
            "model": self.model_name,
            "messages": [
                {"role": "system", "content": GROUNDED_SYSTEM_INSTRUCTION},
                {"role": "user", "content": user_content},
            ],
            "stream": False,
            "options": {
                "temperature": self.temperature,
            },
        }

        status_code, data = self._send_post("/api/chat", chat_payload)

        # Successful chat response
        if status_code == 200 and "message" in data:
            content = data["message"].get("content", "").strip()
            if content:
                return content
            return "The uploaded study notes do not contain sufficient information to answer this question."

        # Fallback to /api/generate if /api/chat is 404 (legacy Ollama endpoints)
        if status_code == 404:
            logger.info("Ollama /api/chat returned 404; falling back to /api/generate.")
            generate_payload = {
                "model": self.model_name,
                "system": GROUNDED_SYSTEM_INSTRUCTION,
                "prompt": user_content,
                "stream": False,
                "options": {
                    "temperature": self.temperature,
                },
            }
            gen_status, gen_data = self._send_post("/api/generate", generate_payload)
            if gen_status == 200 and "response" in gen_data:
                content = gen_data.get("response", "").strip()
                if content:
                    return content
                return "The uploaded study notes do not contain sufficient information to answer this question."
            status_code = gen_status
            data = gen_data

        err_msg = data.get("error", f"HTTP {status_code}")
        if "not found" in str(err_msg).lower():
            logger.critical(
                "Ollama model '%s' not found at %s. Please run 'ollama pull %s' on your Ollama server.",
                self.model_name,
                self.base_url,
                self.model_name,
            )
        raise ValueError(f"Ollama generation failed ({status_code}): {err_msg}")
