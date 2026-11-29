"""Coarse Indian city-centre presets loaded from data/india_city_presets.json."""
from __future__ import annotations

import json
import math
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path


@dataclass(frozen=True)
class CityPreset:
    city: str
    state: str
    latitude: float
    longitude: float


_FALLBACK_PRESETS: tuple[CityPreset, ...] = (
    CityPreset("Ahmedabad", "Gujarat", 23.0225, 72.5714),
    CityPreset("Bengaluru", "Karnataka", 12.9716, 77.5946),
    CityPreset("Chennai", "Tamil Nadu", 13.0827, 80.2707),
    CityPreset("Delhi", "Delhi", 28.6139, 77.2090),
    CityPreset("Hyderabad", "Telangana", 17.3850, 78.4867),
    CityPreset("Jaipur", "Rajasthan", 26.9124, 75.7873),
    CityPreset("Kochi", "Kerala", 9.9312, 76.2673),
    CityPreset("Kolkata", "West Bengal", 22.5726, 88.3639),
    CityPreset("Lucknow", "Uttar Pradesh", 26.8467, 80.9462),
    CityPreset("Mumbai", "Maharashtra", 19.0760, 72.8777),
    CityPreset("Patna", "Bihar", 25.5941, 85.1376),
    CityPreset("Pune", "Maharashtra", 18.5204, 73.8567),
    CityPreset("Thiruvananthapuram", "Kerala", 8.5241, 76.9366),
)


@lru_cache
def load_city_presets() -> tuple[CityPreset, ...]:
    """Load city-centre presets from repository data/india_city_presets.json."""
    repo_root = Path(__file__).resolve().parents[3]
    presets_path = repo_root / "data" / "india_city_presets.json"
    if not presets_path.is_file():
        return _FALLBACK_PRESETS
    try:
        raw = json.loads(presets_path.read_text(encoding="utf-8"))
        records = raw.get("records", [])
        parsed = [
            CityPreset(
                city=str(item["city"]),
                state=str(item["state"]),
                latitude=float(item["latitude"]),
                longitude=float(item["longitude"]),
            )
            for item in records
        ]
        return tuple(parsed) if parsed else _FALLBACK_PRESETS
    except (OSError, ValueError, KeyError, TypeError):
        return _FALLBACK_PRESETS


def resolve_coarse_display_name(latitude: float, longitude: float) -> str | None:
    """Return coarse city-centre label if coordinates are near a preset (~35 km), else None."""
    best_preset: CityPreset | None = None
    best_dist = float("inf")
    for preset in load_city_presets():
        dist = math.hypot(latitude - preset.latitude, longitude - preset.longitude)
        if dist < best_dist:
            best_dist = dist
            best_preset = preset
    if best_preset is not None and best_dist <= 0.35:
        return f"{best_preset.city}, {best_preset.state} (approximate city centre)"
    return None
