from __future__ import annotations

import os
import io
import tempfile
import zipfile
from datetime import date, timedelta
from typing import Any

from garmin_personal_api import GarminPersonalApiClient, PersonalApiAuthenticator, resolve_api_key
from fitparse import FitFile
from mcp.server.fastmcp import FastMCP


server = FastMCP(
    "Garmin Connect",
    instructions=(
        "Read-only access to the connected user's Garmin Connect Personal API data. "
        "Use ISO dates (YYYY-MM-DD). Never expose credentials."
    ),
)


def _date(value: str) -> str:
    parsed = date.fromisoformat(value)
    return parsed.isoformat()


def _range(start_date: str | None, end_date: str | None, days: int) -> tuple[str, str]:
    end = date.today() if end_date is None else date.fromisoformat(end_date)
    start = end - timedelta(days=days - 1) if start_date is None else date.fromisoformat(start_date)
    if start > end:
        raise ValueError("start_date must not be after end_date")
    return start.isoformat(), end.isoformat()


def _call(method: str, *args: Any, **kwargs: Any) -> Any:
    api_key = resolve_api_key()
    with PersonalApiAuthenticator() as authenticator:
        token = authenticator.obtain_token(api_key)
    with GarminPersonalApiClient(token.access_token) as client:
        return getattr(client, method)(*args, **kwargs)


@server.tool()
def garmin_profile() -> Any:
    """Return the connected Garmin profile settings."""
    return _call("get_user_profile_settings")


@server.tool()
def garmin_activities(
    start_date: str | None = None,
    end_date: str | None = None,
    activity_type: str | None = None,
    limit: int = 20,
) -> Any:
    """List activities, optionally filtered by date and activity type."""
    if limit < 1 or limit > 100:
        raise ValueError("limit must be between 1 and 100")
    start = None if start_date is None else _date(start_date)
    end = None if end_date is None else _date(end_date)
    return _call(
        "search_activities",
        start=0,
        limit=limit,
        start_date=start,
        end_date=end,
        activity_type=activity_type,
    )


@server.tool()
def garmin_daily_summaries(
    start_date: str | None = None,
    end_date: str | None = None,
    days: int = 7,
) -> Any:
    """Return daily activity and wellness summaries for a date range."""
    start, end = _range(start_date, end_date, days)
    return _call("get_daily_summaries", start, end)


@server.tool()
def garmin_sleep(calendar_date: str) -> Any:
    """Return detailed sleep data for one date."""
    return _call("get_daily_sleep", _date(calendar_date))


@server.tool()
def garmin_activity_laps(activity_id: int) -> Any:
    """Return the original lap records saved by Garmin in the activity FIT file."""
    if activity_id < 1:
        raise ValueError("activity_id must be positive")
    api_key = resolve_api_key()
    with PersonalApiAuthenticator() as authenticator:
        token = authenticator.obtain_token(api_key)
    with GarminPersonalApiClient(token.access_token) as client:
        archive = client.download_activity(activity_id)
    with zipfile.ZipFile(io.BytesIO(archive)) as zipped:
        fit_name = next(name for name in zipped.namelist() if name.lower().endswith(".fit"))
        fit_bytes = zipped.read(fit_name)
    with tempfile.NamedTemporaryFile(suffix=".fit") as fit_file:
        fit_file.write(fit_bytes)
        fit_file.flush()
        laps = []
        for number, message in enumerate(FitFile(fit_file.name).get_messages("lap"), 1):
            values = {field.name: field.value for field in message.fields}
            distance = values.get("total_distance")
            timer_time = values.get("total_timer_time")
            pace = None
            if distance and timer_time:
                pace_seconds = float(timer_time) / float(distance) * 1000
                pace = f"{int(pace_seconds // 60)}:{int(round(pace_seconds % 60)):02d} /km"
            laps.append({
                "lap": number,
                "start_time": values.get("start_time").isoformat() if values.get("start_time") else None,
                "distance_m": round(distance, 1) if distance is not None else None,
                "timer_time_s": round(timer_time, 1) if timer_time is not None else None,
                "pace": pace,
                "average_heart_rate": values.get("avg_heart_rate"),
                "max_heart_rate": values.get("max_heart_rate"),
                "total_ascent_m": values.get("total_ascent"),
                "average_power_w": values.get("avg_power"),
                "lap_trigger": values.get("lap_trigger"),
            })
    return laps


@server.tool()
def garmin_health(
    metric: str,
    start_date: str | None = None,
    end_date: str | None = None,
    days: int = 7,
) -> Any:
    """Return a supported health metric for a date range.

    Supported metrics: steps, stress, hydration, body_battery, heart_rate,
    hrv, vo2_max, weight, sleep_summaries, and wellness_activity_summaries.
    """
    start, end = _range(start_date, end_date, days)
    ranged = {
        "steps": "get_daily_steps",
        "stress": "get_daily_stress",
        "hydration": "get_daily_hydration",
        "body_battery": "get_daily_body_battery",
        "hrv": "get_daily_hrv_summaries",
        "vo2_max": "get_daily_vo2_max",
        "weight": "get_weight_measurements",
        "sleep_summaries": "get_daily_sleep_summaries",
        "wellness_activity_summaries": "get_wellness_activity_summaries",
    }
    if metric in ranged:
        return _call(ranged[metric], start, end)
    if metric == "heart_rate":
        return {
            current_date: _call("get_daily_heart_rate", current_date)
            for current_date in (
                date.fromisoformat(start) + timedelta(days=offset)
                for offset in range((date.fromisoformat(end) - date.fromisoformat(start)).days + 1)
            )
        }
    raise ValueError(f"Unsupported metric: {metric}")


def main() -> None:
    if not os.environ.get("GARMIN_PERSONAL_API_KEY") and not os.path.exists(
        os.path.expanduser("~/.config/garmin/connect-personal-api-key")
    ):
        raise RuntimeError(
            "Set GARMIN_PERSONAL_API_KEY or create ~/.config/garmin/connect-personal-api-key"
        )
    server.run("stdio")


if __name__ == "__main__":
    main()
