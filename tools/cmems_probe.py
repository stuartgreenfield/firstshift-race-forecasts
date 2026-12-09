"""Copernicus Marine: when the ORIGINAL files of each product we use land, against the cloud copy (ARCO) we read now (FORECASTS window,
8 Dec 2026; their help pages: the subset copy is generally 1 to 4 hours after the original files). Read only, dry runs (nothing downloaded)."""
import os, sys, time, urllib.request
import copernicusmarine as cm
user = os.environ.get('COPERNICUSMARINE_SERVICE_USERNAME', 'firstshift'); pw = os.environ.get('COPERNICUSMARINE_SERVICE_PASSWORD', '')
print('password present:', bool(pw), 'user', user, flush=True)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import gate
DS = {'nwscur': 'cmems_mod_nws_phy-cur_anfc_1.5km-2D_PT1H-i', 'ibicur': 'cmems_mod_ibi_phy_anfc_0.027deg-2D_PT1H-m',
      'nwswav': 'cmems_mod_nws_wav_anfc_1.5km_PT1H-i', 'glocur': 'cmems_mod_glo_phy_anfc_merged-uv_PT1H-i'}
for k, ds in list(DS.items())[:1]:   # login test on one product
    for u in (user, 'stuart@greenfield.co.uk', 'sgreenfield', 'stuartgreenfield'):
        try:
            r = cm.get(dataset_id=ds, filter='*2026120[89]*', dry_run=True, username=u, password=pw, disable_progress_bar=True)
            fs = sorted(r.files, key=lambda f: str(f.last_modified_datetime))
            print(k, ds, 'as', u, len(fs), 'files; newest:', [(f.filename[-60:], str(f.last_modified_datetime)[:19]) for f in fs[-3:]], flush=True)
            break
        except Exception as e: print(k, 'as', u, 'failed:', str(e)[:200], flush=True)
    try:
        with urllib.request.urlopen(urllib.request.Request(gate.CMEMS[k] + '/.zmetadata', method='HEAD'), timeout=20) as x: print('   cloud copy (what we read) changed', x.headers.get('Last-Modified'), flush=True)
    except Exception as e: print('   cloud copy', str(e)[:80])
