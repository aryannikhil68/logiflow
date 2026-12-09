"""PAGE 3: Hub Performance for LogiFlow."""

from __future__ import annotations

import pandas as pd
import plotly.express as px
import streamlit as st

from dashboard.styles import render_kpi_card, style_plotly_fig


def render_hub_performance_page(
    df: pd.DataFrame,
    hubs_df: pd.DataFrame,
    hub_processing_stats: pd.DataFrame,
) -> None:
    st.subheader("Hub Performance & Capacity Intelligence")
    st.markdown(
        '<p class="section-caption">Evaluate sortation hub throughput, average event processing dwell times, delivery rates, and delay bottlenecks.</p>',
        unsafe_allow_html=True,
    )

    if df.empty:
        st.warning("No shipments match the selected sidebar filters.")
        return

    hub_agg = (
        df.groupby("destination_hub", as_index=False)
        .agg(
            total_shipments=("shipment_id", "count"),
            delivered_shipments=("is_delivered", "sum"),
            delayed_shipments=("is_delayed", "sum"),
            rto_shipments=("is_rto", "sum"),
            avg_delivery_hours=("delivery_duration_hours", "mean"),
        )
        .rename(columns={"destination_hub": "hub_name"})
    )

    hub_perf = pd.merge(hubs_df, hub_agg, on="hub_name", how="left").fillna(0)
    if not hub_processing_stats.empty:
        hub_perf = pd.merge(
            hub_perf,
            hub_processing_stats[["hub_name", "avg_processing_hours", "events_processed"]],
            on="hub_name",
            how="left",
        ).fillna(0)
    else:
        hub_perf["avg_processing_hours"] = 0.0
        hub_perf["events_processed"] = 0

    hub_perf["delivery_rate_pct"] = (
        hub_perf["delivered_shipments"] / hub_perf["total_shipments"].replace(0, pd.NA) * 100
    ).fillna(0).round(2)
    hub_perf["delay_rate_pct"] = (
        hub_perf["delayed_shipments"] / hub_perf["delivered_shipments"].replace(0, pd.NA) * 100
    ).fillna(0).round(2)
    hub_perf["avg_delivery_hours"] = hub_perf["avg_delivery_hours"].round(2)
    hub_perf["avg_processing_hours"] = hub_perf["avg_processing_hours"].round(2)

    active_hubs = hub_perf[hub_perf["total_shipments"] > 0]
    busiest_hub = active_hubs.sort_values("total_shipments", ascending=False).iloc[0] if not active_hubs.empty else None
    highest_delay_hub = active_hubs.sort_values("delay_rate_pct", ascending=False).iloc[0] if not active_hubs.empty else None
    fastest_hub = active_hubs.sort_values("avg_processing_hours", ascending=True).iloc[0] if not active_hubs.empty else None

    k1, k2, k3, k4 = st.columns(4)
    with k1:
        render_kpi_card("Active Hubs", f"{len(active_hubs)}", f"Of {len(hubs_df)} total network hubs", "info")
    with k2:
        if busiest_hub is not None:
            render_kpi_card(
                "Highest Volume Hub",
                busiest_hub["city"],
                f"{int(busiest_hub['total_shipments']):,} shipments",
                "default",
            )
    with k3:
        if fastest_hub is not None:
            render_kpi_card(
                "Fastest Hub Dwell",
                f"{fastest_hub['avg_processing_hours']:.1f} hrs",
                fastest_hub["city"],
                "success",
            )
    with k4:
        if highest_delay_hub is not None:
            render_kpi_card(
                "Highest Delay Hub",
                f"{highest_delay_hub['delay_rate_pct']:.1f}%",
                highest_delay_hub["city"],
                "danger",
            )

    st.markdown("---")

    c1, c2 = st.columns(2)
    with c1:
        fig_vol = px.bar(
            active_hubs.sort_values("total_shipments", ascending=True),
            x="total_shipments",
            y="hub_name",
            orientation="h",
            color="delay_rate_pct",
            color_continuous_scale="RdYlGn_r",
            title="Hub-wise Shipment Volume & Delay Rate (%)",
            labels={"total_shipments": "Shipments", "hub_name": "Hub", "delay_rate_pct": "Delay %"},
        )
        st.plotly_chart(style_plotly_fig(fig_vol, 480), use_container_width=True)

    with c2:
        fig_proc = px.bar(
            active_hubs.sort_values("avg_processing_hours", ascending=False),
            x="city",
            y="avg_processing_hours",
            color="avg_processing_hours",
            color_continuous_scale="Blues",
            title="Average Hub Processing / Dwell Time (Hours)",
            labels={"city": "City", "avg_processing_hours": "Avg Processing Hours"},
        )
        st.plotly_chart(style_plotly_fig(fig_proc, 480), use_container_width=True)

    c3, c4 = st.columns(2)
    with c3:
        fig_scatter = px.scatter(
            active_hubs,
            x="total_shipments",
            y="delay_rate_pct",
            size="capacity",
            color="delivery_rate_pct",
            hover_name="hub_name",
            color_continuous_scale="Viridis",
            title="Hub Comparison: Volume vs Delay Rate (Bubble = Capacity)",
            labels={"total_shipments": "Total Shipments", "delay_rate_pct": "Delay Rate (%)"},
        )
        st.plotly_chart(style_plotly_fig(fig_scatter, 400), use_container_width=True)

    with c4:
        fig_delayed = px.bar(
            active_hubs.sort_values("delayed_shipments", ascending=False).head(10),
            x="city",
            y=["delivered_shipments", "delayed_shipments", "rto_shipments"],
            barmode="group",
            title="Top 10 Hubs: Delivered vs Delayed vs RTO",
        )
        st.plotly_chart(style_plotly_fig(fig_delayed, 400), use_container_width=True)

    st.markdown("#### Hub Performance Scorecard")
    hub_search = st.text_input("Search hub by name, city, or state", "").strip().lower()
    table_df = active_hubs.copy()
    if hub_search:
        table_df = table_df[
            table_df["hub_name"].str.lower().str.contains(hub_search)
            | table_df["city"].str.lower().str.contains(hub_search)
            | table_df["state"].str.lower().str.contains(hub_search)
        ]

    st.dataframe(
        table_df[
            [
                "hub_id",
                "hub_name",
                "city",
                "state",
                "capacity",
                "total_shipments",
                "delivered_shipments",
                "delayed_shipments",
                "delivery_rate_pct",
                "delay_rate_pct",
                "avg_processing_hours",
                "avg_delivery_hours",
            ]
        ].sort_values("total_shipments", ascending=False),
        use_container_width=True,
        hide_index=True,
    )
