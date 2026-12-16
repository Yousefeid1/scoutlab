import pathlib

p = pathlib.Path('/downloads/scoutlab/scoutlab/decision.py')
s = p.read_text(encoding='utf-8')

s = s.replace('DECISION_GAP = 0.08        # فرق قيمة يستاهل يتحسب قرار غلط',
              'DECISION_RATIO = 0.60      # قرار غلط = قيمة الاختيار أقل من 60% من أحسن اختيار متاح\n'
              'DECISION_GAP = 0.0         # (محتفظ بيه للتوافق؛ الحكم بالقيمة النسبية مش المطلقة)')

s = s.replace('''        p = P.setdefault(name, {"passes": 0, "completed": 0, "decision_err": 0, "exec_err": 0,
                                "gap_sum": 0.0, "gap_n": 0})''',
'''        p = P.setdefault(name, {"passes": 0, "completed": 0, "decision_err": 0, "exec_err": 0,
                                "gap_sum": 0.0, "gap_n": 0, "rel_sum": 0.0})''')

s = s.replace('''            gap = max(0.0, best - chosen)
            p["gap_sum"] += gap
            p["gap_n"] += 1
            if gap > DECISION_GAP:
                p["decision_err"] += 1
            elif not ok:
                p["exec_err"] += 1''',
'''            gap = max(0.0, best - chosen)
            rel = (chosen / best) if best > 0 else 1.0
            p["gap_sum"] += gap
            p["rel_sum"] += rel
            p["gap_n"] += 1
            if rel < DECISION_RATIO:
                p["decision_err"] += 1
            elif not ok:
                p["exec_err"] += 1''')

s = s.replace('''        p["mean_gap"] = (p["gap_sum"] / p["gap_n"]) if p["gap_n"] else None''',
'''        p["mean_gap"] = (p["gap_sum"] / p["gap_n"]) if p["gap_n"] else None
        p["mean_rel"] = (p["rel_sum"] / p["gap_n"]) if p["gap_n"] else None''')

s = s.replace('''    return {"team": team, "measured": measured, "players": P,
            "thresholds": {"decision_gap": DECISION_GAP, "pressure_r": PRESSURE_R, "lane_r": LANE_R}}''',
'''    return {"team": team, "measured": measured, "players": P,
            "thresholds": {"decision_ratio": DECISION_RATIO, "pressure_r": PRESSURE_R,
                           "lane_r": LANE_R, "receiver_r": RECEIVER_R}}''')
p.write_text(s, encoding='utf-8')
print('proportional rule wired')
