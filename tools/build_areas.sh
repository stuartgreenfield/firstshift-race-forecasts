#!/bin/bash
# Stage 2: build the packs of one family (FS_ONLY) for one area, or for every area side by side ("all", the light families).
# Each area has its own time limit; an area that fails or runs out of time simply has no new pack, and the packer keeps its published one.
# Usage: tools/build_areas.sh <area|all> <minutes>
A="$1"; LIM="${2:-23}"
if [ "$A" = all ]; then AREAS="cervantes fastnet channel-area northsea-area irishsea-area biscay-area celtic-area solent-area tasman-area atlantic-area"; else AREAS="$A"; fi
mkdir -p logs site
( while sleep 10; do free -m | awk '/Mem:/{print $3}'; done > logs/mem.txt ) & MP=$!
for a in $AREAS; do
  if [ "$(python3 -c "import json;print(json.load(open('config/areas.json')).get('$a','on'))" 2>/dev/null || echo on)" = off ]; then echo "$a is switched off"; continue; fi
  ( FS_STATUS_PART="status-$a.json" timeout -k 30 "${LIM}m" python3 scripts/build.py "$a" > "logs/$a.txt" 2>&1; echo "$a finished, exit $? ($(date -u +%H:%M:%S))" >> "logs/$a.txt" ) &
done
for j in $(jobs -p); do [ "$j" != "$MP" ] && wait "$j"; done; kill $MP 2>/dev/null
for a in $AREAS; do [ -f "logs/$a.txt" ] && { echo "::group::$a"; cat "logs/$a.txt"; echo "::endgroup::"; tail -1 "logs/$a.txt"; }; done
echo "memory used at most: $(sort -n logs/mem.txt | tail -1) MB of $(free -m | awk '/Mem:/{print $2}') MB"
ls site
true
