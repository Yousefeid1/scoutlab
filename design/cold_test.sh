#!/bin/bash
# بداية باردة: كاش فاضي + شبكة مقطوعة (بروكسي ميت). لازم كل حاجة ترد من precomputed/.
set -u
cd /downloads/scoutlab || exit 1
rm -rf /tmp/cold_cache /tmp/mpl_cold
export SCOUTLAB_CACHE=/tmp/cold_cache
export HTTPS_PROXY=http://127.0.0.1:9
export HTTP_PROXY=http://127.0.0.1:9
export MPLCONFIGDIR=/tmp/mpl_cold
P=8792

python3 -m gunicorn -w 1 --threads 4 -t 300 -b 127.0.0.1:$P scoutlab.web:app > /tmp/cold.log 2>&1 &
GPID=$!
for i in $(seq 1 40); do
  curl -s -o /dev/null --max-time 2 http://127.0.0.1:$P/health && break
  sleep 0.5
done
echo "ready"

probe () {
  printf '%-64s ' "$1"
  curl -s -o /tmp/cold_out.bin --max-time 60 -w 'code=%{http_code} bytes=%{size_download} t=%{time_total}s\n' "http://127.0.0.1:$P$1"
}
probe /health
probe /
probe /api/competitions
probe '/api/matches?competition=1267&season=107'
probe /replay
probe '/api/video/status?key=8658'
probe '/api/video/state?key=8658&t=40&min_conf=0'
probe '/report/view?competition=1267&season=107&team=Congo%20DR&before=2024-01-28&for_team=Egypt'

PID=$(pgrep -f "gunicorn.*$P" | head -1)
echo "--- worker $PID"
grep -E 'VmHWM|VmRSS' /proc/$PID/status
echo "--- cache"; du -sh /tmp/cold_cache
echo "--- errors"; grep -ciE 'traceback' /tmp/cold.log
pkill -f "gunicorn.*$P" 2>/dev/null
exit 0
