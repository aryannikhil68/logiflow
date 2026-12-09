"""Apache Airflow DAG for LogiFlow Shipment ETL Pipeline (logiflow_shipment_etl)."""

from __future__ import annotations

import json
import logging
import os
import sys
from datetime import datetime, timedelta
from pathlib import Path

from airflow import DAG
from airflow.operators.python import PythonOperator

PROJECT_ROOT = Path(os.getenv("LOGIFLOW_HOME", "/opt/logiflow"))
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from config.settings import PROCESSED_DATA_DIR, RAW_DATA_DIR  # noqa: E402
from data.generate_data import generate_synthetic_datasets  # noqa: E402
from etl.extract import extract_csv_sources  # noqa: E402
from etl.load import load_to_mysql, record_pipeline_run  # noqa: E402
from etl.transform import transform_logistics_data  # noqa: E402
from etl.validate import DataQualityReport, validate_and_clean  # noqa: E402

logger = logging.getLogger("airflow.task.logiflow")
STAGING_DIR = PROJECT_ROOT / "data" / "staging"


def _on_task_failure(context: dict) -> None:
    ti = context.get("task_instance")
    dag_id = ti.dag_id if ti else "logiflow_shipment_etl"
    task_id = ti.task_id if ti else "unknown"
    exc = context.get("exception")
    logger.error(
        "LogiFlow DAG '%s' task '%s' failed! Execution Date: %s | Error: %s",
        dag_id,
        task_id,
        context.get("execution_date"),
        exc,
    )


def task_generate_or_extract_data(**context) -> dict:
    STAGING_DIR.mkdir(parents=True, exist_ok=True)
    required = [RAW_DATA_DIR / "hubs.csv", RAW_DATA_DIR / "shipments.csv", RAW_DATA_DIR / "tracking_events.csv"]
    if not all(p.exists() for p in required):
        generate_synthetic_datasets(output_dir=RAW_DATA_DIR)

    extracted = extract_csv_sources(raw_dir=RAW_DATA_DIR)
    extracted.hubs.to_pickle(STAGING_DIR / "raw_hubs.pkl")
    extracted.shipments.to_pickle(STAGING_DIR / "raw_shipments.pkl")
    extracted.tracking_events.to_pickle(STAGING_DIR / "raw_events.pkl")
    return extracted.source_counts


def task_validate_raw_data(**context) -> dict:
    import pandas as pd

    hubs_df = pd.read_pickle(STAGING_DIR / "raw_hubs.pkl")
    shipments_df = pd.read_pickle(STAGING_DIR / "raw_shipments.pkl")
    events_df = pd.read_pickle(STAGING_DIR / "raw_events.pkl")

    clean_hubs, clean_shipments, clean_events, report = validate_and_clean(
        hubs_df, shipments_df, events_df
    )
    clean_hubs.to_pickle(STAGING_DIR / "clean_hubs.pkl")
    clean_shipments.to_pickle(STAGING_DIR / "clean_shipments.pkl")
    clean_events.to_pickle(STAGING_DIR / "clean_events.pkl")

    report_dict = report.to_dict()
    (STAGING_DIR / "dq_report.json").write_text(json.dumps(report_dict, indent=2), encoding="utf-8")
    return report_dict


def task_transform_shipment_data(**context) -> dict:
    import pandas as pd

    clean_hubs = pd.read_pickle(STAGING_DIR / "clean_hubs.pkl")
    clean_shipments = pd.read_pickle(STAGING_DIR / "clean_shipments.pkl")
    clean_events = pd.read_pickle(STAGING_DIR / "clean_events.pkl")

    transformed = transform_logistics_data(
        clean_hubs, clean_shipments, clean_events, processed_dir=PROCESSED_DATA_DIR
    )
    return {
        "shipments_transformed": len(transformed.shipments),
        "events_transformed": len(transformed.tracking_events),
        "customers": len(transformed.customers),
        "dim_date_rows": len(transformed.dim_date),
    }


