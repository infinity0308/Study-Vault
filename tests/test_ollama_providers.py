import unittest
from unittest.mock import patch
from services.embeddings.ollama import OllamaEmbeddingProvider
from services.embeddings.mock import DeterministicEmbeddingProvider
from services.embeddings import get_embedding_provider
from services.llm.ollama import OllamaAnswerProvider
from services.llm.openai import OpenAIAnswerProvider
from services.llm.mock import MockGemmaAnswerProvider
from services.llm import get_answer_provider


class TestOllamaProviders(unittest.TestCase):
    def test_ollama_embedding_modern_api_success(self):
        provider = OllamaEmbeddingProvider(
            base_url="http://localhost:11434",
            model_name="nomic-embed-text",
            dimension=768,
        )
        fake_vector = [0.1] * 768
        with patch.object(provider, "_send_post", return_value=(200, {"embeddings": [fake_vector]})) as mock_post:
            result = provider.embed_texts(["hello world"])
            self.assertEqual(len(result), 1)
            self.assertEqual(len(result[0]), 768)
            mock_post.assert_called_once_with(
                "/api/embed",
                {"model": "nomic-embed-text", "input": ["hello world"]},
            )

    def test_ollama_embedding_legacy_api_fallback(self):
        provider = OllamaEmbeddingProvider(
            base_url="http://localhost:11434",
            model_name="nomic-embed-text",
            dimension=768,
        )
        fake_vector = [0.2] * 768

        def side_effect(path, payload):
            if path == "/api/embed":
                return 404, {"error": "not found"}
            if path == "/api/embeddings":
                return 200, {"embedding": fake_vector}
            return 500, {}

        with patch.object(provider, "_send_post", side_effect=side_effect):
            result = provider.embed_texts(["legacy text"])
            self.assertEqual(len(result), 1)
            self.assertEqual(result[0], fake_vector)

    def test_ollama_embedding_empty_input(self):
        provider = OllamaEmbeddingProvider()
        result = provider.embed_texts([])
        self.assertEqual(result, [])

    def test_ollama_embedding_error_handling(self):
        provider = OllamaEmbeddingProvider(model_name="missing-model")
        with patch.object(provider, "_send_post", return_value=(404, {"error": "model 'missing-model' not found"})):
            with self.assertRaises(ValueError) as ctx:
                provider.embed_texts(["test text"])
            self.assertIn("missing-model", str(ctx.exception))

    def test_ollama_embedding_dimension_mismatch_warning(self):
        provider = OllamaEmbeddingProvider(dimension=768)
        smaller_vector = [0.1] * 384
        with patch.object(provider, "_send_post", return_value=(200, {"embeddings": [smaller_vector]})):
            with patch("services.embeddings.ollama.logger.warning") as mock_warn:
                res = provider.embed_texts(["dim test"])
                self.assertEqual(len(res[0]), 384)
                mock_warn.assert_called_once()
                self.assertIn("dimension mismatch", mock_warn.call_args[0][0])

    def test_ollama_headers_with_and_without_api_key(self):
        prov_no_key = OllamaEmbeddingProvider(api_key="")
        self.assertEqual(prov_no_key._headers(), {"Content-Type": "application/json"})

        prov_with_key = OllamaEmbeddingProvider(api_key="secret-token-123")
        self.assertEqual(
            prov_with_key._headers(),
            {"Content-Type": "application/json", "Authorization": "Bearer secret-token-123"},
        )

    def test_ollama_answer_chat_api_success(self):
        provider = OllamaAnswerProvider(
            base_url="http://localhost:11434",
            model_name="llama3.2",
            temperature=0.2,
        )
        with patch.object(provider, "_send_post", return_value=(200, {"message": {"content": "Mitochondria produce ATP."}})) as mock_post:
            answer = provider.generate_answer(
                question="What does mitochondria do?",
                context="Mitochondria produce ATP via oxidative phosphorylation.",
            )
            self.assertEqual(answer, "Mitochondria produce ATP.")
            self.assertTrue(mock_post.called)
            called_path = mock_post.call_args[0][0]
            self.assertEqual(called_path, "/api/chat")

    def test_ollama_answer_legacy_generate_fallback(self):
        provider = OllamaAnswerProvider(
            base_url="http://localhost:11434",
            model_name="llama3.2",
        )

        def side_effect(path, payload):
            if path == "/api/chat":
                return 404, {"error": "not found"}
            if path == "/api/generate":
                return 200, {"response": "ATP is the energy currency."}
            return 500, {}

        with patch.object(provider, "_send_post", side_effect=side_effect):
            answer = provider.generate_answer(
                question="What is ATP?",
                context="ATP is the cellular energy currency.",
            )
            self.assertEqual(answer, "ATP is the energy currency.")

    def test_ollama_answer_empty_content_abstains(self):
        provider = OllamaAnswerProvider()
        with patch.object(provider, "_send_post", return_value=(200, {"message": {"content": ""}})):
            answer = provider.generate_answer(
                question="Something unknown?",
                context="Some context",
            )
            self.assertIn("do not contain sufficient information", answer.lower())

    def test_ollama_answer_error_handling(self):
        provider = OllamaAnswerProvider(model_name="nonexistent-model")
        with patch.object(provider, "_send_post", return_value=(500, {"error": "internal failure"})):
            with self.assertRaises(ValueError) as ctx:
                provider.generate_answer(question="q", context="c")
            self.assertIn("internal failure", str(ctx.exception))

    def test_openai_answer_provider_success(self):
        provider = OpenAIAnswerProvider(
            api_key="test-key",
            model_name="gpt-4o-mini",
        )
        fake_response = {
            "choices": [
                {"message": {"content": "Photosynthesis turns light into sugar."}}
            ]
        }
        with patch.object(provider, "_send_post", return_value=(200, fake_response)):
            answer = provider.generate_answer(
                question="What is photosynthesis?",
                context="Photosynthesis is the process...",
            )
            self.assertEqual(answer, "Photosynthesis turns light into sugar.")

    def test_openai_answer_provider_error(self):
        provider = OpenAIAnswerProvider(api_key="bad-key")
        with patch.object(provider, "_send_post", return_value=(401, {"error": "Invalid API key"})):
            with self.assertRaises(ValueError) as ctx:
                provider.generate_answer(question="q", context="c")
            self.assertIn("Invalid API key", str(ctx.exception))

    def test_get_embedding_provider_factory(self):
        # 1. Ollama provider
        with patch("services.embeddings._get_setting", side_effect=lambda k, d=None: "ollama" if k == "EMBEDDING_PROVIDER" else d):
            prov = get_embedding_provider()
            self.assertIsInstance(prov, OllamaEmbeddingProvider)

        # 2. Mock provider
        with patch("services.embeddings._get_setting", side_effect=lambda k, d=None: "mock" if k == "EMBEDDING_PROVIDER" else d):
            prov = get_embedding_provider()
            self.assertIsInstance(prov, DeterministicEmbeddingProvider)

    def test_get_answer_provider_factory(self):
        # 1. Ollama provider
        with patch("services.llm._get_setting", side_effect=lambda k, d=None: "ollama" if k == "LLM_PROVIDER" else d):
            prov = get_answer_provider()
            self.assertIsInstance(prov, OllamaAnswerProvider)

        # 2. OpenAI provider
        with patch("services.llm._get_setting", side_effect=lambda k, d=None: "openai" if k == "LLM_PROVIDER" else d):
            prov = get_answer_provider()
            self.assertIsInstance(prov, OpenAIAnswerProvider)

        # 3. Mock provider
        with patch("services.llm._get_setting", side_effect=lambda k, d=None: "mock" if k == "LLM_PROVIDER" else d):
            prov = get_answer_provider()
            self.assertIsInstance(prov, MockGemmaAnswerProvider)


if __name__ == "__main__":
    unittest.main()
