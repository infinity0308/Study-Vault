"""Django settings for StudyVault project."""
from pathlib import Path
import environ

BASE_DIR = Path(__file__).resolve().parent.parent

env = environ.Env(
    DEBUG=(bool, False),
    SECRET_KEY=(str, "insecure-dev-secret-key-change-in-production"),
    ALLOWED_HOSTS=(list, ["localhost", "127.0.0.1", "0.0.0.0"]),
)

environ.Env.read_env(BASE_DIR / ".env")

SECRET_KEY = env("SECRET_KEY")
DEBUG = env("DEBUG")
ALLOWED_HOSTS = env("ALLOWED_HOSTS")

# CSRF & Proxy Configuration
CSRF_TRUSTED_ORIGINS = env.list(
    "CSRF_TRUSTED_ORIGINS",
    default=["http://localhost", "http://127.0.0.1", "http://0.0.0.0", "http://127.0.0.1:8088"],
)
# Automatically ensure every host in ALLOWED_HOSTS is permitted for CSRF
for host in ALLOWED_HOSTS:
    if host not in ("*", "0.0.0.0"):
        http_host = f"http://{host}"
        https_host = f"https://{host}"
        if http_host not in CSRF_TRUSTED_ORIGINS:
            CSRF_TRUSTED_ORIGINS.append(http_host)
        if https_host not in CSRF_TRUSTED_ORIGINS:
            CSRF_TRUSTED_ORIGINS.append(https_host)

SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")

# Personal mode: single-user local app. When enabled, requests are signed in
# automatically as one local account (PERSONAL_USERNAME); there is no login
# page and no user switching in the UI. The auth model and owner-scoped
# queries stay in place underneath.
PERSONAL_MODE = env.bool("PERSONAL_MODE", default=False)
PERSONAL_USERNAME = env("PERSONAL_USERNAME", default="personal")

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    # Third party
    "rest_framework",
    "corsheaders",
    # StudyVault apps
    "apps.core.apps.CoreConfig",
    "apps.accounts.apps.AccountsConfig",
    "apps.library.apps.LibraryConfig",
    "apps.ingestion.apps.IngestionConfig",
    "apps.assistant.apps.AssistantConfig",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "corsheaders.middleware.CorsMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "apps.core.middleware.PersonalUserMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.debug",
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "apps.core.context_processors.shell_context",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"

# Database configuration
DATABASES = {
    "default": env.db("DATABASE_URL", default=f"sqlite:///{BASE_DIR / 'db.sqlite3'}")
}
if DATABASES["default"]["ENGINE"] == "django.db.backends.sqlite3":
    _db_p = Path(DATABASES["default"]["NAME"])
    if not _db_p.is_absolute():
        DATABASES["default"]["NAME"] = str(BASE_DIR / _db_p)
DATABASES["default"].setdefault("CONN_MAX_AGE", 60)
DATABASES["default"].setdefault("CONN_HEALTH_CHECKS", True)

# Cache (per-process locmem; enough for single-instance personal deployments)
CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
        "LOCATION": "studyvault",
    }
}

# Optional SQL query logging for profiling (enable locally with DB_QUERY_LOG=1)
if env.bool("DB_QUERY_LOG", default=False):
    LOGGING = {
        "version": 1,
        "disable_existing_loggers": False,
        "handlers": {"console": {"class": "logging.StreamHandler"}},
        "loggers": {
            "django.db.backends": {
                "handlers": ["console"],
                "level": "DEBUG",
                "propagate": False,
            }
        },
    }

# Custom User Model
AUTH_USER_MODEL = "accounts.User"

# Password validation
AUTH_PASSWORD_VALIDATORS = [
    {
        "NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.CommonPasswordValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.NumericPasswordValidator",
    },
]

LANGUAGE_CODE = "en-us"
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True

# Static files (CSS, JavaScript, Images)
STATIC_URL = "/static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
STATICFILES_DIRS = [BASE_DIR / "static"]
STATICFILES_STORAGE = "whitenoise.storage.CompressedManifestStaticFilesStorage"

# Media files
MEDIA_URL = "/media/"
MEDIA_ROOT = BASE_DIR / "media"

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# Django REST Framework
REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "rest_framework.authentication.SessionAuthentication",
    ],
    "DEFAULT_PERMISSION_CLASSES": [
        "rest_framework.permissions.IsAuthenticated",
    ],
    "DEFAULT_THROTTLE_CLASSES": [
        "rest_framework.throttling.AnonRateThrottle",
        "rest_framework.throttling.UserRateThrottle",
    ],
    "DEFAULT_THROTTLE_RATES": {
        "anon": "100/day",
        "user": "1000/day",
    },
}

# Celery / Redis
CELERY_BROKER_URL = env("CELERY_BROKER_URL", default="redis://localhost:6379/0")
CELERY_RESULT_BACKEND = env("CELERY_RESULT_BACKEND", default="redis://localhost:6379/0")
CELERY_ACCEPT_CONTENT = ["json"]
CELERY_TASK_SERIALIZER = "json"
CELERY_RESULT_SERIALIZER = "json"
CELERY_TIMEZONE = "UTC"
CELERY_TASK_ALWAYS_EAGER = env.bool("CELERY_TASK_ALWAYS_EAGER", default=True)
CELERY_RESULT_EXPIRES = 3600
CELERY_TASK_EAGER_PROPAGATES = True

