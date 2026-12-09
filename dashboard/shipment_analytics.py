"""PAGE 2: Shipment Analytics for LogiFlow."""

from __future__ import annotations

import pandas as pd
import plotly.express as px
import streamlit as st

from dashboard.styles import style_plotly_fig


def render_shipment_analytics_page(df: pd.DataFrame, events_df: pd.DataFrame) -> None:
    st.subheader("Shipment Analytics & AWB Tracking")
    st.markdown(
        '<p class="section-caption">Analyze status breakdowns, origin-destination corridors, city volumes, delivery attempts, and individual AWB journeys.</p>',
        unsafe_allow_html=True,
    )

    if df.empty:
        st.warning("No shipments match the selected sidebar filters.")
        return

    c1, c2 = st.columns(2)

    with c1:
        status_counts = df["shipment_status"].value_counts().reset_index()
        status_counts.columns = ["Status", "Count"]
        fig_status = px.bar(
            status_counts,
            x="Count",
            y="Status",
            orientation="h",
            text="Count",
            title="Shipment Status Breakdown",
            color="Status",
        )
        fig_status.update_layout(showlegend=False, yaxis={"categoryorder": "total ascending"})
        st.plotly_chart(style_plotly_fig(fig_status, 380), use_container_width=True)

    with c2:
        attempts_df = (
            df.groupby("delivery_attempts", as_index=False)
            .agg(
                Total=("shipment_id", "count"),
                Delivered=("is_delivered", "sum"),
                RTO=("is_rto", "sum"),
            )
        )
        attempts_melted = attempts_df.melt(
            id_vars="delivery_attempts",
            value_vars=["Total", "Delivered", "RTO"],
            var_name="Metric",
            value_name="Shipments",
        )
        fig_attempts = px.bar(
            attempts_melted,
            x="delivery_attempts",
            y="Shipments",
            color="Metric",
            barmode="group",
            title="Delivery Attempt Analysis",
        )
        fig_attempts.update_xaxes(title="Delivery Attempts", dtick=1)
        st.plotly_chart(style_plotly_fig(fig_attempts, 380), use_container_width=True)

    c3, c4 = st.columns(2)

    with c3:
        orig_vol = df["origin_city"].value_counts().rename_axis("City").reset_index(name="Origin")
        dest_vol = df["destination_city"].value_counts().rename_axis("City").reset_index(name="Destination")
        city_vol = pd.merge(orig_vol, dest_vol, on="City", how="outer").fillna(0)
        city_vol["Total"] = city_vol["Origin"] + city_vol["Destination"]
        city_vol = city_vol.sort_values("Total", ascending=False).head(12)
        city_melted = city_vol.melt(
            id_vars="City", value_vars=["Origin", "Destination"], var_name="Direction", value_name="Shipments"
        )
        fig_city = px.bar(
            city_melted,
            x="City",
            y="Shipments",
            color="Direction",
            barmode="group",
            title="Top Cities: Origin vs Destination Volume",
        )
        st.plotly_chart(style_plotly_fig(fig_city, 400), use_container_width=True)

    with c4:
        top_cities = df["origin_city"].value_counts().head(8).index.tolist()
        od_df = df[df["origin_city"].isin(top_cities) & df["destination_city"].isin(top_cities)]
        od_pivot = pd.crosstab(od_df["origin_city"], od_df["destination_city"])
        fig_heat = px.imshow(
            od_pivot,
            text_auto=True,
            aspect="auto",
            color_continuous_scale="Blues",
            title="Origin vs Destination Flow Matrix (Top 8 Cities)",
            labels=dict(x="Destination City", y="Origin City", color="Shipments"),
        )
        st.plotly_chart(style_plotly_fig(fig_heat, 400), use_container_width=True)

    st.markdown("---")
    st.markdown("#### Shipment Detail Search by AWB Number")

    sample_awbs = df["awb_number"].head(5).tolist()
    col_search, col_sample = st.columns([2, 1.5])
    with col_search:
        awb_query = st.text_input(
            "Enter AWB Number or Shipment ID",
            placeholder="e.g., LF1000000073 or SHP-100001",
        ).strip()
    with col_sample:
        selected_sample = st.selectbox(
            "Or pick a sample AWB from filtered results",
            options=["-- Select Sample AWB --"] + sample_awbs,
        )

    lookup_val = awb_query if awb_query else ("" if selected_sample.startswith("--") else selected_sample)

    if lookup_val:
        match = df[
            (df["awb_number"].str.upper() == lookup_val.upper())
            | (df["shipment_id"].str.upper() == lookup_val.upper())
        ]
        if match.empty:
            st.info(f"No shipment found matching `{lookup_val}` within the current filters.")
        else:
            row = match.iloc[0]
            m1, m2, m3, m4 = st.columns(4)
            m1.metric("AWB Number", row["awb_number"])
            m2.metric("Current Status", row["shipment_status"])
            m3.metric("Route", f"{row['origin_city']} → {row['destination_city']}")
            m4.metric("Service / Weight", f"{row['shipment_type']} | {row['weight']} kg")

            detail_cols = [
                "shipment_id",
                "awb_number",
                "customer_id",
                "origin_hub",
                "destination_hub",
                "booking_date",
                "expected_delivery_date",
                "actual_delivery_date",
                "delivery_attempts",
                "distance_km",
                "delivery_duration_hours",
                "delivery_delay_hours",
            ]
            st.dataframe(match[detail_cols], use_container_width=True, hide_index=True)

            ship_events = events_df[events_df["shipment_id"] == row["shipment_id"]].sort_values("event_timestamp")
            st.markdown(f"**Tracking Timeline ({len(ship_events)} events)**")
            if ship_events.empty:
                st.info("No tracking events recorded for this shipment.")
            else:
                st.dataframe(
                    ship_events[["event_timestamp", "event_status", "current_location", "hub_name", "remarks"]],
                    use_container_width=True,
                    hide_index=True,
                )

    st.markdown("#### Filterable Shipments Explorer")
    table_search = st.text_input("Filter table by City, Hub, Status, or AWB", "").strip().lower()
    display_df = df.copy()
    if table_search:
        mask = (
            display_df["awb_number"].str.lower().str.contains(table_search, na=False)
            | display_df["shipment_id"].str.lower().str.contains(table_search, na=False)
            | display_df["origin_city"].str.lower().str.contains(table_search, na=False)
            | display_df["destination_city"].str.lower().str.contains(table_search, na=False)
            | display_df["shipment_status"].str.lower().str.contains(table_search, na=False)
        )
        display_df = display_df[mask]

    st.dataframe(
        display_df[
            [
                "shipment_id",
                "awb_number",
                "origin_city",
                "destination_city",
                "shipment_type",
                "shipment_status",
                "booking_date",
                "delivery_attempts",
                "weight",
                "distance_km",
                "delivery_delay_hours",
            ]
        ].head(500),
        use_container_width=True,
        hide_index=True,
    )
