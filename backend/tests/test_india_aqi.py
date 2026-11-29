"""Unit tests for strict India CPCB 2014 National AQI calculation methodology."""
from __future__ import annotations

from app.services.india_aqi import (
    PollutantAggregateInput,
    calculate_cpcb_aqi,
    categorize_cpcb_aqi,
    compute_sub_index,
)


def test_cpcb_breakpoint_sub_indices_all_pollutants() -> None:
    assert compute_sub_index("pm2_5", 60.0) == 100
    assert compute_sub_index("pm2_5", 120.0) == 300
    assert compute_sub_index("pm2_5", 350.0) == 441
    assert compute_sub_index("pm10", 100.0) == 100
    assert compute_sub_index("co", 2.0) == 100
    assert compute_sub_index("o3", 100.0) == 100
    assert compute_sub_index("pm2_5", -1.0) is None
    assert categorize_cpcb_aqi(45) == "Good"
    assert categorize_cpcb_aqi(180) == "Moderately polluted"
    assert categorize_cpcb_aqi(420) == "Severe"


def test_cpcb_aqi_rejects_insufficient_pollutants_missing_pm_and_forecasts() -> None:
    # Fewer than 3 pollutants -> not_available
    too_few = calculate_cpcb_aqi(
        [
            PollutantAggregateInput("pm2_5", 75.0, "µg/m³", 24.0, 20),
            PollutantAggregateInput("no2", 42.0, "µg/m³", 24.0, 20),
        ]
    )
    assert too_few.status == "not_available"
    assert too_few.aqi is None

    # 3 pollutants but neither PM2.5 nor PM10 -> not_available
    no_pm = calculate_cpcb_aqi(
        [
            PollutantAggregateInput("no2", 50.0, "µg/m³", 24.0, 20),
            PollutantAggregateInput("so2", 30.0, "µg/m³", 24.0, 20),
            PollutantAggregateInput("o3", 80.0, "µg/m³", 8.0, 8),
        ]
    )
    assert no_pm.status == "not_available"

    # Short instantaneous window (1h) -> not_available
    short_window = calculate_cpcb_aqi(
        [
            PollutantAggregateInput("pm2_5", 90.0, "µg/m³", 1.0, 1),
            PollutantAggregateInput("pm10", 140.0, "µg/m³", 1.0, 1),
            PollutantAggregateInput("no2", 50.0, "µg/m³", 1.0, 1),
        ]
    )
    assert short_window.status == "not_available"

    # Incomplete 24h hours (<16 valid hours) -> not_available
    low_hours = calculate_cpcb_aqi(
        [
            PollutantAggregateInput("pm2_5", 90.0, "µg/m³", 24.0, 10),
            PollutantAggregateInput("pm10", 140.0, "µg/m³", 24.0, 10),
            PollutantAggregateInput("no2", 50.0, "µg/m³", 24.0, 10),
        ]
    )
    assert low_hours.status == "not_available"

    # Model forecast data forbidden for official NAQI computation
    model_data = calculate_cpcb_aqi(
        [
            PollutantAggregateInput("pm2_5", 90.0, "µg/m³", 24.0, 20, source_kind="model_forecast"),
            PollutantAggregateInput("pm10", 140.0, "µg/m³", 24.0, 20, source_kind="model_forecast"),
            PollutantAggregateInput("no2", 50.0, "µg/m³", 24.0, 20, source_kind="model_forecast"),
        ]
    )
    assert model_data.status == "not_available"


def test_cpcb_aqi_valid_aggregation_selects_max_sub_index() -> None:
    res = calculate_cpcb_aqi(
        [
            PollutantAggregateInput("pm2_5", 90.0, "µg/m³", 24.0, 20),  # sub-index 200
            PollutantAggregateInput("pm10", 250.0, "µg/m³", 24.0, 20),  # sub-index 200
            PollutantAggregateInput("co", 10.0, "mg/m³", 8.0, 8),  # sub-index 200
            PollutantAggregateInput("no2", 180.0, "µg/m³", 24.0, 20),  # sub-index 200
            PollutantAggregateInput("o3", 250.0, "µg/m³", 8.0, 8),  # > 208 -> ~316 Very Poor
        ]
    )
    assert res.status == "calculated_cpcb_method"
    assert res.aqi is not None
    assert res.aqi > 250
    assert res.prominent_pollutant == "o3"
    assert res.category in {"Poor", "Very Poor"}
