from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=ROOT_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    grok_api_key: str = ""
    grok_base_url: str = "https://api.x.ai/v1"
    grok_model: str = "grok-4.3"

    zerobounce_api_key: str = ""

    resend_api_key: str = ""
    resend_from: str = "PricingFocus <reports@yourverifieddomain.com>"

    database_url: str = "postgresql://user:pass@localhost:5432/pricingfocus"

    calendly_url: str = "https://calendly.com/whatineedisher/30min"
    alert_webhook: str = ""
    risk_alert_threshold: int = 7

    prompts_dir: Path = ROOT_DIR / "app" / "prompts"
    report_template_path: Path = ROOT_DIR / "app" / "report" / "report_template.html"


settings = Settings()
