from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Read from LLMUX_* environment variables."""

    model_config = SettingsConfigDict(env_prefix="LLMUX_", hide_input_in_errors=True)

    # No default on purpose: the server must not start without one.
    admin_token: SecretStr = Field(min_length=16)
    # Colab sessions register with this. Unset turns registration off.
    registration_token: SecretStr | None = Field(default=None, min_length=16)
    database_url: str = "sqlite:///llmux.db"

    # Requests per minute for each API key. 0 turns the limit off.
    rate_limit_per_minute: int = Field(default=60, ge=0)

    ollama_url: str = "http://localhost:11434"
    # The real models behind llmux-chat and llmux-embed.
    chat_model: str = "qwen3:1.7b"
    embed_model: str = "qwen3-embedding:0.6b"
