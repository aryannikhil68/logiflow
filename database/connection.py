"""Database connectivity and schema management for LogiFlow (MySQL via SQLAlchemy)."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Optional, Tuple

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import SQLAlchemyError

from config.settings import DATABASE_DIR, MySQLConfig, get_app_mode, get_mysql_config

logger = logging.getLogger(__name__)


def get_engine(
    config: Optional[MySQLConfig] = None,
    include_database: bool = True,
    connect_timeout: int = 4,
) -> Optional[Engine]:
    cfg = config or get_mysql_config()
    if cfg is None:
        return None

    if include_database:
        url = cfg.sqlalchemy_url
    else:
        from urllib.parse import quote_plus

        url = (
            f"mysql+pymysql://{quote_plus(cfg.user)}:{quote_plus(cfg.password)}"
            f"@{cfg.host}:{cfg.port}/?charset=utf8mb4"
        )

    return create_engine(
        url,
        pool_pre_ping=True,
        pool_recycle=1800,
        connect_args={"connect_timeout": connect_timeout},
    )


def test_connection(config: Optional[MySQLConfig] = None) -> Tuple[bool, str]:
    cfg = config or get_mysql_config()
    if cfg is None:
        return False, "MySQL credentials are not configured."

    try:
        engine = get_engine(cfg, include_database=True)
        if engine is None:
            return False, "MySQL engine could not be created."
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        engine.dispose()
        return True, f"Connected to MySQL ({cfg.host}:{cfg.port}/{cfg.database})."
    except SQLAlchemyError as exc:
        return False, f"MySQL connection failed: {exc.__class__.__name__}: {exc}"
    except Exception as exc:
        return False, f"Unexpected database error: {exc}"


def init_schema(
    schema_path: Path = DATABASE_DIR / "schema.sql",
    config: Optional[MySQLConfig] = None,
) -> None:
    cfg = config or get_mysql_config()
    if cfg is None:
        raise RuntimeError("Cannot initialize schema: MySQL credentials are not configured.")

    sql_text = Path(schema_path).read_text(encoding="utf-8")
    cleaned_lines = [
        line for line in sql_text.splitlines() if not line.strip().startswith("--")
    ]
    statements = [
        stmt.strip() for stmt in "\n".join(cleaned_lines).split(";") if stmt.strip()
    ]

    root_engine = get_engine(cfg, include_database=False)
    if root_engine is None:
        raise RuntimeError("Unable to create MySQL engine.")

    try:
        with root_engine.begin() as conn:
            for stmt in statements:
                upper = stmt.upper()
                if upper.startswith("CREATE DATABASE"):
                    conn.execute(
                        text(
                            f"CREATE DATABASE IF NOT EXISTS `{cfg.database}` "
                            "CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci"
                        )
                    )
                elif upper.startswith("USE "):
                    conn.execute(text(f"USE `{cfg.database}`"))
                else:
                    conn.execute(text(stmt))
        logger.info("MySQL schema initialized successfully on database '%s'.", cfg.database)
    finally:
        root_engine.dispose()


def resolve_runtime_mode() -> Tuple[str, str]:
    requested = get_app_mode()
    if requested == "demo":
        return "demo", "Demo Mode explicitly enabled via configuration."

    connected, msg = test_connection()
    if connected:
        return "local", msg

    if requested == "local":
        return "demo", f"Local Mode requested but MySQL unavailable ({msg}); falling back to Demo Mode."

    return "demo", f"MySQL not configured or unreachable ({msg}). Running in Demo Mode."
