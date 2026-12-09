"""Validation & Data Quality module for LogiFlow ETL pipeline."""

from __future__ import annotations

import logging
import re
from dataclasses import asdict, dataclass, field
from typing import Dict, Tuple

import pandas as pd

from config.settings import CANONICAL_STATUSES

logger = logging.getLogger(__name__)

SHIPMENT_ID_RE = re.compile(r"^SHP-\d{5,}$")
AWB_RE = re.compile(r"^LF\d{10}$")

STATUS_SYNONYMS: Dict[str, str] = {
    "booked": "Booked",
    "picked up": "Picked Up",
    "picked_up": "Picked Up",
    "picked-up": "Picked Up",
    "in transit": "In Transit",
    "in-transit": "In Transit",
    "in_transit": "In Transit",
    "intransit": "In Transit",
    "at hub": "At Hub",
    "at_hub": "At Hub",
    "out for delivery": "Out for Delivery",
    "out_for_delivery": "Out for Delivery",
    "out-for-delivery": "Out for Delivery",
    "ofd": "Out for Delivery",
    "delivered": "Delivered",
    "delvrd": "Delivered",
    "delivery failed": "Delivery Failed",
    "delivery_failed": "Delivery Failed",
    "failed": "Delivery Failed",
    "rto initiated": "RTO Initiated",
    "rto_initiated": "RTO Initiated",
    "rto-initiated": "RTO Initiated",
    "returned to origin": "Returned to Origin",
    "returned_to_origin": "Returned to Origin",
    "rto": "Returned to Origin",
}


def standardize_status(value: object) -> str | None:
    if pd.isna(value):
        return None
    raw = str(value).strip()
    if raw in CANONICAL_STATUSES:
        return raw
    normalized = re.sub(r"\s+", " ", raw.lower())
    return STATUS_SYNONYMS.get(normalized)


@dataclass
class DataQualityReport:
    shipments_input: int = 0
    events_input: int = 0
    total_input_records: int = 0

    valid_shipments: int = 0
    valid_events: int = 0
    total_valid_records: int = 0

    duplicate_shipments: int = 0
    duplicate_events: int = 0
    duplicate_records_total: int = 0

    missing_value_shipments: int = 0
    missing_value_events: int = 0
    missing_value_records_total: int = 0

    invalid_shipments: int = 0
    invalid_events: int = 0
    invalid_records_total: int = 0

    standardized_status_count: int = 0
    column_null_counts: Dict[str, int] = field(default_factory=dict)
    quarantine_reasons: Dict[str, int] = field(default_factory=dict)

    def to_dict(self) -> Dict:
        return asdict(self)


