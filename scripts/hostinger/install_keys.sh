#!/usr/bin/env bash
# Installs API keys for sites, from a folder of keys copied from the R4sputin server.
#
# Usage: install_keys.sh MAPPING_FILE KEYS_DIR
#   MAPPING_FILE: lines "DOMAIN CLIENT_ID" (# starts a comment)
#   KEYS_DIR:     contains CLIENT_ID.key files (one key per client)
#
# Writes ~/.r4sputin/sites/DOMAIN.key (chmod 600) and adds DOMAIN to
# ~/.r4sputin/sites.txt, which run_all.sh reads. Never prints a key.

set -euo pipefail

if [[ $# -ne 2 ]]; then
    echo "Usage: $0 MAPPING_FILE KEYS_DIR" >&2
    exit 1
fi
MAPPING="$1"
KEYS_DIR="$2"
SITES_DIR="$HOME/.r4sputin/sites"
LIST="$HOME/.r4sputin/sites.txt"

umask 077
mkdir -p "$SITES_DIR"
touch "$LIST"

installed=0
skipped=0
while read -r domain client_id _; do
    [[ -z "${domain:-}" || "$domain" == \#* ]] && continue
    src="$KEYS_DIR/$client_id.key"
    if [[ ! -f "$src" ]]; then
        echo "SKIP $domain: no key file for client $client_id"
        skipped=$((skipped + 1))
        continue
    fi
    if [[ ! -d "$HOME/domains/$domain/public_html" ]]; then
        echo "SKIP $domain: folder not found in this account"
        skipped=$((skipped + 1))
        continue
    fi
    cp "$src" "$SITES_DIR/$domain.key"
    chmod 600 "$SITES_DIR/$domain.key"
    grep -qxF "$domain" "$LIST" || echo "$domain" >> "$LIST"
    echo "OK   $domain -> client $client_id"
    installed=$((installed + 1))
done < "$MAPPING"

echo "Done. $installed installed, $skipped skipped."
