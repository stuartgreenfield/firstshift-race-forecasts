# Coastal tide layers fssol_t4..t13 for the TEST app build (FORECASTS, 23 Dec 2026)

For TOOLS FIXES (feat-coastal-areas, TOOLS 13:20). Packed by scripts/pack_live.py at main ddf86c6 with coastal.ON forced on locally, from the models on release coastal-tide-next.

- solent-area/pack: an inshore pack (no inner-water cut): t4 Start Point; t5 to t8 Lyme Bay (West, West-centre, East-centre, East); t9 Portland, t10 Purbeck (Poole to Portland). coastal-layers.json = the layer entries to add to pack.json "layers".
- northsea-area/pack: an offshore pack: t11, t12 North Sea Race (Harwich west, Harwich east); t13 North Sea Race (Scheveningen).
- Every file under 24 MB. Each entry has area, part, inner [w, s, e, n], version, consts, full and lite (bytes, gz, rows ...), as fssol_t1..t3.
- "hours" in each entry are relative to that pack's t0 (packed 23 Dec 2026, t0 23 Dec 00:00Z); for a test pack with another t0, shift them or keep the consts (the constants are what matter).
Test use only. Live never gets these (race_copy.sh exact-id hold). Tide data: our own model from Copernicus Marine NWS tides and EMODnet bathymetry and seabed.
