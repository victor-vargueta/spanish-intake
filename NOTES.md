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

## Step 22: results and hand reading

**Files.**
- `truth_scoring\score_truth.py` is the scorer, frozen at tag `step22-scorer-frozen`.
- `truth_scoring\results\truth_cells.csv` holds one row per persona and field.
- `truth_scoring\results\truth_summary.md` holds the summary.
- `truth_scoring\results\review_packet.md` is what was read by hand.

**By rule.** 49 of 56 cells were answered (48 of 48 without p5_redflag). Of the answered cells, 42 are correct by rule, both for all 7 personas and without p5_redflag.

**Hand reading.** The 7 answered cells that were not correct by rule were read by hand:
- 2 real misses: p4 severity (the note says mild, the truth is 7 out of 10, and no rating was asked) and p5 red_flags (the value holds chest_pain only).
- 2 not elicited, note faithful: p1 severity and p7 onset.
- 2 judgment calls on the hedged denial "que yo sepa": p3 and p4 allergies, where the note says unsure and the truth says denied.
- 1 minor wording loss: p1 associated_symptoms.

**Judge check.** 6 of the 7 Step 20 judge findings on the flagged clean items point at a real gap. The weak one is item_013 red_flags "invented: chest_pain". The answer key caught the p4 severity miss, which the judge cannot see because it reads only the transcript.

**Design findings.**
- The red flag early exit leaves chief_complaint, onset and location empty, although the first message had them.
- The red flag value keeps only the first matched rule.
- No 0 to 10 rating is asked when the patient minimizes.
- Hedged denials become patient_unsure.

**Known holes.**
- A negation inside a stated value is not detected; for example, "no nausea" would still match nausea.
- "days ago" can match a wrong number of days.
- "breathing" could match "no trouble breathing".
- The p6 home remedies have no truth field and are not scored.
- p5 is reported separately because its note is empty by design.
- The key was written by someone who had seen the notes in 22a.

**Warning.** The "After hand reading" part of `truth_summary.md` is written by hand. Do not rerun `make_summary.py`, because it would overwrite it. Done at tag `step22-done`.

## Step 23: cost and trimming

**Files.**
- `cost_replay\cost_report.py` builds the cost and trimming results. With `--run-judge` it makes the judge calls; without it, it makes no model calls.
- `cost_replay\test_cost_report.py` holds offline tests with fake round-number usage.
- `cost_replay\pricing.json` holds the prices (USD per 1 million tokens, confirmed 2026-11-24 from the OpenAI pricing page).
- `cost_replay\results\cost_per_interview.csv`, `trimming_replay.csv` and `cost_summary.md` hold the results. All numbers live there, not here.
- `cost_replay\results\judge_real_notes.json` holds the 7 raw judge results with each attempt's usage. `judge_real_retries.jsonl` is the judge retry log for this step; it is empty because no call needed a retry.

**Interviewer cost.** It is read from `usage_total` in each run listed in `runs\sim_batch.jsonl`. `call_with_retry` adds every attempt's usage before it checks the reply, so retried calls are counted. The patient simulator is the test harness, not the product, so it is left out.

**Judge cost.** One real judge call (prompt "rubric", judge model from `.env`) on each run's final note, through a recording `call=` wrapper. The findings are recorded only, not analyzed.

**Pricing.** Cached input discounts are ignored, so every cost is an upper bound.

**Trimming replay.** For each turn, tiktoken o200k_base counts the conversation part the interviewer received under the real rule (first patient message plus last 6 items, with the omitted marker), and the full conversation up to that turn. The per turn note state was not saved, so the full prompt cannot be rebuilt after turn 1 and only the conversation part is compared.

**Sanity check.** Turn 1 can be rebuilt exactly, because the note is empty then. Its estimate is compared with the logged input tokens; the gap is reported in `cost_summary.md`.

Done at tag `step23-done`.

## Step 23a: bare vs rubric, rules written before running

**The two prompts.**
- "bare" is in `PROMPTS` in `src\judge.py`. It is the one-paragraph bare instruction, followed by the rubric's own output format paragraph copied word for word. That paragraph is there so both prompts share one reply shape and the same parser.
- Both prompts use the same model, the same structured output setting and the same call; only the system prompt differs.
- The rubric prompt text is not changed.

