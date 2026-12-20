# TNFA single-A100 complete trial

Job: 2121911823786577920. This is one bounded trial, not a batch generation run.

Runtime bundle is frozen in bundle.json and checked against bundle-lock.json; the launch command checks the compressed transport payload SHA256 before applying the files to /opt/poreva. The published image is not modified.

Target: full human TNFA trimer, chains A/B/C. Binder length: 70–90. Target accepted count: 1. Existing full 4stage + MPNN + validation workflow and default scientific filters retained. Maximum relaxed trajectories: 2; design wall-clock limit: 3600 seconds (early-rejected attempts are not counted by max_trajectories).

GPU telemetry every 5 seconds; XLA preallocation disabled so the sampled high water mark is more informative. Sampling can miss shorter peaks. Platform startup time is separate from container elapsed time.

All raw design outputs are preserved in trial-artifacts, archived with the COMPLETE marker. COMPLETE means collection finished, not that a design passed filters. See trial_summary.json for exit status and actual accepted design count.

No submission to the competition and no Git push are performed by this run.
