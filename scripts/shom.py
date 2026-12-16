"""SHOM 2D tidal atlas as an hourly tide layer (FORECASTS window, Stuart 16 Dec 2026 12:11 "yes go"; source of times chosen ~12:25).

The atlas (tides/atlas562.npz, from SHOM's ATLASCOURANTS2D_NETCDF Golfe Normand-Breton, Licence Ouverte Etalab 2.0) holds the surface
stream in mm/s for 13 frames, 6 h before to 6 h after high water at St Malo, for coefficient 45 (mean neaps) and 95 (mean springs).
St Malo high waters and tide sizes come from the Copernicus NW Shelf sea level every 15 minutes, read at the sea cell nearest St Malo.
Checks and reasons: Records/SHOM/SHOM-ATLAS-NORMAND-BRETON-CHECK-2026-12-16.md in Stuart's Records."""
import json, numpy as np

SSH = ('https://s3.waw3-1.cloudferro.com/mdl-arco-geo-041/arco/NWSHELF_ANALYSISFORECAST_PHY_004_013/'
       'cmems_mod_nws_phy-ssh_anfc_1.5km-2D_PT15M-i_202511/geoChunked.zarr')
ST_MALO = (48.641167, -2.0275)            # Shom RAM, Saint-Malo
R45, R95 = 9.3 - 4.3, 12.2 - 1.5          # Shom RAM Saint-Malo: PMME - BMME (neap range), PMVE - BMVE (spring range), metres


def stmalo_sea_level(t_from, t_to, get):
    """Times (epoch s) and sea level (m) every 15 min at the sea cell nearest St Malo. get(url) is fetch.py's downloader."""
    import numcodecs
    md = json.loads(get(SSH + '/.zmetadata'))['metadata']
    dec = lambda b, dt: np.frombuffer(numcodecs.Blosc().decode(b), dtype=dt)
    def coord(n):
        z = md[f'{n}/.zarray']; s, c = z['shape'][0], z['chunks'][0]
        return np.concatenate([dec(get(f'{SSH}/{n}/{i}'), z['dtype']) for i in range((s + c - 1) // c)])[:s]
    la = coord('latitude'); lo = coord('longitude'); t = coord('time')
    za = md['zos/.zarray']; at = md['zos/.zattrs']; ch = za['chunks']; fill = za['fill_value']
    it = np.where((t >= t_from) & (t <= t_to))[0]
    if not len(it): raise SystemExit('shom: the sea level store holds none of these times')
    iy0 = int(np.abs(la - ST_MALO[0]).argmin()); ix0 = int(np.abs(lo - ST_MALO[1]).argmin())
    cache = {}
    def chunk(k):
        if k not in cache:
            try: b = get(f'{SSH}/zos/{k[0]}.{k[1]}.{k[2]}')
            except Exception as e:
                if getattr(e, 'code', None) in (403, 404): b = None   # a square not stored holds no sea
                else: raise
            cache[k] = np.full(ch, fill, za['dtype']) if b is None else dec(b, za['dtype']).reshape(ch)
        return cache[k]
    for _, iy, ix in sorted((abs(dy) + abs(dx), iy0 + dy, ix0 + dx) for dy in range(-4, 5) for dx in range(-4, 5)):
        z = np.concatenate([chunk((tb, iy // ch[1], ix // ch[2]))[:, iy % ch[1], ix % ch[2]] for tb in range(it[0] // ch[0], it[-1] // ch[0] + 1)])
        z = z[it - (it[0] // ch[0]) * ch[0]]; ok = z != fill
        if not ok.any(): continue
        last = int(np.where(ok)[0][-1])   # the store's time line runs on past the end of the forecast: those steps are still empty
        if last < 96 or (~ok[:last + 1]).mean() > 0.01: continue   # land, or a cell that dries out
        good = ok[:last + 1]
        return t[it][:last + 1][good], z[:last + 1][good].astype('f8') * at['scale_factor'] + at['add_offset']
    raise SystemExit('shom: no sea cell near St Malo in the sea level store')


def high_waters(t, z, shift_min=0.0):
    """[(time, coefficient)] for each high water: turning points refined with a parabola through the 15-minute values; small wiggles
    (an extreme within 3 h of the last turn) dropped. Coefficient from the range (high water minus the mean of the low waters either
    side), straight line on St Malo's mean neap (45) and spring (95) ranges."""
    ex = []
    for i in range(1, len(z) - 1):
        if not ((z[i] >= z[i - 1] and z[i] > z[i + 1]) or (z[i] <= z[i - 1] and z[i] < z[i + 1])): continue
        if t[i + 1] - t[i - 1] > 1900: continue   # a gap in the series
        a = (z[i - 1] - 2 * z[i] + z[i + 1]) / 2; b = (z[i + 1] - z[i - 1]) / 2
        dx = -b / (2 * a) if a else 0.0; e = (t[i] + dx * (t[i + 1] - t[i - 1]) / 2, z[i] - (b * b / (4 * a) if a else 0.0), 'H' if a < 0 else 'L')
        if ex and ex[-1][2] == e[2]:
            if (e[2] == 'H') == (e[1] > ex[-1][1]): ex[-1] = e
            continue
        if ex and e[0] - ex[-1][0] < 3 * 3600: continue
        ex.append(e)
    out = []
    for i, (te, ze, k) in enumerate(ex):
        if k != 'H': continue
        lows = [ex[j][1] for j in (i - 1, i + 1) if 0 <= j < len(ex) and ex[j][2] == 'L']
        if not lows: continue
        out.append((te + shift_min * 60, 45 + 50 * (ze - np.mean(lows) - R45) / (R95 - R45)))
    return out


def fields(A, iy, ix, hws, want):
    """u, v (m/s) [hour, y, x] at the times wanted (epoch s), and the times kept: those within 6 h 15 min of a St Malo high water."""
    mins = A['minutes'].astype(float) - 360.0   # frame times, minutes after high water (-360 .. +360)
    c45, c95 = [float(x) for x in A['coeff']]
    sl = (slice(None), slice(None), slice(iy[0], iy[-1] + 1), slice(ix[0], ix[-1] + 1))
    raw = {k: A[k][sl] for k in ('u', 'v')}   # [coeff, frame, y, x] int16 mm/s
    land = raw['u'][0, 0] == -32768
    fl = {k: np.where(raw[k] == -32768, np.nan, raw[k].astype('f4') / 1000.0) for k in raw}
    hw_t = np.array([h[0] for h in hws]); U = []; V = []; kept = []
    for w in want:
        if not len(hw_t): break
        j = int(np.argmin(np.abs(hw_t - w))); m = (w - hw_t[j]) / 60.0
        if abs(m) > 375: continue   # no high water near enough: no tide from this layer (the next model is read)
        m = min(max(m, mins[0]), mins[-1]); k = min(int(np.searchsorted(mins, m, side='right')) - 1, len(mins) - 2); f = (m - mins[k]) / (mins[k + 1] - mins[k])
        g = (hws[j][1] - c45) / (c95 - c45)   # tide size: 0 at mean neaps, 1 at mean springs, beyond either for bigger or smaller tides
        one = {}
        for key in ('u', 'v'):
            a45 = fl[key][0, k] * (1 - f) + fl[key][0, k + 1] * f; a95 = fl[key][1, k] * (1 - f) + fl[key][1, k + 1] * f
            one[key] = np.where(land, np.nan, a45 + g * (a95 - a45))
        U.append(one['u']); V.append(one['v']); kept.append(w)
    return np.array(U, 'f4'), np.array(V, 'f4'), kept
