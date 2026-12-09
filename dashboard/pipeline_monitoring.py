"""PAGE 6: Pipeline Monitoring for LogiFlow."""

from __future__ import annotations

from typing import Dict, List

import pandas as pd
import streamlit as st

from config.settings import RAW_DATA_DIR
from dashboard.data_loader import read_etl_log_tail
from dashboard.styles import render_kpi_card
from etl.run_pipeline import run_etl_from_dataframes, run_etl_pipeline


def render_pipeline_monitoring_page(etl_runs: List[Dict], runtime_mode: str) -> None:
    st.subheader("ETL Pipeline Monitoring & Execution Audit")
    st.markdown(
        '<p class="section-caption">Monitor the latest ETL job status, record throughput across Extract-Transform-Load stages, execution history, and logs.</p>',
        unsafe_allow_html=True,
    )

    if etl_runs:
        latest = etl_runs[0]
        last_exec = str(latest.get("finished_at") or latest.get("started_at") or "N/A")
        proc_status = str(latest.get("status", "UNKNOWN"))
        extracted = int(latest.get("records_extracted", 0))
        transformed = int(latest.get("records_transformed", 0))
        loaded = int(latest.get("records_loaded", 0))
    else:
        last_exec = "No runs recorded"
        proc_status = "PENDING"
        extracted = transformed = loaded = 0

    k1, k2, k3, k4, k5 = st.columns(5)
    with k1:
        render_kpi_card("Last Execution", last_exec.replace("T", " "), "Latest ETL timestamp", "info")
    with k2:
        variant = "success" if "SUCCESS" in proc_status else "danger"
        render_kpi_card("Processing Status", proc_status, f"Runtime: {runtime_mode.upper()}", variant)
    with k3:
        render_kpi_card("Records Extracted", f"{extracted:,}", "Raw CSV + API rows", "default")
    with k4:
        render_kpi_card("Records Transformed", f"{transformed:,}", "Cleaned & enriched", "info")
    with k5:
        render_kpi_card("Records Loaded", f"{loaded:,}", "Target warehouse rows", "success")

    st.markdown("---")

    col_action, col_reset, col_info = st.columns([1.1, 1.1, 2.2])
    with col_action:
        if st.button("Run ETL Pipeline Now", type="primary", use_container_width=True):
            with st.spinner("Running Extract → Validate → Transform → Load pipeline..."):
                try:
                    skip_mysql = runtime_mode != "local"
                    run_meta = run_etl_pipeline(generate_if_missing=True, skip_mysql=skip_mysql)
                    st.cache_data.clear()
                    st.cache_resource.clear()
                    st.success(f"ETL run `{run_meta['run_id']}` finished: {run_meta['status']}")
                    st.rerun()
                except Exception as exc:
                    st.error(f"ETL run failed: {exc}")
    with col_reset:
        if st.button("Reset to Default Dataset", use_container_width=True):
            with st.spinner("Restoring default synthetic logistics dataset..."):
                try:
                    skip_mysql = runtime_mode != "local"
                    run_meta = run_etl_pipeline(generate_if_missing=True, skip_mysql=skip_mysql)
                    st.cache_data.clear()
                    st.cache_resource.clear()
                    st.success(f"Default dataset restored (`{run_meta['run_id']}`).")
                    st.rerun()
                except Exception as exc:
                    st.error(f"Reset failed: {exc}")
    with col_info:
        st.info(
            "Apache Airflow (`logiflow_shipment_etl`) runs this pipeline on schedule locally. "
            "You can also upload new CSV datasets below to validate, transform, and analyze them live across all dashboard pages."
        )

    with st.expander("Upload & Analyze New CSV Dataset", expanded=True):
        st.caption(
            "Upload a new `shipments.csv` (and optionally `tracking_events.csv` and `hubs.csv`). "
            "LogiFlow will validate, clean, transform, and update every page in the dashboard with your new data."
        )
        u1, u2, u3 = st.columns(3)
        with u1:
            up_shipments = st.file_uploader("New shipments.csv (Required)", type=["csv"], key="up_shipments")
        with u2:
            up_events = st.file_uploader("New tracking_events.csv (Optional)", type=["csv"], key="up_events")
        with u3:
            up_hubs = st.file_uploader("New hubs.csv (Optional)", type=["csv"], key="up_hubs")

        if up_shipments is not None:
            if st.button("Ingest & Analyze Uploaded Data", type="primary"):
                with st.spinner("Validating, transforming, and loading uploaded dataset..."):
                    try:
                        ship_df = pd.read_csv(up_shipments, dtype={"awb_number": str, "shipment_id": str})
                        if up_hubs is not None:
                            hubs_df = pd.read_csv(up_hubs)
                        else:
                            hubs_df = pd.read_csv(RAW_DATA_DIR / "hubs.csv")

                        if up_events is not None:
                            events_df = pd.read_csv(up_events, dtype={"event_id": str, "shipment_id": str})
                        else:
                            events_df = pd.DataFrame(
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

                        skip_mysql = runtime_mode != "local"
                        run_meta = run_etl_from_dataframes(
                            hubs_df=hubs_df,
                            shipments_df=ship_df,
                            events_df=events_df,
                            skip_mysql=skip_mysql,
                            source_label="Uploaded CSV",
                        )
                        st.cache_data.clear()
                        st.cache_resource.clear()
                        st.success(
                            f"Uploaded dataset processed (`{run_meta['run_id']}`): "
                            f"{run_meta['shipments_valid']:,} valid shipments loaded."
                        )
                        st.rerun()
                    except Exception as exc:
                        st.error(f"Failed to process uploaded CSV: {exc}")

    st.markdown("#### Recent ETL Execution History")
    if etl_runs:
        runs_df = pd.DataFrame(etl_runs)
        preferred_cols = [
            col
            for col in [
                "run_id",
                "started_at",
                "finished_at",
                "status",
                "records_extracted",
                "records_transformed",
                "records_loaded",
                "duplicate_records",
                "invalid_records",
                "error_message",
            ]
            if col in runs_df.columns
        ]
        st.dataframe(runs_df[preferred_cols], use_container_width=True, hide_index=True)
    else:
        st.info("No ETL pipeline runs recorded yet.")

    st.markdown("#### Recent ETL Logs & Errors")
    if etl_runs and any(r.get("error_message") for r in etl_runs):
        errors = [r for r in etl_runs if r.get("error_message")]
        st.error(f"{len(errors)} historical run(s) reported errors. Check the error_message column above.")
    else:
        st.success("Zero ETL execution errors reported in recorded pipeline runs.")

    with st.expander("View ETL Log Tail (logs/etl_pipeline.log)", expanded=False):
        st.code(read_etl_log_tail(max_lines=60), language="text")
