from secrets import token_urlsafe

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    APP_NAME: str = "AgentShield"
    APP_ENV: str = "development"
    SECRET_KEY: str = Field(default_factory=lambda: token_urlsafe(48))
    LEGACY_DEMO_ENABLED: bool = True
    GOVERNANCE_SWEEP_SECONDS: int = Field(default=0, ge=0, le=300)
    GOVERNANCE_STUDY_ENABLED: bool = False
    GOVERNANCE_REQUESTS_PER_MINUTE: int = Field(default=2400, ge=0, le=50000)
    GOVERNANCE_SANDBOX_URL: str = ""
    GOVERNANCE_SANDBOX_KEY_FILE: str = ""
    GOVERNANCE_SANDBOX_TIMEOUT_SECONDS: float = Field(default=2.0, gt=0, le=10)
    GOVERNANCE_AVYENTRA_URL: str = ""
    GOVERNANCE_AVYENTRA_KEY_FILE: str = ""
    GOVERNANCE_AVYENTRA_TENANT_SLUG: str = ""
    GOVERNANCE_AVYENTRA_WORKSPACE: str = ""
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60
    DATABASE_URL: str = "sqlite:///./agentshield.db"
    REDIS_URL: str = "redis://localhost:6379/0"
    CORS_ORIGINS: str = "http://localhost:3000,http://127.0.0.1:3000"
    SCAN_TIMEOUT_SECONDS: int = 15
    MAX_REDIRECTS: int = 3
    MAX_RESPONSE_BYTES: int = 200000
    VERIFICATION_TOKEN_TTL_MINUTES: int = 60
    VERIFICATION_MAX_ATTEMPTS: int = 5
    VERIFICATION_LOCKOUT_MINUTES: int = 15
    MAX_CONCURRENT_SCANS: int = 2
    MAX_SCAN_PAGES: int = 12
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", hide_input_in_errors=True)

    @model_validator(mode="after")
    def evidence_connector_settings(self):
        configured = (
            self.GOVERNANCE_AVYENTRA_URL, self.GOVERNANCE_AVYENTRA_KEY_FILE,
            self.GOVERNANCE_AVYENTRA_TENANT_SLUG, self.GOVERNANCE_AVYENTRA_WORKSPACE,
        )
        if any(configured) and not all(value.strip() for value in configured):
            raise ValueError("Set all four GOVERNANCE_AVYENTRA settings to enable the evidence connector.")
        return self


settings = Settings()
