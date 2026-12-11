#!/bin/sh
# Runs backup.sh once a day at BACKUP_HOUR_UTC (default 20 = 01:30 IST); also once at container start.
set -eu
hour="${BACKUP_HOUR_UTC:-20}"
sh /usr/local/bin/backup.sh || echo "initial backup FAILED" >&2
while true; do
  now=$(date -u +%s)
  next=$(date -u -d "$(date -u +%Y-%m-%d) ${hour}:00:00" +%s 2>/dev/null || echo $((now + 86400)))
  [ "$next" -le "$now" ] && next=$((next + 86400))
  sleep $((next - now))
  sh /usr/local/bin/backup.sh || echo "backup FAILED at $(date -u)" >&2
done