def task_load_data_into_mysql(**context) -> dict:
    import pandas as pd
    from etl.transform import TransformedData

    clean_hubs = pd.read_csv(PROCESSED_DATA_DIR / "hubs_clean.csv")
    customers = pd.read_csv(PROCESSED_DATA_DIR / "customers_clean.csv")
    shipments = pd.read_csv(
        PROCESSED_DATA_DIR / "shipments_clean.csv",
        dtype={"shipment_id": str, "awb_number": str, "customer_id": str},
    )
    for col in ["booking_date", "expected_delivery_date", "actual_delivery_date"]:
        shipments[col] = pd.to_datetime(shipments[col], errors="coerce")

    events = pd.read_csv(
        PROCESSED_DATA_DIR / "tracking_events_clean.csv",
        dtype={"event_id": str, "shipment_id": str},
    )
    events["event_timestamp"] = pd.to_datetime(events["event_timestamp"], errors="coerce")
    dim_date = pd.read_csv(PROCESSED_DATA_DIR / "dim_date.csv")
    hub_stats = pd.read_csv(PROCESSED_DATA_DIR / "hub_processing_stats.csv")

    transformed = TransformedData(
        hubs=clean_hubs,
        customers=customers,
        shipments=shipments,
        tracking_events=events,
        dim_date=dim_date,
        hub_processing_stats=hub_stats,
    )
    return load_to_mysql(transformed, initialize_schema=True)


def task_generate_data_quality_report(**context) -> None:
    ti = context["ti"]
    extract_counts = ti.xcom_pull(task_ids="generate_or_extract_data") or {}
    dq_dict = ti.xcom_pull(task_ids="validate_raw_data") or {}
    load_counts = ti.xcom_pull(task_ids="load_data_into_mysql") or {}

    report = DataQualityReport(**{k: v for k, v in dq_dict.items() if k in DataQualityReport.__dataclass_fields__})
    now_iso = datetime.now().isoformat(timespec="seconds")
    run_meta = {
        "run_id": f"AIRFLOW-{context.get('run_id', now_iso)}",
        "started_at": now_iso,
        "finished_at": now_iso,
        "status": "SUCCESS",
        "mode": "Airflow -> MySQL",
        "shipments_extracted": extract_counts.get("shipments", 0),
        "events_extracted": extract_counts.get("tracking_events", 0),
        "records_extracted": extract_counts.get("shipments", 0) + extract_counts.get("tracking_events", 0),
        "shipments_valid": report.valid_shipments,
        "events_valid": report.valid_events,
        "records_transformed": report.total_valid_records,
        "shipments_loaded": load_counts.get("shipments", 0),
        "events_loaded": load_counts.get("tracking_events", 0),
        "records_loaded": load_counts.get("shipments", 0) + load_counts.get("tracking_events", 0),
        "duplicate_records": report.duplicate_records_total,
        "missing_value_records": report.missing_value_records_total,
        "invalid_records": report.invalid_records_total,
        "error_message": None,
    }
    record_pipeline_run(run_meta, report, processed_dir=PROCESSED_DATA_DIR)


default_args = {
    "owner": "logiflow-data-eng",
    "depends_on_past": False,
    "email_on_failure": False,
    "email_on_retry": False,
    "retries": 2,
    "retry_delay": timedelta(minutes=5),
    "on_failure_callback": _on_task_failure,
}

with DAG(
    dag_id="logiflow_shipment_etl",
    default_args=default_args,
    description="End-to-end logistics ETL pipeline: Extract -> Validate -> Transform -> MySQL Load -> DQ Report",
    schedule="0 2 * * *",
    start_date=datetime(2026, 9, 1),
    catchup=False,
    max_active_runs=1,
    tags=["logiflow", "etl", "mysql", "logistics"],
) as dag:
    t1 = PythonOperator(task_id="generate_or_extract_data", python_callable=task_generate_or_extract_data)
    t2 = PythonOperator(task_id="validate_raw_data", python_callable=task_validate_raw_data)
    t3 = PythonOperator(task_id="transform_shipment_data", python_callable=task_transform_shipment_data)
    t4 = PythonOperator(task_id="load_data_into_mysql", python_callable=task_load_data_into_mysql)
    t5 = PythonOperator(task_id="generate_data_quality_report", python_callable=task_generate_data_quality_report)

    t1 >> t2 >> t3 >> t4 >> t5
