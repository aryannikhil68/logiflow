"""Transform module for LogiFlow ETL pipeline."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from config.settings import PROCESSED_DATA_DIR

logger = logging.getLogger(__name__)


@dataclass
class TransformedData:
    hubs: pd.DataFrame
    customers: pd.DataFrame
    shipments: pd.DataFrame
    tracking_events: pd.DataFrame
    dim_date: pd.DataFrame
    hub_processing_stats: pd.DataFrame


def build_customers_dimension(shipments_df: pd.DataFrame) -> pd.DataFrame:
    grouped = (
        shipments_df.groupby("customer_id", as_index=False)
        .agg(
            primary_city=("origin_city", lambda s: s.mode().iloc[0] if not s.mode().empty else s.iloc[0]),
            shipment_count=("shipment_id", "count"),
        )
    )

    def _assign_segment(cnt: int) -> str:
        if cnt >= 12:
            return "Enterprise"
        if cnt >= 6:
            return "SMB"
        return "D2C"

    grouped["segment"] = grouped["shipment_count"].apply(_assign_segment)
    grouped["customer_name"] = grouped["customer_id"].apply(
        lambda cid: f"Merchant {cid.replace('CUST-', '')}"
    )
    return grouped[["customer_id", "customer_name", "segment", "primary_city"]]


def build_dim_date(shipments_df: pd.DataFrame) -> pd.DataFrame:
    dates = pd.to_datetime(shipments_df["booking_date"]).dt.normalize().drop_duplicates().sort_values()
    dim = pd.DataFrame({"full_date": dates})
    dim["date_key"] = dim["full_date"].dt.strftime("%Y%m%d").astype(int)
    dim["day_of_week"] = dim["full_date"].dt.day_name()
    dim["week_of_year"] = dim["full_date"].dt.isocalendar().week.astype(int)
    dim["month_num"] = dim["full_date"].dt.month
    dim["month_name"] = dim["full_date"].dt.month_name()
    dim["quarter_num"] = dim["full_date"].dt.quarter
    dim["year_num"] = dim["full_date"].dt.year
    dim["is_weekend"] = dim["full_date"].dt.dayofweek.isin([5, 6]).astype(int)
    dim["full_date"] = dim["full_date"].dt.date
    return dim[
        [
            "date_key",
            "full_date",
            "day_of_week",
            "week_of_year",
            "month_num",
            "month_name",
            "quarter_num",
            "year_num",
            "is_weekend",
        ]
    ].reset_index(drop=True)


def compute_hub_processing_stats(events_df: pd.DataFrame) -> pd.DataFrame:
    sorted_ev = events_df.sort_values(["shipment_id", "event_timestamp"]).copy()
    sorted_ev["next_ts"] = sorted_ev.groupby("shipment_id")["event_timestamp"].shift(-1)
    sorted_ev["leg_hours"] = (
        (sorted_ev["next_ts"] - sorted_ev["event_timestamp"]).dt.total_seconds() / 3600.0
    )
    valid_legs = sorted_ev.dropna(subset=["leg_hours"])
    valid_legs = valid_legs[valid_legs["leg_hours"] >= 0]

    stats = (
        valid_legs.groupby("hub_name", as_index=False)
        .agg(
            events_processed=("event_id", "count"),
            avg_processing_hours=("leg_hours", "mean"),
            median_processing_hours=("leg_hours", "median"),
        )
    )
    stats["avg_processing_hours"] = stats["avg_processing_hours"].round(2)
    stats["median_processing_hours"] = stats["median_processing_hours"].round(2)
    return stats


def transform_logistics_data(
    hubs_df: pd.DataFrame,
    shipments_df: pd.DataFrame,
    events_df: pd.DataFrame,
    processed_dir: Path | None = PROCESSED_DATA_DIR,
) -> TransformedData:
    s_df = shipments_df.copy()
    e_df = events_df.copy()

    s_df["booking_date"] = pd.to_datetime(s_df["booking_date"])
    s_df["expected_delivery_date"] = pd.to_datetime(s_df["expected_delivery_date"])
    s_df["actual_delivery_date"] = pd.to_datetime(s_df["actual_delivery_date"])
    e_df["event_timestamp"] = pd.to_datetime(e_df["event_timestamp"])

    s_df["delivery_duration_hours"] = np.where(
        s_df["actual_delivery_date"].notna(),
        (s_df["actual_delivery_date"] - s_df["booking_date"]).dt.total_seconds() / 3600.0,
        np.nan,
    )
    s_df["delivery_duration_hours"] = s_df["delivery_duration_hours"].round(2)

    s_df["delivery_delay_hours"] = np.where(
        (s_df["shipment_status"] == "Delivered") & s_df["actual_delivery_date"].notna(),
        (s_df["actual_delivery_date"] - s_df["expected_delivery_date"]).dt.total_seconds() / 3600.0,
        np.nan,
    )
    s_df["delivery_delay_hours"] = s_df["delivery_delay_hours"].round(2)

    s_df["is_delivered"] = (s_df["shipment_status"] == "Delivered").astype(int)
    s_df["is_delayed"] = (
        (s_df["is_delivered"] == 1) & (s_df["delivery_delay_hours"].fillna(0) > 0)
    ).astype(int)
    s_df["is_rto"] = s_df["shipment_status"].isin(["RTO Initiated", "Returned to Origin"]).astype(int)
    s_df["first_attempt_success"] = (
        (s_df["is_delivered"] == 1) & (s_df["delivery_attempts"] == 1)
    ).astype(int)
    s_df["booking_date_key"] = s_df["booking_date"].dt.strftime("%Y%m%d").astype(int)

    s_df["weight"] = s_df["weight"].round(2)
    s_df["distance_km"] = s_df["distance_km"].round(2)

    customers_df = build_customers_dimension(s_df)
    dim_date_df = build_dim_date(s_df)
    hub_stats_df = compute_hub_processing_stats(e_df)

    if processed_dir is not None:
        out_dir = Path(processed_dir)
        out_dir.mkdir(parents=True, exist_ok=True)
        hubs_df.to_csv(out_dir / "hubs_clean.csv", index=False)
        customers_df.to_csv(out_dir / "customers_clean.csv", index=False)
        s_df.to_csv(out_dir / "shipments_clean.csv", index=False)
        e_df.to_csv(out_dir / "tracking_events_clean.csv", index=False)
        dim_date_df.to_csv(out_dir / "dim_date.csv", index=False)
        hub_stats_df.to_csv(out_dir / "hub_processing_stats.csv", index=False)
        logger.info("Saved transformed datasets to %s", out_dir)

    return TransformedData(
        hubs=hubs_df,
        customers=customers_df,
        shipments=s_df,
        tracking_events=e_df,
        dim_date=dim_date_df,
        hub_processing_stats=hub_stats_df,
    )
