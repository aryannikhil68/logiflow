"""PAGE 5: Data Quality Monitoring for LogiFlow."""

from __future__ import annotations

from typing import Dict, List

import pandas as pd
import plotly.express as px
import streamlit as st

from dashboard.styles import render_kpi_card, style_plotly_fig


def render_data_quality_page(dq_report: Dict, etl_runs: List[Dict]) -> None:
    st.subheader("Data Quality Monitoring")
    st.markdown(
        '<p class="section-caption">Visibility into raw ingestion validation: duplicates removed, missing fields detected, invalid records quarantined, and status standardization.</p>',
        unsafe_allow_html=True,
    )

    if not dq_report:
        st.warning("No Data Quality report found. Run `python -m etl.run_pipeline` to generate validation metrics.")
        return

    total_input = int(dq_report.get("total_input_records", 0))
    valid_records = int(dq_report.get("total_valid_records", 0))
    dup_records = int(dq_report.get("duplicate_records_total", 0))
    missing_records = int(dq_report.get("missing_value_records_total", 0))
    invalid_records = int(dq_report.get("invalid_records_total", 0))
    std_status = int(dq_report.get("standardized_status_count", 0))

    last_status = etl_runs[0].get("status", "UNKNOWN") if etl_runs else "N/A"
    pass_rate = (valid_records / total_input * 100.0) if total_input else 0.0

    k1, k2, k3, k4, k5, k6 = st.columns(6)
    with k1:
        render_kpi_card("Total Input Records", f"{total_input:,}", "Shipments + Events", "default")
    with k2:
        render_kpi_card("Valid Records", f"{valid_records:,}", f"{pass_rate:.1f}% pass rate", "success")
    with k3:
        render_kpi_card("Duplicates Detected", f"{dup_records:,}", "Deduplicated rows", "warning")
    with k4:
        render_kpi_card("Missing Values", f"{missing_records:,}", "Rows with null fields", "warning")
    with k5:
        render_kpi_card("Invalid Records", f"{invalid_records:,}", "Quarantined rows", "danger")
    with k6:
        variant = "success" if "SUCCESS" in str(last_status) else "danger"
        render_kpi_card("ETL Status", str(last_status), f"{std_status:,} statuses fixed", variant)

    st.markdown("---")

    c1, c2 = st.columns(2)
    with c1:
        reasons = dq_report.get("quarantine_reasons", {})
        if reasons:
            reasons_df = (
                pd.DataFrame(
                    [{"Rule Violation": k.replace("_", " ").title(), "Records": v} for k, v in reasons.items()]
                )
                .sort_values("Records", ascending=True)
            )
            fig_reasons = px.bar(
                reasons_df,
                x="Records",
                y="Rule Violation",
                orientation="h",
                text="Records",
                color="Records",
                color_continuous_scale="OrRd",
                title="Records Flagged / Quarantined by Validation Rule",
            )
            st.plotly_chart(style_plotly_fig(fig_reasons, 400), use_container_width=True)
        else:
            st.info("Zero quarantine rule violations recorded.")

    with c2:
        col_nulls = dq_report.get("column_null_counts", {})
        if col_nulls:
            null_df = pd.DataFrame(
                [{"Column": col, "Null Count": cnt} for col, cnt in col_nulls.items() if cnt > 0]
            )
            if not null_df.empty:
                null_df = null_df.sort_values("Null Count", ascending=False)
                fig_nulls = px.bar(
                    null_df,
                    x="Column",
                    y="Null Count",
                    text="Null Count",
                    color="Null Count",
                    color_continuous_scale="YlOrBr",
                    title="Missing Values Detected per Raw Shipment Column",
                )
                st.plotly_chart(style_plotly_fig(fig_nulls, 400), use_container_width=True)
            else:
                st.success("No null values detected in raw shipment columns.")

    st.markdown("#### Dataset-Level Validation Breakdown")
    breakdown_df = pd.DataFrame(
        [
            {
                "Dataset": "Shipments",
                "Input Rows": dq_report.get("shipments_input", 0),
                "Valid Rows": dq_report.get("valid_shipments", 0),
                "Duplicates Removed": dq_report.get("duplicate_shipments", 0),
                "Missing Value Rows": dq_report.get("missing_value_shipments", 0),
                "Invalid Rows": dq_report.get("invalid_shipments", 0),
            },
            {
                "Dataset": "Tracking Events",
                "Input Rows": dq_report.get("events_input", 0),
                "Valid Rows": dq_report.get("valid_events", 0),
                "Duplicates Removed": dq_report.get("duplicate_events", 0),
                "Missing Value Rows": dq_report.get("missing_value_events", 0),
                "Invalid Rows": dq_report.get("invalid_events", 0),
            },
        ]
    )
    st.dataframe(breakdown_df, use_container_width=True, hide_index=True)
