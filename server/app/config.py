from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env")

    database_url: str

    # Websites allowed to call this API from a browser (see CORS in main.py).
    cors_origins: list[str] = [
        "http://localhost:5173",
        "https://schedule-app-sandy-gamma.vercel.app",
    ]

    @property
    def sqlalchemy_url(self) -> str:
        return self.database_url.replace("postgresql://", "postgresql+psycopg://", 1)


settings = Settings()