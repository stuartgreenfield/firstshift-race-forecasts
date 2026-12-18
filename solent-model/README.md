# FirstShift Solent tidal model (trial, test only)

Started 18 Dec 2026 (Stuart: "Trial our own atlas", "ok go"). Our own 2D shallow-water model on the EMODnet grid
(about 75 x 115 m), Christchurch Bay to Selsey, driven at its open edges by Copernicus NW Shelf 15-minute sea level and currents.
Nothing here is used by the forecast pipeline or the app yet. Record: Records/SOLENT-MODEL-TRIAL-2026-12-18.md on Stuart's Mac.

- prep.py: depths (EMODnet, LAT to MSL approximation) and the edge data from Copernicus -> run/*.bin
- swe.c: the model (gcc -O3 -march=native -fopenmp -o swe swe.c -lm); about 22 s per hour of tide on 2 cores
- check.py: peaks and turns at nine Solent places against Copernicus; pic.py: picture of both at one moment
- cmems.py: reads Copernicus 15-minute stores for many points
