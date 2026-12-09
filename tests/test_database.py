"""Tests for database configuration, SQL assets, and dashboard data loading."""

import numpy as np
import pandas as pd

from config.settings import DATABASE_DIR
from dashboard.data_loader import apply_shipment_filters, load_dashboard_data
from database.connection import resolve_runtime_mode, test_connection as check_mysql_connection
from etl.load import _df_to_records


def test_sql_scripts_exist_and_have_required_objects():
    schema_sql = (DATABASE_DIR / "schema.sql").read_text(encoding="utf-8")
    queries_sql = (DATABASE_DIR / "queries.sql").read_text(encoding="utf-8")

    for table in [
        "hubs",
        "customers",
        "shipments",
        "tracking_events",
        "dim_date",
        "dim_hub",
        "fact_shipment_performance",
        "etl_pipeline_runs",
    ]:
        assert table in schema_sql

    for idx in range(1, 11):
        assert f"-- {idx}." in queries_sql


def test_demo_mode_fallback_without_mysql(monkeypatch):
    monkeypatch.setenv("LOGIFLOW_MODE", "auto")
    monkeypatch.delenv("MYSQL_HOST", raising=False)
    monkeypatch.delenv("MYSQL_USER", raising=False)
    monkeypatch.delenv("MYSQL_PASSWORD", raising=False)

    connected, msg = check_mysql_connection()
    assert connected is False
    assert "not configured" in msg.lower() or "failed" in msg.lower()

    mode, _ = resolve_runtime_mode()
    assert mode == "demo"


def test_dashboard_data_loading_and_filters(monkeypatch):
    monkeypatch.setenv("LOGIFLOW_MODE", "demo")
    dataset = load_dashboard_data()

    assert dataset.mode == "demo"
    assert len(dataset.shipments) >= 10000
    assert len(dataset.hubs) == 20
    assert len(dataset.tracking_events) > 10000
    assert dataset.data_quality_report.get("total_input_records", 0) > 0

    min_d = dataset.shipments["booking_date"].min().date()
    max_d = dataset.shipments["booking_date"].max().date()
    filtered = apply_shipment_filters(
        dataset.shipments,
        date_range=(min_d, max_d),
        selected_cities=["Mumbai"],
        selected_statuses=["Delivered"],
        selected_hubs=[],
    )
    assert not filtered.empty
    assert (filtered["shipment_status"] == "Delivered").all()
    assert ((filtered["origin_city"] == "Mumbai") | (filtered["destination_city"] == "Mumbai")).all()


def test_df_to_records_sanitizes_nulls():
    df = pd.DataFrame(
        [
            {"id": "1", "dt": pd.Timestamp("2026-10-01 10:00:00"), "val": np.nan},
            {"id": "2", "dt": pd.NaT, "val": 12.5},
        ]
    )
    records = _df_to_records(df)
    assert records[0]["val"] is None
    assert records[1]["dt"] is None
    assert records[1]["val"] == 12.5
