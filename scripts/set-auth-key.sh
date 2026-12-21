#!/usr/bin/env bash
# Store the Shelly cloud auth key as an encrypted SSM parameter.
# Uses your own session: the deploy role can't read or write the key.
# Usage: scripts/set-auth-key.sh AWS_PROFILE [AWS_REGION]
set -euo pipefail

profile=${1:?usage: $0 AWS_PROFILE [AWS_REGION]}
region=${2:-us-east-2}
name=shelly-weather-plug

read -rsp "Shelly auth key (hidden): " key
echo
[[ -n $key ]] || { echo "No key given." >&2; exit 1; }

# Passed in a private temp file so the key stays out of shell history and
# process listings. (The AWS CLI can't read this JSON from stdin.)
umask 077
input=$(mktemp)
trap 'rm -f "$input"' EXIT
printf '%s' "$key" |
  python3 -c 'import json, sys; print(json.dumps({"Name": sys.argv[1], "Value": sys.stdin.read().strip(), "Type": "SecureString", "Overwrite": True}))' "/$name/auth-key" >"$input"
aws ssm put-parameter --profile "$profile" --region "$region" --cli-input-json "file://$input"
