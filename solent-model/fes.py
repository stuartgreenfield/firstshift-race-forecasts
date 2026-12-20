"""FES2022 tide heights for the model's open edges (FORECASTS, 18 Dec 2026; Stuart chose 'Independent edge tides').
Licence: FES2022 heights may be used for any purpose with the credit below; registration with AVISO+ required. FES does not
distribute currents, so edge currents stay with the Copernicus constituents (harm.py).
Credit: "The FES2022 Tide product was funded by CNES, produced by LEGOS, NOVELTIS and CLS and made freely available by AVISO".

  python3 fes.py fetch       download the extrapolated FES2022b constituents from AVISO+ (SFTP, login from the GitHub
                             secrets AVISO_USER and AVISO_PASS), keep only the model box plus a margin in data/fes_box.npz,
                             delete each global file at once. With no login it says so and stops cleanly (exit 0).
  fes.tide(lat, lon, t)      heights (m) at points for unix times t, from data/fes_box.npz.
Nothing from FES is ever committed: data/ is ignored, the job keeps fes_box.npz only in its own cache.
The login never appears in logs or files: it is read from the environment and passed only to the FTP connection."""
import os, sys, json, lzma, tempfile, numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
BOX = os.path.join(HERE, 'data', 'fes_box.npz')
HOST = 'ftp-access.aviso.altimetry.fr'; DIR = '/auxiliary/tide_model/fes2022b/ocean_tide_extrapolated'
# the constituents that matter in the Channel (semi-diurnal, diurnal, and the shallow-water ones that shape Solent tides)
WAVES = ['m2', 's2', 'n2', 'k2', '2n2', 'mu2', 'nu2', 'l2', 't2', 'lambda2', 'eps2', 'r2', 'mks2',
         'k1', 'o1', 'p1', 'q1', 'j1', 's1', 'm3', 'm4', 'ms4', 'mn4', 'n4', 's4', 'm6', 'm8']
MARGIN = 0.25   # degrees round the model box

def fetch(only=None):
    user, pw = os.environ.get('AVISO_USER', ''), os.environ.get('AVISO_PASS', '')
    if not user or not pw:
        print('FES skipped: the GitHub secrets AVISO_USER and AVISO_PASS are not set (Stuart, FC20)'); return 0
    import netCDF4
    S, N, W, E = json.load(open(os.path.join(HERE, 'config.json')))['box']
    have = dict(np.load(BOX)) if os.path.exists(BOX) else {}
    # 19 Dec 2026: AVISO+'s FTP server does not offer TLS ("500 AUTH not understood", run 50491694250) and plain FTP would send the
    # password unencrypted, so SFTP (SSH, port 2221) is used instead.
    import paramiko
    import time as _t
    for _try in range(6):   # 20 Dec 2026: AVISO+ sometimes times out a connection (n2, m8 in runs 50549415354, 50559274169); wait and try again
        try:
            tr = paramiko.Transport((HOST, 2221)); tr.connect(username=user, password=pw); break
        except Exception as e:
            print('FES: connection attempt', _try + 1, 'failed:', type(e).__name__, flush=True)
            if _try == 5: raise
            _t.sleep(60 * (_try + 1))
    sftp = paramiko.SFTPClient.from_transport(tr)
    try:
        names = set(sftp.listdir(DIR))
    except IOError:
        print('FES: folder not found on the SFTP server; top level holds:', sorted(sftp.listdir('/'))[:30]); raise
    print('FES: signed in to AVISO+ (SFTP), constituents listed:', len(names), flush=True)
    for w in (only or WAVES):
        f = f'{w}_fes2022.nc.xz'
        if f'{w}_amp' in have: continue
        if f not in names: print('not on AVISO+:', f); continue
        with tempfile.TemporaryDirectory() as td:
            xz, nc = os.path.join(td, f), os.path.join(td, f[:-3])
            sftp.get(DIR + '/' + f, xz)
            with lzma.open(xz) as src, open(nc, 'wb') as dst:
                while True:
                    b = src.read(1 << 24)
                    if not b: break
                    dst.write(b)
            os.remove(xz)
            d = netCDF4.Dataset(nc); v = d.variables
            la = v['lat'][:]; lo = v['lon'][:]; lo = np.where(lo > 180, lo - 360, lo)
            iy = np.where((la >= S - MARGIN) & (la <= N + MARGIN))[0]; ix = np.where((lo >= W - MARGIN) & (lo <= E + MARGIN))[0]
            amp = v['amplitude'][iy.min():iy.max() + 1, :][:, ix]; ph = v['phase'][iy.min():iy.max() + 1, :][:, ix]
            units = getattr(v['amplitude'], 'units', 'cm')
            scale = 0.01 if units.strip().lower() in ('cm', 'centimeters', 'centimetre', 'centimeter') else 1.0
            have[f'{w}_amp'] = np.ma.filled(amp.astype('f8'), np.nan) * scale; have[f'{w}_pha'] = np.ma.filled(ph.astype('f8'), np.nan)
            have['lat'] = np.asarray(la[iy]); have['lon'] = np.asarray(lo[ix])
            d.close()
        np.savez_compressed(BOX, **have)
        print('FES', w, 'kept', have[f'{w}_amp'].shape, 'cells round the box', flush=True)
    sftp.close(); tr.close()
    print('FES done:', sorted(k[:-4] for k in have if k.endswith('_amp')))
    return 0

