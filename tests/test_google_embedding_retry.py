from types import SimpleNamespace
from unittest.mock import patch

import pytest

from services.embeddings.google import GoogleGenAIEmbeddingProvider


def _provider():
    provider = GoogleGenAIEmbeddingProvider.__new__(GoogleGenAIEmbeddingProvider)
    provider.api_key = "test-key"
    provider.model_name = "gemini-embedding-001"
    provider.dimension = 3
    provider.client = None
    return provider


def _ok_response():
    return SimpleNamespace(embeddings=[SimpleNamespace(values=[0.1, 0.2, 0.3])])


def test_429_retries_with_parsed_delay_then_succeeds():
    provider = _provider()
    calls = {"n": 0}

    def fake_embed(model, contents, config):
        calls["n"] += 1
        if calls["n"] == 1:
            raise Exception("429 RESOURCE_EXHAUSTED. Please retry in 1.5s.")
        return _ok_response()

    provider.client = SimpleNamespace(models=SimpleNamespace(embed_content=fake_embed))
    with patch("services.embeddings.google.time.sleep") as mock_sleep:
        result = provider.embed_texts(["hello"])

    assert result == [[0.1, 0.2, 0.3]]
    assert calls["n"] == 2
    mock_sleep.assert_called_once()
    assert mock_sleep.call_args[0][0] == pytest.approx(3.5)


def test_429_exhausts_retries_and_raises():
    provider = _provider()
    calls = {"n": 0}

    def always_quota(model, contents, config):
        calls["n"] += 1
        raise Exception("429 RESOURCE_EXHAUSTED retry in 1s")

    provider.client = SimpleNamespace(models=SimpleNamespace(embed_content=always_quota))
    with patch("services.embeddings.google.time.sleep"):
        with pytest.raises(Exception, match="429"):
            provider.embed_texts(["hello"])

    assert calls["n"] == 5  # initial attempt + 4 retries


def test_non_quota_error_is_not_retried():
    provider = _provider()
    calls = {"n": 0}

    def auth_error(model, contents, config):
        calls["n"] += 1
        raise Exception("403 API_KEY_INVALID")

    provider.client = SimpleNamespace(models=SimpleNamespace(embed_content=auth_error))
    with patch("services.embeddings.google.time.sleep") as mock_sleep:
        with pytest.raises(Exception, match="403"):
            provider.embed_texts(["hello"])

    assert calls["n"] == 1
    mock_sleep.assert_not_called()
