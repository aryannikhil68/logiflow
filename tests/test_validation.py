"""Unit tests for LogiFlow data validation and cleaning rules."""

import pandas as pd

from data.generate_data import generate_hubs_df
from etl.validate import standardize_status, validate_and_clean


def test_standardize_status_variants():
    assert standardize_status("delivered") == "Delivered"
    assert standardize_status("DELIVERED") == "Delivered"
    assert standardize_status("delvrd") == "Delivered"
    assert standardize_status("in-transit") == "In Transit"
    assert standardize_status("IN_TRANSIT") == "In Transit"
    assert standardize_status("out for delivery") == "Out for Delivery"
    assert standardize_status("rto") == "Returned to Origin"
    assert standardize_status("UNKNOWN_STATE") is None
    assert standardize_status(None) is None


def test_validate_and_clean_catches_dirty_records():
    hubs = generate_hubs_df()
    h1, h2 = hubs.iloc[0]["hub_name"], hubs.iloc[1]["hub_name"]
    c1, c2 = hubs.iloc[0]["city"], hubs.iloc[1]["city"]

    shipments = pd.DataFrame(
        [
            {
                "shipment_id": "SHP-100001",
                "awb_number": "LF1000000001",
                "customer_id": "CUST-0001",
                "origin_city": c1,
                "destination_city": c2,
                "origin_hub": h1,
                "destination_hub": h2,
                "shipment_type": "Express",
                "booking_date": "2026-10-01 10:00:00",
                "expected_delivery_date": "2026-10-03 10:00:00",
                "actual_delivery_date": "2026-10-03 08:00:00",
                "shipment_status": "delvrd",
                "delivery_attempts": 1,
                "weight": 2.5,
                "distance_km": 400.0,
            },
            {
                "shipment_id": "SHP-100001",
                "awb_number": "LF1000000001",
                "customer_id": "CUST-0001",
                "origin_city": c1,
                "destination_city": c2,
                "origin_hub": h1,
                "destination_hub": h2,
                "shipment_type": "Express",
                "booking_date": "2026-10-01 10:00:00",
                "expected_delivery_date": "2026-10-03 10:00:00",
                "actual_delivery_date": "2026-10-03 08:00:00",
                "shipment_status": "Delivered",
                "delivery_attempts": 1,
                "weight": 2.5,
                "distance_km": 400.0,
            },
            {
                "shipment_id": "SHP-100002",
                "awb_number": "LF1000000002",
                "customer_id": "CUST-0002",
                "origin_city": None,
                "destination_city": c2,
                "origin_hub": h1,
                "destination_hub": h2,
                "shipment_type": "Standard",
                "booking_date": "2026-10-01 10:00:00",
                "expected_delivery_date": "2026-10-04 10:00:00",
                "actual_delivery_date": "",
                "shipment_status": "In Transit",
                "delivery_attempts": 0,
                "weight": 1.2,
                "distance_km": 300.0,
            },
            {
                "shipment_id": "SHP-100003",
                "awb_number": "LF1000000003",
                "customer_id": "CUST-0003",
                "origin_city": c1,
                "destination_city": c2,
                "origin_hub": h1,
                "destination_hub": h2,
                "shipment_type": "Standard",
                "booking_date": "2026-10-01 10:00:00",
                "expected_delivery_date": "2026-10-04 10:00:00",
                "actual_delivery_date": "",
                "shipment_status": "In Transit",
                "delivery_attempts": 0,
                "weight": -3.0,
                "distance_km": 300.0,
            },
            {
                "shipment_id": "SHP-100004",
                "awb_number": "LF1000000004",
                "customer_id": "CUST-0004",
                "origin_city": c1,
                "destination_city": c2,
                "origin_hub": h1,
                "destination_hub": h2,
                "shipment_type": "Standard",
                "booking_date": "2026-10-05 10:00:00",
                "expected_delivery_date": "2026-10-07 10:00:00",
                "actual_delivery_date": "2026-10-01 10:00:00",
                "shipment_status": "Delivered",
                "delivery_attempts": 1,
                "weight": 2.0,
                "distance_km": 250.0,
            },
        ]
    )

    events = pd.DataFrame(
        [
            {
                "event_id": "EVT-0000001",
                "shipment_id": "SHP-100001",
                "event_timestamp": "2026-10-01 10:00:00",
                "current_location": c1,
                "hub_name": h1,
                "event_status": "booked",
                "remarks": "Order created",
            },
            {
                "event_id": "EVT-0000001",
                "shipment_id": "SHP-100001",
                "event_timestamp": "2026-10-01 10:00:00",
                "current_location": c1,
                "hub_name": h1,
                "event_status": "Booked",
                "remarks": "Order created",
            },
            {
                "event_id": "EVT-0000002",
                "shipment_id": "SHP-100003",
                "event_timestamp": "2026-10-01 11:00:00",
                "current_location": c1,
                "hub_name": h1,
                "event_status": "Booked",
                "remarks": "Orphan",
            },
        ]
    )

    clean_hubs, clean_shipments, clean_events, report = validate_and_clean(
        hubs, shipments, events
    )

    assert len(clean_hubs) == len(hubs)
    assert len(clean_shipments) == 1
    assert clean_shipments.iloc[0]["shipment_status"] == "Delivered"
    assert len(clean_events) == 1
    assert clean_events.iloc[0]["event_status"] == "Booked"
    assert report.duplicate_shipments == 1
    assert report.duplicate_events == 1
    assert report.missing_value_shipments == 1
    assert report.invalid_shipments >= 2
