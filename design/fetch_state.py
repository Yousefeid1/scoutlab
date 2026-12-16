import json, sys
sys.path.insert(0, '/downloads/scoutlab')
from scoutlab import video_source

for t in (27.0, 40.0):
    s = video_source.state('8658', t, 0.0, 0.0)
    out = {k: s[k] for k in ('t', 'clock', 'score', 'home', 'away', 'evaluation', 'limits', 'formations', 'vision') if k in s}
    out['teams'] = {tm: {k: s['teams'][tm][k] for k in
                         ('passes', 'pass_acc', 'shots', 'xg', 'dribbles', 'ppda', 'press', 'corners',
                          'fouls', 'box_entries', 'loss_own_half', 'pass_share', 'formation')
                         if k in s['teams'][tm]} for tm in (s['home'], s['away'])}
    out['reference'] = s.get('reference')
    with open('/tmp/state%d.json' % int(t), 'w') as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    print(int(t), out['clock'], out['score'], {tm: (out['teams'][tm]['passes'], out['teams'][tm]['shots']) for tm in out['teams']})
