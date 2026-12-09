"""Delivery Delay Prediction Model for LogiFlow (Scikit-learn)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List

import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import (
    accuracy_score,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
)
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler


@dataclass
class DelayPredictionResult:
    pipeline: Pipeline
    metrics: Dict[str, float]
    confusion_matrix: List[List[int]]
    feature_importances: pd.DataFrame
    origin_hub_delay_map: Dict[str, float]
    dest_hub_delay_map: Dict[str, float]
    hub_dwell_map: Dict[str, float]
    global_delay_rate: float
    global_dwell_hours: float
    train_size: int
    test_size: int


def _prepare_base_features(shipments_df: pd.DataFrame) -> pd.DataFrame:
    df = shipments_df[shipments_df["shipment_status"] == "Delivered"].copy()
    df["booking_date"] = pd.to_datetime(df["booking_date"])
    df["booking_hour"] = df["booking_date"].dt.hour
    df["booking_dayofweek"] = df["booking_date"].dt.dayofweek
    return df


def train_delay_model(
    shipments_df: pd.DataFrame,
    hub_processing_stats: pd.DataFrame | None = None,
    test_size: float = 0.2,
    random_state: int = 42,
) -> DelayPredictionResult:
    df = _prepare_base_features(shipments_df)
    if len(df) < 100:
        raise ValueError("Not enough delivered shipments to train delay prediction model.")

    y = df["is_delayed"].astype(int)
    X_raw = df[
        [
            "distance_km",
            "weight",
            "delivery_attempts",
            "shipment_type",
            "origin_city",
            "destination_city",
            "origin_hub",
            "destination_hub",
            "booking_hour",
            "booking_dayofweek",
        ]
    ].copy()

    X_train_raw, X_test_raw, y_train, y_test = train_test_split(
        X_raw, y, test_size=test_size, random_state=random_state, stratify=y
    )

    train_with_target = X_train_raw.copy()
    train_with_target["is_delayed"] = y_train.values
    global_delay_rate = float(y_train.mean())

    origin_hub_delay_map = (
        train_with_target.groupby("origin_hub")["is_delayed"].mean().to_dict()
    )
    dest_hub_delay_map = (
        train_with_target.groupby("destination_hub")["is_delayed"].mean().to_dict()
    )

    if hub_processing_stats is not None and not hub_processing_stats.empty:
        hub_dwell_map = dict(
            zip(hub_processing_stats["hub_name"], hub_processing_stats["avg_processing_hours"])
        )
        global_dwell = float(hub_processing_stats["avg_processing_hours"].mean())
    else:
        hub_dwell_map = {}
        global_dwell = 8.0

    def _enrich_features(frame: pd.DataFrame) -> pd.DataFrame:
        out = frame.copy()
        out["origin_hub_hist_delay"] = (
            out["origin_hub"].map(origin_hub_delay_map).fillna(global_delay_rate)
        )
        out["dest_hub_hist_delay"] = (
            out["destination_hub"].map(dest_hub_delay_map).fillna(global_delay_rate)
        )
        out["dest_hub_avg_dwell_hrs"] = (
            out["destination_hub"].map(hub_dwell_map).fillna(global_dwell)
        )
        return out.drop(columns=["origin_hub", "destination_hub"])

    X_train = _enrich_features(X_train_raw)
    X_test = _enrich_features(X_test_raw)

    numeric_cols = [
        "distance_km",
        "weight",
        "delivery_attempts",
        "booking_hour",
        "booking_dayofweek",
        "origin_hub_hist_delay",
        "dest_hub_hist_delay",
        "dest_hub_avg_dwell_hrs",
    ]
    categorical_cols = ["shipment_type", "origin_city", "destination_city"]

    preprocessor = ColumnTransformer(
        transformers=[
            ("num", StandardScaler(), numeric_cols),
            ("cat", OneHotEncoder(handle_unknown="ignore"), categorical_cols),
        ]
    )

    clf = RandomForestClassifier(
        n_estimators=160,
        max_depth=12,
        min_samples_leaf=8,
        class_weight="balanced",
        random_state=random_state,
        n_jobs=-1,
    )

    pipeline = Pipeline(steps=[("preprocessor", preprocessor), ("classifier", clf)])
    pipeline.fit(X_train, y_train)

    y_pred = pipeline.predict(X_test)
    y_prob = pipeline.predict_proba(X_test)[:, 1]

    metrics = {
        "accuracy": round(float(accuracy_score(y_test, y_pred)), 4),
        "precision": round(float(precision_score(y_test, y_pred, zero_division=0)), 4),
        "recall": round(float(recall_score(y_test, y_pred, zero_division=0)), 4),
        "f1_score": round(float(f1_score(y_test, y_pred, zero_division=0)), 4),
        "roc_auc": round(float(roc_auc_score(y_test, y_prob)), 4),
    }

    cm = confusion_matrix(y_test, y_pred).tolist()

    feature_names = pipeline.named_steps["preprocessor"].get_feature_names_out()
    importances = pipeline.named_steps["classifier"].feature_importances_
    fi_df = (
        pd.DataFrame({"feature": feature_names, "importance": importances})
        .sort_values("importance", ascending=False)
        .head(15)
        .reset_index(drop=True)
    )
    fi_df["feature"] = fi_df["feature"].str.replace("num__", "").str.replace("cat__", "")

    return DelayPredictionResult(
        pipeline=pipeline,
        metrics=metrics,
        confusion_matrix=cm,
        feature_importances=fi_df,
        origin_hub_delay_map=origin_hub_delay_map,
        dest_hub_delay_map=dest_hub_delay_map,
        hub_dwell_map=hub_dwell_map,
        global_delay_rate=global_delay_rate,
        global_dwell_hours=global_dwell,
        train_size=len(X_train),
        test_size=len(X_test),
    )


def predict_single_shipment(
    model_result: DelayPredictionResult,
    distance_km: float,
    weight: float,
    delivery_attempts: int,
    shipment_type: str,
    origin_city: str,
    destination_city: str,
    origin_hub: str,
    destination_hub: str,
    booking_hour: int = 14,
    booking_dayofweek: int = 2,
) -> Dict[str, float | str]:
    sample = pd.DataFrame(
        [
            {
                "distance_km": distance_km,
                "weight": weight,
                "delivery_attempts": delivery_attempts,
                "shipment_type": shipment_type,
                "origin_city": origin_city,
                "destination_city": destination_city,
                "booking_hour": booking_hour,
                "booking_dayofweek": booking_dayofweek,
                "origin_hub_hist_delay": model_result.origin_hub_delay_map.get(
                    origin_hub, model_result.global_delay_rate
                ),
                "dest_hub_hist_delay": model_result.dest_hub_delay_map.get(
                    destination_hub, model_result.global_delay_rate
                ),
                "dest_hub_avg_dwell_hrs": model_result.hub_dwell_map.get(
                    destination_hub, model_result.global_dwell_hours
                ),
            }
        ]
    )
    prob = float(model_result.pipeline.predict_proba(sample)[0][1])
    label = "Likely Delayed" if prob >= 0.5 else "Likely On-Time"
    return {"delay_probability": round(prob, 4), "prediction": label}
