from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    database_url: str
    secret_key: str
    algorithm: str = "HS256"
    access_token_expire_minutes: int = 43200  # 30 days

    # Email (optional: leave blank in development and the reset link prints in the terminal)
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    mail_from: str = ""
    brevo_api_key: str = ""
    frontend_url: str = "http://localhost:5173"  # the deployed website; used in email links and CORS
    cors_origins: str = ""  # extra allowed website addresses, separated by commas (optional)
    reset_token_expire_minutes: int = 30
    support_email: str = ""

    # How far (in km) a donor can be from a hospital or camp and still be matched
    match_radius_km: float = Field(default=5, gt=0, le=50)

    # Hospital-to-hospital stock enquiries: how far to look for other hospitals
    stock_radius_km: float = Field(default=25, gt=0, le=200)

    # Automatic escalation of unfilled requests (see escalation.py)
    escalation_enabled: bool = True
    escalation_check_seconds: int = Field(default=60, ge=5)
    escalation_time_scale: float = Field(default=1.0, gt=0)  # 0.1 = ten times faster (demos)
    escalation_max_radius_km: float = Field(default=25, gt=0, le=200)

    model_config = SettingsConfigDict(env_file=".env")


settings = Settings()