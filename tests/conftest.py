import pytest
from services.vector_store.qdrant import reset_in_memory_qdrant


@pytest.fixture(autouse=True)
def configure_test_settings(settings):
    """Automatically configure isolated in-memory vector store and eager tasks for tests."""
    # Backend auth/isolation tests run with personal auto-login off;
    # personal-mode view tests opt in explicitly via the settings fixture.
    settings.PERSONAL_MODE = False
    settings.QDRANT_URL = ":memory:"
    settings.CELERY_TASK_ALWAYS_EAGER = True
    settings.GEMMA_API_KEY = ""
    settings.EMBEDDING_PROVIDER = "mock"
    settings.LLM_PROVIDER = "mock"
    reset_in_memory_qdrant()
    yield
    reset_in_memory_qdrant()
