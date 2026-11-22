# Project notes

## 2026-11-20: Step 19 (error injection for the LLM judge), done

**What Step 19 produced** (all in `error_injection\`, tagged `step19-frozen`):
- **Sources.** The 7 simulated-patient runs from Step 21 (`runs\sim_batch.jsonl`).
- **33 items.** In `items\item_001.json` to `item_033.json`: 26 corrupted notes with exactly one planted error each, and 7 clean controls. The split is drop 7, flip_negation 7, invent 7, change_value 5 and clean 7. change_value was skipped on p2_vague and p5_redflag, because neither note has an onset or severity value that a change rule fits (see `skips.csv`).
- **Opaque ids.** Item ids are shuffled with seed 42, so they reveal neither the persona nor the error type. Each item file holds only item_id, source_run, transcript and note.
- **`manifest.csv`.** The answer key: what was planted, where, and the expected judge kind. It is never read by the judge runner.
- **`results\rubric\<item_id>.json`.** The raw Step 18 judge output (rubric prompt) for all 33 items: findings with quote_found, attempts and retries. These files contain no usage or cost. Usage goes to the gitignored `runs\step19_judge_usage.jsonl`.

**Frozen rule.** The item set is frozen. Never rebuild it, and never edit the items, the manifest or the skips file. (`build_items.py` refuses to run over an existing items folder.) The second judge prompt variant reuses these exact items through `py error_injection\run_judge.py --prompt <name>`, which writes to its own `results\<name>\` folder. A new prompt must first be added to `PROMPTS` in `src\judge.py`.

**Next: Step 20.** Compare the results with `manifest.csv`: catch rate per error type, and false positives on the clean controls.

## 2026-11-22: Step 20 (judge scoring), done

- `py error_injection\score_judge.py [--prompt rubric]` scores the judge results with no model calls and writes `results\<prompt>_scores.csv` and `results\<prompt>_summary.md`; offline tests are in `error_injection\test_score_judge.py`.
- Rubric result: 26 of 26 planted errors caught with the exact kind, but 2 catches are ambiguous because their p5_redflag clean control already flags red_flags (item_008 same kind, item_017 different kind), and 3 of 7 clean controls have findings (2 of 6 excluding p5_redflag).
