"""Build the live forecast pack for one race area from the fetched npz files.
Same format as the 2026 hindcast: one file per layer, full and lite, cut to the course band and the hours ahead.
Env: FS_DATA (npz folder), FS_SITE (output folder for this race), FS_STATIC (static race files), FS_T0 (epoch of the common cycle)."""
import json, os, gzip, shutil, time, numpy as np
D = os.environ['FS_DATA']; OUT = os.path.join(os.environ['FS_SITE'], 'pack'); ST = os.environ['FS_STATIC']
os.makedirs(OUT, exist_ok=True)
for f in os.listdir(OUT): os.remove(os.path.join(OUT, f))
T0 = float(os.environ['FS_T0']); KM = 111.2; K = np.cos(np.radians(50.1))
static = json.load(open(os.path.join(ST, 'static.json')))
band = static['course']['band']

def excess(LA, LO):
    if not band:   # a whole region: everything inside the box
        R0 = static['course'].get('region') or static['box']
        return np.where((LA >= R0['s']) & (LA <= R0['n']) & (LO >= R0['w']) & (LO <= R0['e']), -1.0, 1e9)
    best = np.full(np.shape(LA), 1e9)
    for la1, lo1, la2, lo2, W in band:
        ax, ay = lo1 * 60 * K, la1 * 60; bx, by = lo2 * 60 * K, la2 * 60; px, py = LO * 60 * K, LA * 60
        dx, dy = bx - ax, by - ay; u = np.clip(((px - ax) * dx + (py - ay) * dy) / (dx * dx + dy * dy), 0, 1)
        best = np.minimum(best, np.hypot(px - ax - u * dx, py - ay - u * dy) - W)
    return best

now_h = (time.time() - T0) / 3600
h0 = max(0, int(np.floor(now_h - 1))); h1 = int(static['course'].get('hours', 48))
print('window', h0, h1, 'hours after', time.strftime('%Y-%m-%d %H:%MZ', time.gmtime(T0)))

def pack_layer(lid, v, la, lo, hours, fields, scale, cell_nm, lo_h=None, hi_h=None):
    lo_h = h0 - 3 if lo_h is None else lo_h   # 12 Dec 2026: tide layers pass the start of their model run (see add)
    hi_h = h1 + 3 if hi_h is None else min(hi_h, h1 + 3)   # 1 Jan 2027: a layer shortened to stay under the host's file size limit (see add)
    keep = [i for i, h in enumerate(hours) if lo_h <= h <= hi_h]
    hours = [float(hours[i]) for i in keep]
    LA, LO = np.meshgrid(la, lo, indexing='ij'); ins = excess(LA, LO) <= cell_nm * 1.5
    rows = []; n = 0
    for y in range(len(la)):
        xs = np.where(ins[y])[0]
        if len(xs): rows.append([int(xs[0]), int(xs[-1]), n]); n += int(xs[-1] - xs[0] + 1)
        else: rows.append(None)
    buf = bytearray(); idx = {}
    for k, arr in fields.items():
        a = np.asarray(arr, 'f4')[keep]; parts = [a[t, y, r[0]:r[1] + 1] for t in range(a.shape[0]) for y, r in enumerate(rows) if r]
        q = np.concatenate(parts) / scale[k] if parts else np.zeros(0)
        q = np.clip(np.rint(np.nan_to_num(q, nan=-32768)), -32768, 32767).astype('<i2')
        idx[k] = dict(off=len(buf), n=int(q.size), scale=scale[k]); buf.extend(q.tobytes())
    fn = f'{lid}-{v}.wasm'; open(f'{OUT}/{fn}', 'wb').write(bytes(buf))
    dlat = float((la[-1] - la[0]) / (len(la) - 1)); dlon = float((lo[-1] - lo[0]) / (len(lo) - 1))
    return dict(file=fn, bytes=len(buf), gz=len(gzip.compress(bytes(buf), 6)), lat0=float(la[0]), dlat=dlat, ny=len(la), lon0=float(lo[0]), dlon=dlon, nx=len(lo),
                hours=hours, rows=rows, plane=n, res_km=[round(dlat * KM, 2), round(dlon * KM * 0.64, 2)],
                step_h=float(np.median(np.diff(hours))) if len(hours) > 1 else None, **idx)

