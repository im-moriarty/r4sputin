#!/usr/bin/env bash
# Read only. Lists the WordPress installs in this hosting account, one domain per line.
# Changes nothing and prints no passwords or keys.
#
# Usage: discover_sites.sh > ~/r4sputin-sites-found.txt

set -euo pipefail

for dir in "$HOME"/domains/*/public_html; do
    [[ -f "$dir/wp-config.php" ]] || continue
    basename "$(dirname "$dir")"
done
