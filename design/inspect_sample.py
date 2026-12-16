import json, re

d = json.load(open('/downloads/scoutlab/samples/congo_dr_before_egypt/metrics.json'))
print('team', d['team'])
print('matches', len(d['matches']))
for m in d['matches']:
    print('  ', m)
dv = d['derived']
for k in ('n', 'ppda', 'bu_final_rate', 'entries_conceded_pm', 'press_height', 'crosses_pm', 'gk_long_share'):
    print(k, dv.get(k))

s = open('/downloads/scoutlab/samples/congo_dr_before_egypt.html', encoding='utf-8').read()
i = s.find('مباريات للفريق')
print('BANNER CTX:', repr(s[max(0, i - 200):i + 30]))
