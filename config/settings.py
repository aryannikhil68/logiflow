"""Application configuration and environment management for LogiFlow."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
RAW_DATA_DIR = DATA_DIR / "raw"
PROCESSED_DATA_DIR = DATA_DIR / "processed"
DATABASE_DIR = BASE_DIR / "database"
LOGS_DIR = BASE_DIR / "logs"

load_dotenv(BASE_DIR / ".env")


@dataclass(frozen=True)
class MySQLConfig:
    """MySQL connection configuration sourced from environment or Streamlit secrets."""

    host: str
    port: int
    database: str
    user: str
    password: str

    @property
    def is_configured(self) -> bool:
        return bool(self.host and self.database and self.user and self.password)

    @property
    def sqlalchemy_url(self) -> str:
        from urllib.parse import quote_plus

        encoded_user = quote_plus(self.user)
        encoded_pass = quote_plus(self.password)
        return (
            f"mysql+pymysql://{encoded_user}:{encoded_pass}"
            f"@{self.host}:{self.port}/{self.database}?charset=utf8mb4"
        )


def _read_streamlit_secrets() -> dict:
    try:
        import streamlit as st

        if hasattr(st, "secrets"):
            return dict(st.secrets)
    except Exception:
        pass
    return {}


def get_mysql_config() -> Optional[MySQLConfig]:
    secrets = _read_streamlit_secrets()
    mysql_sec = secrets.get("mysql", {}) if isinstance(secrets.get("mysql", {}), dict) else {}

    host = os.getenv("MYSQL_HOST") or mysql_sec.get("host", "")
    port_raw = os.getenv("MYSQL_PORT") or mysql_sec.get("port", 3306)
    database = os.getenv("MYSQL_DATABASE") or mysql_sec.get("database", "")
    user = os.getenv("MYSQL_USER") or mysql_sec.get("user", "")
    password = os.getenv("MYSQL_PASSWORD") or mysql_sec.get("password", "")

    try:
        port = int(port_raw)
    except (TypeError, ValueError):
        port = 3306

    cfg = MySQLConfig(
        host=str(host).strip(),
        port=port,
        database=str(database).strip(),
        user=str(user).strip(),
        password=str(password),
    )
    return cfg if cfg.is_configured else None


def get_app_mode() -> str:
    secrets = _read_streamlit_secrets()
    mode = os.getenv("LOGIFLOW_MODE") or secrets.get("LOGIFLOW_MODE", "auto")
    mode = str(mode).strip().lower()
    if mode not in {"auto", "local", "demo"}:
        return "auto"
    return mode


CANONICAL_STATUSES = [
    "Booked",
    "Picked Up",
    "In Transit",
    "At Hub",
    "Out for Delivery",
    "Delivered",
    "Delivery Failed",
    "RTO Initiated",
    "Returned to Origin",
]

SHIPMENT_TYPES = ["Express", "Standard", "Surface", "Same-Day"]

SLA_HOURS_BY_TYPE = {
    "Same-Day": 18,
    "Express": 48,
    "Standard": 96,
    "Surface": 144,
}
