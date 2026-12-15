# Windows setup

## Install locally

For an end-user installation with no Python dependency, first build or obtain `garmin-personal-mcp.exe` and place it beside `install-garmin-mcp.cmd`. Then double-click `install-garmin-mcp.cmd`. The installer:

1. Copies the bundled EXE to `%LOCALAPPDATA%\GarminMcp`.
2. Opens a password-style window for the Garmin Personal API key.
3. Stores the key at `%USERPROFILE%\.config\garmin\connect-personal-api-key`.
4. Adds `garmin_personal_local` to `%USERPROFILE%\.codex\config.toml` when that file exists.

## Build the EXE

The build machine needs Python 3.12+ once. From this folder, double-click `build-exe.cmd`. It creates `garmin-personal-mcp.exe`; end users do not need Python.

Alternatively, push this project to GitHub and run the `Build Windows Garmin MCP` workflow from the Actions tab. Choose `Run workflow`, then download the `garmin-personal-mcp-windows` artifact. The workflow builds on a native Windows runner, so the Mac does not need a Windows installation.

The server reads original FIT laps and records by closing the temporary file before parsing it, which avoids Windows `Permission denied` errors caused by `NamedTemporaryFile` locks.

To change the key later, double-click `change-garmin-key.cmd`.

## Add it to Codex

Restart Codex after installation. The server should appear as `garmin_personal_local`. If you need to add it manually, add this to `%USERPROFILE%\.codex\config.toml`:

```toml
[mcp_servers.garmin_personal_local]
command = "C:/path/to/garmin-mcp/.venv/Scripts/python.exe"
args = ["-m", "garmin_mcp.server"]
```

Start a new Codex chat and ask: `Show my Garmin activities from the last 30 days.`

## Add it to ChatGPT Desktop

ChatGPT web cannot connect directly to a local MCP process. ChatGPT Desktop can use local MCP apps through a Desktop-only plugin. Create or import a plugin containing a local MCP app whose command is:

```text
C:\Users\YOUR_NAME\AppData\Local\GarminMcp\garmin-personal-mcp.exe
```

Install that plugin in ChatGPT Desktop, start a new chat, select the plugin or use its `@` mention, and ask for Garmin data. Local MCP plugins are not available in ChatGPT web or mobile. For a web chat, expose the server through a Secure MCP Tunnel or use a hosted HTTPS MCP endpoint.
