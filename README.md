# FirstShift Race forecasts

Forecast collection for FirstShift Race (set up 29 November 2026). The workflow `Race forecasts` collects weather, wave and tide
model runs for each race area as soon as they are out, builds the forecast packs and pre-routes, and publishes forecast data only to
the branch `site`. FirstShift Race's own sites are built from that branch. This repository holds no app code.

- `scripts/`: the collection and packing scripts, the same as FirstShift Route's (github.com/stuartgreenfield/firstshift-route).
- `static/`, `config/`: each area's fixed data and the on/off switch for areas.
- `tools/gate.py`: decides every 15 minutes whether there is anything new to collect.
- `tools/route_app.sh`: borrows Route's public router page for packing and pre-routing during a run; it is never published here.
