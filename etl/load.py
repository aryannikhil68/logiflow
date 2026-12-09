"""Load module for LogiFlow ETL pipeline."""

from __future__ import annotations

import json
import logging
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional

import numpy as np
import pandas as pd
from sqlalchemy import text
from sqlalchemy.dialects.mysql import insert as mysql_insert
from sqlalchemy.engine import Engine
from sqlalchemy.exc import SQLAlchemyError

from config.settings import PROCESSED_DATA_DIR
from database.connection import get_engine, init_schema
from etl.transform import TransformedData
from etl.validate import DataQualityReport

logger = logging.getLogger(__name__)


def _df_to_records(df: pd.DataFrame) -> List[Dict]:
    clean_df = df.copy()
    for col in clean_df.select_dtypes(include=["datetime64[ns]", "datetimetz"]).columns:
        clean_df[col] = clean_df[col].dt.to_pydatetime()
    clean_df = clean_df.replace({np.nan: None, pd.NaT: None})
    records = clean_df.to_dict(orient="records")
    for rec in records:
        for k, v in rec.items():
            if pd.isna(v):
                rec[k] = None
    return records


def _upsert_batch(conn, table_name: str, records: List[Dict], update_cols: List[str], chunk_size: int = 1000) -> int:
    if not records:
        return 0

    from sqlalchemy import MetaData, Table

    metadata = MetaData()
    table = Table(table_name, metadata, autoload_with=conn)

    total = 0
    for start in range(0, len(records), chunk_size):
        batch = records[start : start + chunk_size]
        stmt = mysql_insert(table).values(batch)
        update_dict = {col: stmt.inserted[col] for col in update_cols if col in table.c}
        if update_dict:
            stmt = stmt.on_duplicate_key_update(**update_dict)
        conn.execute(stmt)
        total += len(batch)
    return total


def load_to_mysql(
    transformed: TransformedData,
    engine: Optional[Engine] = None,
    initialize_schema: bool = True,
) -> Dict[str, int]:
    own_engine = False
    if engine is None:
        if initialize_schema:
            init_schema()
        engine = get_engine()
        own_engine = True

    if engine is None:
        raise RuntimeError("MySQL engine is not available; check database configuration.")

    counts: Dict[str, int] = {}

    try:
        with engine.begin() as conn:
            hub_records = _df_to_records(transformed.hubs[["hub_id", "hub_name", "city", "state", "capacity"]])
            counts["hubs"] = _upsert_batch(conn, "hubs", hub_records, ["hub_name", "city", "state", "capacity"])
            counts["dim_hub"] = _upsert_batch(conn, "dim_hub", hub_records, ["hub_name", "city", "state", "capacity"])

            cust_records = _df_to_records(transformed.customers[["customer_id", "customer_name", "segment", "primary_city"]])
            counts["customers"] = _upsert_batch(conn, "customers", cust_records, ["customer_name", "segment", "primary_city"])

            date_records = _df_to_records(transformed.dim_date)
            counts["dim_date"] = _upsert_batch(
                conn,
                "dim_date",
                date_records,
                ["day_of_week", "week_of_year", "month_num", "month_name", "quarter_num", "year_num", "is_weekend"],
            )

            ship_cols = [
                "shipment_id",
                "awb_number",
                "customer_id",
                "origin_city",
                "destination_city",
                "origin_hub",
                "destination_hub",
                "shipment_type",
                "booking_date",
                "expected_delivery_date",
                "actual_delivery_date",
                "shipment_status",
                "delivery_attempts",
                "weight",
                "distance_km",
                "delivery_duration_hours",
                "delivery_delay_hours",
                "is_delayed",
                "is_rto",
                "first_attempt_success",
            ]
            ship_records = _df_to_records(transformed.shipments[ship_cols])
            counts["shipments"] = _upsert_batch(
                conn,
                "shipments",
                ship_records,
                [c for c in ship_cols if c not in {"shipment_id", "awb_number"}],
            )

            ev_cols = [
                "event_id",
                "shipment_id",
                "event_timestamp",
                "current_location",
                "hub_name",
                "event_status",
                "remarks",
            ]
            ev_records = _df_to_records(transformed.tracking_events[ev_cols])
            counts["tracking_events"] = _upsert_batch(
                conn,
                "tracking_events",
                ev_records,
                ["current_location", "hub_name", "event_status", "remarks"],
            )

            hub_key_rows = conn.execute(text("SELECT hub_key, hub_name FROM dim_hub")).fetchall()
            hub_key_map = {row[1]: row[0] for row in hub_key_rows}

            fact_df = transformed.shipments[
                [
                    "shipment_id",
                    "booking_date_key",
                    "origin_hub",
                    "destination_hub",
                    "shipment_type",
                    "shipment_status",
                    "weight",
                    "distance_km",
                    "delivery_attempts",
                    "delivery_duration_hours",
                    "delivery_delay_hours",
                    "is_delivered",
                    "is_delayed",
                    "is_rto",
                    "first_attempt_success",
                ]
            ].copy()
            fact_df["origin_hub_key"] = fact_df["origin_hub"].map(hub_key_map)
            fact_df["destination_hub_key"] = fact_df["destination_hub"].map(hub_key_map)
            fact_df = fact_df.drop(columns=["origin_hub", "destination_hub"])

            fact_records = _df_to_records(fact_df)
            counts["fact_shipment_performance"] = _upsert_batch(
                conn,
                "fact_shipment_performance",
                fact_records,
                [
                    "booking_date_key",
                    "origin_hub_key",
                    "destination_hub_key",
                    "shipment_type",
                    "shipment_status",
                    "weight",
                    "distance_km",
                    "delivery_attempts",
                    "delivery_duration_hours",
                    "delivery_delay_hours",
                    "is_delivered",
                    "is_delayed",
                    "is_rto",
                    "first_attempt_success",
                ],
            )

        logger.info("Successfully loaded transformed records into MySQL: %s", counts)
        return counts
    except SQLAlchemyError as exc:
        logger.exception("Database load failed: %s", exc)
        raise
    finally:
        if own_engine:
            engine.dispose()


