#!/bin/bash
# Nightly backup of the database, the truck documents and the company logos.
#
# Each night gets its own folder, like /srv/ncl/backups/2026-12-04, and the
# newest 14 are kept. A file that did not change since the night before is a
# hard link to that night's copy, so it takes no extra space.
# /srv/ncl/backups/latest always points to the newest night.
#
# Cron runs it every night as the ncl user (see deploy/cron). To run it by hand:
#   sudo -u ncl /srv/ncl/app/deploy/backup.sh

set -euo pipefail
umask 027   # only the ncl user and its group can read the backups

BACKUPS=/srv/ncl/backups
KEEP=14
TODAY="$BACKUPS/$(date +%F)"
LAST_NIGHT=$(ls -1d "$BACKUPS"/20*/ 2>/dev/null | grep -v "$TODAY" | tail -n 1 || true)

mkdir -p "$TODAY"

# 1. The database
pg_dump --format=custom ncl_clearance > "$TODAY/database.dump"

# 2. The truck documents and the company logos
for folder in private_files media; do
    if [ -n "$LAST_NIGHT" ]; then
        same_as="--link-dest=$LAST_NIGHT$folder"
    else
        same_as=""
    fi
    rsync -a --delete --chmod=D750,F640 $same_as "/srv/ncl/$folder/" "$TODAY/$folder/"
done

ln -sfn "$TODAY" "$BACKUPS/latest"

# 3. Keep only the newest nights
ls -1d "$BACKUPS"/20*/ | head -n -"$KEEP" | xargs -r rm -rf

echo "$(date '+%F %T') backup done, the backups folder now uses $(du -sh "$BACKUPS" | cut -f1)"
