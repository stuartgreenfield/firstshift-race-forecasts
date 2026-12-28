#!/usr/bin/env python3
"""Wind score, part 2: save the buoys' own readings from NOAA's National Data Buoy Center.
Use: python3 -I record_readings.py <folder>     (needs www.ndbc.noaa.gov; one request a buoy)
Adds new lines to <folder>/readings/<buoy>.csv: time (epoch s), wind from (deg true), wind (m/s). Never repeats or rewrites a line."""
import calendar, json, os, subprocess, sys, time
OUT = os.path.join(sys.argv[1], 'readings'); os.makedirs(OUT, exist_ok=True)
BASE = sys.argv[2] if len(sys.argv) > 2 else 'https://www.ndbc.noaa.gov/data/realtime2'
bad = 0
for s in json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'stations.json'))):
    r = subprocess.run(['curl', '-sf', '--retry', '2', '-m', '60', '%s/%s.txt' % (BASE, s['id'])], capture_output=True, text=True)
    if r.returncode: print(s['id'], 'NOT READ, curl', r.returncode); bad += 1; continue
    head = r.stdout.split('\n', 1)[0].lstrip('#').split(); ix = {k: i for i, k in enumerate(head)}
    if 'WDIR' not in ix or 'WSPD' not in ix: print(s['id'], 'NOT READ, unknown layout'); bad += 1; continue
    f = os.path.join(OUT, s['id'] + '.csv'); have = {l.split(',')[0] for l in open(f)} if os.path.exists(f) else set(); new = []
    for l in r.stdout.splitlines():
        q = l.split()
        if l.startswith('#') or len(q) < len(head) or 'MM' in (q[ix['WDIR']], q[ix['WSPD']]): continue
        t = str(calendar.timegm(tuple(int(x) for x in q[:5]) + (0,)))
        if t not in have: have.add(t); new.append('%s,%s,%s' % (t, q[ix['WDIR']], q[ix['WSPD']]))
    if new: open(f, 'a').write('\n'.join(sorted(new)) + '\n')
    print(s['id'], len(new), 'new, newest', time.strftime('%d %b %H:%MZ', time.gmtime(max(map(int, have)))) if have else 'none with wind')
sys.exit(1 if bad else 0)
