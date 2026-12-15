# Garmin Personal MCP

A local, read-only MCP server for Garmin Connect's official Personal API. The API key never enters the chat: the MCP process reads it from an environment variable or Garmin's standard local key file.

## Setup

```sh
cd /Users/radix/IdeaProjects/garmin-mcp
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e .
```

For a one-step macOS setup that builds the server, opens a hidden API-key dialog, and adds a local MCP entry to Codex, run:

```sh
./setup_garmin_mcp.sh
```

To replace the key later, run:

```sh
./change_garmin_key.sh
```

Windows installers and key-rotation scripts are in `windows/`. Double-click `windows/install-garmin-mcp.cmd` to install the server and enter the key in a hidden Windows dialog.

Store the key in the environment:

```sh
export GARMIN_PERSONAL_API_KEY='your-key'
```

Or store it in `~/.config/garmin/connect-personal-api-key` with permissions `0600`.

## MCP configuration

Add this server to the MCP client configuration:

```json
{
  "mcpServers": {
    "garmin-personal": {
      "command": "/Users/radix/IdeaProjects/garmin-mcp/.venv/bin/python",
      "args": ["-m", "garmin_mcp.server"],
      "env": {
        "GARMIN_PERSONAL_API_KEY": "your-key"
      }
    }
  }
}
```

Prefer the key file when possible so the secret is not stored in the MCP configuration. Restart the MCP client after changing its configuration.

## Reusable build prompt

> Build a local, read-only Garmin Connect MCP server using Garmin's official Personal API client. Store the Personal API key only in a per-user secure key file, never in source code, chat, or MCP configuration. Support macOS and Windows installers: create `setup_garmin_mcp.sh` and `windows/install-garmin-mcp.ps1` plus double-clickable `.cmd` launchers. Each installer must create a Python 3.12+ virtual environment, install the project, open a hidden-answer GUI dialog for the key, save it securely, and add a local MCP server entry to the user's Codex configuration. Create matching key-rotation scripts. Expose read-only MCP tools for profile, activities, daily summaries, sleep, steps, stress, heart rate, HRV, Body Battery, VO2 max, weight, and wellness summaries. Document how to use the local server in Codex and ChatGPT Desktop, and explain that ChatGPT web requires a remote HTTPS endpoint or Secure MCP Tunnel. Validate syntax, imports, and MCP tool registration without printing secrets.

## Tools

- `garmin_profile`
- `garmin_activities`
- `garmin_daily_summaries`
- `garmin_sleep`
- `garmin_activity_laps`
- `garmin_activity_records` — raw FIT samples with normalized GPS, speed, pace, HR, power, cadence, elevation and running-dynamics fields when present
- `garmin_download_activity_fit` — saves the original FIT file locally
- `garmin_activity_details`, `garmin_activity_hr_zones`, `garmin_activity_polyline`, `garmin_activity_weather`
- `garmin_activity_history` — paginated activity history for up to 730 days
- `garmin_sleep_hrv_history` — full daily Sleep and HRV payloads, readings and baselines for up to 366 days
- `garmin_fitness_stats` and `garmin_fitness_stats_local` — daily, ISO-weekly and monthly totals, with local fallback when Garmin returns 404
- `garmin_training_load_history` — explicit local 7-day acute / 42-day chronic EWMA and load ratio
- `garmin_personal_records`, `garmin_profile_zones`
- `garmin_additional_health` — respiration, Body Battery, hydration, fitness age and SpO₂ when available
- `garmin_performance_metrics` — probes Training Readiness/Status, load, lactate threshold, race predictions and performance condition; unavailable metrics are reported explicitly
- `garmin_health`
