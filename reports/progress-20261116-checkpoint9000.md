# Poreva progress update: recovered checkpoint-9000

Updated 2026-11-16, Asia/Shanghai. This is a retrospective artifact and execution audit, not a new design run or biological assessment.

## Completion and outcome
- checkpoint-9000 recovered to /pyg-vepfs/public/qlw/poreva-trial02-recovery-20261116/recheck-145510Z/checkpoint-9000/.
- All 60 files and 3426870 bytes match the source path/size listing. COMPLETE exists. Local SHA-256 manifest retained; source SHA-256 was unavailable.
- trial_summary.json and process_status.json both report exit_code=0.
- Terminal logs say the configured target of two trajectories was reached and execution finished; logs report six trajectory attempts overall.
- The second trajectory has unrelaxed and relaxed PDB files plus 20 FASTA files in the recovered snapshot. This confirms its execution outputs were saved, not that it produced an accepted final candidate.
- trajectory_stats.csv contains two rows. final_design_stats.csv and mpnn_design_stats.csv contain zero data rows. The terminal log reports no accepted MPNN designs for the last trajectory. Do not treat header-only score files as final scored candidates.
- Trisol's last observed job status remains failed. These archived files establish normal inner-process completion but do not establish the cause of the outer job failure.

## Timing and telemetry
- Start Beijing time: 2026-11-16 00:37:49.728.
- End Beijing time: 2026-11-16 03:36:37.690.
- Whole-run elapsed: 10727.96 seconds (2h 58m 47.96s).
- The terminal per-trajectory design/validation timer says 5m48s; it is a stage timer, not the total job duration.
- GPU: one NVIDIA A100-SXM4-80GB. 2126 samples, intended interval 5 seconds, largest observed gap about 6.98 seconds, no reported telemetry errors.
- Sampled peak GPU memory: 37407 MiB (36.53 GiB); sample mean GPU utilization: 87.58%; maximum: 100%.
- These are device-level sampled values, not proof of an unsampled absolute peak or per-process memory attribution.

## Inventory and status
- 7 PDB files, 40 FASTA files, 4 CSV tables, runner/design logs, metadata, process status, summary, telemetry, preflight and completion marker retained.
- Compared with checkpoint-0017, 24 new file paths: second trajectory's 20 FASTA files, two PDB files, process status and final summary. Existing files such as telemetry/logs also contain later data.
- checkpoint-0017 was not overwritten. No original recovered files were modified by this audit.
- Recovery blocker resolved. Trial execution and output retention now confirmed. Accepted final candidates: none evidenced. Official submission or score: no evidence in the inspected project directories.
- Changjiang competition status unchanged by this recovery.

Detailed audit: /pyg-vepfs/public/qlw/poreva-trial02-recovery-20261116/recheck-145510Z/run-audit.json.

## Follow-up termination audit
The zero accepted result matches 40 logged base-filter rejection events, not missing downloaded rows. The actual submitted runner propagates its child exit code, which the summary records as 0. Trisol still records exit code 1. No live pod or historical pod-event details remain accessible through the queried CLI, so the outer failure cause is unresolved. Full audit: /pyg-vepfs/public/qlw/poreva-trial02-recovery-20261116/recheck-145510Z/TERMINATION-AUDIT.md. No rerun or filter changes were made.

## Administrative rules audit (2026-11-17)
Current public official page checked: https://porevaopen.megalaxylab.com/challenges/tnf-alpha/ (FAQ 1, 3, 5, 8, 13). It does not specify BindCraft filter acceptance as a submission prerequisite. Internal rejection must not be equated with automatic official ineligibility. Supporting metrics inform review; no eligibility, selection, or biological performance guarantee follows from syntax checks.
All 40 FASTA files parse as one record each, use standard amino-acid letters, have unique names and unique sequences; 20 are length 72 and 20 length 82, within the public single-chain length range. Official count is 24 and upload format is CSV; the 40-file collection is not a ready submission package. No candidates were selected/ranked and no export/submission performed.
De novo provenance, similarity/originality compliance, previous-submission history, no-added-tag/molecule declarations, current authenticated form schema, team eligibility, and required metadata remain unverified. Historical local form/guide snapshots disagree on certain column/length conventions; do not treat those old snapshots as the current form. Public first-round deadline is November 18, Beijing time; exact cutoff time not confirmed.
Raw administrative audit: /pyg-vepfs/public/qlw/poreva-trial02-recovery-20261116/recheck-145510Z/administrative-format-audit-20261117.json.

## 2026-11-17 additional run inventory correction
Cursor conversation d3fc6603-18ca-4fa3-b49e-dc79d57a40e3 revealed the separate /pyg-vepfs/public/qlw/poreva-openfold3-runs directory. Four terminal runs and one active/no-final-summary run were found. Two terminal runs exited 124 at their six-hour limit; they must not be described as normally completed. All inspected final candidate tables contain zero rows. Administrative materials and the new run inventory are saved under /pyg-vepfs/public/qlw/poreva-admin-review-20261117/. No submission or new compute task was initiated.
