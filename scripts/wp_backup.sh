#!/usr/bin/env bash
# Sends one WordPress backup (database + uploads) to the R4sputin server.
#
# Runs on the hosting account over SSH, outside public_html.
# Needs: wp (WP-CLI), tar, gzip, curl. The API key lives in a chmod 600 file.
#
# Usage: r4sputin-backup.sh
# Config is read from the variables below; change them per site.

set -euo pipefail

# Say which line failed, so a silent stop is never silent again.
trap 'echo "Failed at line $LINENO (exit $?)" >&2' ERR

SITE_DIR="$HOME/domains/anacostaliderancaecultura.com.br/public_html"
KEY_FILE="$HOME/.r4sputin/ana-costa.key"
UPLOAD_URL="https://r4sputin.duckdns.org/backup/upload"

if [[ ! -f "$KEY_FILE" ]]; then
    echo "Missing API key file: $KEY_FILE" >&2
    exit 1
fi

# Keep the key file private: refuse to run if other users can read it.
if [[ "$(stat -c %a "$KEY_FILE")" != "600" ]]; then
    echo "Key file must have permission 600: $KEY_FILE" >&2
    exit 1
fi

STAGE_DIR="$(mktemp -d "$HOME/r4sputin-stage.XXXXXX")"
trap 'rm -rf "$STAGE_DIR"' EXIT

STAMP="$(date +%Y%m%d_%H%M%S)"
DB_PLAIN="$STAGE_DIR/${STAMP}_db.sql"
DB_FILE="$DB_PLAIN.gz"
FILES_FILE="$STAGE_DIR/${STAMP}_uploads.tar.gz"

echo "[1/3] Exporting database"
# Write to a file first (not stdout), so WP-CLI errors show up and the exit code is checked.
wp --path="$SITE_DIR" --skip-plugins --skip-themes db export "$DB_PLAIN"
gzip -f "$DB_PLAIN"

echo "[2/3] Packing uploads"
tar -czf "$FILES_FILE" -C "$SITE_DIR/wp-content" uploads

echo "[3/3] Sending to R4sputin"
for backup in "$DB_FILE" "$FILES_FILE"; do
    curl --fail --silent --show-error --max-time 3600 \
        -H "X-API-Key: $(cat "$KEY_FILE")" \
        -F "file=@${backup}" \
        "$UPLOAD_URL"
    echo
done

echo "Done."
