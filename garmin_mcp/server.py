from __future__ import annotations

import os
import io
import math
import pathlib
import tempfile
import zipfile
from datetime import date, datetime, timedelta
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


def _with_client() -> tuple[PersonalApiAuthenticator, GarminPersonalApiClient]:
    """Create an authenticated client; callers must close both objects."""
    api_key = resolve_api_key()
    authenticator = PersonalApiAuthenticator()
    token = authenticator.obtain_token(api_key)
    return authenticator, GarminPersonalApiClient(token.access_token)


def _fit_bytes(activity_id: int) -> tuple[bytes, str]:
    authenticator, client = _with_client()
    try:
        archive = client.download_activity(activity_id)
    finally:
        client.close()
        authenticator.close()
    with zipfile.ZipFile(io.BytesIO(archive)) as zipped:
        fit_name = next((name for name in zipped.namelist() if name.lower().endswith(".fit")), None)
        if fit_name is None:
            raise ValueError("Garmin activity archive did not contain a FIT file")
        return zipped.read(fit_name), pathlib.PurePosixPath(fit_name).name


def _json_value(value: Any) -> Any:
    if hasattr(value, "isoformat"):
        return value.isoformat()
    if isinstance(value, dict):
        return {key: _json_value(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_value(item) for item in value]
    return value


def _normalize_record(values: dict[str, Any]) -> dict[str, Any]:
    """Keep raw FIT fields and add human-friendly normalized aliases."""
    result = dict(values)
    lat = values.get("position_lat")
    lon = values.get("position_long")
    if lat is not None and lon is not None:
        result["gps"] = {
            "latitude": float(lat) * 180.0 / 2**31,
            "longitude": float(lon) * 180.0 / 2**31,
        }
    if values.get("enhanced_speed") is not None:
        result["speed_mps"] = values["enhanced_speed"]
        result["pace_s_per_km"] = (
            1000.0 / float(values["enhanced_speed"])
            if float(values["enhanced_speed"]) > 0 else None
        )
    elif values.get("speed") is not None:
        result["speed_mps"] = values["speed"]
    result["heart_rate_bpm"] = values.get("heart_rate")
    result["power_w"] = values.get("power")
    result["cadence_spm"] = values.get("cadence")
    result["elevation_m"] = values.get("enhanced_altitude", values.get("altitude"))
    return result


def _parse_fit(activity_id: int, include_records: bool = False, max_records: int = 5000) -> dict[str, Any]:
    fit_bytes, fit_name = _fit_bytes(activity_id)
    with tempfile.NamedTemporaryFile(suffix=".fit", delete=False) as fit_file:
        fit_path = fit_file.name
        fit_file.write(fit_bytes)
    try:
        fit = FitFile(fit_path)
        laps = []
        for number, message in enumerate(fit.get_messages("lap"), 1):
            values = {field.name: _json_value(field.value) for field in message.fields}
            distance = values.get("total_distance")
            timer_time = values.get("total_timer_time")
            pace = None
            if distance and timer_time:
                pace_seconds = float(timer_time) / float(distance) * 1000
                pace = f"{int(pace_seconds // 60)}:{int(round(pace_seconds % 60)):02d} /km"
            laps.append({
                "lap": number,
                "start_time": values.get("start_time"),
                "distance_m": round(distance, 1) if distance is not None else None,
                "timer_time_s": round(timer_time, 1) if timer_time is not None else None,
                "pace": pace,
                "average_heart_rate": values.get("avg_heart_rate"),
                "max_heart_rate": values.get("max_heart_rate"),
                "total_ascent_m": values.get("total_ascent"),
                "average_power_w": values.get("avg_power"),
                "average_running_cadence": values.get("avg_running_cadence"),
                "lap_trigger": values.get("lap_trigger"),
            })
        result: dict[str, Any] = {"fit_file": fit_name, "laps": laps}
        if include_records:
            records = []
            for message in fit.get_messages("record"):
                values = {field.name: _json_value(field.value) for field in message.fields}
                records.append(_normalize_record(values))
                if len(records) >= max_records:
                    break
            result["records"] = records
            result["records_truncated"] = len(records) >= max_records
        return result
    finally:
        try:
            os.unlink(fit_path)
        except FileNotFoundError:
            pass


def _api_get(path: str, params: dict[str, Any] | None = None) -> Any:
    authenticator, client = _with_client()
    try:
        return _json_value(client.get(path, params=params))
    finally:
        client.close()
        authenticator.close()


def _activities_range(start_date: str, end_date: str, activity_type: str | None = None) -> list[dict[str, Any]]:
    """Fetch all activity pages for a bounded date range."""
    start, end = _range(start_date, end_date, days=1)
    authenticator, client = _with_client()
    try:
        activities: list[dict[str, Any]] = []
        offset = 0
        while True:
            page = client.search_activities(
                start=offset, limit=100, start_date=start, end_date=end,
                activity_type=activity_type,
            )
            if not page:
                break
            activities.extend(_json_value(page))
            if len(page) < 100:
                break
            offset += len(page)
        return activities
    finally:
        client.close()
        authenticator.close()


def _activity_day(activity: dict[str, Any]) -> str:
    return str(activity.get("startTimeLocal") or activity.get("startTimeGMT"))[:10]


def _activity_load(activity: dict[str, Any]) -> float:
    value = activity.get("activityTrainingLoad")
    if value is not None:
        return float(value)
    # Transparent fallback when Garmin did not provide a load value.
    duration = float(activity.get("movingDuration") or activity.get("duration") or 0)
    hr = float(activity.get("averageHR") or 0)
    return duration / 60.0 * (hr / 100.0) if duration and hr else 0.0


def _fit_hr_zone_fallback(activity_id: int) -> dict[str, Any]:
    """Derive transparent HR buckets from FIT samples when Garmin omits the zone endpoint."""
    records = _parse_fit(activity_id, include_records=True, max_records=100000).get("records", [])
    samples = [(row.get("timestamp"), float(row["heart_rate_bpm"])) for row in records if row.get("heart_rate_bpm") is not None]
    if not samples:
        raise ValueError("FIT file did not contain heart-rate samples")
    values = [hr for _, hr in samples]
    observed_min = min(values)
    observed_max = max(values)
    thresholds = [round(observed_max * fraction) for fraction in (0.50, 0.60, 0.70, 0.80, 0.90)]
    seconds = {f"zone_{index}": 0.0 for index in range(1, 6)}
    for index, (_, hr) in enumerate(samples):
        duration = 1.0
        if index + 1 < len(samples) and samples[index + 1][0] and samples[index][0]:
            current = samples[index][0]
            following = samples[index + 1][0]
            if isinstance(current, str):
                current = datetime.fromisoformat(current.replace("Z", "+00:00"))
            if isinstance(following, str):
                following = datetime.fromisoformat(following.replace("Z", "+00:00"))
            delta = (following - current).total_seconds()
            if 0 < delta <= 10:
                duration = delta
        zone = 1 if hr < thresholds[0] else 2 if hr < thresholds[1] else 3 if hr < thresholds[2] else 4 if hr < thresholds[3] else 5
        seconds[f"zone_{zone}"] += duration
    return {
        "source": "fit_derived_observed_max",
        "activity_id": activity_id,
        "warning": "Garmin returned 404 and did not expose configured zone thresholds; buckets use 50/60/70/80/90% of observed activity max HR.",
        "observed_min_hr": round(observed_min, 1),
        "observed_max_hr": round(observed_max, 1),
        "thresholds_bpm": thresholds,
        "sample_count": len(samples),
        "seconds": {key: round(value, 1) for key, value in seconds.items()},
    }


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
def garmin_activity_history(
    start_date: str | None = None,
    end_date: str | None = None,
    days: int = 90,
    activity_type: str | None = None,
) -> Any:
    """Return all activities in a bounded history window, paginated beyond 100 items."""
    if days < 1 or days > 730:
        raise ValueError("days must be between 1 and 730")
    start, end = _range(start_date, end_date, days)
    return {
        "start_date": start,
        "end_date": end,
        "activities": _activities_range(start, end, activity_type),
    }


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
    return _parse_fit(activity_id)["laps"]


@server.tool()
def garmin_activity_records(activity_id: int, max_records: int = 5000) -> Any:
    """Return raw FIT record samples: timestamp, distance, speed, HR, power,
    cadence, elevation, GPS, and any available running-dynamics fields."""
    if activity_id < 1 or max_records < 1 or max_records > 100000:
        raise ValueError("activity_id must be positive and max_records must be 1..100000")
    return _parse_fit(activity_id, include_records=True, max_records=max_records)


@server.tool()
def garmin_activity_details(activity_id: int, max_chart_size: int = 10000) -> Any:
    """Return Garmin's activity time-series detail payload."""
    if activity_id < 1 or not 1 <= max_chart_size <= 100000:
        raise ValueError("activity_id must be positive and max_chart_size must be 1..100000")
    return _api_get(
        f"/activity-service/activity/{activity_id}/details",
        {"maxChartSize": max_chart_size, "maxPolylineSize": 0, "maxHeatMapSize": 2000},
    )


@server.tool()
def garmin_activity_hr_zones(activity_id: int) -> Any:
    """Return time spent in heart-rate zones for an activity."""
    if activity_id < 1:
        raise ValueError("activity_id must be positive")
    try:
        return _api_get(f"/activity-service/activity/{activity_id}/hrTimeInZones")
    except Exception as endpoint_error:
        try:
            activity = _call("get_activity", activity_id)
            zones = {
                f"zone_{index}": activity.get(f"hrTimeInZone_{index}")
                for index in range(1, 6)
                if activity.get(f"hrTimeInZone_{index}") is not None
            }
            if zones:
                return {"source": "activity_summary_fallback", "activity_id": activity_id, "seconds": zones}
        except Exception:
            pass
        try:
            return _fit_hr_zone_fallback(activity_id)
        except Exception:
            raise endpoint_error


@server.tool()
def garmin_sleep_hrv_history(start_date: str | None = None, end_date: str | None = None, days: int = 90) -> Any:
    """Return full Daily Sleep and Daily HRV payloads, including readings and baselines."""
    if days < 1 or days > 366:
        raise ValueError("days must be between 1 and 366")
    start, end = _range(start_date, end_date, days)
    start_day = date.fromisoformat(start)
    end_day = date.fromisoformat(end)
    authenticator, client = _with_client()
    try:
        history = []
        current = start_day
        while current <= end_day:
            day = current.isoformat()
            row: dict[str, Any] = {"date": day}
            try:
                row["sleep"] = _json_value(client.get_daily_sleep(day))
            except Exception as exc:
                row["sleep_error"] = str(exc)
            try:
                row["hrv"] = _json_value(client.get_daily_hrv(day))
            except Exception as exc:
                row["hrv_error"] = str(exc)
            history.append(row)
            current += timedelta(days=1)
        return {"start_date": start, "end_date": end, "days": history}
    finally:
        client.close()
        authenticator.close()


@server.tool()
def garmin_fitness_stats_local(start_date: str | None = None, end_date: str | None = None, days: int = 90) -> Any:
    """Compute daily, ISO-weekly and monthly fitness totals locally from activities."""
    if days < 1 or days > 730:
        raise ValueError("days must be between 1 and 730")
    start, end = _range(start_date, end_date, days)
    activities = _activities_range(start, end)
    daily: dict[str, dict[str, float]] = {}
    for activity in activities:
        day = _activity_day(activity)
        row = daily.setdefault(day, {"activities": 0, "distance_km": 0.0, "duration_min": 0.0, "calories": 0.0, "load": 0.0})
        row["activities"] += 1
        row["distance_km"] += float(activity.get("distance") or 0) / 1000.0
        row["duration_min"] += float(activity.get("movingDuration") or activity.get("duration") or 0) / 60.0
        row["calories"] += float(activity.get("calories") or 0)
        row["load"] += _activity_load(activity)
    for row in daily.values():
        row["distance_km"] = round(row["distance_km"], 3)
        for key in ("duration_min", "calories", "load"):
            row[key] = round(row[key], 2)

    weekly: dict[str, dict[str, float]] = {}
    monthly: dict[str, dict[str, float]] = {}
    for day, values in daily.items():
        parsed = date.fromisoformat(day)
        iso = parsed.isocalendar()
        week_key = f"{iso.year}-W{iso.week:02d}"
        month_key = day[:7]
        for key, bucket in ((week_key, weekly), (month_key, monthly)):
            row = bucket.setdefault(key, {"activities": 0, "distance_km": 0.0, "duration_min": 0.0, "calories": 0.0, "load": 0.0})
            for metric, value in values.items():
                row[metric] += value
    for bucket in (weekly, monthly):
        for row in bucket.values():
            row["distance_km"] = round(row["distance_km"], 3)
            for key in ("duration_min", "calories", "load"):
                row[key] = round(row[key], 2)
    return {"source": "local_activity_aggregation", "start_date": start, "end_date": end, "daily": daily, "weekly": weekly, "monthly": monthly, "activity_count": len(activities)}


@server.tool()
def garmin_training_load_history(start_date: str | None = None, end_date: str | None = None, days: int = 90) -> Any:
    """Compute independent 7-day acute load, 42-day chronic load and ratio.

    Load source is Garmin activityTrainingLoad when present. The EWMA model is
    intentionally explicit and reproducible; these are not Garmin-native scores.
    """
    if days < 1 or days > 730:
        raise ValueError("days must be between 1 and 730")
    start, end = _range(start_date, end_date, days)
    activities = _activities_range(start, end)
    first = date.fromisoformat(start)
    last = date.fromisoformat(end)
    by_day = {first + timedelta(days=i): 0.0 for i in range((last - first).days + 1)}
    for activity in activities:
        day = date.fromisoformat(_activity_day(activity))
        if day in by_day:
            by_day[day] += _activity_load(activity)
    acute = chronic = 0.0
    acute_alpha = 1.0 - math.exp(-1.0 / 7.0)
    chronic_alpha = 1.0 - math.exp(-1.0 / 42.0)
    rows = []
    for day, load in by_day.items():
        acute = acute + acute_alpha * (load - acute)
        chronic = chronic + chronic_alpha * (load - chronic)
        rows.append({"date": day.isoformat(), "daily_load": round(load, 2), "acute_load_7d": round(acute, 2), "chronic_load_42d": round(chronic, 2), "load_ratio": round(acute / chronic, 3) if chronic else None})
    return {"model": {"acute_days": 7, "chronic_days": 42, "source": "Garmin activityTrainingLoad with duration/HR fallback", "is_garmin_native": False}, "start_date": start, "end_date": end, "days": rows}


@server.tool()
def garmin_activity_polyline(activity_id: int) -> Any:
    """Return the full-resolution GPS polyline when Garmin exposes it."""
    if activity_id < 1:
        raise ValueError("activity_id must be positive")
    return _api_get(f"/activity-service/activity/{activity_id}/polyline/full-resolution/")


@server.tool()
def garmin_activity_weather(activity_id: int) -> Any:
    """Return weather conditions recorded for an activity."""
    if activity_id < 1:
        raise ValueError("activity_id must be positive")
    return _api_get(f"/activity-service/activity/{activity_id}/weather")


@server.tool()
def garmin_fitness_stats(start_date: str, end_date: str, aggregation: str = "daily", metric: str = "duration") -> Any:
    """Return Garmin fitness stats, falling back to local activity aggregation on HTTP 404."""
    start, end = _range(start_date, end_date, days=1)
    if aggregation not in {"daily", "weekly", "monthly"}:
        raise ValueError("aggregation must be daily, weekly, or monthly")
    if metric not in {"duration", "distance", "calories"}:
        raise ValueError("metric must be duration, distance, or calories")
    try:
        return _api_get("/fitnessstats-service/activity", {
            "aggregation": aggregation,
            "startDate": start,
            "endDate": end,
            "groupByActivityType": "true",
            "standardizedUnits": "true",
            "groupByParentActivityType": "false",
            "userFirstDay": "sunday",
            "metric": metric,
        })
    except Exception as endpoint_error:
        local = garmin_fitness_stats_local(start_date=start, end_date=end, days=1)
        local["garmin_endpoint_error"] = str(endpoint_error)
        local["requested_aggregation"] = aggregation
        local["requested_metric"] = metric
        return local


@server.tool()
def garmin_personal_records(include_history: bool = True) -> Any:
    """Return personal records and, optionally, their history."""
    profile = _call("get_user_profile_settings")
    display_name = profile.get("displayName") or profile.get("userName")
    if not display_name:
        raise ValueError("Garmin profile did not include a display name")
    return _api_get(
        f"/personalrecord-service/personalrecord/prs/{display_name}",
        {"includeHistory": str(include_history).lower()},
    )


@server.tool()
def garmin_profile_zones() -> Any:
    """Return configured heart-rate and power zones."""
    return {
        "heart_rate_zones": _api_get("/biometric-service/heartRateZones/"),
        "power_zones": _api_get("/biometric-service/powerZones/sports/all"),
    }


@server.tool()
def garmin_additional_health(calendar_date: str | None = None) -> Any:
    """Return additional daily health payloads: respiration, body battery and hydration."""
    target = _date(calendar_date or date.today().isoformat())
    result: dict[str, Any] = {"date": target, "available": {}, "unavailable": []}
    candidates = {
        "respiration": f"/wellness-service/wellness/daily/respiration/{target}",
        "body_battery_today": "/wellness-service/wellness/bodyBattery/messagingToday",
        "hydration": f"/usersummary-service/usersummary/hydration/allData/{target}",
        "fitness_age": f"/fitnessage-service/fitnessage/v2/{target}",
        "spo2": f"/wellness-service/wellness/daily/spo2acclimation/{target}",
    }
    for name, path in candidates.items():
        try:
            result["available"][name] = {"path": path, "data": _api_get(path)}
        except Exception as exc:
            result["unavailable"].append({"metric": name, "reason": str(exc)})
    return result


@server.tool()
def garmin_download_activity_fit(activity_id: int, output_path: str | None = None) -> Any:
    """Save the original Garmin FIT file locally and return its path."""
    if activity_id < 1:
        raise ValueError("activity_id must be positive")
    fit_bytes, fit_name = _fit_bytes(activity_id)
    target = pathlib.Path(output_path).expanduser() if output_path else pathlib.Path.cwd() / fit_name
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(fit_bytes)
    return {"path": str(target), "bytes": len(fit_bytes), "activity_id": activity_id}


@server.tool()
def garmin_performance_metrics(calendar_date: str | None = None) -> Any:
    """Read Garmin performance metrics when exposed by the account/device.

    Returns availability and raw responses for Training Readiness, Training
    Status, load metrics, lactate threshold, race predictions, and performance
    condition. Some fields are device/model dependent and may be unavailable.
    """
    target_date = _date(calendar_date or date.today().isoformat())
    candidates = {
        "training_readiness": [f"/metrics-service/metrics/trainingreadiness/{target_date}"],
        "training_status": [f"/metrics-service/metrics/trainingstatus/{target_date}", "/metrics-service/metrics/trainingstatus"],
        "load": [f"/metrics-service/metrics/trainingload/{target_date}", f"/metrics-service/metrics/load/{target_date}"],
        "lactate_threshold": [f"/metrics-service/metrics/lactatethreshold/{target_date}", "/metrics-service/metrics/lactatethreshold"],
        "race_predictions": [f"/metrics-service/metrics/racepredictions/{target_date}", f"/metrics-service/metrics/racepredictions"],
        "performance_condition": [f"/metrics-service/metrics/performancecondition/{target_date}"],
    }
    authenticator, client = _with_client()
    try:
        result: dict[str, Any] = {"date": target_date, "metrics": {}, "unavailable": []}
        for metric, paths in candidates.items():
            found = False
            for path in paths:
                try:
                    result["metrics"][metric] = {"path": path, "data": _json_value(client.get(path))}
                    found = True
                    break
                except Exception as exc:
                    last_error = str(exc)
            if not found:
                result["unavailable"].append({"metric": metric, "reason": last_error})
        return result
    finally:
        client.close()
        authenticator.close()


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