**Runs.**
- The Step 20 rubric result (`error_injection\results\rubric\`) is rubric run 1.
- The rerun of the same rubric prompt (`error_injection\results\rubric_run2\`, made with `--tag run2`) is rubric run 2.
- The bare run is `error_injection\results\bare\`.
- Each run judges the same 33 frozen items (tag `step19-frozen`).

**Rules, fixed before any run.**
1. Planted errors caught: an item counts when the judge has a finding on the planted field with the expected kind (`caught_exact` in `score_judge.py`). It is counted out of 26, overall and by type: drop out of 7, flip_negation out of 7, invent out of 7, change_value out of 5.
2. Clean notes flagged: a clean item counts when it has at least one finding. It is counted out of 7, together with the total number of findings on the 7 clean items.
3. Run to run noise: the number of the 33 items whose set of (field, kind) findings differs between rubric run 1 and rubric run 2. Quotes are ignored, and so is the order of findings.
4. A bare vs rubric difference only counts as real if it is larger than that rubric noise. The difference is bare minus rubric run 1 on each count from rules 1 and 2. It is real only if its absolute size is larger than the noise count from rule 3; equal or smaller is not real.

Frozen at tag `step23a-rules-frozen`.

### Written after the first bare run

**The saved bare text differs from the frozen rules.** The frozen rules give the bare instruction alone. The saved text adds a JSON format line, which is the same line the rubric ends with; `json_object` mode also needs the word JSON in the input. The exact saved text is:

```
You are checking an intake note against the interview transcript. List every fact that is in the transcript but missing from the note (kind: dropped) and every fact that is in the note but not supported by the transcript (kind: invented). For each one give the field, the kind and a supporting quote.

Return only JSON in this shape: {"findings": [{"field": "chief_complaint", "kind": "dropped", "quote": "exact words"}]}. Use an empty list when there are no findings. No other text.
```

**Bare failed on 14 of 33 items.**
- The 14 are 4 flip_negation, 3 clean, 3 invent, 2 drop and 2 change_value.
- On each, the judge used field names outside the eight (for example "course", "radiation" and "progression"). The parser rejects the whole reply when any finding has an unknown field, so all 3 attempts failed.
- 19 of 33 items have results in `error_injection\results\bare\`. Bare is NOT scored and has no catch rate.

**A finding about structured output.** `json_object` mode only makes the reply valid JSON; it does not enforce allowed values. A `json_schema` response format with an enum for field would. This is future work and is not built.

**The next variant, bare_fields.** It is the bare text plus one sentence naming the eight fields, placed right before the format line. It was added after seeing bare fail, and before running bare_fields.

**New rules, written before running bare_fields.**
- (i) An item with no usable reply after 3 attempts counts as a miss on a planted item and as not flagged on a clean item. The number of such items is shown next to every bare_fields number.
- (ii) A bare_fields vs rubric gap counts as real only if it is at least 2 items, because rubric run 1 and run 2 differed on 2 of 33 items.

Frozen at tag `step23a-rules2-frozen`.

## Code freeze

**Date.** 2026-11-29. Tag `code-freeze-2026-11-29`.

**What is frozen.**
- Everything in `src\`.
- The judge prompts in `PROMPTS` in `src\judge.py`: rubric, bare and bare_fields.
- `error_injection\`: the items, the manifest, the skips file and the scripts.
- The truth scoring key `truth_scoring\truth_terms.json`.

**What is allowed after the freeze.**
- Bug fixes, each with a note in this file giving the bug and the fix.
- Report and demo work.
- A front end, only in a new folder that imports from the frozen code without editing it.

**Accepted design limits.** The four design findings from Step 22 are documented limitations. They are not to be changed, because the Step 21 and Step 22 results depend on the current code:
1. The red flag early exit leaves chief_complaint, onset and location empty, although the first message had them.
2. The red flag value keeps only the first matched rule.
3. No 0 to 10 rating is asked when the patient minimizes.
4. Hedged denials become patient_unsure.

**Backup.** `runs\` is gitignored and was copied, without `.env`, to `C:\Users\victo\OneDrive\Desktop\CS301R\spanish-intake-backups\runs_20261129\`. A SHA256 manifest (file, size, hash) is next to it in `spanish-intake-backups\manifest_sha256.csv`, and the copy was verified against the source.

## Post freeze fix 1: fainting noun forms and negation guard

**What changed.** Only `src\redflags.py` changed, in two places:
- A new `NOUN_RULES` table holds two fainting patterns: the noun "desmayo" or "desmayos", and "perdida de conocimiento" (also "perdida del conocimiento").
- `find_red_flag` checks `NOUN_RULES` only after every original rule in `RULES` has failed. A noun match is skipped when one of the 3 words before it is no, ni, ningun, ninguna, nunca or sin (after accent stripping).

The guard applies only to the new noun patterns. Every original pattern and its result is unchanged, so "no puedo respirar" still fires breathing. The new tests are added to `run_tests()` in the same file, and all the original tests still pass.

**Why.** In the live run, the patient answered the alarm question with "desmayo, solo una vez" and no red flag fired, because every fainting rule needs a verb with me or se. The red_flags value in that note came from the interviewer model, not from the safety rules. The negation guard is there because patients often answer the same question with the alarm words in the negative ("ningun desmayo", "no he tenido desmayos").

**Guard trace.**
- "no he tenido desmayos": the noun matches at "desmayos", the 3 words before are no, he and tenido, and "no" is a negation word, so it does not fire.
- "tuve un desmayo": the words before are tuve and un, so it fires fainting.

**Known effect.** "ni desmayos ni falta de aire" still fires breathing through the original rule "falta de aire". That rule was not changed, so the guard does not reach it.

**Regression result.** The frozen `redflags.py` (tag `code-freeze-2026-11-29`) and the fixed one were run over every patient message in the 7 persona runs and the live run, with no model calls. The only message whose result changed is "desmayo, solo una vez" in the live run, which now fires fainting. No persona message changed.

**What the evaluation results correspond to.** The evaluation results of Steps 19 to 23a correspond to tag `code-freeze-2026-11-29`. This fix is the only code change after the freeze. Tag `post-freeze-fix-1`.

## Live run findings (Nov 29)

- **Red flag gap.** A fainting answer in noun form ("desmayo, solo una vez") did not trigger the safety rules, so the patient saw the normal closing message instead of the emergency message. It is fixed by post freeze fix 1 above.
- **Wrong evidence quote.** associated_symptoms was marked denied with the quote "no, solamente ahi", which answered the question about whether the pain spreads, not the question about other symptoms. The real answer, "ninguno que yo sienta", was left out. The judge caught both as one invented and one dropped finding.
- **Severity without a rating.** severity holds "worsening", which answered whether the pain was getting better or worse. No 0 to 10 rating was asked.
- **Nothing validates evidence quotes.** The schema only checks that a quote is present for each status. No code checks that the quote appears in the transcript or that it answers the question about that field. The read only audit in `quote_audit\` lists the denied and patient_unsure quotes with the question before them, for hand reading.
- **Future work.** A stroke rule (for example sudden weakness on one side, a drooping face, or trouble speaking) is not in the safety rules and is listed as future work.

## Quote audit: hand reading (Nov 29)

**What the audit found.** `quote_audit\` checked 57 answered fields over 8 interviews (the 7 persona runs and the live run). All 57 evidence quotes appear verbatim in a patient message. 19 of them are denied or patient_unsure, and those are listed in `quote_audit\results\denied_unsure_pairs.md` with the question asked before each quote.

**Hand reading.**
- 17 of the 19 are fine.
- 2 are misattributed: live_20261129 associated_symptoms and p4_minimizing associated_symptoms. Both quotes answer "¿Le corre a otra parte?" (does it spread), not a question about other symptoms.
- In p4, no assistant question asked about other symptoms at all, so its "denied" is an inference from an answer about radiation.

**Only the judge catches it.**
- The judge flagged both as associated_symptoms invented, in the live run and in the real p4 note (`cost_replay\results\judge_real_notes.json`). It is the only check that catches this error.
- The schema validator only checks that a quote is present, not that it answers the field.

**Effect on Step 22.**
- p4 associated_symptoms matched the hidden truth (denied), so Step 22 scored it correct. That is the right status for the wrong reason: when the truth is denied or patient_unsure, Step 22 compares the status only (rule 3 in `truth_scoring\score_truth.py`).
- The Step 22 results are not changed; this is an addendum.

**Future work.**
- Ask an open question about other symptoms before closing.
- Check that the question before a quote relates to that quote's field.

## Step 23b: Streamlit front end in app_ui (Dec 1)

**What app_ui does.** `app_ui\app.py` is a Streamlit page with the header "This tool does not diagnose. A clinician reviews every note." The Spanish chat is on the left and the 8 field note is on the right, in schema order, with the field name, a status label, the English value and the Spanish evidence quote in italics. A field that changed this turn is shown in a blue info box marked "NEW THIS TURN". Nothing in src\, error_injection\, truth_scoring\, cost_replay\, quote_audit\ or data\ was edited; app_ui puts `src\` on sys.path and imports the frozen code. Streamlit 1.68.0 was installed into the venv and added to requirements.txt.

**Two modes (sidebar switch).**
- Replay (the default): pick one of the 7 personas from `runs\sim_batch.jsonl` and press "Next turn". No key, no network, zero model calls. The frozen `find_red_flag` runs on each patient turn, so p5 shows the escalation banner at turn 1 and stops there.
- Live: one call to the frozen `call_with_retry` per submitted answer, with the same order as the frozen loop in `src\run_interview.py`: quit word, then the red flag check, then the model, then the fallback question, then the end checks. A red flag hit shows the frozen MESSAGES text in a red banner, is logged with the frozen `log_red_flag` to `runs\redflags.jsonl`, and ends the interview. Because the current `src\redflags.py` is imported, post freeze fix 1 applies.

**Replay caveat.** The note at each turn is rebuilt from the final note: each field appears at the first patient message that contains its evidence quote (accents stripped, lowercase). The real note state per turn was not saved, so Replay shows when the evidence appeared, not when the model wrote the field. For all 7 personas every quote was located exactly.

**Judge button.** "Check note with judge" makes one `judge_note` call with prompt_name="rubric" on the persona's final note (Replay) or the finished note (Live, enabled only after the interview ends). Findings are shown as field, kind and quote; quote_found is not shown. Results and judge retries go to `runs\ui_judge_log.jsonl` only; no frozen results file is written.

**Damaged version.** The Replay checkbox "Load damaged version (item_004)" loads `error_injection\items\item_004.json` read only (p7 with the allergies field dropped), so the judge button can show the dropped allergy. It was small enough to include.

**Tests.** `py app_ui\test_ui_helpers.py`: 12 helper tests and 5 AppTest checks (Replay p7, Replay p5 banner, the damaged item, Live red flag, Live with no model), 17 passed, offline. The AppTest checks replace the OpenAI client with a stub that raises, so no request can leave the machine. All existing offline test files and src self tests still pass.

**Not done in this step.** Live mode and the judge button were not run against the real model, because this step makes no model calls. Nothing from the spec was skipped.

**Choices made during the build, not in the spec.**
- Replay is the default mode, so the page opens with no key needed.
- `src\` itself is put on sys.path, not the repo root, because the src modules import each other by bare name.
- Extra pure helpers in ui_helpers.py: `transcript_until`, `first_red_flag_turn`, `changed_fields`, `patient_texts`. In Live mode a field is marked NEW THIS TURN when its finding differs from the previous turn.
- `first_supported_turn` returns two things: the field to turn map and the set of fields whose quote was not located.
- Live mode does not save an `interview_<timestamp>.json` file; the transcript and note are kept in the judge log line when the judge button is used.
- If the key or network is missing in Live mode, the patient message is not kept, so it can be sent again. The frozen loop has no such path because it would stop with an error.
- Replay does not write to `runs\redflags.jsonl`; only Live mode logs hits.
- The judge button uses the same check as `judge.py` that JUDGE_MODEL and INTERVIEWER_MODEL are both set and differ.
- The AppTest checks live in `test_ui_helpers.py`, not in a separate file, so they can be rerun.
