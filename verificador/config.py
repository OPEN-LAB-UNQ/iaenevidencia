from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv


@dataclass(frozen=True)
class Settings:
    anthropic_api_key: str
    openai_api_key: str
    gemini_api_key: str
    gemini_model: str
    deepseek_api_key: str
    deepseek_base_url: str
    deepseek_model: str
    google_cloud_project: str
    google_cloud_location: str
    google_genai_use_enterprise: bool
    google_application_credentials: str
    ollama_base_url: str
    ollama_api_key: str
    ollama_model: str
    flask_secret_key: str
    db_path: Path
    report_dir: Path
    audit_log: Path
    site_access_password: str = ""
    # Modelo base detras del tag de Ollama (p. ej. "llama3.2:3b (Q4_K_M)"),
    # resuelto con /api/show del endpoint; el tag solo no identifica el modelo.
    ollama_model_base: str = ""


REQUIRED_ENV = (
    "OPENAI_API_KEY",
    "FLASK_SECRET_KEY",
    "SITE_ACCESS_PASSWORD",
    "DATABASE_PATH",
)


class ConfigError(RuntimeError):
    pass


def _required(name: str) -> str:
    value = os.environ.get(name)
    if not value:
        raise ConfigError(f"Missing required environment variable: {name}")
    return value


def _truthy(name: str) -> bool:
    return os.getenv(name, "").strip().lower() in {"1", "true", "yes", "on"}


def load_settings(*, validate: bool = True) -> Settings:
    load_dotenv()
    if validate:
        missing = [name for name in REQUIRED_ENV if not os.environ.get(name)]
        if missing:
            raise ConfigError("Missing required environment variables: " + ", ".join(missing))

    return Settings(
        anthropic_api_key=os.getenv("ANTHROPIC_API_KEY", ""),
        openai_api_key=_required("OPENAI_API_KEY") if validate else os.getenv("OPENAI_API_KEY", ""),
        gemini_api_key=os.getenv("GEMINI_API_KEY", ""),
        gemini_model=os.getenv("GEMINI_MODEL", "gemini-3.5-flash"),
        deepseek_api_key=os.getenv("DEEPSEEK_API_KEY", ""),
        deepseek_base_url=os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com"),
        deepseek_model=os.getenv("DEEPSEEK_MODEL", "deepseek-chat"),
        google_cloud_project=os.getenv("GOOGLE_CLOUD_PROJECT", ""),
        google_cloud_location=os.getenv("GOOGLE_CLOUD_LOCATION", "global"),
        google_genai_use_enterprise=_truthy("GOOGLE_GENAI_USE_ENTERPRISE"),
        google_application_credentials=os.getenv("GOOGLE_APPLICATION_CREDENTIALS", ""),
        ollama_base_url=os.getenv("OLLAMA_BASE_URL", ""),
        ollama_api_key=os.getenv("OLLAMA_API_KEY", ""),
        ollama_model=os.getenv("OLLAMA_MODEL", "Llama/Ollama"),
        ollama_model_base=os.getenv("OLLAMA_MODEL_BASE", ""),
        flask_secret_key=_required("FLASK_SECRET_KEY") if validate else os.getenv("FLASK_SECRET_KEY", ""),
        site_access_password=_required("SITE_ACCESS_PASSWORD") if validate else os.getenv("SITE_ACCESS_PASSWORD", ""),
        db_path=Path(_required("DATABASE_PATH") if validate else os.getenv("DATABASE_PATH", "data/verificador.sqlite3")),
        report_dir=Path(os.getenv("VERIFICADOR_REPORT_DIR", "reports")),
        audit_log=Path(os.getenv("VERIFICADOR_LOG", "data/audit.jsonl")),
    )
