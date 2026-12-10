"""Stage 2 test (Stuart 9 Dec 2026 09:44): compare the families (site-v2) with the old job (site), model by model and run by run.
Reads compare.json from the branch stage2-compare (written every 5 minutes by tools/dispatch.py): the first time each model's run was seen
published on each branch. Prints one line per run and, per model, how many minutes earlier (+) or later (-) the families published.
Usage: python3 tools/compare_v2.py [compare.json]   (without a file it is read from GitHub, public raw address)"""
import json, sys, time, urllib.request
if len(sys.argv) > 1: log = json.load(open(sys.argv[1]))
else:
    with urllib.request.urlopen(f'https://raw.githubusercontent.com/stuartgreenfield/firstshift-race-forecasts/stage2-compare/compare.json?t={int(time.time())}', timeout=20) as r: log = json.load(r)
NEW = 'site-v2'
hm = lambda t: time.strftime('%d %H:%M', time.gmtime(t)) if t else '   -    '
tot = {}
print(f'{"model":8s} {"run":10s} {"old job":9s} {"families":9s} gain (min)')
for m in sorted(log.get('runs', {})):
    for run, row in sorted(log['runs'][m].items()):
        a, b = row.get('site'), row.get(NEW)
        if a and b and min(a, b) <= log.get('started', 0) + 120: continue   # already out on both when the test began
        g = round((a - b) / 60) if a and b else None
        if g is not None: tot.setdefault(m, []).append(g)
        print(f'{m:8s} {run:10s} {hm(a):9s} {hm(b):9s} {"" if g is None else f"{g:+d}"}')
print('\nPer model (runs seen on both since the test began): median and range of minutes the families were earlier (+) or later (-)')
for m, gs in sorted(tot.items()):
    s = sorted(gs); med = s[len(s) // 2]
    print(f'{m:8s} {len(s):2d} runs  median {med:+4d}  from {s[0]:+d} to {s[-1]:+d}')
for k in ('preroutes',):
    for br, ts in (log.get(k) or {}).items(): print(f'{k} on {br}: {len(ts)} times, last {ts[-3:]}')
print('log updated', hm(log.get('updated')), 'UTC')
