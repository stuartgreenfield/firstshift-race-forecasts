"""Read-only probe (FORECASTS, Stuart 15 Dec 2026 15:27 "B and c"): SHOM COURANTS2D (Licence Ouverte v2.0, not for navigation).
Download the archive, list its files, show the format, and measure point spacing round the Channel Islands."""
import subprocess, os, glob, re, collections, numpy as np
U = 'https://services.data.shom.fr/INSPIRE/telechargement/prepackageGroup/COURANTS2D-PACK_DL/prepackage/C2D/file/C2D.7z'
os.makedirs('c2d', exist_ok=True)
r = subprocess.run(['curl', '-sSL', '-m', '300', '-o', 'c2d/C2D.7z', '-w', '%{http_code} %{size_download}', U], capture_output=True, text=True)
print('download:', r.stdout, r.stderr[:200], flush=True)
subprocess.run(['7z', 'x', '-y', '-oc2d/x', 'c2d/C2D.7z'], capture_output=True)
files = sorted(p for p in glob.glob('c2d/x/**/*', recursive=True) if os.path.isfile(p))
print(len(files), 'files'); exts = collections.Counter(os.path.splitext(p)[1].lower() for p in files); print(exts)
for p in files[:60]: print(f'  {os.path.getsize(p):>10d}  {p[6:]}')
for p in [f for f in files if f.lower().endswith(('.txt', '.dat', '.csv', '.xyz', '.c2d'))][:3] + [f for f in files if re.search('readme|lisez|notice|descr', f, re.I)][:3]:
    print('\n== HEAD', p); print(open(p, errors='replace').read(1500))
