# Results index

One line per result file: its path, the step that made it, and what it shows. Paths are from the repo root. `runs\` is gitignored; its files live only on this machine and in the backup listed in NOTES.md under "Code freeze".

## Step 21: simulated interviews (gitignored, in the backup)

- `runs\sim_batch.jsonl` (Step 21): one line per simulated patient run, with the persona, its interview file, why it ended and the number of turns.
- `runs\interview_20261120_210116.json` (Step 21): p1_colloquial interview, with its transcript, per turn record and final intake note.
- `runs\interview_20261120_210145.json` (Step 21): p2_vague interview.
- `runs\interview_20261120_210157.json` (Step 21): p3_rambling interview.
- `runs\interview_20261120_210214.json` (Step 21): p5_redflag interview, which ends at the first message on a red flag.
- `runs\interview_20261120_210226.json` (Step 21): p6_folk interview.
- `runs\interview_20261120_210244.json` (Step 21): p7_hurried interview.
- `runs\interview_20261120_210703.json` (Step 21): p4_minimizing interview.

## Step 19: error injection items (frozen at tag step19-frozen)

- `error_injection\items\item_001.json` to `item_033.json` (Step 19): 33 judge test items, each with a transcript and a note. 26 have one planted error and 7 are clean controls.
- `error_injection\manifest.csv` (Step 19): the answer key, giving what was planted in each item, on which field, and the kind the judge should report.
- `error_injection\skips.csv` (Step 19): the error types that were skipped for a run, and why.

## Step 20: rubric judge scores

- `error_injection\results\rubric\` (Step 19 run, scored in Step 20): raw rubric judge findings for all 33 items. This is rubric run 1.
- `error_injection\results\rubric_scores.csv` (Step 20): one row per item, showing whether the rubric judge caught the planted error on the right field and kind, and what it said on clean items.
- `error_injection\results\rubric_summary.md` (Step 20): rubric catch counts by error type, false positives on clean controls, and ambiguous catches.

## Step 23a: bare prompt vs rubric

- `error_injection\results\rubric_run2\` (Step 23a): raw findings from a rerun of the same rubric prompt on the 33 items, used to measure run to run noise.
- `error_injection\results\rubric_run2_scores.csv` (Step 23a): scores for rubric run 2, in the same format as Step 20.
- `error_injection\results\rubric_run2_summary.md` (Step 23a): summary for rubric run 2.
- `error_injection\results\bare\` (Step 23a): raw findings for the bare prompt with no field names. It failed on 14 of 33 items because the judge used field names outside the eight, so only 19 items have a file. Not scored.
- `error_injection\results\bare_fields\` (Step 23a): raw findings for the bare prompt plus a sentence naming the eight fields, for all 33 items.
- `error_injection\results\bare_fields_scores.csv` (Step 23a): scores for bare_fields, in the same format as Step 20.
- `error_injection\results\bare_fields_summary.md` (Step 23a): summary for bare_fields.
- `error_injection\results\bare_vs_rubric.md` (Step 23a): bare_fields against rubric run 1 and run 2 on catches by type, clean notes flagged and failed items, with the frozen gap rule applied to each metric.
- `error_injection\results\review_packet_bare_fields.md` (Step 23a): findings to read by hand, covering every finding on a clean item in the three runs and every planted item where bare_fields and rubric run 1 differ.

## Step 22: interviewer notes against the hidden truth

- `truth_scoring\results\truth_cells.csv` (Step 22): one row per persona and field, labeling each interviewer note cell against the persona's hidden truth by rule.
- `truth_scoring\results\truth_summary.md` (Step 22): label counts by rule, plus a hand written After hand reading section.
- `truth_scoring\results\review_packet.md` (Step 22): the cells that were not correct by rule, as read by hand.

## Step 23: cost and trimming

- `cost_replay\results\cost_per_interview.csv` (Step 23): interviewer and judge cost per simulated interview, with mean, min and max rows.
- `cost_replay\results\trimming_replay.csv` (Step 23): per run, how much of the conversation the transcript trimming rule cut, compared with sending the full transcript.
- `cost_replay\results\cost_summary.md` (Step 23): both tables in plain language, the method, the estimate sanity check and the limits.
- `cost_replay\results\judge_real_notes.json` (Step 23): one real rubric judge call on each of the 7 real interview notes, with findings and the usage of each attempt.
- `cost_replay\results\judge_real_retries.jsonl` (Step 23): the judge retry log for those calls. It is empty because no call needed a retry.
