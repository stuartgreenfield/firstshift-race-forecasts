"""F4 (Stuart 6 Dec 2026 08:06, FORECAST-HEALTH-CHECK-2026-12-06.md): after Race's forecasts are published, check that no model has fallen
two runs behind. The forecasts are always published first (a model whose newest run failed keeps its last good run, on purpose); this only
makes the workflow run turn RED when a model is stale, so GitHub tells Stuart, instead of a dead model going unnoticed (ICON-EU, 3 to 6 Dec).
Rule: a model is stale when the age of its newest published run (now minus run time) is more than its slowest arrival in the history Race
keeps (status.json arrivals, up to 12 runs) plus two of its cycles (6 h for the models taken at 00, 06, 12, 18Z; 12 h for the ensemble).
Usage: python3 tools/stale_check.py <status.json>   exit 1 when any model is stale, printing why."""
import json, sys, time, calendar
j = json.load(open(sys.argv[1] if len(sys.argv) > 1 else 'site/status.json'))
now = time.time(); CYC = {'ens': 12, 'ukvl': 12, 'ukvh': 3}; bad = []; rows = []
def rt(run): return calendar.timegm(time.strptime(str(run)[:10], '%Y%m%d%H'))
import os
# 15 Dec 2026 (Stuart 15:27 "B and c"): models in tools/paused_models.json (source known down) are reported PAUSED, not STALE, until their date.
try: PAUSED = {k: v for k, v in json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'paused_models.json'))).items()
               if not k.startswith('_') and now < calendar.timegm(time.strptime(v['until'], '%Y-%m-%d'))}
except FileNotFoundError: PAUSED = {}
ONLY = [x for x in os.environ.get('ONLY', '').replace(',', ' ').split() if x]   # stage 2 (9 Dec 2026): one family's models only
for m, v in sorted((j.get('received') or {}).items()):
    if not isinstance(v, dict) or not v.get('run'): continue
    if ONLY and m not in ONLY: continue
    arr = [a for a in (j.get('arrivals') or {}).get(m, []) if isinstance(a, list) and len(a) == 2]
    lags = sorted((a[1] - rt(a[0])) / 3600 for a in arr) or [8.0]
    cyc = CYC.get(m, 6); limit = lags[-1] + 2 * cyc; age = (now - rt(v['run'])) / 3600
    if age > limit and m in PAUSED:
        rows.append(f'{m:8s} run {v["run"]}  age {age:5.1f} h  limit {limit:5.1f} h  PAUSED until {PAUSED[m]["until"]}: {PAUSED[m]["why"]}')
        print(f'::notice::{m} paused until {PAUSED[m]["until"]}: still tried, not counted as stale'); continue
    rows.append(f'{m:8s} run {v["run"]}  age {age:5.1f} h  limit {limit:5.1f} h  {"STALE" if age > limit else "ok"}')
    if age > limit: bad.append(f'{m}: newest run {v["run"]} is {age:.0f} h old (limit {limit:.0f} h: slowest arrival {lags[-1]:.1f} h plus two {cyc} h cycles)')
print('\n'.join(rows))
fails = sorted({k.split(':')[1] + ': ' + str(s).split('\n')[0][:160] for k, s in (j.get('sources') or {}).items() if 'failed' in str(s)})
if fails: print('fetch failures in the last collection:\n  ' + '\n  '.join(fails))
if bad:
    print('::error::Race forecasts: ' + '; '.join(bad)); sys.exit(1)
print('All models within two runs.' + (f' (paused, not counted: {", ".join(sorted(PAUSED))})' if PAUSED else ''))
