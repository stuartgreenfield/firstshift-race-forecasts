#!/usr/bin/env bash
# Solent model test run (FirstShift FORECASTS, Dec 2026): depths, datum, edges, model, port check. Settings in config.json.
set -euo pipefail
cd "$(dirname "$0")"; mkdir -p data run
read S N W E < <(python3 -c "import json;b=json.load(open('config.json'))['box'];print(*b)")
[ -s data/bathy.tif ] || curl -sS -m 300 -o data/bathy.tif "https://ows.emodnet-bathymetry.eu/wcs?service=WCS&version=2.0.1&request=GetCoverage&coverageId=emodnet__mean&format=image/tiff&subset=Lat($S,$N)&subset=Long($W,$E)"
[ -s data/z0pts.npy ] || python3 z0.py | tail -8
START=${SOLENT_START:-$(python3 -c "import json;print(json.load(open('config.json'))['start'])")}; END=${SOLENT_END:-$(python3 -c "import json;print(json.load(open('config.json'))['end'])")}
MODE=${SOLENT_MODE:-$(python3 -c "import json;print(json.load(open('config.json')).get('edge_tide','full'))")}
echo "period $START to $END"

if [ "$MODE" != full ]; then [ -s data/harm.pkl ] || python3 harm.py | tail -3; fi
if [ "$MODE" = fes ]; then [ -s data/fes_box.npz ] || { echo "no FES2022 yet (the fes fetch job fills the cache): edges from the Copernicus constituents"; MODE=harm; }; fi
echo "edge tide: $MODE"
python3 prep.py "$START" "$END" "$MODE" run | tail -4
if [ "${SOLENT_SEABED:-0}" = 1 ]; then python3 seabed.py run; fi   # 20 Dec 2026: Manning by sea-bed type (EMODnet EUSeaMap substrate)
python3 ports.py
gcc -O3 -march=native -fopenmp -w -o swe swe.c -lm
read NY NX LAT0 DLAT DLON NB NT BDT < <(python3 -c "import json;h=json.load(open('run/hdr.json'));print(h['ny'],h['nx'],h['lat0'],h['dlat'],h['dlon'],h['nb'],h['nt'],h['dt'])")
read TEND OUT0 OUTDT MANN < <(python3 -c "
import json;c=json.load(open('config.json'));h=json.load(open('run/hdr.json'))
print(int((h['nt']-1)*h['dt']-2400), int(c['spinup_h']*3600), c.get('out_every_s',3600), c.get('manning',0.025))")
MANN=${SOLENT_MANN:-$MANN}
echo "model: $NY x $NX, $TEND s, threads $(nproc)"
OMP_NUM_THREADS=$(nproc) ./swe $NY $NX $LAT0 $DLAT $DLON $NB $NT $BDT $TEND 1.0 $OUT0 $OUTDT $MANN 0 2>&1 | tee run/log.txt
if [ "${SOLENT_CHECK:-1}" = 1 ]; then python3 tidecheck.py run | tee run/check.txt; python3 lwsum.py run || true; fi
if [ -n "${SOLENT_LAYER:-}" ]; then python3 tolayer.py run "$SOLENT_LAYER" 3600; fi   # 19 Dec 2026: the app layer file (fssol)
