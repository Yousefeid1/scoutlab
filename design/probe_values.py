import json

keys = ['press_success', 'setpiece_xg_share', 'ppda', 'bu_final_rate', 'gk_long_share',
        'entries_conceded_pm', 'crosses_pm', 'pass_share', 'xg_for_pm']
for p in ('/tmp/runA', '/downloads/scoutlab/samples/congo_dr_before_egypt',
          '/downloads/scoutlab/samples/single_match_egypt_v_congo_dr'):
    d = json.load(open(p + '/metrics.json'))
    dv = d['derived']
    print(p, 'n=', dv.get('n'))
    for k in sorted(dv):
        if k in keys or 'press' in k or 'set' in k:
            print('   ', k, dv[k] if not isinstance(dv[k], float) else round(dv[k], 2))