def validate_and_clean(
    hubs_df: pd.DataFrame,
    shipments_df: pd.DataFrame,
    events_df: pd.DataFrame,
) -> Tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, DataQualityReport]:
    report = DataQualityReport(
        shipments_input=len(shipments_df),
        events_input=len(events_df),
        total_input_records=len(shipments_df) + len(events_df),
    )

    reasons: Dict[str, int] = {}

    def _add_reason(key: str, count: int) -> None:
        if count > 0:
            reasons[key] = reasons.get(key, 0) + int(count)

    clean_hubs = hubs_df.dropna(subset=["hub_id", "hub_name", "city", "state"]).copy()
    clean_hubs = clean_hubs.drop_duplicates(subset=["hub_id"]).drop_duplicates(subset=["hub_name"])
    clean_hubs["capacity"] = pd.to_numeric(clean_hubs["capacity"], errors="coerce").fillna(10000).astype(int)
    valid_hub_names = set(clean_hubs["hub_name"].tolist())
    hub_city_map = dict(zip(clean_hubs["hub_name"], clean_hubs["city"]))

    s_df = shipments_df.copy()
    critical_shipment_cols = [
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
        "shipment_status",
        "weight",
        "distance_km",
    ]
    report.column_null_counts = {
        col: int(s_df[col].isna().sum()) for col in s_df.columns
    }

    missing_mask = s_df[critical_shipment_cols].isna().any(axis=1)
    report.missing_value_shipments = int(missing_mask.sum())
    _add_reason("shipment_missing_critical_fields", report.missing_value_shipments)
    s_df = s_df.loc[~missing_mask].copy()

    before_dup = len(s_df)
    s_df = s_df.drop_duplicates(subset=["shipment_id"], keep="first")
    s_df = s_df.drop_duplicates(subset=["awb_number"], keep="first")
    report.duplicate_shipments = before_dup - len(s_df)
    _add_reason("shipment_duplicates", report.duplicate_shipments)

    id_ok = s_df["shipment_id"].astype(str).str.strip().str.match(SHIPMENT_ID_RE)
    awb_ok = s_df["awb_number"].astype(str).str.strip().str.match(AWB_RE)
    bad_id_count = int((~(id_ok & awb_ok)).sum())
    _add_reason("shipment_invalid_id_or_awb", bad_id_count)
    s_df = s_df.loc[id_ok & awb_ok].copy()

    hub_ok = s_df["origin_hub"].isin(valid_hub_names) & s_df["destination_hub"].isin(valid_hub_names)
    bad_hub_count = int((~hub_ok).sum())
    _add_reason("shipment_unknown_hub", bad_hub_count)
    s_df = s_df.loc[hub_ok].copy()

    s_df["weight"] = pd.to_numeric(s_df["weight"], errors="coerce")
    s_df["distance_km"] = pd.to_numeric(s_df["distance_km"], errors="coerce")
    s_df["delivery_attempts"] = pd.to_numeric(s_df["delivery_attempts"], errors="coerce").fillna(0)
    num_ok = (s_df["weight"] > 0) & (s_df["distance_km"] > 0) & (s_df["delivery_attempts"] >= 0)
    bad_num_count = int((~num_ok).sum())
    _add_reason("shipment_invalid_numeric_values", bad_num_count)
    s_df = s_df.loc[num_ok].copy()
    s_df["delivery_attempts"] = s_df["delivery_attempts"].astype(int)

    raw_statuses = s_df["shipment_status"].astype(str).str.strip()
    std_statuses = raw_statuses.map(standardize_status)
    standardized_changed = int(((std_statuses.notna()) & (std_statuses != raw_statuses)).sum())
    report.standardized_status_count += standardized_changed
    bad_status_count = int(std_statuses.isna().sum())
    _add_reason("shipment_unrecognized_status", bad_status_count)
    s_df["shipment_status"] = std_statuses
    s_df = s_df.loc[s_df["shipment_status"].notna()].copy()

    s_df["booking_date"] = pd.to_datetime(s_df["booking_date"], errors="coerce", format="mixed")
    s_df["expected_delivery_date"] = pd.to_datetime(s_df["expected_delivery_date"], errors="coerce", format="mixed")
    s_df["actual_delivery_date"] = pd.to_datetime(s_df["actual_delivery_date"], errors="coerce", format="mixed")

    ts_valid = (
        s_df["booking_date"].notna()
        & s_df["expected_delivery_date"].notna()
        & (s_df["expected_delivery_date"] >= s_df["booking_date"])
        & (
            s_df["actual_delivery_date"].isna()
            | (s_df["actual_delivery_date"] >= s_df["booking_date"])
        )
        & (
            (s_df["shipment_status"] != "Delivered")
            | s_df["actual_delivery_date"].notna()
        )
    )
    bad_ts_count = int((~ts_valid).sum())
    _add_reason("shipment_invalid_or_inverted_timestamps", bad_ts_count)
    s_df = s_df.loc[ts_valid].copy()

    report.invalid_shipments = bad_id_count + bad_hub_count + bad_num_count + bad_status_count + bad_ts_count
    report.valid_shipments = len(s_df)

    e_df = events_df.copy()
    valid_shipment_ids = set(s_df["shipment_id"].tolist())

    missing_hub_or_loc = e_df["hub_name"].isna() | e_df["current_location"].isna()
    report.missing_value_events = int(
        (e_df[["event_id", "shipment_id", "event_timestamp", "event_status"]].isna().any(axis=1) | missing_hub_or_loc).sum()
    )

    loc_fill_mask = e_df["current_location"].isna() & e_df["hub_name"].isin(valid_hub_names)
    e_df.loc[loc_fill_mask, "current_location"] = e_df.loc[loc_fill_mask, "hub_name"].map(hub_city_map)

    ev_missing_critical = e_df[
        ["event_id", "shipment_id", "event_timestamp", "hub_name", "current_location", "event_status"]
    ].isna().any(axis=1)
    _add_reason("event_missing_critical_fields", int(ev_missing_critical.sum()))
    e_df = e_df.loc[~ev_missing_critical].copy()

    e_df["event_timestamp"] = pd.to_datetime(e_df["event_timestamp"], errors="coerce", format="mixed")
    bad_ev_ts = int(e_df["event_timestamp"].isna().sum())
    _add_reason("event_invalid_timestamp", bad_ev_ts)
    e_df = e_df.loc[e_df["event_timestamp"].notna()].copy()

    ev_raw_status = e_df["event_status"].astype(str).str.strip()
    ev_std_status = ev_raw_status.map(standardize_status)
    report.standardized_status_count += int(((ev_std_status.notna()) & (ev_std_status != ev_raw_status)).sum())
    bad_ev_status = int(ev_std_status.isna().sum())
    _add_reason("event_unrecognized_status", bad_ev_status)
    e_df["event_status"] = ev_std_status
    e_df = e_df.loc[e_df["event_status"].notna()].copy()

    ev_before_dup = len(e_df)
    e_df = e_df.drop_duplicates(subset=["event_id"], keep="first")
    e_df = e_df.drop_duplicates(subset=["shipment_id", "event_timestamp", "event_status"], keep="first")
    report.duplicate_events = ev_before_dup - len(e_df)
    _add_reason("event_duplicates", report.duplicate_events)

    orphan_mask = ~e_df["shipment_id"].isin(valid_shipment_ids)
    orphan_count = int(orphan_mask.sum())
    _add_reason("event_orphan_shipment_id", orphan_count)
    e_df = e_df.loc[~orphan_mask].copy()

    e_df["remarks"] = e_df["remarks"].fillna("").astype(str).str.slice(0, 250)

    report.invalid_events = bad_ev_ts + bad_ev_status + orphan_count
    report.valid_events = len(e_df)

    report.total_valid_records = report.valid_shipments + report.valid_events
    report.duplicate_records_total = report.duplicate_shipments + report.duplicate_events
    report.missing_value_records_total = report.missing_value_shipments + report.missing_value_events
    report.invalid_records_total = report.invalid_shipments + report.invalid_events
    report.quarantine_reasons = reasons

    logger.info(
        "Validation finished: valid_shipments=%d/%d, valid_events=%d/%d, duplicates=%d, invalid=%d",
        report.valid_shipments,
        report.shipments_input,
        report.valid_events,
        report.events_input,
        report.duplicate_records_total,
        report.invalid_records_total,
    )

    return clean_hubs, s_df.reset_index(drop=True), e_df.reset_index(drop=True), report
