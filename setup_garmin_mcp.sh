#!/bin/bash
set -euo pipefail

project_dir="$(cd "$(dirname "$0")" && pwd)"
config_file="${HOME}/.codex/config.toml"

cd "${project_dir}"
if [ ! -x "${project_dir}/.venv/bin/python" ]; then
  python3 -m venv .venv
fi
"${project_dir}/.venv/bin/python" -m pip install -e .
"${project_dir}/change_garmin_key.sh"

if [ -f "${config_file}" ] && ! grep -q '^\[mcp_servers\.garmin_personal_local\]' "${config_file}"; then
  cat >> "${config_file}" <<EOF

[mcp_servers.garmin_personal_local]
command = "${project_dir}/.venv/bin/python"
args = ["-m", "garmin_mcp.server"]
EOF
  printf 'Added garmin_personal_local to %s\n' "${config_file}"
else
  printf 'MCP config entry already exists or %s is missing.\n' "${config_file}"
fi

printf '%s\n' 'Setup complete. Restart Codex to load Garmin MCP tools.'
