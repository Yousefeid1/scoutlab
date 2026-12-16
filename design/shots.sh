set -e
cd /downloads/scoutlab
SCOUTLAB_CACHE=/downloads/scoutlab/data_cache python3 -c "
from scoutlab.web import create_app
create_app().run(host='127.0.0.1', port=5055, threaded=True)
" >/tmp/srv.log 2>&1 &
echo $! > /tmp/srv.pid
for i in $(seq 1 30); do sleep 1; curl -sf http://127.0.0.1:5055/health >/dev/null && break; done
curl -sf http://127.0.0.1:5055/health && echo " server up"
shot () {
  google-chrome --headless=new --disable-gpu --no-sandbox --hide-scrollbars \
    --force-device-scale-factor=1 --window-size=$3,$4 --virtual-time-budget=12000 \
    --screenshot="$2" "$1" >/dev/null 2>&1 || echo "FAIL $2"
  python3 -c "from PIL import Image; im=Image.open('$2'); print('$2', im.size)"
}
mkdir -p /downloads/shots
shot "http://127.0.0.1:5055/" /downloads/shots/index_desktop.png 1440 1500
shot "http://127.0.0.1:5055/" /downloads/shots/index_phone.png 390 1400
shot "http://127.0.0.1:5055/report" /downloads/shots/form_desktop.png 1440 1400
shot "http://127.0.0.1:5055/report" /downloads/shots/form_phone.png 390 1300
shot "http://127.0.0.1:5055/replay" /downloads/shots/replay_desktop.png 1440 1600
shot "http://127.0.0.1:5055/replay" /downloads/shots/replay_phone.png 390 1400
shot "http://127.0.0.1:5055/samples/verdicts_wc2022/verdicts.html" /downloads/shots/verdicts_desktop.png 1440 4200
shot "http://127.0.0.1:5055/samples/verdicts_wc2022/verdicts.html" /downloads/shots/verdicts_phone.png 390 6000
