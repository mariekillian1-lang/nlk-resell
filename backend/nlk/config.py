"""Configuration : uniquement des variables d'environnement, jamais de valeur sensible dans le code."""
from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Config(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql://postgres:postgres@127.0.0.1:54329/nlk"
    master_key: str = ""  # clé Fernet : python -m nlk.cli generate-key
    public_url: str = "http://localhost:8000"
    embedded_worker: bool = True  # False si le worker tourne dans son propre conteneur
    tick_token: str = ""  # jeton du réveil externe (pg_cron)
    static_dir: str = "../frontend/out"
    session_days: int = 14
    ebay_verification_token: str = ""
    setup_token: str = ""  # exigé pour créer le tout premier compte administrateur
    trust_proxy: bool = False  # True derrière Render/un reverse proxy

    @property
    def secure_cookies(self) -> bool:
        return self.public_url.startswith("https://")


@lru_cache
def config() -> Config:
    return Config()
