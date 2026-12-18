"""Read Copernicus NW Shelf 15-minute fields (geoChunked ARCO stores) for many cells at once: one download per chunk."""
import json, urllib.request, urllib.error, numpy as np, numcodecs
BASE = 'https://s3.waw3-1.cloudferro.com/mdl-arco-geo-041/arco/NWSHELF_ANALYSISFORECAST_PHY_004_013/'
SSH = BASE + 'cmems_mod_nws_phy-ssh_anfc_1.5km-2D_PT15M-i_202511/geoChunked.zarr'
CUR = BASE + 'cmems_mod_nws_phy-cur_anfc_1.5km-2D_PT15M-i_202511/geoChunked.zarr'
def get(u, missing_ok=False):
    err = None
    for _ in range(5):
        try: return urllib.request.urlopen(u, timeout=90).read()
        except urllib.error.HTTPError as e:
            if missing_ok and e.code in (403, 404): return None
            err = e
        except Exception as e: err = e
    raise err
dec = lambda b, dt: np.frombuffer(numcodecs.Blosc().decode(b), dtype=dt)
class Store:
    def __init__(s, url):
        s.url = url; s.md = json.loads(get(url + '/.zmetadata'))['metadata']
        s.lat = s.coord('latitude'); s.lon = s.coord('longitude'); s.t = s.coord('time'); s.cache = {}
    def coord(s, n):
        z = s.md[f'{n}/.zarray']; S, c = z['shape'][0], z['chunks'][0]
        return np.concatenate([dec(get(f'{s.url}/{n}/{i}'), z['dtype']) for i in range((S + c - 1) // c)])[:S]
    def series(s, var, cells, t_from, t_to):
        """cells: list of (iy, ix). Returns times, array [time, cell] (NaN where no sea)."""
        za = s.md[f'{var}/.zarray']; at = s.md[f'{var}/.zattrs']; ch = za['chunks']; fill = za['fill_value']
        it = np.where((s.t >= t_from) & (s.t <= t_to))[0]
        tbs = range(it[0] // ch[0], it[-1] // ch[0] + 1); out = np.full((len(it), len(cells)), np.nan)
        for k, (iy, ix) in enumerate(cells):
            col = []
            for tb in tbs:
                key = (var, tb, iy // ch[1], ix // ch[2])
                if key not in s.cache:
                    b = get(f'{s.url}/{var}/{tb}.{iy // ch[1]}.{ix // ch[2]}', missing_ok=True)
                    s.cache[key] = None if b is None else dec(b, za['dtype']).reshape(ch)
                c = s.cache[key]
                col.append(np.full(ch[0], fill, za['dtype']) if c is None else c[:, iy % ch[1], ix % ch[2]])
            z = np.concatenate(col)[it - tbs[0] * ch[0]].astype('f8')
            out[:, k] = np.where(z == fill, np.nan, z * at.get('scale_factor', 1) + at.get('add_offset', 0))
        return s.t[it], out
