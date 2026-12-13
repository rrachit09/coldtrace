"""ColdVault Predict integration (display-only).
Any failure here yields status UNAVAILABLE; it never touches alerts or serial ingestion."""
import math
import statistics
import threading
import time

import config
import state

SENSORS = ["Front_Top", "Front_Middle", "Front_Bottom", "Middle_Top", "Middle_Middle",
           "Middle_Bottom", "Rear_Top", "Rear_Middle", "Rear_Bottom"]

_model_lock = threading.Lock()
_bundle = None
_model_error = None
_cache = {"ts": 0.0, "value": None}


def _load_model():
    """Lazy-load once. Only load a .pkl you trained yourself (joblib uses pickle)."""
    global _bundle, _model_error
    with _model_lock:
        if _bundle is not None or _model_error is not None:
            return _bundle
        try:
            import joblib
            import pandas  # noqa: F401
            bundle = joblib.load(config.MODEL_PATH)
            if "model" not in bundle or "features" not in bundle:
                raise ValueError("model file missing 'model'/'features'")
            _bundle = bundle
        except FileNotFoundError:
            _model_error = f"model file not found: {config.MODEL_PATH}"
        except Exception as e:
            _model_error = f"model failed to load: {e}"
        if _model_error:
            print(f"[Forecast disabled] {_model_error}")
        return _bundle


def _result(status, reason="", **extra):
    out = {"status": status, "reason": reason, "predicted": None, "current": None,
           "horizon_min": 30, "coverage": None, "window": None}
    out.update(extra)
    return out


def compute_forecast():
    try:
        bundle = _load_model()
        if bundle is None:
            return _result("UNAVAILABLE", _model_error or "model not loaded")

        now = time.time()
        with state.lock:
            window = [(t, v) for t, v in state.temp_history if now - t <= config.FORECAST_WINDOW_SEC]

        if len(window) < config.FORECAST_MIN_POINTS:
            return _result("WARMING UP", f"collecting data ({len(window)}/{config.FORECAST_MIN_POINTS} readings)")

        temps = [v for _, v in window]
        span = window[-1][0] - window[0][0]
        coverage = min(span / config.FORECAST_WINDOW_SEC, 1.0)
        current = temps[-1]
        stats = {"mean": statistics.fmean(temps), "max": max(temps), "min": min(temps),
                 "std": statistics.pstdev(temps), "n": len(temps), "span_min": round(span / 60, 1)}
        base = dict(current=current, coverage=round(coverage, 2), window=stats)

        if coverage < config.FORECAST_MIN_COVERAGE:
            return _result("INSUFFICIENT DATA",
                           f"window covers {span/60:.0f} of 60 min (need {config.FORECAST_MIN_COVERAGE*60:.0f}+)", **base)

        lo, hi = config.FORECAST_VALID_RANGE
        if stats["min"] < lo or stats["max"] > hi:
            return _result("OUT OF MODEL RANGE",
                           f"readings outside {lo:g} to {hi:g} C; the model would be extrapolating", **base)

        # One physical sensor, nine model positions: replicate the latest reading (indicative only).
        row = {name: current for name in SENSORS}
        row.update({"T_mean": stats["mean"], "T_max_window": stats["max"], "T_min_window": stats["min"],
                    "T_std": stats["std"], "coverage_points": 1.0, "coverage_time": coverage})

        import pandas as pd
        features = bundle["features"]
        missing = [f for f in features if f not in row]
        if missing:
            return _result("UNAVAILABLE", f"model expects unknown features: {missing}", **base)

        predicted = float(bundle["model"].predict(pd.DataFrame([row], columns=features))[0])
        if not math.isfinite(predicted):
            return _result("UNAVAILABLE", "model returned a non-finite value", **base)

        if predicted < config.TEMP_MIN:
            status = "PREDICTED LOW-TEMPERATURE EXCURSION"
        elif predicted > config.TEMP_MAX:
            status = "PREDICTED HIGH-TEMPERATURE EXCURSION"
        elif current < config.TEMP_MIN or current > config.TEMP_MAX:
            status = "CURRENT TEMPERATURE OUT OF RANGE (forecast returns to range)"
        else:
            status = "WITHIN CONFIGURED RANGE"
        return _result(status, "", predicted=round(predicted, 2), **base)
    except Exception as e:  # never let the forecast take anything else down
        print(f"[Forecast error] {e}")
        return _result("UNAVAILABLE", f"forecast error: {e}")


def get_forecast():
    """Cached wrapper. Must NOT be called while holding state.lock."""
    now = time.time()
    if _cache["value"] is None or now - _cache["ts"] >= config.FORECAST_CACHE_SEC:
        _cache["value"] = compute_forecast()
        _cache["ts"] = now
    return _cache["value"]
