#!/usr/bin/env bash
# Sends one WordPress backup (database + uploads) to the R4sputin server.
#
# Runs on the hosting account over SSH, outside public_html.
# Needs: wp (WP-CLI), mariadb-dump or mysqldump, tar, gzip, curl.
# The API key lives in a chmod 600 file.
# WP-CLI's own db export needs PHP exec(), which this host disables, so the
# dump is run by the shell instead. Passwords are read into variables only.
#
# Usage:
#   r4sputin-backup.sh [all|db|files]              # the default site (Ana Costa)
#   r4sputin-backup.sh DOMAIN [all|db|files]        # any site in this account
# Each site's API key is read from ~/.r4sputin/sites/DOMAIN.key (the default site
# uses ~/.r4sputin/ana-costa.key). Keys are never printed.

set -euo pipefail

# Say which line failed, so a silent stop is never silent again.
trap 'echo "Failed at line $LINENO (exit $?)" >&2' ERR

DEFAULT_DOMAIN="anacostaliderancaecultura.com.br"
UPLOAD_URL="https://r4sputin.duckdns.org/backup/upload"

if [[ $# -eq 0 || "${1:-}" =~ ^(all|db|files)$ ]]; then
    DOMAIN="$DEFAULT_DOMAIN"
    MODE="${1:-all}"
    KEY_FILE="$HOME/.r4sputin/ana-costa.key"
else
    DOMAIN="$1"
    MODE="${2:-all}"
    KEY_FILE="$HOME/.r4sputin/sites/$DOMAIN.key"
fi
SITE_DIR="$HOME/domains/$DOMAIN/public_html"

if [[ ! "$MODE" =~ ^(all|db|files)$ ]]; then
    echo "Usage: $0 [DOMAIN] [all|db|files]" >&2
    exit 1
fi
if [[ ! -f "$SITE_DIR/wp-config.php" ]]; then
    echo "No WordPress install at $SITE_DIR" >&2
    exit 1
fi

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

# db    = database only (small, can run daily)
# files = uploads only (large, run less often until retention exists)

# The server adds the date and time to the name, so these names stay plain.
DB_FILE="$STAGE_DIR/db.sql.gz"
FILES_FILE="$STAGE_DIR/uploads.tar.gz"
SENT_FILES=()

if [[ "$MODE" != "files" ]]; then
    echo "[db] Exporting database"
    DUMP_BIN="$(command -v mariadb-dump || command -v mysqldump || true)"
    if [[ -z "$DUMP_BIN" ]]; then
        echo "Neither mariadb-dump nor mysqldump was found" >&2
        exit 1
    fi

    # Database settings come from wp-config.php, read with sed (no PHP).
    # Values stay in shell variables and are never printed.
    WP_CONFIG="$SITE_DIR/wp-config.php"
    get_define() {
        sed -n -E "s/^[[:space:]]*define\([[:space:]]*['\"]$1['\"][[:space:]]*,[[:space:]]*['\"](.*)['\"][[:space:]]*\);.*$/\1/p" "$WP_CONFIG" | head -n 1
    }
    DB_NAME="$(get_define DB_NAME)"
    DB_USER="$(get_define DB_USER)"
    DB_PASSWORD="$(get_define DB_PASSWORD)"
    DB_HOST="$(get_define DB_HOST)"
    if [[ -z "$DB_NAME" || -z "$DB_USER" || -z "$DB_HOST" ]]; then
        echo "Could not read DB settings from $WP_CONFIG" >&2
        exit 1
    fi

    # MYSQL_PWD passes the password to this one command only, not on the command line.
    MYSQL_PWD="$DB_PASSWORD" "$DUMP_BIN" \
        -h "$DB_HOST" -u "$DB_USER" \
        --single-transaction --quick --routines \
        "$DB_NAME" | gzip -c > "$DB_FILE"
    SENT_FILES+=("$DB_FILE")
fi

if [[ "$MODE" != "db" ]]; then
    echo "[files] Packing uploads"
    tar -czf "$FILES_FILE" -C "$SITE_DIR/wp-content" uploads
    SENT_FILES+=("$FILES_FILE")
fi

echo "Sending to R4sputin"
for backup in "${SENT_FILES[@]}"; do
    curl --fail --silent --show-error --max-time 3600 \
        -H "X-API-Key: $(cat "$KEY_FILE")" \
        -F "file=@${backup}" \
        "$UPLOAD_URL"
    echo
done

echo "Done."
