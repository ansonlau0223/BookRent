from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    database_url: str
    app_base_url: str = "http://127.0.0.1:8000"

    jwt_secret: str
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 60
    openrouter_api_key: str | None = None
    openrouter_model: str = "openrouter/free"
    model_config = SettingsConfigDict(
        env_file=".env",
        extra="ignore"
    )
    brevo_api_key: str | None = None
    brevo_sender_email: str | None = None
    brevo_sender_name: str = "BookRent"
    admin_email: str = "BookRent-notify@outlook.com"
    admin_password: str

    @field_validator("database_url", mode="before")
    @classmethod
    def use_psycopg_for_postgres_urls(cls, value):
        if isinstance(value, str):
            for prefix in ("postgresql://", "postgres://"):
                if value.startswith(prefix):
                    return "postgresql+psycopg://" + value[len(prefix):]
        return value


    @field_validator("openrouter_api_key", "brevo_api_key", "brevo_sender_email", mode="before")
    @classmethod
    def empty_optional_settings_are_none(cls, value):
        return None if isinstance(value, str) and not value.strip() else value


settings = Settings()
