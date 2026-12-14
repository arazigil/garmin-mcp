#!/bin/bash
set -euo pipefail

key_dir="${HOME}/.config/garmin"
key_file="${key_dir}/connect-personal-api-key"

if command -v osascript >/dev/null 2>&1; then
  key="$(osascript <<'APPLESCRIPT'
display dialog "Enter your Garmin Personal API key:" default answer "" with hidden answer buttons {"Cancel", "Save"} default button "Save" with title "Garmin MCP"
text returned of result
APPLESCRIPT
)"
else
  printf 'Enter your Garmin Personal API key: '
  read -r key
fi

if [ -z "${key}" ]; then
  printf '%s\n' 'No key entered; nothing changed.' >&2
  exit 1
fi

mkdir -p "${key_dir}"
umask 077
printf '%s' "${key}" > "${key_file}"
chmod 600 "${key_file}"
printf 'Garmin API key saved to %s\n' "${key_file}"
