"""Optional ML Extension Page: Delivery Delay Prediction (Scikit-learn)."""

from __future__ import annotations

import pandas as pd
import plotly.express as px
import streamlit as st

from dashboard.styles import render_kpi_card, style_plotly_fig
from ml.delay_prediction import predict_single_shipment, train_delay_model


@st.cache_resource(show_spinner="Training Scikit-learn Delay Prediction model...")
def _cached_train_model(shipments_df: pd.DataFrame, hub_stats: pd.DataFrame):
    return train_delay_model(shipments_df, hub_processing_stats=hub_stats)


def render_ml_prediction_page(
    shipments_df: pd.DataFrame,
    hubs_df: pd.DataFrame,
    hub_stats: pd.DataFrame,
) -> None:
    st.subheader("Delivery Delay Prediction (ML Extension)")
    st.markdown(
        '<p class="section-caption">Scikit-learn Random Forest classifier trained with strict train/test split and leak-free hub delay encoding. '
        "All metrics below are computed on the held-out 20% test set and kept separate from historical operational KPIs.</p>",
        unsafe_allow_html=True,
    )

    try:
        result = _cached_train_model(shipments_df, hub_stats)
    except Exception as exc:
        st.error(f"Could not train ML model: {exc}")
        return

    m = result.metrics
    k1, k2, k3, k4, k5 = st.columns(5)
    with k1:
        render_kpi_card("Test Accuracy", f"{m['accuracy'] * 100:.1f}%", f"n_test={result.test_size:,}", "info")
    with k2:
        render_kpi_card("Precision", f"{m['precision'] * 100:.1f}%", "Predicted delayed", "default")
    with k3:
        render_kpi_card("Recall", f"{m['recall'] * 100:.1f}%", "Actual delayed caught", "warning")
    with k4:
        render_kpi_card("F1 Score", f"{m['f1_score']:.3f}", "Balanced harmonic mean", "default")
    with k5:
        render_kpi_card("ROC-AUC", f"{m['roc_auc']:.3f}", f"n_train={result.train_size:,}", "success")

    st.markdown("---")
    c1, c2 = st.columns([1.3, 1])

    with c1:
        fig_fi = px.bar(
            result.feature_importances.sort_values("importance", ascending=True),
            x="importance",
            y="feature",
            orientation="h",
            title="Top 15 Predictive Features (Random Forest Importance)",
        )
        st.plotly_chart(style_plotly_fig(fig_fi, 420), use_container_width=True)

    with c2:
        cm_df = pd.DataFrame(
            result.confusion_matrix,
            index=["Actual On-Time", "Actual Delayed"],
            columns=["Pred On-Time", "Pred Delayed"],
        )
        fig_cm = px.imshow(
            cm_df,
            text_auto=True,
            color_continuous_scale="Blues",
            title="Test Set Confusion Matrix",
        )
        st.plotly_chart(style_plotly_fig(fig_cm, 420), use_container_width=True)

    st.markdown("---")
    st.markdown("#### Interactive Shipment Delay Risk Simulator")

    city_hub_map = dict(zip(hubs_df["city"], hubs_df["hub_name"]))
    cities = sorted(hubs_df["city"].unique().tolist())

    sc1, sc2, sc3, sc4 = st.columns(4)
    with sc1:
        origin_city = st.selectbox("Origin City", cities, index=0)
        dest_city = st.selectbox("Destination City", cities, index=min(1, len(cities) - 1))
    with sc2:
        shipment_type = st.selectbox("Shipment Type", ["Express", "Standard", "Surface", "Same-Day"])
        distance_km = st.number_input("Distance (km)", min_value=5.0, max_value=3500.0, value=950.0, step=50.0)
    with sc3:
        weight = st.number_input("Weight (kg)", min_value=0.2, max_value=30.0, value=2.5, step=0.5)
        attempts = st.selectbox("Delivery Attempts", [1, 2, 3], index=0)
    with sc4:
        booking_hour = st.slider("Booking Hour", 0, 23, 14)
        origin_hub = city_hub_map.get(origin_city, hubs_df["hub_name"].iloc[0])
        dest_hub = city_hub_map.get(dest_city, hubs_df["hub_name"].iloc[0])

    pred = predict_single_shipment(
        model_result=result,
        distance_km=distance_km,
        weight=weight,
        delivery_attempts=attempts,
        shipment_type=shipment_type,
        origin_city=origin_city,
        destination_city=dest_city,
        origin_hub=origin_hub,
        destination_hub=dest_hub,
        booking_hour=booking_hour,
    )

    prob_pct = pred["delay_probability"] * 100.0
    if pred["prediction"] == "Likely Delayed":
        st.warning(f"**Prediction: {pred['prediction']}** — Estimated delay probability: **{prob_pct:.1f}%** (Destination Hub: `{dest_hub}`)")
    else:
        st.success(f"**Prediction: {pred['prediction']}** — Estimated delay probability: **{prob_pct:.1f}%** (Destination Hub: `{dest_hub}`)")
