#!/usr/bin/env bash
# Runs the backup for every domain listed in ~/.r4sputin/sites.txt, one after another.
# A failing site does not stop the others. One line per run goes to the log.
#
# Usage: run_all.sh [db|files|all]   (default: db)
# Cron (hPanel): run_all.sh db  daily; run_all.sh files  weekly.

set -uo pipefail

MODE="${1:-db}"
if [[ ! "$MODE" =~ ^(all|db|files)$ ]]; then
    echo "Usage: $0 [all|db|files]" >&2
    exit 1
fi

LIST="$HOME/.r4sputin/sites.txt"
LOG="$HOME/r4sputin-backup.log"
if [[ ! -f "$LIST" ]]; then
    echo "Missing $LIST" >&2
    exit 1
fi

ok=0
failed=0
while read -r domain _; do
    [[ -z "${domain:-}" || "$domain" == \#* ]] && continue
    if "$HOME/bin/r4sputin-backup.sh" "$domain" "$MODE" >> "$LOG" 2>&1; then
        ok=$((ok + 1))
        echo "$(date '+%F %T') OK $domain ($MODE)" >> "$LOG"
    else
        failed=$((failed + 1))
        echo "$(date '+%F %T') FAILED $domain ($MODE)" >> "$LOG"
    fi
done < "$LIST"

echo "$(date '+%F %T') run $MODE: $ok ok, $failed failed" >> "$LOG"
echo "run $MODE: $ok ok, $failed failed"
