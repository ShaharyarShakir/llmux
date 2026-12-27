from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Read from LLMUX_* environment variables."""

    model_config = SettingsConfigDict(env_prefix="LLMUX_", hide_input_in_errors=True)

    # No default on purpose: the server must not start without one.
    admin_token: SecretStr = Field(min_length=16)
    database_url: str = "sqlite:///llmux.db"

    ollama_url: str = "http://localhost:11434"
    # The real models behind llmux-chat and llmux-embed.
    chat_model: str = "qwen3:1.7b"
    embed_model: str = "qwen3-embedding:0.6b"
