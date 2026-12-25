import unittest
from unittest.mock import patch
from services.embeddings.huggingface import HuggingFaceEmbeddingProvider
from services.embeddings import get_embedding_provider
from services.llm.huggingface import HuggingFaceAnswerProvider
from services.llm import get_answer_provider


class TestHuggingFaceProviders(unittest.TestCase):
    def test_huggingface_embedding_success(self):
        provider = HuggingFaceEmbeddingProvider(
            api_key="hf_test-token",
            model_name="sentence-transformers/all-MiniLM-L6-v2",
            dimension=384,
        )
        fake_vector = [0.1] * 384
        with patch.object(provider, "_send_post", return_value=(200, {"data": [{"embedding": fake_vector, "index": 0}]})) as mock_post:
            result = provider.embed_texts(["hello world"])
            self.assertEqual(len(result), 1)
            self.assertEqual(len(result[0]), 384)
            mock_post.assert_called_once_with(
                "/embeddings",
                {"model": "sentence-transformers/all-MiniLM-L6-v2", "input": ["hello world"]},
            )

    def test_huggingface_embedding_sorts_by_index(self):
        provider = HuggingFaceEmbeddingProvider(api_key="hf_test-token", dimension=2)
        fake = (200, {"data": [
            {"embedding": [0.2, 0.2], "index": 1},
            {"embedding": [0.1, 0.1], "index": 0},
        ]})
        with patch.object(provider, "_send_post", return_value=fake):
            result = provider.embed_texts(["first", "second"])
            self.assertEqual(result, [[0.1, 0.1], [0.2, 0.2]])

    def test_huggingface_embedding_empty_input(self):
        provider = HuggingFaceEmbeddingProvider(api_key="hf_test-token")
        with patch.object(provider, "_send_post") as mock_post:
            self.assertEqual(provider.embed_texts([]), [])
            mock_post.assert_not_called()

    def test_huggingface_embedding_missing_token(self):
        provider = HuggingFaceEmbeddingProvider(api_key="")
        with self.assertRaises(ValueError) as ctx:
            provider.embed_texts(["test text"])
        self.assertIn("HF_TOKEN", str(ctx.exception))

    def test_huggingface_embedding_error_handling(self):
        provider = HuggingFaceEmbeddingProvider(api_key="hf_bad-token", model_name="missing-model")
        with patch.object(provider, "_send_post", return_value=(400, {"error": {"message": "model not supported"}})):
            with self.assertRaises(ValueError) as ctx:
                provider.embed_texts(["test text"])
        self.assertIn("model not supported", str(ctx.exception))

    def test_huggingface_embedding_dimension_mismatch_warning(self):
        provider = HuggingFaceEmbeddingProvider(api_key="hf_test-token", dimension=384)
        smaller_vector = [0.1] * 768
        with patch.object(provider, "_send_post", return_value=(200, {"data": [{"embedding": smaller_vector, "index": 0}]})):
            with patch("services.embeddings.huggingface.logger.warning") as mock_warn:
                res = provider.embed_texts(["dim test"])
                self.assertEqual(len(res[0]), 768)
                mock_warn.assert_called_once()
                self.assertIn("dimension mismatch", mock_warn.call_args[0][0])

    def test_huggingface_headers(self):
        provider = HuggingFaceEmbeddingProvider(api_key="hf_secret-token-123")
        self.assertEqual(
            provider._headers(),
            {"Content-Type": "application/json", "Authorization": "Bearer hf_secret-token-123"},
        )

    def test_huggingface_answer_chat_api_success(self):
        provider = HuggingFaceAnswerProvider(
            api_key="hf_test-token",
            model_name="meta-llama/Llama-3.1-8B-Instruct",
            temperature=0.2,
        )
        fake_response = {"choices": [{"message": {"content": "Mitochondria produce ATP."}}]}
        with patch.object(provider, "_send_post", return_value=(200, fake_response)) as mock_post:
            answer = provider.generate_answer(
                question="What does mitochondria do?",
                context="Mitochondria produce ATP via oxidative phosphorylation.",
            )
            self.assertEqual(answer, "Mitochondria produce ATP.")
            called_path = mock_post.call_args[0][0]
            self.assertEqual(called_path, "/chat/completions")

    def test_huggingface_answer_empty_content_abstains(self):
        provider = HuggingFaceAnswerProvider(api_key="hf_test-token")
        with patch.object(provider, "_send_post", return_value=(200, {"choices": [{"message": {"content": ""}}]})):
            answer = provider.generate_answer(question="Something unknown?", context="Some context")
            self.assertIn("do not contain sufficient information", answer.lower())

    def test_huggingface_answer_error_handling(self):
        provider = HuggingFaceAnswerProvider(api_key="hf_bad-token", model_name="missing-model")
        with patch.object(provider, "_send_post", return_value=(400, {"error": {"message": "model not supported"}})):
            with self.assertRaises(ValueError) as ctx:
                provider.generate_answer(question="q", context="c")
            self.assertIn("model not supported", str(ctx.exception))

    def test_huggingface_answer_missing_token(self):
        provider = HuggingFaceAnswerProvider(api_key="")
        with self.assertRaises(ValueError) as ctx:
            provider.generate_answer(question="q", context="c")
        self.assertIn("HF_TOKEN", str(ctx.exception))

    def test_get_huggingface_provider_factories(self):
        with patch("services.embeddings._get_setting", side_effect=lambda k, d=None: "huggingface" if k == "EMBEDDING_PROVIDER" else d):
            prov = get_embedding_provider()
            self.assertIsInstance(prov, HuggingFaceEmbeddingProvider)

        with patch("services.llm._get_setting", side_effect=lambda k, d=None: "huggingface" if k == "LLM_PROVIDER" else d):
            prov = get_answer_provider()
            self.assertIsInstance(prov, HuggingFaceAnswerProvider)


if __name__ == "__main__":
    unittest.main()
