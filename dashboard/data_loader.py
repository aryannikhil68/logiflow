"""Data access layer for LogiFlow Streamlit dashboard."""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

import pandas as pd
import streamlit as st
from sqlalchemy import text

from config.settings import LOGS_DIR, PROCESSED_DATA_DIR, RAW_DATA_DIR
from database.connection import get_engine, resolve_runtime_mode
from etl.transform import compute_hub_processing_stats

logger = logging.getLogger(__name__)


@dataclass
class DashboardDataset:
    mode: str
    mode_reason: str
    shipments: pd.DataFrame
    hubs: pd.DataFrame
    tracking_events: pd.DataFrame
    hub_processing_stats: pd.DataFrame
    data_quality_report: Dict
    etl_runs: List[Dict]


def _ensure_demo_data_ready() -> None:
    required = [
        PROCESSED_DATA_DIR / "shipments_clean.csv",
        PROCESSED_DATA_DIR / "hubs_clean.csv",
        PROCESSED_DATA_DIR / "tracking_events_clean.csv",
    ]
    if not all(p.exists() for p in required):
        from etl.run_pipeline import run_etl_pipeline

        logger.info("Processed datasets missing; running local ETL pipeline for Demo Mode.")
        run_etl_pipeline(
            raw_dir=RAW_DATA_DIR,
            processed_dir=PROCESSED_DATA_DIR,
            generate_if_missing=True,
            skip_mysql=True,
        )


def _load_json_safe(path, default):
    if path.exists():
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            return default
    return default


def _load_from_mysql() -> Optional[DashboardDataset]:
    engine = get_engine()
    if engine is None:
        return None
    try:
        with engine.connect() as conn:
            cnt = conn.execute(text("SELECT COUNT(*) FROM shipments")).scalar()
            if not cnt:
                return None

            shipments = pd.read_sql("SELECT * FROM shipments", conn)
            hubs = pd.read_sql("SELECT hub_id, hub_name, city, state, capacity FROM hubs", conn)
            events = pd.read_sql(
                "SELECT event_id, shipment_id, event_timestamp, current_location, hub_name, event_status, remarks "
                "FROM tracking_events",
                conn,
            )
            etl_runs_df = pd.read_sql(
                "SELECT * FROM etl_pipeline_runs ORDER BY started_at DESC LIMIT 50", conn
            )

        for col in ["booking_date", "expected_delivery_date", "actual_delivery_date"]:
            shipments[col] = pd.to_datetime(shipments[col], errors="coerce")
        shipments["is_delivered"] = (shipments["shipment_status"] == "Delivered").astype(int)
        events["event_timestamp"] = pd.to_datetime(events["event_timestamp"], errors="coerce")

        hub_stats = compute_hub_processing_stats(events)
        dq_report = _load_json_safe(PROCESSED_DATA_DIR / "data_quality_report.json", {})

        etl_runs = []
        if not etl_runs_df.empty:
            etl_runs_df["started_at"] = etl_runs_df["started_at"].astype(str)
            etl_runs_df["finished_at"] = etl_runs_df["finished_at"].astype(str)
            etl_runs = etl_runs_df.to_dict(orient="records")
            for r in etl_runs:
                r["records_extracted"] = int(r.get("shipments_extracted", 0)) + int(r.get("events_extracted", 0))
                r["records_transformed"] = int(r.get("shipments_valid", 0)) + int(r.get("events_valid", 0))
                r["records_loaded"] = int(r.get("shipments_loaded", 0)) + int(r.get("events_loaded", 0))
        else:
            etl_runs = _load_json_safe(PROCESSED_DATA_DIR / "etl_runs_history.json", [])

        return DashboardDataset(
            mode="local",
            mode_reason="Connected to MySQL operational & analytics warehouse.",
            shipments=shipments,
            hubs=hubs,
            tracking_events=events,
            hub_processing_stats=hub_stats,
            data_quality_report=dq_report,
            etl_runs=etl_runs,
        )
    except Exception as exc:
        logger.warning("Failed to load from MySQL, falling back to Demo Mode: %s", exc)
        return None
    finally:
        engine.dispose()


def _load_from_demo_files(reason: str) -> DashboardDataset:
    _ensure_demo_data_ready()

    shipments = pd.read_csv(
        PROCESSED_DATA_DIR / "shipments_clean.csv",
        dtype={"shipment_id": str, "awb_number": str, "customer_id": str},
    )
    for col in ["booking_date", "expected_delivery_date", "actual_delivery_date"]:
        shipments[col] = pd.to_datetime(shipments[col], errors="coerce")

    hubs = pd.read_csv(PROCESSED_DATA_DIR / "hubs_clean.csv")
    events = pd.read_csv(
        PROCESSED_DATA_DIR / "tracking_events_clean.csv",
        dtype={"event_id": str, "shipment_id": str},
    )
    events["event_timestamp"] = pd.to_datetime(events["event_timestamp"], errors="coerce")

    hub_stats_path = PROCESSED_DATA_DIR / "hub_processing_stats.csv"
    if hub_stats_path.exists():
        hub_stats = pd.read_csv(hub_stats_path)
    else:
        hub_stats = compute_hub_processing_stats(events)

    dq_report = _load_json_safe(PROCESSED_DATA_DIR / "data_quality_report.json", {})
    etl_runs = _load_json_safe(PROCESSED_DATA_DIR / "etl_runs_history.json", [])

    return DashboardDataset(
        mode="demo",
        mode_reason=reason,
        shipments=shipments,
        hubs=hubs,
        tracking_events=events,
        hub_processing_stats=hub_stats,
        data_quality_report=dq_report,
        etl_runs=etl_runs,
    )


@st.cache_data(ttl=300, show_spinner=False)
def load_dashboard_data() -> DashboardDataset:
    mode, reason = resolve_runtime_mode()
    if mode == "local":
        mysql_data = _load_from_mysql()
        if mysql_data is not None:
            return mysql_data
        reason = "MySQL connected, but tables are not populated yet. Showing Demo Mode synthetic datasets."

    return _load_from_demo_files(reason)


def apply_shipment_filters(
    shipments_df: pd.DataFrame,
    date_range: Tuple,
    selected_cities: List[str],
    selected_statuses: List[str],
    selected_hubs: List[str],
) -> pd.DataFrame:
    df = shipments_df.copy()

    if date_range and len(date_range) == 2:
        start_d, end_d = pd.Timestamp(date_range[0]), pd.Timestamp(date_range[1]) + pd.Timedelta(days=1) - pd.Timedelta(seconds=1)
        df = df[(df["booking_date"] >= start_d) & (df["booking_date"] <= end_d)]

    if selected_cities:
        df = df[
            df["origin_city"].isin(selected_cities)
            | df["destination_city"].isin(selected_cities)
        ]

    if selected_statuses:
        df = df[df["shipment_status"].isin(selected_statuses)]

    if selected_hubs:
        df = df[
            df["origin_hub"].isin(selected_hubs)
            | df["destination_hub"].isin(selected_hubs)
        ]

    return df


def read_etl_log_tail(max_lines: int = 80) -> str:
    log_path = LOGS_DIR / "etl_pipeline.log"
    if not log_path.exists():
        return "No local ETL execution log file found yet. Run `python -m etl.run_pipeline` to generate logs."
    lines = log_path.read_text(encoding="utf-8", errors="replace").splitlines()
    return "\n".join(lines[-max_lines:])
