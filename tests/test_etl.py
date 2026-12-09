"""Integration & unit tests for LogiFlow ETL pipeline and ML extension."""

from pathlib import Path

import pytest

from data.generate_data import generate_hubs_df, generate_synthetic_datasets
from etl.extract import extract_csv_sources, validate_source_files
from etl.run_pipeline import run_etl_from_dataframes, run_etl_pipeline
from etl.transform import transform_logistics_data
from etl.validate import validate_and_clean
from ml.delay_prediction import predict_single_shipment, train_delay_model


def test_validate_source_files_raises_when_missing(tmp_path: Path):
    with pytest.raises(FileNotFoundError):
        validate_source_files(raw_dir=tmp_path)


def test_etl_pipeline_end_to_end(tmp_path: Path):
    raw_dir = tmp_path / "raw"
    proc_dir = tmp_path / "processed"

    generate_synthetic_datasets(output_dir=raw_dir, num_shipments=600, seed=7)
    meta = run_etl_pipeline(
        raw_dir=raw_dir,
        processed_dir=proc_dir,
        generate_if_missing=False,
        skip_mysql=True,
    )

    assert meta["status"] == "SUCCESS_LOCAL_FILES"
    assert meta["shipments_valid"] >= 500
    assert meta["duplicate_records"] > 0
    assert (proc_dir / "shipments_clean.csv").exists()
    assert (proc_dir / "data_quality_report.json").exists()
    assert (proc_dir / "etl_runs_history.json").exists()


def test_transform_calculations_and_ml_pipeline(tmp_path: Path):
    raw_dir = tmp_path / "raw"
    proc_dir = tmp_path / "processed"
    generate_synthetic_datasets(output_dir=raw_dir, num_shipments=800, seed=11)

    extracted = extract_csv_sources(raw_dir=raw_dir)
    c_hubs, c_ships, c_events, _ = validate_and_clean(
        extracted.hubs, extracted.shipments, extracted.tracking_events
    )
    transformed = transform_logistics_data(c_hubs, c_ships, c_events, processed_dir=proc_dir)

    delivered = transformed.shipments[transformed.shipments["shipment_status"] == "Delivered"]
    assert not delivered["delivery_duration_hours"].isna().any()
    assert (delivered["delivery_duration_hours"] >= 0).all()
    assert set(transformed.shipments["is_delayed"].unique()).issubset({0, 1})
    assert len(transformed.dim_date) > 0
    assert len(transformed.customers) > 0

    ml_res = train_delay_model(
        transformed.shipments,
        hub_processing_stats=transformed.hub_processing_stats,
    )
    for metric_val in ml_res.metrics.values():
        assert 0.0 <= metric_val <= 1.0

    pred = predict_single_shipment(
        model_result=ml_res,
        distance_km=1200.0,
        weight=4.5,
        delivery_attempts=2,
        shipment_type="Surface",
        origin_city=c_hubs.iloc[0]["city"],
        destination_city=c_hubs.iloc[1]["city"],
        origin_hub=c_hubs.iloc[0]["hub_name"],
        destination_hub=c_hubs.iloc[1]["hub_name"],
    )
    assert 0.0 <= pred["delay_probability"] <= 1.0
    assert pred["prediction"] in {"Likely Delayed", "Likely On-Time"}


def test_run_etl_from_dataframes_with_new_upload(tmp_path: Path):
    import pandas as pd

    hubs = generate_hubs_df()
    h1, h2 = hubs.iloc[0]["hub_name"], hubs.iloc[1]["hub_name"]
    c1, c2 = hubs.iloc[0]["city"], hubs.iloc[1]["city"]

    new_shipments = pd.DataFrame(
        [
            {
                "shipment_id": "SHP-900001",
                "awb_number": "LF9000000001",
                "customer_id": "CUST-0101",
                "origin_city": c1,
                "destination_city": c2,
                "origin_hub": h1,
                "destination_hub": h2,
                "shipment_type": "Express",
                "booking_date": "2026-12-01 09:00:00",
                "expected_delivery_date": "2026-12-03 09:00:00",
                "actual_delivery_date": "2026-12-03 14:00:00",
                "shipment_status": "Delivered",
                "delivery_attempts": 1,
                "weight": 3.0,
                "distance_km": 420.0,
            }
        ]
    )
    empty_events = pd.DataFrame(
        columns=[
            "event_id",
            "shipment_id",
            "event_timestamp",
            "current_location",
            "hub_name",
            "event_status",
            "remarks",
        ]
    )

    proc_dir = tmp_path / "processed"
    meta = run_etl_from_dataframes(
        hubs_df=hubs,
        shipments_df=new_shipments,
        events_df=empty_events,
        processed_dir=proc_dir,
        skip_mysql=True,
        source_label="Uploaded CSV",
    )

    assert meta["shipments_valid"] == 1
    assert meta["events_valid"] == 0
    cleaned = pd.read_csv(proc_dir / "shipments_clean.csv")
    assert len(cleaned) == 1
    assert cleaned.iloc[0]["is_delayed"] == 1
