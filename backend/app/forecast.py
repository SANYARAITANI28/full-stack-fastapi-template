import csv
from pathlib import Path

DATA_FILE = Path(__file__).parent / "data" / "processed_pollution_data.csv"


def get_recent_aqi(city: str, n: int = 3) -> list[float]:
    """Return the last n AQI readings for a city from the dataset."""
    values: list[float] = []
    with open(DATA_FILE, newline="", encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            if row.get("City", "").strip().lower() == city.strip().lower():
                try:
                    values.append(float(row["AQI"]))
                except (KeyError, ValueError):
                    continue
    return values[-n:]


def forecast_aqi(city: str) -> float | None:
    """Baseline forecast: average of the last 3 readings.

    Returns None if the city has no data. In Stage 2 this function
    will be replaced by a call to the trained ML model.
    """
    recent = get_recent_aqi(city)
    if not recent:
        return None
    return sum(recent) / len(recent)