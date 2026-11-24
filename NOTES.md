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

## Step 22: truth key-term table (frozen)

**What it is.** `truth_scoring\truth_terms.json` is a hand-written answer key of the words that prove each hidden truth fact, for 7 personas by 8 fields (56 cells, 34 of them stated). Step 22 uses it to score the interviewer's real notes against the persona truth with plain code and no model calls.

**How it was written.** Only from `data\personas.json` (the truth and behavior fields) and the rule names in `src\redflags.py`. Disclosure: Claude Code had already printed the 7 notes in Step 22a before writing the first version, so the first draft was not blind. All later rulings (10 edits in total: 7 in 22c-1, 3 in 22c-2) were made by the project owner without seeing any note.

**Structure of each cell.**
- `status`: copied from the truth (stated, denied or patient_unsure).
- `parts`: one list of accepted words per independent fact. Empty when the truth is not stated.
- `coarse`: vaguer words that point the right way, one list per part, or empty.
- `forbidden` and `forbidden_ok_phrases`: a term that must not appear in the note value unless it sits inside a negation such as "no fever". Only p6 associated_symptoms uses them.

**Scoring rules, decided before any scoring run (for Step 22c-3).**
- Cleaning: lowercase, strip accents, turn every character that is not a letter or digit into a space, and collapse spaces. The same cleaning applies to terms and to note values. Example: chest_pain becomes "chest pain"; 8/10 becomes "8 10".
- A term matches only as a whole phrase, with a space or the string edge on both sides. Example: the term "8" matches "8 10" but not "18".
- Per part: exact hit if any parts term matches; otherwise coarse hit if any coarse term for that part matches; otherwise miss.
- Truth stated and note stated: wrong_value if a forbidden term is present after removing the ok phrases; else correct if every part has an exact hit; else partial if at least one part has an exact or coarse hit; else wrong_value.
- Truth stated and note denied or patient_unsure: wrong_status. Truth denied or patient_unsure and note with the same status: correct. Truth denied or patient_unsure and note with a different status (including stated): wrong_status. Note not_asked: not_asked, whatever the truth.
- p5_redflag is reported separately from the other six personas, as in Step 20, because its note only has red_flags filled by design.

**Known holes, accepted.**
- "days ago" and "days" can also match a wrong number of days.
- "breathing" in p5 red_flags could match "no trouble breathing".
- A bare severity number could match an unrelated number.
- p6 home remedies (manzanilla tea, oil rub) have no truth field and are not scored.
- Parenthetical truth details such as "(rash)" are optional.

**Policy.** In Step 22d every stated cell that is not correct is read by hand, and results are reported two ways, "by rule" and "after reading". The key is not edited after this freeze, except for a genuine typo or bug; each such change is logged here with its reason, and never to improve a score. Frozen at tag `step22-terms-frozen`.
