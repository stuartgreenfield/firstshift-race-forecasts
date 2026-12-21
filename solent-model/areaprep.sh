#!/usr/bin/env bash
# 21 Dec 2026: inputs for one coastal area, made once before its 18 model parts: depths (EMODnet), mean sea level above LAT and edge tide
# constituents (Copernicus record). Usage: SOLENT_CFG=areas/<name>.json bash areaprep.sh
set -euo pipefail
cd "$(dirname "$0")"; CF=${SOLENT_CFG}; export SOLENT_CFG=$(readlink -f "$CF")
read DD BATHY Z0F HARMF S N W E < <(python3 -c "import json;c=json.load(open('$CF'));print(c['data'],c['bathy'],c['z0'],c['harm'],*c['box'])")
mkdir -p "$DD"
[ -s "$BATHY" ] || curl -sS -m 300 -o "$BATHY" "https://ows.emodnet-bathymetry.eu/wcs?service=WCS&version=2.0.1&request=GetCoverage&coverageId=emodnet__mean&format=image/tiff&subset=Lat($S,$N)&subset=Long($W,$E)"
python3 -c "import rasterio;r=rasterio.open('$BATHY');z=r.read(1);print('bathy',r.shape,'deepest',float(z.min()),'m')"
[ -s "$Z0F" ] || python3 z0.py | tail -3
[ -s "$HARMF" ] || python3 harm.py "$HARMF" | tail -3
ls -la "$DD"
