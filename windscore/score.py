#!/usr/bin/env python3
"""Wind score, part 3: each model against the buoys, by hours ahead of the moment the forecasts were saved
(so: of the forecasts a navigator had on the phone at that moment, which was nearest the wind he then got). Use: python3 -I score.py <folder> [buoy,buoy]
Only times when EVERY model compared has a value are counted, so no model is judged on easier weather.
Speeds are left as given: a buoy measures lower down than the models' 10 m, so 'mean' (model less buoy) holds that height difference
until each buoy's height is known. Compare models with each other; do not read 'mean' as the model's own fault."""
import bisect, glob, gzip, json, math, os, sys
D = sys.argv[1]; only = set(sys.argv[2].split(',')) if len(sys.argv) > 2 else None
B = [(0, 12), (12, 24), (24, 48), (48, 72), (72, 120)]; KN = 1.943844
obs = {}
for f in glob.glob(D + '/readings/*.csv'):
    k = os.path.basename(f)[:-4]
    if only and k not in only: continue
    rows = []
    for l in open(f):
        try: rows.append(tuple(map(float, l.split(','))))
        except ValueError: pass   # e.g. direction 'VRB' (variable): kept in the file, left out of the score
    obs[k] = sorted(r for r in rows if len(r) == 3)
def near(k, t):
    o = obs.get(k); 
    if not o: return None
    i = bisect.bisect(o, (t,)); c = min(o[max(0, i - 1):i + 1], key=lambda x: abs(x[0] - t)); return c if abs(c[0] - t) <= 1200 else None
val = {}   # (buoy, valid time, band) -> model -> (hours ahead, speed, direction); the newest forecast in the band is used
for f in sorted(glob.glob(D + '/forecasts/*.json.gz')):
    rec = json.load(gzip.open(f, 'rt'))
    for m, M in rec['models'].items():
        for k, x in M['at'].items():
            for t, w in zip(x['t'], x['w']):
                if not w: continue
                h = (t - rec['saved']) / 3600; b = next((b for b in B if b[0] <= h < b[1]), None)
                if b:
                    q = val.setdefault((k, t, b), {})
                    if m not in q or h < q[m][0]: q[m] = (h, w[0], w[1])
isens = lambda m: m[0] == 'e' and m[1:].isdigit()
models = sorted({m for q in val.values() for m in q if not isens(m)})
for b in B:
    cnt = {m: sum(m in q for (k, t, bb), q in val.items() if bb == b) for m in models}
    here = [m for m in models if cnt[m] and cnt[m] >= 0.6 * cnt.get('ecmwf', 0) or m == 'aifs' and cnt[m]]   # a model that covers only part of the band is left out of it; AIFS has 6-hour steps
    rows = {m: [] for m in here}
    for (k, t, bb), q in val.items():
        if bb != b or any(m not in q for m in here): continue
        o = near(k, t)
        if not o: continue
        for m in here:
            _, s, d = q[m]; r = math.radians; du = s * math.sin(r(d)) - o[2] * math.sin(r(o[1])); dv = s * math.cos(r(d)) - o[2] * math.cos(r(o[1]))
            rows[m].append((s - o[2], abs((d - o[1] + 540) % 360 - 180) if o[2] >= 3 else None, du * du + dv * dv))
    n = len(rows[here[0]]) if here else 0
    print('\n%d to %d hours ahead: %d comparisons' % (b[0], b[1], n) + ('' if n >= 200 else ' (too few to judge: wait for 200)'))
    if [m for m in models if m not in here]: print('left out, forecast too short:', ', '.join(m for m in models if m not in here))
    if not n: continue
    print('model    mean kn  typical kn  direction  whole wind kn')
    for m in sorted(here, key=lambda m: sum(x[2] for x in rows[m])):
        r = rows[m]; dd = [x[1] for x in r if x[1] is not None]
        print('%-8s %+7.1f %11.1f %10s %14.1f' % (m, KN * sum(x[0] for x in r) / n, KN * sum(abs(x[0]) for x in r) / n, '%.0f' % (sum(dd) / len(dd)) if dd else '-', KN * math.sqrt(sum(x[2] for x in r) / n)))

# 2. Does a model read light when it blows? Grouped by what the MODEL said, never by what the buoy said.
# Picking out the times the buoy read high makes even a perfect forecast look light (tested: 2.3 kn light at 25 kn with an error of 3.5 kn).
W = [(0, 10), (10, 15), (15, 20), (20, 25), (25, 30), (30, 99)]
print('\nBuoy wind as a percentage of the forecast, by forecast wind, 0 to 48 hours ahead (n). Buoy height is not allowed for yet.')
print('model   ' + ''.join('%14s' % ('%d to %d kn' % w if w[1] < 99 else '30 kn up') for w in W))
for m in models:
    g = {w: [] for w in W}
    for (k, t, b), q in val.items():
        if m not in q or b[1] > 48: continue
        o = near(k, t); f = q[m][1] * KN
        if o: g[next(w for w in W if w[0] <= f < w[1])].append((f, o[2] * KN))
    print('%-8s' % m + ''.join('%14s' % ('%.0f%% (%d)' % (100 * sum(o for _, o in g[w]) / sum(f for f, _ in g[w]), len(g[w])) if g[w] and sum(f for f, _ in g[w]) else '-') for w in W))
# 3. Is the ensemble's spread honest? How often the buoy's wind lies between its lowest and highest member.
print('\nEnsemble: how often the buoy lies inside the range of the members (an honest 10 would hold it 82% of the time)')
for b in B:
    c = [0, 0, 0]; need = 0
    for (k, t, bb), q in val.items():
        e = [q[m][1] for m in q if isens(m)]
        if bb != b or len(e) < 10: continue
        o = near(k, t); need = len(e)
        if o: c[0 if o[2] < min(e) else 2 if o[2] > max(e) else 1] += 1
    n = sum(c)
    if n: print('%3d to %3d h ahead: inside %3.0f%%, buoy below all %3.0f%%, above all %3.0f%% (%d)%s' % (b[0], b[1], 100 * c[1] / n, 100 * c[0] / n, 100 * c[2] / n, n, '' if n >= 200 else ' too few to judge'))