def _bilinear(A, la, lo, plat, plon):
    """bilinear from the FES grid, ignoring missing (land) corners"""
    fy = np.interp(plat, la, np.arange(len(la))); fx = np.interp(plon, lo, np.arange(len(lo)))
    y0 = np.clip(np.floor(fy).astype(int), 0, len(la) - 2); x0 = np.clip(np.floor(fx).astype(int), 0, len(lo) - 2)
    wy, wx = fy - y0, fx - x0; acc = np.zeros(len(plat), complex); ws = np.zeros(len(plat))
    for dy, dx, w in ((0, 0, (1 - wy) * (1 - wx)), (1, 0, wy * (1 - wx)), (0, 1, (1 - wy) * wx), (1, 1, wy * wx)):
        a = A[y0 + dy, x0 + dx]; ok = ~np.isnan(a); acc[ok] += w[ok] * a[ok]; ws[ok] += w[ok]
    return np.where(ws > 0, acc / np.maximum(ws, 1e-9), np.nan)

def predict(names, amp, pha, t):
    """heights for unix times t from amplitudes (m) and Greenwich phase lags (deg), arrays [constituent, point];
    FES nodal corrections and astronomical arguments from pyTMD (the FES convention)."""
    import pyTMD.constituents as C
    mjd = np.asarray(t, 'f8') / 86400.0 + 40587.0
    pu, pf, G = C.arguments(mjd, list(names), corrections='FES')       # [time, constituent]
    th = np.radians(G) + pu
    return np.einsum('tc,tcp->tp', pf, np.cos(th[:, :, None] - np.radians(pha)[None]) * amp[None])

def tide(plat, plon, t):
    B = np.load(BOX); names = [k[:-4] for k in B.files if k.endswith('_amp')]
    hc = [_bilinear(B[n + '_amp'] * np.exp(-1j * np.radians(B[n + '_pha'])), B['lat'], B['lon'], plat, plon) for n in names]
    hc = np.array(hc)
    return predict(names, np.abs(hc), np.degrees(-np.angle(hc)) % 360, t)

def combine(paths):   # 19 Dec 2026: the waves are fetched in parallel jobs (one SFTP download takes about 25 min); put them together
    have = {}
    for q in paths:
        z = dict(np.load(q)); have.update(z)
    np.savez_compressed(BOX, **have); print('FES combined:', sorted(k[:-4] for k in have if k.endswith('_amp')))

if __name__ == '__main__':
    if len(sys.argv) > 2 and sys.argv[1] == 'fetch':   # fetch one wave: python3 fes.py fetch m2 (writes data/fes_box.npz with that wave only)
        sys.exit(fetch([sys.argv[2]]))
    if len(sys.argv) > 1 and sys.argv[1] == 'fetch': sys.exit(fetch())
    if len(sys.argv) > 2 and sys.argv[1] == 'combine': sys.exit(combine(sys.argv[2:]))
    print(__doc__)
