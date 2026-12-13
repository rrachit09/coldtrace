import pandas as pd
import numpy as np
import joblib
import json
import re

from pathlib import Path
from lightgbm import LGBMRegressor, early_stopping
from sklearn.metrics import (
    mean_absolute_error,
    mean_squared_error,
    r2_score
)

SENSORS = [
    "Front_Top",
    "Front_Middle",
    "Front_Bottom",
    "Middle_Top",
    "Middle_Middle",
    "Middle_Bottom",
    "Rear_Top",
    "Rear_Middle",
    "Rear_Bottom"
]

FEATURES = SENSORS + [
    "T_mean",
    "T_max_window",
    "T_min_window",
    "T_std",
    "coverage_points",
    "coverage_time"
]


def load_shipment(name):
    """Load a shipment (e.g. 's3') from data/ as .parquet or .csv.

    Matches any file whose name contains the shipment id as its own
    token (s3.parquet, train-s3.parquet, s3-00000-of-00001.parquet...).
    Parquet is preferred over CSV. Multiple shards are concatenated.
    """
    pattern = re.compile(rf"(^|[^a-z0-9]){name}([^a-z0-9]|$)")

    files = [
        p for p in Path("data").rglob("*")
        if p.suffix.lower() in (".parquet", ".csv")
        and pattern.search(p.stem.lower())
    ]

    parquet = sorted(p for p in files if p.suffix.lower() == ".parquet")
    csv = sorted(p for p in files if p.suffix.lower() == ".csv")
    chosen = parquet or csv

    if not chosen:
        found = sorted(
            str(p) for p in Path("data").rglob("*")
            if p.is_file()
        )
        raise FileNotFoundError(
            f"No parquet/csv file found for shipment '{name}' in data/. "
            f"Files present: {found}"
        )

    print(f"Loading {name}: {[p.name for p in chosen]}")

    frames = [
        pd.read_parquet(p) if p.suffix.lower() == ".parquet"
        else pd.read_csv(p)
        for p in chosen
    ]

    return pd.concat(frames, ignore_index=True)


def prepare_data(name):

    df = load_shipment(name)

    df["Time"] = pd.to_datetime(df["Time"])

    df = df.sort_values("Time").reset_index(drop=True)

    # Require a complete 30-minute interval.
    future_time = df["Time"].shift(-3)

    future_values = (
        df[SENSORS]
        .shift(-3)
        .mean(axis=1)
    )

    valid_interval = (
        future_time - df["Time"]
    ) == pd.Timedelta(minutes=30)

    # Require at least five future sensor readings.
    future_sensor_count = (
        df[SENSORS]
        .shift(-3)
        .notna()
        .sum(axis=1)
    )

    df["future_mean_temp"] = future_values

    df = df[
        valid_interval &
        (future_sensor_count >= 5)
    ].copy()

    df = df.dropna(
        subset=["future_mean_temp"]
    )

    return df


def main():

    Path("models").mkdir(exist_ok=True)
    Path("reports").mkdir(exist_ok=True)

    train_df = prepare_data("s3")

    test_frames = []

    for shipment in ["s1", "s2", "s4", "s5", "s6"]:

        test_frames.append(
            prepare_data(shipment)
        )

    test_df = pd.concat(
        test_frames,
        ignore_index=True
    )

    # Chronological training/validation split.
    split_index = int(len(train_df) * 0.8)

    train = train_df.iloc[:split_index]
    validation = train_df.iloc[split_index:]

    X_train = train[FEATURES]
    y_train = train["future_mean_temp"]

    X_val = validation[FEATURES]
    y_val = validation["future_mean_temp"]

    X_test = test_df[FEATURES]
    y_test = test_df["future_mean_temp"]

    model = LGBMRegressor(
        n_estimators=500,
        learning_rate=0.03,
        num_leaves=15,
        max_depth=6,
        random_state=42,
        verbosity=-1
    )

    print("Training LightGBM...")

    model.fit(
        X_train,
        y_train,
        eval_set=[(X_val, y_val)],
        callbacks=[
            early_stopping(
                stopping_rounds=30,
                verbose=False
            )
        ]
    )

    predictions = model.predict(X_test)

    metrics = {
        "MAE": float(
            mean_absolute_error(
                y_test, predictions
            )
        ),
        "RMSE": float(
            np.sqrt(
                mean_squared_error(
                    y_test, predictions
                )
            )
        ),
        "R2": float(
            r2_score(y_test, predictions)
        )
    }

    print("\nEvaluation results:")
    print(json.dumps(metrics, indent=4))

    joblib.dump(
        {
            "model": model,
            "features": FEATURES,
            "forecast_minutes": 30,
            "dataset": "cold-chain-strawberry-sensors"
        },
        "models/coldvault_model.pkl"
    )

    with open(
        "reports/metrics.json", "w"
    ) as file:
        json.dump(metrics, file, indent=4)

    print("\nModel saved successfully.")


if __name__ == "__main__":
    main()