def load(k):
    p = f'{D}/{k}.npz'
    if not os.path.exists(p): return None
    try: z = dict(np.load(p))
    except Exception as e: print('unreadable', k, e); return None                    # a failed fetch never stops the others
    if 'hours' not in z or z['hours'].dtype == object or not len(z['hours']): return None
    z['hours'] = z['hours'] + (float(z['t0']) - T0) / 3600   # every layer on the common clock
    if 'held_from' in z and len(z['hours']) > 1 and z['hours'][-2] < h1 + 3 < z['hours'][-1]: z['hours'][-1] = h1 + 3.0   # 1 Jan 2027 (Stuart 11:49, no current): the held current's last step lay past the window's end and was cut off, so there was no current after day ten. It is the same current at every hour, so its step is put at the end of the window
    if not len(z['hours']) or z['hours'][-1] < h0 + 6: return None                  # too short to be useful
    return z

def thin(z, keys, sp=1, every=1):
    hrs = z['hours']; keep = np.array([i for i, h in enumerate(hrs) if round(h) % every == 0])
    return z['lat'][::sp], z['lon'][::sp], hrs[keep], {k: z[k][keep][:, ::sp, ::sp] for k in keys}

LIMIT_B = 23_500_000   # 1 Jan 2027: every file stays under Cloudflare Pages' 25 MiB per file, with room (as scripts/coastal.py)
layers = []; runs = {}
try: RECV = json.load(open(f'{D}/received.json'))
except Exception: RECV = {}
def add(kind, k, name, note, keys, sc, sp, ev):
    z = load(k)
    if z is None: print('skip', k); return
    cell = lambda la, lo: max(abs(la[1] - la[0]) * 60, abs(lo[1] - lo[0]) * 60 * K)
    # 12 Dec 2026 (Stuart 08:51 "Tide doesn't start until half way through race"; his go 10:5x "Yes, fix on test now"): a tide
    # layer is kept from the start of its model run (00Z or 12Z), not only from 4 h before this packing. Copernicus is packed
    # every hour, so its first hour crept forward through the day (05Z at 10:24 on 12 Dec) while the wind still began at 00Z:
    # a route or replay starting earlier had no tide until then. Wind layers keep the old window.
    # 12 Dec 2026 later (Stuart, "Forecasts keep past tide", 24 to 36 h): and back to 36 h before now, from the past hours fetched.
    # 12 Dec 2026 12:47 (Stuart "Yes to wind"): wind, waves and weather are also kept from the start of their own model run, so a route
    # or replay that began earlier today has wind from its start. (Hours before the run are not in a weather model's file.)
    lo_h = min(h0 - 3, (float(z['t0']) - T0) / 3600)
    if kind in ('tide', 'level'): lo_h = min(lo_h, np.floor(now_h) - float(os.environ.get('FS_TIDE_KEEP', '36')))
    fsp = 1
    while True:   # long races: thin the full layer until it fits comfortably under the host's 25 MiB per file
        la_, lo_, h_, f_ = thin(z, keys, fsp, 1)
        full = pack_layer(k, 'full', la_, lo_, h_, f_, sc, cell(la_, lo_), lo_h)
        if full['bytes'] < 18e6 or fsp >= 4: break
        if fsp == 1 and kind not in ('tide', 'level') and lo_h < h0 - 3:   # never lose detail for the earlier hours: drop them first
            lo_h = h0 - 3; print(k, 'too big with the hours since its run began: kept from 4 h before now, at full detail'); continue
        fsp += 1
    # 1 Jan 2027 (Stuart 08:16, "A size limit must not freeze the app ever"): NO file over the host's limit is ever made. Past 4 the full
    # layer is thinned further, to 8; then the far end of the forecast is cut, a day at a time; if even a day will not fit, the layer is
    # left out of this area (the others carry on). A file over the limit would stop the test and live copies and the phones getting it.
    hi_h = None; short = ''
    while full['bytes'] > LIMIT_B:
        if fsp < 8: fsp += 1
        else:
            top = max(x for x in h_ if x <= h1 + 3) if hi_h is None else hi_h
            hi_h = top - 24
            if hi_h <= max(h0, lo_h) + 24: print(k, 'LEFT OUT of this area: over', LIMIT_B, 'bytes even with one day kept'); return
        la_, lo_, h_, f_ = thin(z, keys, fsp, 1)
        full = pack_layer(k, 'full', la_, lo_, h_, f_, sc, cell(la_, lo_), lo_h, hi_h)
    if hi_h is not None:
        short = '; shortened to %d h ahead to stay under the host\'s file size limit' % round(hi_h - now_h); print(k, 'full shortened to', round(hi_h - now_h), 'h ahead, thinned by', fsp, full['bytes'], 'bytes')
    if fsp > 1: print(k, 'full thinned by', fsp)
    sp = max(sp, fsp)   # 11 Dec 2026 (Stuart 10:30): the phone ("lite") file is never finer, so never larger, than the computer ("full") one
    la, lo, h, f = thin(z, keys, sp, ev); lite = pack_layer(k, 'lite', la, lo, h, f, sc, cell(la, lo), lo_h, hi_h)
    if lite['bytes'] > full['bytes']: lite = full; print(k, 'lite would be larger than full: the full file is used for both')
    run = time.strftime('%HZ %a %d %b', time.gmtime(float(z['t0']))); runs[k] = run
    layers.append(dict(kind=kind, id=k, name=name, note=note + ', run ' + run + short, full=full, lite=lite, run_t0=float(z['t0']), recv=RECV.get(k, {}).get('at'), latest=RECV.get(k, {}).get('latest'), newest=RECV.get(k, {}).get('newest')))

