# Solent constants rebuilds (touch this file on branch solent-heights to run solent-consts)
- 20 Dec 2026 17:15: rebuild with sea level (fssolh) and the sea-bed friction map, to the staging release solent-tide-next
- 21 Dec 2026 11:27: rebuild with NO edge correction (edge_offset_s [0, 0, 0]; edge test run 50754295317: streams within 8.7 min on average of the chart diamonds, against 19.6 with the 25 min correction). Stuart's yes 11:25. Staging release solent-tide-next only.
- 21 Dec 2026 14:45: rebuild with friction map x0.6 (Manning 0.015) and no edge correction, 18 parts; Stuart: 'Rebuild with x0.6, then app'. Staging solent-tide-next.
- 21 Dec 2026 16:06: east edge timing test: east edge tide delayed 30 min (edge_offset_s [0, 0, -1800]; negative = later), friction x0.6. Own staging release solent-tide-east, so solent-tide-next (x0.6) is kept. Stuart's 'ok' 16:04. Revert config and tag after the test unless adopted.
