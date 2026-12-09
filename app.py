"""
LogiFlow – Logistics Data Engineering & Intelligence Platform
Main Streamlit Application Entry Point.
"""

from __future__ import annotations

import streamlit as st

from config.settings import CANONICAL_STATUSES
from dashboard.data_loader import apply_shipment_filters, load_dashboard_data
from dashboard.data_quality import render_data_quality_page
from dashboard.delivery_performance import render_delivery_performance_page
from dashboard.hub_performance import render_hub_performance_page
from dashboard.ml_insights import render_ml_prediction_page
from dashboard.overview import render_overview_page
from dashboard.pipeline_monitoring import render_pipeline_monitoring_page
from dashboard.shipment_analytics import render_shipment_analytics_page
from dashboard.styles import inject_custom_css

st.set_page_config(
    page_title="LogiFlow – Logistics Data Engineering & Intelligence Platform",
    page_icon="🚚",
    layout="wide",
    initial_sidebar_state="expanded",
)


def main() -> None:
    inject_custom_css()

    st.title("LogiFlow – Logistics Data Engineering & Intelligence Platform")

    with st.spinner("Loading LogiFlow logistics intelligence warehouse..."):
        try:
            dataset = load_dashboard_data()
        except Exception as exc:
            st.error(f"Failed to load LogiFlow datasets: {exc}")
            st.stop()

    with st.sidebar:
        st.markdown("### LogiFlow Navigation")
        page = st.radio(
            "Select Dashboard Module",
            options=[
                "1. Executive Overview",
                "2. Shipment Analytics",
                "3. Hub Performance",
                "4. Delivery Performance",
                "5. Data Quality Monitoring",
                "6. Pipeline Monitoring",
                "7. Delay Prediction (ML)",
            ],
            label_visibility="collapsed",
        )

        st.markdown("---")
        if dataset.mode == "local":
            st.markdown('<span class="mode-badge-local">LOCAL MODE • MySQL Connected</span>', unsafe_allow_html=True)
        else:
            st.markdown('<span class="mode-badge-demo">DEMO MODE • Synthetic Dataset</span>', unsafe_allow_html=True)
        st.caption(dataset.mode_reason)

        st.markdown("---")
        st.markdown("### Global Filters")

        min_date = dataset.shipments["booking_date"].min().date()
        max_date = dataset.shipments["booking_date"].max().date()
        date_range = st.date_input(
            "Booking Date Range",
            value=(min_date, max_date),
            min_value=min_date,
            max_value=max_date,
        )

        all_cities = sorted(
            set(dataset.shipments["origin_city"].dropna().unique()).union(
                set(dataset.shipments["destination_city"].dropna().unique())
            )
        )
        selected_cities = st.multiselect("Cities (Origin or Destination)", options=all_cities, default=[])

        available_statuses = [
            s for s in CANONICAL_STATUSES if s in set(dataset.shipments["shipment_status"].unique())
        ]
        selected_statuses = st.multiselect("Shipment Status", options=available_statuses, default=[])

        all_hubs = sorted(dataset.hubs["hub_name"].dropna().unique().tolist())
        selected_hubs = st.multiselect("Hubs (Origin or Destination)", options=all_hubs, default=[])

        st.markdown("---")
        st.caption(
            "Disclaimer: All shipment, hub, and tracking datasets are 100% synthetic "
            "for portfolio demonstration and do not represent any company's internal data."
        )

    filtered_shipments = apply_shipment_filters(
        dataset.shipments,
        date_range=date_range if isinstance(date_range, tuple) else (min_date, max_date),
        selected_cities=selected_cities,
        selected_statuses=selected_statuses,
        selected_hubs=selected_hubs,
    )

    if page.startswith("1."):
        render_overview_page(filtered_shipments)
    elif page.startswith("2."):
        render_shipment_analytics_page(filtered_shipments, dataset.tracking_events)
    elif page.startswith("3."):
        render_hub_performance_page(filtered_shipments, dataset.hubs, dataset.hub_processing_stats)
    elif page.startswith("4."):
        render_delivery_performance_page(filtered_shipments)
    elif page.startswith("5."):
        render_data_quality_page(dataset.data_quality_report, dataset.etl_runs)
    elif page.startswith("6."):
        render_pipeline_monitoring_page(dataset.etl_runs, dataset.mode)
    elif page.startswith("7."):
        render_ml_prediction_page(dataset.shipments, dataset.hubs, dataset.hub_processing_stats)


if __name__ == "__main__":
    main()