for k, name, note, sp, ev in [('ukv', 'Met Office UKV', 'UK 2 km model, hourly', 2, 3),
                               ('ukvl', 'Met Office UKV long', 'UK 2 km model, 03Z and 15Z runs: hourly to 54 h, then 3-hourly to 120 h', 2, 3),
                               ('ukvh', 'Met Office UKV latest', 'UK 2 km model, newest hourly run, to 12 h', 2, 1), ('ecmwf', 'ECMWF IFS', 'global 9 km model', 1, 6), ('gfs', 'NOAA GFS', 'global 0.25°', 1, 3),
                               ('aifs', 'ECMWF AIFS', 'AI model, 6-hourly', 1, 6), ('mog', 'Met Office Global', 'global 10 km model', 1, 6),
                               ('icon', 'DWD ICON-EU', 'Europe 7 km model, hourly to 78 h', 2, 3),
                               ('arome', 'Meteo-France AROME HD', 'France 1.1 km model (0.01°), hourly to 51 h; every second point in large areas', 3, 3), ('arpege', 'Meteo-France ARPEGE', 'Europe 0.1° model, hourly to 102 h', 1, 3)]:
    add('wind', k, name, note, ['u', 'v'], dict(u=0.01, v=0.01), sp, ev)
for k, name, note in [('nwscur', 'Copernicus NW Shelf', 'tidal streams, 1.5 km hourly'), ('ibicur', 'Copernicus Iberia-Biscay-Ireland', 'tidal streams, 3 km hourly'), ('mars', 'Ifremer MARS2D', 'tidal streams round the Channel Islands and Cherbourg, 500 m hourly (Licence Ouverte)'), ('shom', 'SHOM tidal atlas', 'tidal streams round the Channel Islands, Alderney Race and Gulf of St Malo, 500 m hourly, timed from St Malo high water (Shom 2026, Licence Ouverte)'), ('glocur', 'Copernicus Global Ocean', 'ocean current and tidal stream, 1/12° (about 9 km) hourly')]:
    if k == 'glocur' and int(static['course'].get('hours', 48)) > 246: note = 'ocean current and tidal stream, 0.25° every 3 hours for ten days; after that the last day\'s mean current is held'   # 31 Dec 2026: a whole ocean (fetch.py)
    add('tide', k, name, note, ['u', 'v'], dict(u=0.001, v=0.001), 2, 1)
