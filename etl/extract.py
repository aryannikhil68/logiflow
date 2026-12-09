"""Extract module for LogiFlow ETL pipeline."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, Optional, Protocol

import pandas as pd

from config.settings import RAW_DATA_DIR

logger = logging.getLogger(__name__)


class APIIngestionAdapter(Protocol):
    """Protocol for future REST/webhook API ingestion into LogiFlow."""

    def fetch_shipments(self) -> pd.DataFrame: ...

    def fetch_tracking_events(self) -> pd.DataFrame: ...


@dataclass
class ExtractedData:
    hubs: pd.DataFrame
    shipments: pd.DataFrame
    tracking_events: pd.DataFrame
    source_counts: Dict[str, int]


def validate_source_files(raw_dir: Path = RAW_DATA_DIR) -> Dict[str, Path]:
    raw_dir = Path(raw_dir)
    required = {
        "hubs": raw_dir / "hubs.csv",
        "shipments": raw_dir / "shipments.csv",
        "tracking_events": raw_dir / "tracking_events.csv",
    }
    missing = [name for name, path in required.items() if not path.exists() or path.stat().st_size == 0]
    if missing:
        raise FileNotFoundError(
            f"Missing or empty raw dataset files in {raw_dir}: {', '.join(missing)}. "
            "Run `python -m data.generate_data` to generate synthetic datasets."
        )
    return required


def extract_csv_sources(
    raw_dir: Path = RAW_DATA_DIR,
    api_adapter: Optional[APIIngestionAdapter] = None,
) -> ExtractedData:
    files = validate_source_files(raw_dir)
    logger.info("Extracting raw datasets from %s", raw_dir)

    hubs_df = pd.read_csv(files["hubs"])
    shipments_df = pd.read_csv(files["shipments"], dtype={"awb_number": str, "shipment_id": str})
    events_df = pd.read_csv(files["tracking_events"], dtype={"event_id": str, "shipment_id": str})

    if api_adapter is not None:
        logger.info("Fetching incremental records from API adapter...")
        api_shipments = api_adapter.fetch_shipments()
        api_events = api_adapter.fetch_tracking_events()
        if not api_shipments.empty:
            shipments_df = pd.concat([shipments_df, api_shipments], ignore_index=True)
        if not api_events.empty:
            events_df = pd.concat([events_df, api_events], ignore_index=True)

    counts = {
        "hubs": len(hubs_df),
        "shipments": len(shipments_df),
        "tracking_events": len(events_df),
    }
    logger.info(
        "Extraction complete: hubs=%d, shipments=%d, tracking_events=%d",
        counts["hubs"],
        counts["shipments"],
        counts["tracking_events"],
    )

    return ExtractedData(
        hubs=hubs_df,
        shipments=shipments_df,
        tracking_events=events_df,
        source_counts=counts,
    )
