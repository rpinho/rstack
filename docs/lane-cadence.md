# Lane cadence file

11-30 cull: the cadence check is gone. There is no STALLED or WARN status, no cadence subcommand of `rh lanes`, no lint failure for a missing or stale delivery, no public-activity read of GitHub and no cadence alerts. The one outcome number is `harness/tools/published/published.py` (things published in the last 24 h, and one push to general when a lane worked 6 h and published nothing).

What stays: `CADENCE.toml` is still read by `harness/cadence.py` `load()`, because a sweep reads `window_closes` from it to retire a lane. `rh lanes upstream [--lane L] [--refresh]` is the other thing that module serves. Lane-health notifications still append to `RH_AGENT_ALERTS` through [lane_alerts.py](../harness/lane_alerts.py) for lint and pod alerts.

`tools/event-watch` can wait for new paths, stale files, process exit, matching log lines and deadlines. It establishes an initial baseline and tracks offsets, so old lines do not repeatedly trigger.

Code: [cadence.py](../harness/cadence.py), [lane_alerts.py](../harness/lane_alerts.py).
