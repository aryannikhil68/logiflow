"""PAGE 4: Delivery Performance for LogiFlow."""

from __future__ import annotations

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from dashboard.styles import render_kpi_card, style_plotly_fig


def render_delivery_performance_page(df: pd.DataFrame) -> None:
    st.subheader("Delivery Performance & SLA Analytics")
    st.markdown(
        '<p class="section-caption">Track on-time vs delayed SLA compliance, delivery durations, first-attempt delivery success, and RTO trends.</p>',
        unsafe_allow_html=True,
    )

    if df.empty:
        st.warning("No shipments match the selected sidebar filters.")
        return

    delivered_df = df[df["shipment_status"] == "Delivered"].copy()
    delivered_count = len(delivered_df)
    delayed_count = int(delivered_df["is_delayed"].sum()) if delivered_count else 0
    ontime_count = delivered_count - delayed_count
    ontime_rate = (ontime_count / delivered_count * 100.0) if delivered_count else 0.0

    first_attempt_count = int(delivered_df["first_attempt_success"].sum()) if delivered_count else 0
    first_attempt_rate = (first_attempt_count / delivered_count * 100.0) if delivered_count else 0.0

    avg_dur = (
        float(delivered_df["delivery_duration_hours"].dropna().mean())
        if not delivered_df["delivery_duration_hours"].dropna().empty
        else 0.0
    )
    rto_count = int(df["is_rto"].sum())
    rto_rate = (rto_count / len(df) * 100.0) if len(df) else 0.0

    k1, k2, k3, k4 = st.columns(4)
    with k1:
        render_kpi_card(
            "On-Time Delivery Rate",
            f"{ontime_rate:.1f}%",
            f"{ontime_count:,} on-time / {delayed_count:,} delayed",
            "success",
        )
    with k2:
        render_kpi_card(
            "First-Attempt Success",
            f"{first_attempt_rate:.1f}%",
            f"{first_attempt_count:,} delivered on 1st attempt",
            "info",
        )
    with k3:
        render_kpi_card(
            "Avg Delivery Duration",
            f"{avg_dur:.1f} hrs",
            "Across delivered shipments",
            "default",
        )
    with k4:
        render_kpi_card(
            "RTO Impact",
            f"{rto_rate:.1f}%",
            f"{rto_count:,} RTO Initiated / Returned",
            "danger",
        )

    st.markdown("---")

    c1, c2 = st.columns(2)
    with c1:
        if delivered_count:
            sla_df = pd.DataFrame(
                {
                    "Category": ["On-Time Delivered", "Delayed Delivered"],
                    "Shipments": [ontime_count, delayed_count],
                }
            )
            fig_sla = px.pie(
                sla_df,
                names="Category",
                values="Shipments",
                hole=0.5,
                color="Category",
                color_discrete_map={
                    "On-Time Delivered": "#10B981",
                    "Delayed Delivered": "#EF4444",
                },
                title="On-Time vs Delayed Deliveries",
            )
            st.plotly_chart(style_plotly_fig(fig_sla, 380), use_container_width=True)
        else:
            st.info("No delivered shipments in the selected filter range.")

    with c2:
        if delivered_count:
            dur_by_type = (
                delivered_df.groupby("shipment_type", as_index=False)
                .agg(
                    avg_duration_hrs=("delivery_duration_hours", "mean"),
                    on_time_pct=("is_delayed", lambda s: (1 - s.mean()) * 100.0),
                )
            )
            fig_type = px.bar(
                dur_by_type,
                x="shipment_type",
                y="avg_duration_hrs",
                color="on_time_pct",
                color_continuous_scale="RdYlGn",
                text_auto=".1f",
                title="Avg Delivery Duration & On-Time % by Service Tier",
                labels={"shipment_type": "Service Tier", "avg_duration_hrs": "Avg Hours", "on_time_pct": "On-Time %"},
            )
            st.plotly_chart(style_plotly_fig(fig_type, 380), use_container_width=True)

    c3, c4 = st.columns(2)
    with c3:
        daily_perf = (
            delivered_df.assign(booking_day=delivered_df["booking_date"].dt.date)
            .groupby("booking_day", as_index=False)
            .agg(
                delivered=("shipment_id", "count"),
                delayed=("is_delayed", "sum"),
                avg_duration=("delivery_duration_hours", "mean"),
            )
            .sort_values("booking_day")
        )
        if not daily_perf.empty:
            daily_perf["ontime_pct"] = (
                (daily_perf["delivered"] - daily_perf["delayed"]) / daily_perf["delivered"] * 100.0
            ).round(2)
            fig_trend = go.Figure()
            fig_trend.add_trace(
                go.Scatter(
                    x=daily_perf["booking_day"],
                    y=daily_perf["ontime_pct"],
                    mode="lines",
                    name="On-Time %",
                    line=dict(color="#10B981", width=2.5),
                )
            )
            fig_trend.update_layout(
                title="Daily On-Time Delivery % Trend",
                xaxis_title="Booking Date",
                yaxis_title="On-Time Rate (%)",
                yaxis=dict(range=[0, 105]),
            )
            st.plotly_chart(style_plotly_fig(fig_trend, 380), use_container_width=True)

    with c4:
        rto_by_city = (
            df.groupby("destination_city", as_index=False)
            .agg(
                total=("shipment_id", "count"),
                rto=("is_rto", "sum"),
                first_attempt=("first_attempt_success", "sum"),
                delivered=("is_delivered", "sum"),
            )
        )
        rto_by_city["rto_pct"] = (rto_by_city["rto"] / rto_by_city["total"] * 100.0).round(2)
        top_rto = rto_by_city.sort_values("rto_pct", ascending=False).head(10)
        fig_rto = px.bar(
            top_rto,
            x="destination_city",
            y="rto_pct",
            color="rto",
            color_continuous_scale="Reds",
            text_auto=".1f",
            title="Top 10 Cities by RTO Percentage",
            labels={"destination_city": "Destination City", "rto_pct": "RTO %", "rto": "RTO Count"},
        )
        st.plotly_chart(style_plotly_fig(fig_rto, 380), use_container_width=True)
