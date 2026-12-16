import json, re, sys

for path in ('samples/congo_dr_full_tournament', 'samples/congo_dr_before_egypt', 'samples/single_match_egypt_v_congo_dr'):
    d = json.load(open(path + '/metrics.json'))
    dv = d['derived']
    print('==', path, 'matches', len(d['matches']), d['matches'])
    print('   n', dv.get('n'), 'ppda', round(dv.get('ppda', 0), 2), 'bu_final_rate', round(dv.get('bu_final_rate', 0), 2),
          'gk_long_share', round(dv.get('gk_long_share', 0), 2), 'press_height', round(dv.get('press_height', 0), 2))
    s = open(path + '/report.html', encoding='utf-8').read()
    m = re.search(r'<li>مبني على ([^<]*)', s)
    print('   banner:', m.group(1)[:60] if m else 'NONE')
    # قيم الجدول الأساسي مقابل قيم الرسمة: ندور على PPDA في الـHTML
    i = s.find('PPDA')
    print('   ppda ctx:', re.sub(r'<[^>]+>', '|', s[i - 120:i + 160]).replace('\n', ' ')[:200])
