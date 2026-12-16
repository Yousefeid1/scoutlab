import json

A = json.load(open('/tmp/runA/metrics.json'))['derived']
targets = []
for k, v in A.items():
    if isinstance(v, float) and (abs(v - 21.17) < 0.005 or abs(v - 30.08) < 0.005 or abs(v - 21.37) < 0.005 or abs(v - 30.38) < 0.005):
        targets.append((k, round(v, 2)))
print('candidate keys:', targets)
print('all float keys:')
for k in sorted(A):
    if isinstance(A[k], float):
        print('  ', k, round(A[k], 2))
