#!/usr/bin/env bash
# Upload one finished MP4 to a public Cloudflare R2 bucket.
# Reads credentials from .agents/.secrets/r2.env and never prints them.
# Requires the AWS CLI. Does not publish to Instagram.
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
AGENTS="$(cd "$HERE/.." && pwd)"
SECRET_FILE="${IG_R2_SECRET_FILE:-$AGENTS/.secrets/r2.env}"
IG_ENV_FILE="${IG_ENV_FILE:-$AGENTS/.secrets/ig.env}"

if [[ $# -ne 1 ]]; then
  echo "usage: $0 /path/to/reel.mp4" >&2
  exit 2
fi
FILE="$1"
if [[ ! -f "$FILE" ]]; then
  echo "no file at $FILE" >&2
  exit 2
fi
if [[ ! -f "$SECRET_FILE" ]]; then
  echo "missing $SECRET_FILE (copy deploy/r2.env.example, then chmod 600)" >&2
  exit 2
fi

set -a
if [[ -f "$IG_ENV_FILE" ]]; then
  # shellcheck disable=SC1090
  . "$IG_ENV_FILE"    # only for IG_VIDEO_BASE_URL
fi
# shellcheck disable=SC1090
. "$SECRET_FILE"
set +a

for name in R2_ACCOUNT_ID R2_BUCKET R2_ACCESS_KEY_ID R2_SECRET_ACCESS_KEY; do
  if [[ -z "${!name:-}" ]]; then
    echo "$name is empty in $SECRET_FILE" >&2
    exit 2
  fi
done

if ! command -v aws >/dev/null 2>&1; then
  echo "aws CLI not found; install it first (https://aws.amazon.com/cli/)" >&2
  exit 2
fi

# Same video gate as ig-publish. A blocking check stops the upload.
if ! validation="$(python3 "$AGENTS/skills/ig-publish/publish.py" --validate "$FILE" 2>&1)"; then
  echo "$validation" >&2
  echo "video failed validation; not uploaded" >&2
  exit 1
fi

KEY="$(basename "$FILE")"
export AWS_ACCESS_KEY_ID="$R2_ACCESS_KEY_ID"
export AWS_SECRET_ACCESS_KEY="$R2_SECRET_ACCESS_KEY"
export AWS_DEFAULT_REGION=auto
export AWS_EC2_METADATA_DISABLED=true
# AWS CLI v2 sends CRC64NVME checksums by default. R2 does not fully support
# that. Send checksums only when the API requires them.
export AWS_REQUEST_CHECKSUM_CALCULATION=when_required
export AWS_RESPONSE_CHECKSUM_VALIDATION=when_required

aws s3 cp "$FILE" "s3://$R2_BUCKET/$KEY" \
  --endpoint-url "https://$R2_ACCOUNT_ID.r2.cloudflarestorage.com" \
  --content-type video/mp4 --no-progress >/dev/null

echo "uploaded: $KEY"
if [[ -n "${IG_VIDEO_BASE_URL:-}" ]]; then
  echo "url: ${IG_VIDEO_BASE_URL%/}/$KEY"
  echo "check it while signed out of Cloudflare before a live run."
else
  echo "IG_VIDEO_BASE_URL is not set in $IG_ENV_FILE; add it to get the public URL."
fi
