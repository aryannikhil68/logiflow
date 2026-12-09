"""Standalone CLI runner for the LogiFlow ETL pipeline."""

from __future__ import annotations

import argparse
import logging
import sys
import uuid
from datetime import datetime
from pathlib import Path
from typing import Dict

import pandas as pd

from config.settings import LOGS_DIR, PROCESSED_DATA_DIR, RAW_DATA_DIR
from data.generate_data import generate_synthetic_datasets
from database.connection import test_connection
from etl.extract import extract_csv_sources
from etl.load import load_to_mysql, record_pipeline_run
from etl.transform import transform_logistics_data
from etl.validate import DataQualityReport, validate_and_clean


def configure_logging() -> None:
    LOGS_DIR.mkdir(parents=True, exist_ok=True)
    log_file = LOGS_DIR / "etl_pipeline.log"
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
        handlers=[
            logging.StreamHandler(sys.stdout),
            logging.FileHandler(log_file, encoding="utf-8"),
        ],
    )


def run_etl_from_dataframes(
    hubs_df: pd.DataFrame,
    shipments_df: pd.DataFrame,
    events_df: pd.DataFrame,
    processed_dir: Path = PROCESSED_DATA_DIR,
    skip_mysql: bool = False,
    source_label: str = "Uploaded CSVs",
) -> Dict:
    """Execute Validate -> Transform -> Load from in-memory DataFrames."""
    logger = logging.getLogger("logiflow.etl")
    run_id = f"RUN-{datetime.now().strftime('%Y%m%d-%H%M%S')}-{uuid.uuid4().hex[:6]}"
    started_at = datetime.now().isoformat(timespec="seconds")

    report = DataQualityReport()
    shipments_extracted = len(shipments_df)
    events_extracted = len(events_df)
    shipments_loaded = 0
    events_loaded = 0
    status = "SUCCESS"
    error_message = None

    try:
        clean_hubs, clean_shipments, clean_events, report = validate_and_clean(
            hubs_df, shipments_df, events_df
        )
        transformed = transform_logistics_data(
            clean_hubs, clean_shipments, clean_events, processed_dir=processed_dir
        )

        if not skip_mysql:
            connected, conn_msg = test_connection()
            if connected:
                loaded_counts = load_to_mysql(transformed)
                shipments_loaded = loaded_counts.get("shipments", 0)
                events_loaded = loaded_counts.get("tracking_events", 0)
                status = "SUCCESS"
            else:
                logger.warning("MySQL unavailable (%s). Processed files saved locally.", conn_msg)
                shipments_loaded = len(transformed.shipments)
                events_loaded = len(transformed.tracking_events)
                status = "SUCCESS_DEMO"
        else:
            shipments_loaded = len(transformed.shipments)
            events_loaded = len(transformed.tracking_events)
            status = "SUCCESS_LOCAL_FILES"
    except Exception as exc:
        status = "FAILED"
        error_message = f"{exc.__class__.__name__}: {exc}"
        logger.exception("ETL pipeline failed: %s", error_message)
        raise
    finally:
        finished_at = datetime.now().isoformat(timespec="seconds")
        run_meta = {
            "run_id": run_id,
            "started_at": started_at,
            "finished_at": finished_at,
            "status": status,
            "mode": f"{source_label} -> {'MySQL' if status == 'SUCCESS' else 'Processed Files'}",
            "shipments_extracted": shipments_extracted,
            "events_extracted": events_extracted,
            "records_extracted": shipments_extracted + events_extracted,
            "shipments_valid": report.valid_shipments,
            "events_valid": report.valid_events,
            "records_transformed": report.total_valid_records,
            "shipments_loaded": shipments_loaded,
            "events_loaded": events_loaded,
            "records_loaded": shipments_loaded + events_loaded,
            "duplicate_records": report.duplicate_records_total,
            "missing_value_records": report.missing_value_records_total,
            "invalid_records": report.invalid_records_total,
            "error_message": error_message,
        }
        record_pipeline_run(run_meta, report, processed_dir=processed_dir)

    logger.info("ETL pipeline %s completed with status=%s", run_id, status)
    return run_meta


