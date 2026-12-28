# Wind score: which forecast is right, and where
Started 28 Dec 2026 on Stuart's yes (00:23). Research only: nothing in Race, its sites or its forecasts is changed.

- record_forecasts.py saves, once a day, what each of Race's nine wind models says at the buoys. The forecast files keep no history, so a day not saved is lost.
- record_readings.py saves what the buoys measured, from NOAA's National Data Buoy Center (free). It adds only new lines.
- score.py compares the two, by hours ahead. Under 200 comparisons it says so: too few to judge.
- stations.json: 16 buoys and lightships, places from NOAA's list read on 28 Dec 2026. 62081 lies outside every Race area and is not scored. 62107 (Sevenstones) and 62127 were not giving full wind in that list; they are kept in case.

Checked 28 Dec 2026: 7,644 saved values against Race's own wind sampler (router.js, build 393), Channel, North Sea and Celtic areas: the same to rounding (0.005 m/s, half a degree). Scoring tried on made-up readings: a model given perfect readings scores 0.0.

Limits
- NOAA keeps 45 days for its own stations, and promises only 24 hours for others. These buoys are others.
- A buoy measures the wind lower than the 10 m the models give. The size of that is not allowed for yet: compare models with each other, not with zero.
- Buoys are offshore. This says little about the Solent or sea breezes: that needs coast stations, the next step.
- Forecasts at some buoys come from the thinned large-area files, as Race itself uses there.

## 28 Dec 2026, 07:16: made ready for GitHub (Stuart 07:10)
- Now also saves the 10 ensemble members, and score.py also reports: buoy wind as a percentage of the forecast by forecast wind; how often the buoy lies inside the ensemble's range.
- Tested on made-up readings set at exactly 110% of GFS: the score gave 110% at every strength.
- wind-score.yml is the job: twice a day, writes only to a branch wind-score.
- To put in: scripts and stations.json to windscore/ on main, wind-score.yml to .github/workflows/, and make the branch wind-score with the forecasts/ folder in it.
- Not tried: GitHub's own access to www.ndbc.noaa.gov.
- UKV appears twice at some hours (ukv and ukvh, the same run): count it once when judging.
