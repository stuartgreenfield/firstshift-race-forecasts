#!/bin/bash
# Leaves only forecast data in the folder given (default ./site): each area's pack/ and pre/, and status.json. Nothing else is published.
set -e; S=${1:-site}; T=$(mktemp -d)
for d in "$S"/*/; do n=$(basename "$d"); for k in pack pre; do [ -d "$S/$n/$k" ] && { mkdir -p "$T/$n"; cp -r "$S/$n/$k" "$T/$n/"; }; done; done
[ -f "$S/status.json" ] && cp "$S/status.json" "$T/"
printf '# FirstShift Race forecasts\nForecast data only, written by the Race forecasts workflow of this repository. Published %s.\n' "$(date -u +%Y-%m-%dT%H:%MZ)" > "$T/README.md"
rm -rf "$S"; mv "$T" "$S"