# 16 Dec 2026 (Stuart 12:5x, "App works it out"): the SHOM layer also carries its compact form: the atlas itself (both tide sizes, 13 frames,
# 500 m, this area's part, sea cells only) as one file, and the St Malo high waters with their tide sizes. An app that knows the form works
# the stream out at 500 m for any hour; an app that does not reads the hourly files as before. Format: Records/SHOM brief for TOOLS FIXES.
_shom = next((l for l in layers if l['id'] == 'shom'), None); _zs = load('shom') if _shom else None
if _shom and _zs is not None and 'hw_t' in _zs:
    _A = np.load(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'tides', 'atlas562.npz'))
    _iy = np.where((_A['lat'] >= _zs['lat'][0] - 1e-6) & (_A['lat'] <= _zs['lat'][-1] + 1e-6))[0]; _ix = np.where((_A['lon'] >= _zs['lon'][0] - 1e-6) & (_A['lon'] <= _zs['lon'][-1] + 1e-6))[0]
    _u = _A['u'][:, :, _iy[0]:_iy[-1] + 1, _ix[0]:_ix[-1] + 1]; _v = _A['v'][:, :, _iy[0]:_iy[-1] + 1, _ix[0]:_ix[-1] + 1]
    _sea = _u[0, 0] != -32768; _rows = []; _n = 0
    for _y in range(_sea.shape[0]):
        _xs = np.where(_sea[_y])[0]
        if len(_xs): _rows.append([int(_xs[0]), int(_xs[-1]), _n]); _n += int(_xs[-1] - _xs[0] + 1)
        else: _rows.append(None)
    _buf = bytearray(); _idx = {}
    for _k, _a in (('u', _u), ('v', _v)):
        _parts = [_a[c, f, _y, r[0]:r[1] + 1] for c in range(_a.shape[0]) for f in range(_a.shape[1]) for _y, r in enumerate(_rows) if r]
        _q = np.concatenate(_parts).astype('<i2'); _idx[_k] = dict(off=len(_buf), n=int(_q.size), scale=0.001); _buf.extend(_q.tobytes())
    open(f'{OUT}/shom-atlas.wasm', 'wb').write(bytes(_buf))
    _la, _lo = _A['lat'][_iy], _A['lon'][_ix]
    _shom['atlas'] = dict(file='shom-atlas.wasm', bytes=len(_buf), gz=len(gzip.compress(bytes(_buf), 6)), lat0=float(_la[0]), dlat=float((_la[-1] - _la[0]) / (len(_la) - 1)), ny=len(_la),
                          lon0=float(_lo[0]), dlon=float((_lo[-1] - _lo[0]) / (len(_lo) - 1)), nx=len(_lo), rows=_rows, plane=_n, order='size, frame, row', sizes=[int(c) for c in _A['coeff']],
                          frames_min=[int(m) - 360 for m in _A['minutes']], ref='St Malo high water', **_idx)
    _h0t, _h1t = T0 + (_shom['full']['hours'][0] - 7) * 3600, T0 + (_shom['full']['hours'][-1] + 7) * 3600
    _shom['hw'] = [[int(round(t)), round(float(c), 1)] for t, c in zip(_zs['hw_t'], _zs['hw_c']) if _h0t <= t <= _h1t]   # [epoch s, tide size as a coefficient]
    print('shom compact form:', len(_buf), 'bytes atlas,', len(_shom['hw']), 'high waters')

