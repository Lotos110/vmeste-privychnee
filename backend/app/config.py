"""Настройки сервера. Значения читаются из переменных окружения и файла .env."""

import logging
import secrets
from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

log = logging.getLogger("vmeste")

BASE_DIR = Path(__file__).resolve().parent.parent  # папка backend/
# Эта строка лежит в открытом репозитории, поэтому ею нельзя подписывать токены: она только метка
# «ключ не задан». Вместо неё берётся случайный ключ (см. get_settings).
DEV_SECRET = "dev-secret-change-me"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    environment: str = "development"
    database_url: str = f"sqlite:///{BASE_DIR / 'vmeste.db'}"
    secret_key: str = DEV_SECRET
    access_token_minutes: int = 30
    refresh_token_days: int = 60

    media_dir: str = str(BASE_DIR / "media")
    max_avatar_mb: int = 5

    auto_create_tables: bool = True
    run_scheduler: bool = True
    reminder_interval_minutes: int = 15
    risk_hour: int = 20

    admin_username: str = "admin"
    admin_password: str = ""

    # Страницы /docs и /openapi.json: по умолчанию открыты везде, кроме production.
    enable_docs: bool | None = None

    @property
    def sqlalchemy_url(self) -> str:
        # Драйвер psycopg 3: «postgresql://» в SQLAlchemy по умолчанию означает psycopg2.
        url = self.database_url
        if url.startswith("postgres://"):
            url = "postgresql://" + url[len("postgres://") :]
        if url.startswith("postgresql://"):
            url = "postgresql+psycopg://" + url[len("postgresql://") :]
        return url

    @property
    def is_sqlite(self) -> bool:
        return self.sqlalchemy_url.startswith("sqlite")

    @property
    def docs_enabled(self) -> bool:
        if self.enable_docs is not None:
            return self.enable_docs
        return self.environment != "production"


def _persisted_dev_secret(path: Path) -> str:
    """Случайный ключ для разработки: создаётся один раз и хранится в файле (его нет в git), чтобы
    входы пользователей не слетали при каждом перезапуске сервера."""
    try:
        existing = path.read_text(encoding="utf-8").strip()
        if len(existing) >= 32:
            return existing
    except OSError:
        pass
    key = secrets.token_urlsafe(48)
    try:
        path.write_text(key, encoding="utf-8")
        path.chmod(0o600)
    except OSError:
        log.warning("Не удалось сохранить ключ подписи токенов в %s: после перезапуска все выйдут из аккаунтов", path)
    return key


@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    unset = not settings.secret_key or settings.secret_key == DEV_SECRET
    if settings.environment == "production":
        if unset or len(settings.secret_key) < 32:
            raise RuntimeError(
                "В production нужен SECRET_KEY длиной не менее 32 символов "
                '(python -c "import secrets; print(secrets.token_urlsafe(48))")'
            )
    elif unset:
        # Раньше здесь использовалась известная всем строка: на сервере, где забыли задать SECRET_KEY,
        # любой мог бы подделать токен. Теперь ключ у каждой установки свой.
        settings.secret_key = _persisted_dev_secret(BASE_DIR / ".dev-secret-key")
        log.warning(
            "SECRET_KEY не задан: используется случайный ключ из файла .dev-secret-key. "
            "На рабочем сервере задайте SECRET_KEY и ENVIRONMENT=production."
        )
    return settings