def record_pipeline_run(
    run_meta: Dict,
    report: DataQualityReport,
    processed_dir: Path = PROCESSED_DATA_DIR,
    engine: Optional[Engine] = None,
) -> None:
    processed_dir = Path(processed_dir)
    processed_dir.mkdir(parents=True, exist_ok=True)

    dq_path = processed_dir / "data_quality_report.json"
    dq_path.write_text(json.dumps(report.to_dict(), indent=2), encoding="utf-8")

    history_path = processed_dir / "etl_runs_history.json"
    history: List[Dict] = []
    if history_path.exists():
        try:
            history = json.loads(history_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            history = []
    history.insert(0, run_meta)
    history = history[:50]
    history_path.write_text(json.dumps(history, indent=2), encoding="utf-8")

    own_engine = False
    if engine is None:
        engine = get_engine()
        own_engine = True
    if engine is not None:
        try:
            with engine.begin() as conn:
                conn.execute(
                    text(
                        """
                        INSERT INTO etl_pipeline_runs (
                            run_id, started_at, finished_at, status,
                            shipments_extracted, events_extracted,
                            shipments_valid, events_valid,
                            shipments_loaded, events_loaded,
                            duplicate_records, missing_value_records,
                            invalid_records, error_message
                        ) VALUES (
                            :run_id, :started_at, :finished_at, :status,
                            :shipments_extracted, :events_extracted,
                            :shipments_valid, :events_valid,
                            :shipments_loaded, :events_loaded,
                            :duplicate_records, :missing_value_records,
                            :invalid_records, :error_message
                        )
                        ON DUPLICATE KEY UPDATE
                            finished_at = VALUES(finished_at),
                            status = VALUES(status),
                            shipments_loaded = VALUES(shipments_loaded),
                            events_loaded = VALUES(events_loaded),
                            error_message = VALUES(error_message)
                        """
                    ),
                    {
                        "run_id": run_meta["run_id"],
                        "started_at": datetime.fromisoformat(run_meta["started_at"]),
                        "finished_at": datetime.fromisoformat(run_meta["finished_at"]),
                        "status": run_meta["status"],
                        "shipments_extracted": run_meta["shipments_extracted"],
                        "events_extracted": run_meta["events_extracted"],
                        "shipments_valid": run_meta["shipments_valid"],
                        "events_valid": run_meta["events_valid"],
                        "shipments_loaded": run_meta["shipments_loaded"],
                        "events_loaded": run_meta["events_loaded"],
                        "duplicate_records": run_meta["duplicate_records"],
                        "missing_value_records": run_meta["missing_value_records"],
                        "invalid_records": run_meta["invalid_records"],
                        "error_message": run_meta.get("error_message"),
                    },
                )
        except Exception as exc:
            logger.warning("Could not write pipeline run to MySQL (logged locally): %s", exc)
        finally:
            if own_engine:
                engine.dispose()