# 19 Dec 2026 (Stuart 16:39 "lets get this built to integrate in to the test site", "Both with explained options in settings"): FirstShift Solent
# tide constants (layers fssol_t1 West, fssol_t2 Central, fssol_t3 East; full 100 m, lite 200 m). Each file holds, per sea cell, the mean and
# the cos and sin parts of 17 constituents for u and v (int16 mm/s); 'consts' gives each constituent's speed and, for 62 days from 2 days
# before this pack, its angle at 00:00 UTC and nodal factor, so an app works the stream out for any moment in those days:
# u = mean + sum f (a cos(th0 + speed h) + b sin(th0 + speed h)). Held from any Race app whose code does not name 'fssol' (race_copy.sh).
# 22 Dec 2026: two sets, the published Solent model (fssol_t*) and its rebuild for the test app (fssolx_t*, from fssolc/next; race_copy.sh)
import zlib
for _fd, _pref, _what in ((os.path.join(D, 'fssolc'), 'fssol', 'FirstShift Solent tide model'), (os.path.join(D, 'fssolc', 'next'), 'fssolx', 'FirstShift Solent tide model (rebuild under test)')):
  if os.path.exists(os.path.join(_fd, 'fssolc.json')):
      _H = json.load(open(os.path.join(_fd, 'fssolc.json'))); _i0 = max(0, int((T0 - _H['d0']) // 86400) - 2); _i1 = min(len(_H['th0']), _i0 + 62)
      _d0 = _H['d0'] + _i0 * 86400; _NC = len(_H['constituents'])
      _cons = dict(c=_H['constituents'], d0=int(_d0), th0=_H['th0'][_i0:_i1], f=_H['f'][_i0:_i1], planes=_H['planes'])
      _span = [(_d0 - T0) / 3600.0, (_H['d0'] + _i1 * 86400 - T0) / 3600.0]
      _B = static['box']
      _INSHORE = os.path.basename(os.path.normpath(ST)) in ('solent-area',)   # the inshore pack keeps every harbour and river
      # inner waters left out of offshore packs (lat_min, lat_max, lon_min, lon_max): Southampton Water above Calshot; Portsmouth, Langstone and
      # Chichester harbours; Poole Harbour inside the entrance
      _INNER = [(50.825, 51.0, -1.47, -1.28), (50.795, 51.0, -1.13, -0.78), (50.687, 51.0, -2.10, -1.945)]
      def _fs_cut(b, P, npl):
          D = np.frombuffer(b, '<i2').reshape(npl, P['plane']); rows = []; cols = []; off = 0
          for y, r in enumerate(P['rows']):
              if not r: rows.append(None); continue
              la = P['lat0'] + y * P['dlat']; xs = np.arange(r[0], r[1] + 1); lo = P['lon0'] + xs * P['dlon']
              out = np.zeros(len(xs), bool)
              for a, bb, c, d in _INNER: out |= (la >= a) & (la <= bb) & (lo >= c) & (lo <= d)
              keep = np.flatnonzero(~out & (D[0, r[2]:r[2] + len(xs)] != -32768))
              if not len(keep): rows.append(None); continue
              k0, k1 = int(keep[0]), int(keep[-1]); seg = D[:, r[2] + k0:r[2] + k1 + 1].copy()
              seg[:, out[k0:k1 + 1]] = -32768; cols.append(seg); rows.append([int(r[0] + k0), int(r[0] + k1), off]); off += k1 - k0 + 1
          return np.ascontiguousarray(np.concatenate(cols, 1)).tobytes(), rows
      for _n, _pn in enumerate(['west', 'central', 'east'], 1):
          _F, _L = _H['parts'].get('100-' + _pn), _H['parts'].get('200-' + _pn)
          if not _F or not _L: continue
          if _F['lat0'] > _B['n'] or _F['lat0'] + _F['ny'] * _F['dlat'] < _B['s'] or _F['lon0'] > _B['e'] or _F['lon0'] + _F['nx'] * _F['dlon'] < _B['w']: continue
          _id = f'{_pref}_t{_n}'; _v = {}
          for _c, _P in (('full', _F), ('lite', _L)):
              _b = open(os.path.join(_fd, _P['file']), 'rb').read(); _rows = _P['rows']
              if not _INSHORE:   # 19 Dec 2026 (Stuart 23:53 "Yes"): offshore packs leave out the inner waters no race route goes near
                  _b, _rows = _fs_cut(_b, _P, 2 + 4 * _NC)
              open(f'{OUT}/{_id}-{_c}.wasm', 'wb').write(_b)
              _v[_c] = dict(file=f'{_id}-{_c}.wasm', bytes=len(_b), gz=len(gzip.compress(_b, 6)), lat0=_P['lat0'], dlat=_P['dlat'], ny=_P['ny'], lon0=_P['lon0'], dlon=_P['dlon'], nx=_P['nx'],
                            rows=_rows, plane=sum(r[1] - r[0] + 1 for r in _rows if r), nplanes=2 + 4 * _NC, scale=0.001, res_km=_P['res_m'] / 1000.0, hours=_span)
          layers.append(dict(id=_id, kind='tide', name='FirstShift coastal', part=_pn, version=int(_H['run'][0]) + (0 if _pref == 'fssol' else 1 + zlib.crc32(json.dumps(_H['parts'], sort_keys=True).encode()) % 100000),   # 22 Dec 2026: the rebuild has the same run dates, so its own number, else a test app that has the old files keeps them
                             # version: the fit's run start; a new number = new files to download (19 Dec 2026)
                             note=_what + ', tide only, %s part; tide constants: any moment in the next 2 months, 100 m (lite 200 m)' % _pn,
                             consts=_cons, **_v))
          print(_pref, 'constants', _id, _pn, 'full', _v['full']['bytes'], 'lite', _v['lite']['bytes'])

# 23 Dec 2026 (Stuart 07:13; TOOLS 07:35): the coastal models outside the Solent as fssol_t4 and up (scripts/coastal.py), each with "area",
# "part" and "inner" [w, s, e, n] (the model box less its edge band on open edges, cut to the part). A part whose 100 m file would be over
# coastal.MAXB is cut by longitude into pieces of about equal size, 100 m and 200 m at the same longitude. race_copy.sh: TEST only.
import coastal as _co, math as _m
_INSHORE = os.path.basename(os.path.normpath(ST)) in ('solent-area',)   # as for the Solent parts
if '_fs_cut' not in globals():   # an area pack without the Solent model: the same cut of the inner waters as the Solent parts use
    _INNER = [(50.825, 51.0, -1.47, -1.28), (50.795, 51.0, -1.13, -0.78), (50.687, 51.0, -2.10, -1.945)]
    def _fs_cut(b, P, npl):
        D = np.frombuffer(b, '<i2').reshape(npl, P['plane']); rows = []; cols = []; off = 0
        for y, r in enumerate(P['rows']):
            if not r: rows.append(None); continue
            la = P['lat0'] + y * P['dlat']; xs = np.arange(r[0], r[1] + 1); lo = P['lon0'] + xs * P['dlon']
            out = np.zeros(len(xs), bool)
            for a, bb, c, d in _INNER: out |= (la >= a) & (la <= bb) & (lo >= c) & (lo <= d)
            keep = np.flatnonzero(~out & (D[0, r[2]:r[2] + len(xs)] != -32768))
            if not len(keep): rows.append(None); continue
            k0, k1 = int(keep[0]), int(keep[-1]); seg = D[:, r[2] + k0:r[2] + k1 + 1].copy()
            seg[:, out[k0:k1 + 1]] = -32768; cols.append(seg); rows.append([int(r[0] + k0), int(r[0] + k1), off]); off += k1 - k0 + 1
        return np.ascontiguousarray(np.concatenate(cols, 1)).tobytes(), rows
def _co_lon(P, a, b):   # the part's cells between longitudes a and b, in the same rows form, with its own lon0 and nx
    x0 = max(0, int(_m.floor((a - P['lon0']) / P['dlon'] + 1e-9))); x1 = min(P['nx'] - 1, int(_m.ceil((b - P['lon0']) / P['dlon'] - 1e-9)) - 1)
    return x0, x1
def _co_cut(b, P, npl, x0, x1):
    D = np.frombuffer(b, '<i2').reshape(npl, P['plane']); rows = []; cols = []; off = 0
    for r in P['rows']:
        if not r: rows.append(None); continue
        a, c = max(r[0], x0), min(r[1], x1)
        if a > c: rows.append(None); continue
        cols.append(D[:, r[2] + a - r[0]:r[2] + c - r[0] + 1]); rows.append([a - x0, c - x0, off]); off += c - a + 1
    Q = dict(P, rows=rows, plane=off, lon0=P['lon0'] + x0 * P['dlon'], nx=x1 - x0 + 1)
    return (np.ascontiguousarray(np.concatenate(cols, 1)).tobytes() if cols else b''), Q
def _co_blank(b, P, npl, boxes):   # 25 Dec 2026: cells in these boxes (s, n, w, e) become "no tide here"; same size, same rows
    D = np.frombuffer(b, '<i2').reshape(npl, P['plane']).copy(); n = 0
    for y, r in enumerate(P['rows']):
        if not r: continue
        la = P['lat0'] + y * P['dlat']; lo = P['lon0'] + np.arange(r[0], r[1] + 1) * P['dlon']
        for s, nn, w, e in boxes:
            if s <= la <= nn: k = r[2] + np.flatnonzero((lo >= w) & (lo <= e)); n += int((D[0, k] != -32768).sum()); D[:, k] = -32768
    return np.ascontiguousarray(D).tobytes(), n
def _co_splits(P, k):   # k-1 cut longitudes with about equal cells either side
    if k <= 1: return []
    n = np.zeros(P['nx'])
    for r in P['rows']:
        if r: n[r[0]:r[1] + 1] += 1
    c = np.cumsum(n); return [P['lon0'] + (int(np.searchsorted(c, c[-1] * j / k)) + 0.5) * P['dlon'] for j in range(1, k)]
for _num, _pre, _pn, _area, _names in (_co.LAYERS if _co.ON else []):
    _cd = os.path.join(D, 'fssolc', 'coastal', _pre); _M = _co.MODELS[_pre]
    if not os.path.exists(os.path.join(_cd, _pre + 'c.json')) or not _co.overlaps(_M['box'], static['box']): continue
    _H = json.load(open(os.path.join(_cd, _pre + 'c.json'))); _F0, _L0 = _H['parts'].get('100-' + _pn), _H['parts'].get('200-' + _pn)
    if not _F0 or not _L0: print('coastal', _pre, _pn, 'not in the header'); continue
    _i0 = max(0, int((T0 - _H['d0']) // 86400) - 2); _i1 = min(len(_H['th0']), _i0 + 62); _d0 = _H['d0'] + _i0 * 86400; _NC = len(_H['constituents'])
    _cons = dict(c=_H['constituents'], d0=int(_d0), th0=_H['th0'][_i0:_i1], f=_H['f'][_i0:_i1], planes=_H['planes'])
    _span = [(_d0 - T0) / 3600.0, (_H['d0'] + _i1 * 86400 - T0) / 3600.0]; _B = static['box']; _npl = 2 + 4 * _NC
    _bF = open(os.path.join(_cd, _F0['file']), 'rb').read(); _bL = open(os.path.join(_cd, _L0['file']), 'rb').read()
    _cuts = [_F0['lon0']] + _co_splits(_F0, len(_names)) + [_F0['lon0'] + _F0['nx'] * _F0['dlon']]
    s_, n_, w_, e_ = _M['box']; _bd = _co.BAND_KM / 111.2; _bo = _co.BAND_KM / (111.2 * _m.cos(_m.radians((s_ + n_) / 2)))
    _box_in = [w_ + (_bo if 'w' in _M['open'] else 0), s_ + (_bd if 's' in _M['open'] else 0), e_ - (_bo if 'e' in _M['open'] else 0), n_ - (_bd if 'n' in _M['open'] else 0)]
    _ver = int(_H['run'][0]) + 1 + zlib.crc32(json.dumps(_H['parts'], sort_keys=True).encode()) % 100000
    for _j, _nm in enumerate(_names):
        _a, _b2 = _cuts[_j], _cuts[_j + 1]
        if not _co.overlaps((_F0['lat0'], _F0['lat0'] + _F0['ny'] * _F0['dlat'], _a, _b2), _B): continue
        _id = f'fssol_t{_num + _j}'; _v = {}; _ok = True
        for _c, _P, _b in (('full', _F0, _bF), ('lite', _L0, _bL)):
            _x0, _x1 = _co_lon(_P, _a, _b2); _bb, _Q = _co_cut(_b, _P, _npl, _x0, _x1)
            if not _INSHORE: _bb, _rr = _fs_cut(_bb, _Q, _npl); _Q = dict(_Q, rows=_rr)
            if _num + _j in _co.BLANK and _bb: _bb, _nb = _co_blank(_bb, dict(_Q, plane=sum(r[1] - r[0] + 1 for r in _Q['rows'] if r)), _npl, _co.BLANK[_num + _j]); print('coastal', _id, _c, _nb, 'cells blanked')   # after the cut: the file keeps its size and rows
            if len(_bb) > _co.MAXB: print('coastal', _id, _c, len(_bb), 'bytes: over', _co.MAXB, '- left out'); _ok = False; break
            if not _bb: _ok = False; break
            open(f'{OUT}/{_id}-{_c}.wasm', 'wb').write(_bb)
            _v[_c] = dict(file=f'{_id}-{_c}.wasm', bytes=len(_bb), gz=len(gzip.compress(_bb, 6)), lat0=_Q['lat0'], dlat=_Q['dlat'], ny=_Q['ny'], lon0=_Q['lon0'], dlon=_Q['dlon'], nx=_Q['nx'],
                          rows=_Q['rows'], plane=sum(r[1] - r[0] + 1 for r in _Q['rows'] if r), nplanes=_npl, scale=0.001, res_km=_P['res_m'] / 1000.0, hours=_span)
        if not _ok: continue
        _inner = [round(max(_box_in[0], _a), 5), round(_box_in[1], 5), round(min(_box_in[2], _b2), 5), round(_box_in[3], 5)]
        layers.append(dict(id=_id, kind='tide', name='FirstShift coastal', area=_area, part=_nm, inner=_inner, version=_ver + (1 if _num + _j in _co.BLANK else 0),
                           note='FirstShift coastal tide model, %s, %s part; tide only; tide constants: any moment in the next 2 months, 100 m (lite 200 m)' % (_area, _nm),
                           consts=_cons, **_v))
        print('coastal', _id, _area, _nm, 'full', _v['full']['bytes'], 'lite', _v['lite']['bytes'])

# 19 Dec 2026 (Stuart 09:49 "Yes go", HW1, high water at the boat): sea level with the tide, a layer of its own kind 'level', one field h in
# metres (scale 0.001) above the geoid, about mean sea level, NOT above chart datum. Hourly, same grid and window as the tidal streams.
# An app whose code does not know the layer never receives it (tools/race_copy.sh holds it out of any Race branch whose pages do not name it).
for k, name, note in [('nwsssh', 'Copernicus NW Shelf sea level', 'height of the sea with the tide, above mean sea level (not chart datum), 1.5 km hourly'),
                      ('ibissh', 'Copernicus Iberia-Biscay-Ireland sea level', 'height of the sea with the tide, above mean sea level (not chart datum), 3 km hourly means')]:
    add('level', k, name, note, ['h'], dict(h=0.001), 2, 1)

for k, name, note, sp in [('nwswav', 'Copernicus NW Shelf waves', 'height, direction, period; 1.5 km hourly', 3), ('ecwav', 'ECMWF waves', '0.25°, 3-hourly', 1)]:
    z = load(k)
    if z is not None:
        for q in ('hs', 'dir', 'tp'): z[q] = np.where(z[q] > 1000, np.nan, z[q])
        np.savez(f'{D}/{k}.npz', **{a: (b if a != 'hours' else b - (float(z['t0']) - T0) / 3600) for a, b in z.items()})
    if k == 'ecwav' and int(static['course'].get('hours', 48)) > 246: sp = 2   # 31 Dec 2026: a whole ocean: every second point in the phone's file (0.5 degree; 16 MB to 4 MB)
    add('wave', k, name, note, ['hs', 'dir', 'tp'], dict(hs=0.01, dir=0.1, tp=0.01), sp, 3)

_m = load('ecmet')
add('met', 'ecmet', 'ECMWF weather', 'gusts, pressure, rain, thunderstorm energy, cloud, air and sea temperature; 0.25°, 3-hourly', ['gust', 'msl', 'rain', 'cape', 'cloud', 'temp'] + (['sst'] if _m is not None and 'sst' in _m else []),
    dict(gust=0.01, msl=0.1, rain=0.01, cape=1.0, cloud=1.0, temp=0.01, sst=0.01), 1, 6)

for m in range(1, 11):   # ECMWF ensemble members: routed only when you ask for the ensemble
    add('ens', f'e{m:02d}', f'ECMWF ensemble member {m}', '0.25°, 6-hourly then 12-hourly', ['u', 'v'], dict(u=0.01, v=0.01), 1, 1)

# depth and coast are static for the race area
for f in os.listdir(ST):
    if f.endswith('.wasm') or f.endswith('-runs.json'): shutil.copy(os.path.join(ST, f), OUT)
layers.append(static['depth'])

ov = None
if os.path.exists(f'{D}/overview.npz'):
    z = np.load(f'{D}/overview.npz'); buf = bytearray(); idx = {}
    for k, sc in (('msl', 0.1), ('u', 0.01), ('v', 0.01)):
        q = np.clip(np.rint(np.asarray(z[k] if k != 'msl' else z['msl'] / 100) / sc), -32768, 32767).astype('<i2'); idx[k] = dict(off=len(buf), n=int(q.size), scale=sc); buf.extend(q.tobytes())
    lsm = (z['lsm'] > 0.5).astype(np.uint8); off = len(buf); buf.extend(np.packbits(lsm.ravel()).tobytes())
    open(f'{OUT}/overview.wasm', 'wb').write(bytes(buf)); la, lo = z['lat'], z['lon']; shift = (float(z['t0']) - T0) / 3600
    ov = dict(file='overview.wasm', bytes=len(buf), gz=len(gzip.compress(bytes(buf), 6)), lat0=float(la[0]), dlat=float(la[1] - la[0]), ny=len(la), lon0=float(lo[0]), dlon=float(lo[1] - lo[0]), nx=len(lo),
              hours=[float(h) + shift for h in z['hours']], lsm=dict(off=off, lat0=float(z['lsm_lat'][0]), dlat=0.25, ny=lsm.shape[0], lon0=float(z['lsm_lon'][0]), dlon=0.25, nx=lsm.shape[1]), **idx,
              name='ECMWF overview, north-west Europe', note='1°, 6-hourly, 3 days: pressure and wind')

course = dict(static['course']); course['window'] = [h0, h1]
made = time.strftime('Built %H:%M UTC %a %d %b %Y', time.gmtime())
meta = dict(built=int(time.time()), t0=T0, run=time.strftime('%H:%M UTC, %a %d %b %Y', time.gmtime(T0)), made=made + '. Live forecasts; fleet from the 2026 entry list until 2027 entries are published',
            live=True, runs=runs, layers=layers, overview=ov, coast=static['coast'], fleet=static['fleet'], course=course)
json.dump(meta, open(f'{OUT}/pack.json', 'w'), separators=(',', ':'))
print('layers', [L['id'] for L in layers], 'full MB', round(sum(L['full']['gz'] for L in layers) / 1e6, 2))
