from typing import Literal
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")
    app_mode: Literal["demo","hybrid","live"] = "demo"
    openai_api_key: str = ""
    openai_model: str = ""
    ts_api_base_url: str = ""
    ts_api_service_key: str = ""
    ts_mcp_url: str = ""
    ts_mcp_transport: str = ""
    ts_mcp_api_key: str = ""
    synthetic_data_path: str = "./data/synthetic/"
    frontend_url: str = "http://localhost:5173"
    api_timeout_seconds: float = 30


settings = Settings()