# Cloudflare R2 Storage (S3-compatible)
R2_ACCOUNT_ID = env("R2_ACCOUNT_ID", default="")
R2_ACCESS_KEY_ID = env("R2_ACCESS_KEY_ID", default="")
R2_SECRET_ACCESS_KEY = env("R2_SECRET_ACCESS_KEY", default="")
R2_BUCKET_NAME = env("R2_BUCKET_NAME", default="studyvault-docs")
R2_ENDPOINT_URL = env("R2_ENDPOINT_URL", default="")

# Qdrant Vector Database
QDRANT_URL = env("QDRANT_URL", default="http://localhost:6333")
QDRANT_API_KEY = env("QDRANT_API_KEY", default="")
QDRANT_COLLECTION_NAME = env("QDRANT_COLLECTION_NAME", default="study_chunks_v1")

# LLM & Embedding Settings
LLM_PROVIDER = env("LLM_PROVIDER", default="google_gemma")
GEMMA_API_KEY = env("GEMMA_API_KEY", default="")
GEMMA_MODEL = env("GEMMA_MODEL", default="gemma-2-9b-it")
EMBEDDING_PROVIDER = env("EMBEDDING_PROVIDER", default="google_genai")
EMBEDDING_MODEL = env("EMBEDDING_MODEL", default="text-embedding-004")
EMBEDDING_DIMENSION = env.int("EMBEDDING_DIMENSION", default=768)
# Token budget per embedding API batch during ingestion (rough chars/4 estimate).
# Keep under the provider's per-minute token quota (e.g. Google free tier: 30k/min).
EMBED_BATCH_TOKEN_BUDGET = env.int("EMBED_BATCH_TOKEN_BUDGET", default=20000)
# Ask-path context budget: cap total retrieved context chars sent to the LLM
# and chunks per (document, page) to avoid redundant overlapping evidence.
RAG_MAX_CONTEXT_CHARS = env.int("RAG_MAX_CONTEXT_CHARS", default=15000)
RAG_MAX_CHUNKS_PER_PAGE = env.int("RAG_MAX_CHUNKS_PER_PAGE", default=2)

# Ollama Global & Fallback Settings
OLLAMA_BASE_URL = env("OLLAMA_BASE_URL", default="http://localhost:11434")
OLLAMA_TIMEOUT = env.float("OLLAMA_TIMEOUT", default=120.0)
OLLAMA_API_KEY = env("OLLAMA_API_KEY", default="")

# Ollama Local Embedding Settings
OLLAMA_EMBEDDING_BASE_URL = env("OLLAMA_EMBEDDING_BASE_URL", default=OLLAMA_BASE_URL)
OLLAMA_EMBEDDING_MODEL = env("OLLAMA_EMBEDDING_MODEL", default=env("EMBEDDING_MODEL", default="nomic-embed-text"))
OLLAMA_EMBEDDING_API_KEY = env("OLLAMA_EMBEDDING_API_KEY", default=OLLAMA_API_KEY)

# Ollama Online / Remote Text Gen (Answering) Settings
OLLAMA_LLM_BASE_URL = env("OLLAMA_LLM_BASE_URL", default=OLLAMA_BASE_URL)
OLLAMA_LLM_MODEL = env("OLLAMA_LLM_MODEL", default=env("GEMMA_MODEL", default="llama3.2"))
OLLAMA_LLM_API_KEY = env("OLLAMA_LLM_API_KEY", default=OLLAMA_API_KEY)
OLLAMA_TEMPERATURE = env.float("OLLAMA_TEMPERATURE", default=0.2)

# OpenAI / OpenAI-Compatible Online LLM Settings
OPENAI_API_KEY = env("OPENAI_API_KEY", default="")
OPENAI_BASE_URL = env("OPENAI_BASE_URL", default="https://api.openai.com/v1")
OPENAI_MODEL = env("OPENAI_MODEL", default="gpt-4o-mini")
OPENAI_TEMPERATURE = env.float("OPENAI_TEMPERATURE", default=0.2)
OPENAI_TIMEOUT = env.float("OPENAI_TIMEOUT", default=60.0)

# Hugging Face (Inference Providers router, OpenAI-compatible endpoints)
HF_TOKEN = env("HF_TOKEN", default="")
HUGGINGFACE_API_KEY = env("HUGGINGFACE_API_KEY", default=HF_TOKEN)
HUGGINGFACE_BASE_URL = env(
    "HUGGINGFACE_BASE_URL",
    default=env("HF_BASE_URL", default="https://router.huggingface.co/v1"),
)
HF_BASE_URL = HUGGINGFACE_BASE_URL
HF_LLM_MODEL = env("HF_LLM_MODEL", default=env("HUGGINGFACE_MODEL", default="meta-llama/Llama-3.1-8B-Instruct"))
HUGGINGFACE_MODEL = HF_LLM_MODEL
HF_EMBEDDING_MODEL = env(
    "HF_EMBEDDING_MODEL",
    default=env("HUGGINGFACE_EMBEDDING_MODEL", default="sentence-transformers/all-MiniLM-L6-v2"),
)
HUGGINGFACE_EMBEDDING_MODEL = HF_EMBEDDING_MODEL
HF_TEMPERATURE = env.float("HF_TEMPERATURE", default=0.2)
HF_TIMEOUT = env.float("HF_TIMEOUT", default=120.0)

# Auth URLs (personal mode has no login page; the chat is the home surface)
LOGIN_URL = "assistant:ask"
LOGIN_REDIRECT_URL = "assistant:ask"
LOGOUT_REDIRECT_URL = "assistant:ask"

# Document upload limits
MAX_UPLOAD_SIZE_BYTES = 25 * 1024 * 1024  # 25 MB
ALLOWED_MIME_TYPES = ["application/pdf"]
