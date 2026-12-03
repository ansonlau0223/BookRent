from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    jwt_secret: str
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 60
    openrouter_api_key: str | None = None
    openrouter_model: str = "openrouter/free"
    model_config = SettingsConfigDict(
        env_file=".env"
    )
    brevo_api_key: str | None = None
    brevo_sender_email: str | None = None
    brevo_sender_name: str = "BookRent"


settings = Settings()