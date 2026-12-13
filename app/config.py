from typing import Literal
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")
    app_mode: Literal["demo","hybrid","live"] = "demo"
    openai_api_key: str = ""
    openai_model: str = ""
    ts_api_base_url: str = "https://apis.data.go.kr/B553881"
    ts_stats_api_url: str = ""
    ts_synth_api_url: str = ""
    ts_auth_api_url: str = ""
    ts_stats_api_key: str = ""
    ts_synth_api_key: str = ""
    ts_auth_api_key: str = ""
    ts_month: str = Field("202610",pattern=r"^20[0-9]{2}(0[1-9]|1[0-2])$")
    live_openai: bool = False
    ts_api_service_key: str = ""
    ts_mcp_url: str = ""
    ts_mcp_transport: str = ""
    ts_mcp_api_key: str = ""
    synthetic_data_path: str = "./data/synthetic/"
    frontend_url: str = "http://localhost:5173"
    api_timeout_seconds: float = 30


settings = Settings()