def run_etl_pipeline(
    raw_dir: Path = RAW_DATA_DIR,
    processed_dir: Path = PROCESSED_DATA_DIR,
    generate_if_missing: bool = True,
    skip_mysql: bool = False,
) -> Dict:
    logger = logging.getLogger("logiflow.etl")
    run_id = f"RUN-{datetime.now().strftime('%Y%m%d-%H%M%S')}-{uuid.uuid4().hex[:6]}"
    started_at = datetime.now().isoformat(timespec="seconds")

    report = DataQualityReport()
    shipments_extracted = 0
    events_extracted = 0
    shipments_loaded = 0
    events_loaded = 0
    status = "SUCCESS"
    error_message = None

    try:
        if generate_if_missing:
            required_files = [
                Path(raw_dir) / "hubs.csv",
                Path(raw_dir) / "shipments.csv",
                Path(raw_dir) / "tracking_events.csv",
            ]
            if not all(p.exists() for p in required_files):
                logger.info("Raw CSV files missing; generating synthetic datasets...")
                generate_synthetic_datasets(output_dir=raw_dir)

        extracted = extract_csv_sources(raw_dir=raw_dir)
        shipments_extracted = extracted.source_counts["shipments"]
        events_extracted = extracted.source_counts["tracking_events"]

        clean_hubs, clean_shipments, clean_events, report = validate_and_clean(
            extracted.hubs, extracted.shipments, extracted.tracking_events
        )

        transformed = transform_logistics_data(
            clean_hubs, clean_shipments, clean_events, processed_dir=processed_dir
        )

        if not skip_mysql:
            connected, conn_msg = test_connection()
            if connected:
                loaded_counts = load_to_mysql(transformed)
                shipments_loaded = loaded_counts.get("shipments", 0)
                events_loaded = loaded_counts.get("tracking_events", 0)
                status = "SUCCESS"
            else:
                logger.warning("MySQL unavailable (%s). Processed files saved locally.", conn_msg)
                shipments_loaded = len(transformed.shipments)
                events_loaded = len(transformed.tracking_events)
                status = "SUCCESS_DEMO"
        else:
            shipments_loaded = len(transformed.shipments)
            events_loaded = len(transformed.tracking_events)
            status = "SUCCESS_LOCAL_FILES"

    except Exception as exc:
        status = "FAILED"
        error_message = f"{exc.__class__.__name__}: {exc}"
        logger.exception("ETL pipeline failed: %s", error_message)
        raise
    finally:
        finished_at = datetime.now().isoformat(timespec="seconds")
        run_meta = {
            "run_id": run_id,
            "started_at": started_at,
            "finished_at": finished_at,
            "status": status,
            "mode": "Demo / Processed Files" if status != "SUCCESS" else "MySQL + Processed Files",
            "shipments_extracted": shipments_extracted,
            "events_extracted": events_extracted,
            "records_extracted": shipments_extracted + events_extracted,
            "shipments_valid": report.valid_shipments,
            "events_valid": report.valid_events,
            "records_transformed": report.total_valid_records,
            "shipments_loaded": shipments_loaded,
            "events_loaded": events_loaded,
            "records_loaded": shipments_loaded + events_loaded,
            "duplicate_records": report.duplicate_records_total,
            "missing_value_records": report.missing_value_records_total,
            "invalid_records": report.invalid_records_total,
            "error_message": error_message,
        }
        record_pipeline_run(run_meta, report, processed_dir=processed_dir)

    logger.info("ETL pipeline %s completed with status=%s", run_id, status)
    return run_meta


def main() -> None:
    configure_logging()
    parser = argparse.ArgumentParser(description="Run LogiFlow ETL Pipeline")
    parser.add_argument(
        "--generate-if-missing",
        action="store_true",
        default=True,
        help="Generate synthetic raw data if raw CSVs do not exist.",
    )
    parser.add_argument(
        "--skip-mysql",
        action="store_true",
        default=False,
        help="Skip MySQL loading and only write processed datasets.",
    )
    args = parser.parse_args()
    meta = run_etl_pipeline(
        generate_if_missing=args.generate_if_missing,
        skip_mysql=args.skip_mysql,
    )
    print("ETL Run Summary:", meta)


if __name__ == "__main__":
    main()
