"""PAGE 1: Executive Overview for LogiFlow."""

from __future__ import annotations

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from dashboard.styles import render_kpi_card, style_plotly_fig


def render_overview_page(df: pd.DataFrame) -> None:
    st.subheader("Executive Overview")
    st.markdown(
        '<p class="section-caption">High-level operational KPIs, daily booking & delivery trends, and shipment status mix.</p>',
        unsafe_allow_html=True,
    )

    if df.empty:
        st.warning("No shipments match the selected sidebar filters. Adjust filters to view metrics.")
        return

    total_shipments = len(df)
    delivered_df = df[df["shipment_status"] == "Delivered"]
    delivered_count = len(delivered_df)
    delayed_count = int(delivered_df["is_delayed"].sum()) if delivered_count else 0
    delivery_success_rate = (delivered_count / total_shipments * 100.0) if total_shipments else 0.0
    avg_delivery_time = (
        float(delivered_df["delivery_duration_hours"].dropna().mean())
        if not delivered_df["delivery_duration_hours"].dropna().empty
        else 0.0
    )
    rto_count = int(df["is_rto"].sum())
    rto_rate = (rto_count / total_shipments * 100.0) if total_shipments else 0.0

    c1, c2, c3, c4, c5, c6 = st.columns(6)
    with c1:
        render_kpi_card("Total Shipments", f"{total_shipments:,}", "Filtered volume", "default")
    with c2:
        render_kpi_card("Delivered", f"{delivered_count:,}", "Completed orders", "success")
    with c3:
        render_kpi_card(
            "Delayed Shipments",
            f"{delayed_count:,}",
            f"{(delayed_count / delivered_count * 100.0) if delivered_count else 0.0:.1f}% of delivered",
            "warning",
        )
    with c4:
        render_kpi_card("Delivery Success", f"{delivery_success_rate:.1f}%", "Delivered / Total", "success")
    with c5:
        render_kpi_card("Avg Delivery Time", f"{avg_delivery_time:.1f} hrs", "Booking to POD", "info")
    with c6:
        render_kpi_card("RTO Rate", f"{rto_rate:.1f}%", f"{rto_count:,} RTO shipments", "danger")

    st.markdown("---")

    col_left, col_right = st.columns([1.45, 1])

    with col_left:
        daily = (
            df.assign(booking_day=df["booking_date"].dt.date)
            .groupby("booking_day", as_index=False)
            .agg(
                Total=("shipment_id", "count"),
                Delivered=("is_delivered", "sum"),
                Delayed=("is_delayed", "sum"),
            )
            .sort_values("booking_day")
        )
        fig_trend = go.Figure()
        fig_trend.add_trace(
            go.Scatter(
                x=daily["booking_day"],
                y=daily["Total"],
                mode="lines",
                name="Total Shipments",
                line=dict(width=2.5, color="#1E40AF"),
                fill="tozeroy",
                fillcolor="rgba(30, 64, 175, 0.08)",
            )
        )
        fig_trend.add_trace(
            go.Scatter(
                x=daily["booking_day"],
                y=daily["Delivered"],
                mode="lines",
                name="Delivered",
                line=dict(width=2, color="#10B981"),
            )
        )
        fig_trend.add_trace(
            go.Scatter(
                x=daily["booking_day"],
                y=daily["Delayed"],
                mode="lines",
                name="Delayed",
                line=dict(width=2, color="#F59E0B"),
            )
        )
        fig_trend.update_layout(
            title="Daily Shipment Trends",
            xaxis_title="Booking Date",
            yaxis_title="Shipments",
            hovermode="x unified",
        )
        st.plotly_chart(style_plotly_fig(fig_trend, 400), use_container_width=True)

    with col_right:
        status_dist = df["shipment_status"].value_counts().reset_index()
        status_dist.columns = ["shipment_status", "count"]
        fig_pie = px.pie(
            status_dist,
            names="shipment_status",
            values="count",
            hole=0.48,
            title="Shipment Status Distribution",
        )
        fig_pie.update_traces(textposition="inside", textinfo="percent+label")
        st.plotly_chart(style_plotly_fig(fig_pie, 400), use_container_width=True)

    st.markdown("#### Service Tier Performance Snapshot")
    tier_summary = (
        df.groupby("shipment_type", as_index=False)
        .agg(
            shipments=("shipment_id", "count"),
            delivered=("is_delivered", "sum"),
            delayed=("is_delayed", "sum"),
            rto=("is_rto", "sum"),
            avg_duration_hrs=("delivery_duration_hours", "mean"),
        )
    )
    tier_summary["delivery_rate_pct"] = (tier_summary["delivered"] / tier_summary["shipments"] * 100).round(2)
    tier_summary["avg_duration_hrs"] = tier_summary["avg_duration_hrs"].round(2)
    st.dataframe(tier_summary, use_container_width=True, hide_index=True)
