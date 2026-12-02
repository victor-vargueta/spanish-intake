# Spanish Health Intake Interviewer (spanish-intake)

A schema-driven agent that interviews patients in colloquial Spanish and writes a structured SOAP-style note, with a red flag safety layer and an LLM judge that checks the note against the transcript. CS 301R final project.

## What it does

A patient describes their symptoms in everyday, colloquial Spanish. The agent asks follow up questions until the intake fields are covered. It then writes a structured intake note in English that a clinician can read in about 30 seconds. A separate LLM judge checks the final note against the transcript for facts that were dropped or invented. The project is part of a wider goal: AI health technology for underserved Latin American communities.

**Safety**

- It does not diagnose. A clinician reviews every note.
- It was built and tested with simulated patients only.
- It is not clinically validated and it is not a medical device.

## How it works

1. **Schema** (`src/schema.py`). Eight fields, in this order: chief_complaint, onset, location, severity, associated_symptoms, medications, allergies, red_flags. Each field is a Finding with a status (stated, denied, not_asked, patient_unsure), a value in English and an evidence quote in Spanish. The schema drives the interview: the next question targets the next open field.
2. **Red flag layer** (`src/redflags.py`). Deterministic Spanish regex rules, matched with accents stripped, in five categories: chest pain, breathing, fainting, heavy bleeding, self harm. It runs on every patient message before any model call. A hit ends the interview with a fixed emergency message.
3. **Interviewer loop** (`src/run_interview.py`, `src/model_call.py`, `src/interview.py`). Each model reply is validated against the schema, with at most 3 attempts per turn; retries are logged. If the model gives no question, a fixed Spanish fallback question is asked. Context management sends the answered fields, a hint for the next field and a trimmed transcript.
4. **Judge** (`src/judge.py`). A separate model compares the note with the transcript and reports findings per field, each of kind dropped or invented. The interviewer and judge models must differ, and the code checks this.
5. **Front end** (`app_ui/`). A Streamlit app with a Live mode, a Replay mode for saved runs, and a "Check note with judge" button.

## Results

Counts only. These results come from the code at tag `code-freeze-2026-11-29`. The only later code change is the fainting fix at tag `post-freeze-fix-1`. File paths for each result are listed in `RESULTS_INDEX.md`.

- **Judge on planted errors.** On 33 notes (26 with one planted error, 7 I had not damaged), the rubric judge prompt caught 26 of 26 planted errors on the right field and kind. It also flagged 3 of the 7 undamaged notes with 7 findings in total. Reading those 7 findings against the hidden patient truth, 6 pointed at a real gap in the note and 1 was weak.
- **Interviewer notes against hidden patient truth.** Across 7 simulated patients and 56 fields: 42 correct, 7 left blank on purpose because a red flag ended the interview early, and 7 sent to hand review, which found 2 real misses. Most fields came out right; the blanks are the expected cost of stopping at a red flag.
- **Judge prompt variants.** A shorter judge prompt that names the eight fields caught 25 of 26 and was run once. A version that did not name the fields broke the output format on 14 of 33 notes. In this test, naming the eight fields is what kept the judge output usable.

## Limitations

- A red flag ends the interview early, so chief complaint, onset and location can stay empty.
- The red_flags value holds only the first matched rule.
- No 0 to 10 severity rating is asked when a patient minimizes their symptoms.
- Hedged denials such as "que yo sepa" become patient_unsure.
- Bundled questions can leave a field holding the wrong kind of answer (for example, onset holding "worsening").
- Evidence quotes are not checked against the field they belong to.
- The judge cannot see facts the patient never said aloud.
- There is no stroke red flag rule yet.
- Negated answers can still trigger the original red flag rules. This over alerting is by design.

## Setup and run

All commands are Windows PowerShell, run from the repo root. Developed with Python 3.14 (the repo does not pin a version).

**1. Create a virtual environment and install packages**

```powershell
py -m venv .venv
.venv\Scripts\Activate.ps1
$env:PYTHONUTF8 = "1"
py -m pip install -r requirements.txt
```

**2. Create `.env` in the repo root** with these variable names (values are not shown here):

- `OPENAI_API_KEY`: read by the OpenAI client.
- `INTERVIEWER_MODEL`: the model that runs the interview.
- `JUDGE_MODEL`: the judge model; it must differ from `INTERVIEWER_MODEL`.
- `SIM_PATIENT_MODEL` (optional): the simulated patient model; `src/simulate_patient.py` has a default.

**3. Run an interview in the terminal** (makes real model calls; type `salir` to quit). The run is saved to `runs\` and the clinician view of the note is printed at the end.

```powershell
$env:PYTHONUTF8 = "1"
py src\run_interview.py --interview
```

**4. Launch the app**

```powershell
$env:PYTHONUTF8 = "1"
py -m streamlit run app_ui\app.py
```

Live mode and the judge button make real model calls and need the key in `.env`. Replay mode needs no key. It reads the saved simulated runs in `runs\` (`runs\sim_batch.jsonl` and the interview files it lists), which are not in git.

**5. Run the tests** (offline, no model calls).

```powershell
$env:PYTHONUTF8 = "1"
py app_ui\test_ui_helpers.py
py cost_replay\test_cost_report.py
py error_injection\test_inject.py
py error_injection\test_score_judge.py
py quote_audit\test_quote_audit.py
py truth_scoring\test_make_summary.py
py truth_scoring\test_score_truth.py
```

`app_ui\test_ui_helpers.py` and `error_injection\test_inject.py` read the saved Step 21 runs in `runs\`, so they need that folder.

Most modules in `src\` also run offline self tests when run with no arguments, for example `py src\redflags.py`, `py src\schema.py`, `py src\interview.py`, `py src\run_interview.py` and `py src\judge.py`. `src\model_call.py` and `src\never_diagnose.py` call the model only when given `--live`. Do not run `src\smoke_test.py` unless you mean to; it calls the API.

## Repo layout

```
spanish-intake/
  src/              interviewer, schema, red flag rules, judge, simulated patient, clinician view
  app_ui/           Streamlit front end and its tests
  data/             personas.json, the simulated patients and their hidden truth
  error_injection/  judge test items with planted errors, judge runs and scoring
  truth_scoring/    scoring of interviewer notes against the hidden patient truth
  cost_replay/      replay of saved runs for cost and transcript trimming
  quote_audit/      read only audit of the evidence quotes in saved notes
  NOTES.md          design decisions and step by step project notes
  RESULTS_INDEX.md  one line per result file and what it shows
  requirements.txt  pinned Python packages
```

`runs\` (saved interviews and logs) and `.env` are gitignored, as are `.venv\` and `__pycache__\`.

## Status

Course project for CS 301R at BYU, December 2026. Private repository.
