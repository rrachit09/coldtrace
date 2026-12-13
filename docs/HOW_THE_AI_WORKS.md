# How the AI in ColdVault Predict Works

## 1. The problem

A refrigerated shipment has 9 temperature sensors. Alarms that fire only when a limit is already crossed are *reactive*. This project is *predictive*: given the last hour of readings, it estimates the **average temperature 30 minutes from now**, so a problem can be flagged before it happens.

This is a **regression** task (predicting a number), not classification.

## 2. The pipeline

```
Sensor data (10-min samples)
        |
        v
  Feature vector (15 numbers)
        |
        v
  LightGBM model  --->  predicted temperature in 30 min
        |
        v
  Compare with limits (0 C to 4 C)  --->  status / warning
```

## 3. The data

Each row is one observation time for one shipment:

- 9 sensor readings (front/middle/rear x top/middle/bottom)
- Window statistics over the previous hour: mean, max, min, standard deviation
- Coverage indicators: how complete the sensor data was (points and time)

Six shipments exist (S1–S6). Each is a separate refrigerated trip.

## 4. Building the answer key (the target)

Machine learning needs examples with known answers. For every row at time *t*, the answer is the mean of the sensors **3 rows later** (3 x 10 min = 30 min):

```
future_mean_temp(t) = mean( sensors at t + 30 min )
```

Rows are kept only if:

- the gap really is exactly 30 minutes (no missing timestamps), and
- at least 5 of the 9 future sensors have readings.

Rows near the end of a shipment have no future, so they are dropped.

**No leakage:** the model never receives future risk labels or future statistics as inputs. If it did, it would "cheat" and look far more accurate than it truly is.

## 5. The model: LightGBM (gradient-boosted decision trees)

A decision tree asks a chain of yes/no questions about the features ("is T_max_window above 3.8? is Rear_Top above 3.2?") and ends at a predicted number.

One tree is weak. **Gradient boosting** builds many trees in sequence:

1. Tree 1 makes a rough prediction.
2. Tree 2 is trained to predict tree 1's *errors* (residuals).
3. Tree 3 corrects what is still wrong, and so on.
4. The final prediction is the sum of all trees' contributions.

Settings used:

| Setting | Value | Meaning |
|---|---|---|
| n_estimators | 500 | Maximum number of trees |
| learning_rate | 0.03 | Each tree contributes a small step, which reduces overfitting |
| num_leaves | 15 | Limits how complex each tree can be |
| max_depth | 6 | Limits how deep each tree can go |
| early stopping | 30 rounds | Stop adding trees when validation error stops improving |

## 6. Training and honest evaluation

- **Train:** the first 80% of shipment S3 (in time order).
- **Validate:** the last 20% of S3. The model checks its error here after each tree; when it stops improving for 30 rounds, training stops (*early stopping*).
- **Test:** shipments S1, S2, S4, S5, S6, which the model never saw at all.

Splitting by time, and testing on whole unseen shipments, avoids overlapping windows leaking between training and testing. A random row split would give inflated scores, because neighbouring rows are nearly identical.

### Metrics

- **MAE:** average error in °C. Easiest to interpret ("off by 0.3 °C on average").
- **RMSE:** like MAE but punishes large misses more.
- **R²:** fraction of variance explained. A high R² can still hide a useless model: if temperature barely changes in 30 minutes, "predict the current value" already scores a high R². Always compare against that simple baseline and look at MAE.

## 7. Making a prediction

1. Build the 15-feature vector.
2. Every tree votes a small adjustment; the sum is the forecast.
3. The dashboard compares the forecast and the current average with the limits and picks a status:

| Condition | Status |
|---|---|
| Coverage below 0.5 | INSUFFICIENT DATA |
| Forecast below 0 °C | PREDICTED LOW-TEMPERATURE EXCURSION |
| Forecast above 4 °C | PREDICTED HIGH-TEMPERATURE EXCURSION |
| Current average already outside limits | CURRENT TEMPERATURE ABOVE/BELOW LIMIT |
| Otherwise | WITHIN CONFIGURED RANGE |

## 8. Why the odd screenshot result happened

With average 7.5 °C but max 4.0 °C and min 2.0 °C, the inputs were impossible: a window's average cannot exceed its maximum. Tree models cannot extrapolate. They only reproduce patterns from training data, so with inputs unlike anything seen, the answer is arbitrary. The dashboard now rejects such inputs.

## 9. Limitations (be honest in a demo)

- Trained on **strawberry** shipments from one dataset. It may not generalise to other cargo, vehicles or climates.
- It only knows the past hour. Events such as door openings, compressor failures or sun exposure are invisible to it.
- The dashboard sliders are a simplification (all 9 sensors set equal). Real use needs a true one-hour sensor window.
- A forecast is an estimate, not a guarantee. Keep the hardware threshold alarms as the safety layer.
- The 0–4 °C limits are demo values, not validated regulatory limits.

## 10. Ways to improve

Multi-horizon forecasts (30/60/120 min), humidity and door-event inputs, lag and trend features (temperature change per 10 minutes), SHAP explanations to show which sensors drove a forecast, and a comparison against a naive "no change" baseline.
