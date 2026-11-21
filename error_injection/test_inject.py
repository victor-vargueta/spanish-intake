"""Step 19a tests: plain asserts, zero model calls.

Run from the repo root:   py error_injection\test_inject.py
A failing assert stops the script with an AssertionError; if you see "ALL TESTS PASSED" every check held.
"""

import copy
import json
import os
import random

import inject
from inject import (
    INJECTORS, FIELD_NAMES, FLIP_FIELDS, INVENT_POOL, IntakeNote,
    inject_drop, inject_flip_negation, inject_invent, inject_change_value, make_clean,
    appears_in, already_mentioned, change_options,
)

REPO = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
RUNS = os.path.join(REPO, "runs")


def passed(name):
    print("PASS", name)


# ---------- test data ----------

def load_sources():
    """The 7 Step 21 runs listed in runs/sim_batch.jsonl (read only)."""
    with open(os.path.join(RUNS, "sim_batch.jsonl"), encoding="utf-8") as f:
        names = [json.loads(line)["interview_file"] for line in f if line.strip()]
    sources = []
    for name in sorted(names):
        with open(os.path.join(RUNS, name), encoding="utf-8") as f:
            record = json.load(f)
        sources.append((name, record["transcript"], record["note"]))
    return sources


def empty_note():
    """A note with every field not_asked."""
    return {name: {"status": "not_asked", "value": None, "evidence_quote": None} for name in FIELD_NAMES}


def stated(value, quote):
    return {"status": "stated", "value": value, "evidence_quote": quote}


def denied(quote):
    return {"status": "denied", "value": None, "evidence_quote": quote}


def changed_fields(a, b):
    """Names of the fields that differ between two notes."""
    return [name for name in FIELD_NAMES if a[name] != b[name]]


SHORT_TRANSCRIPT = [{"role": "assistant", "text": "¿Qué le trae hoy?"}, {"role": "patient", "text": "Me duele la cabeza."}]


# ---------- 1. the core rules, on every real source note ----------

sources = load_sources()
assert len(sources) == 7, "expected the 7 Step 21 runs"
passed("loaded 7 source notes from sim_batch.jsonl")

made = {name: 0 for name, _ in INJECTORS}
for run_name, transcript, note in sources:
    original = copy.deepcopy(note)
    for error_type, injector in INJECTORS:
        result = injector(note, transcript, random.Random(42))
        assert note == original, error_type + " changed the original note in " + run_name
        if result is None:
            continue
        made[error_type] += 1
        new_note, info = result
        IntakeNote.model_validate(new_note)  # raises if the note is broken
        assert new_note is not note, "must return a new object, not the original"
        assert info["error_type"] == error_type
        if error_type == "clean":
            assert new_note == note, "clean copy must equal the original exactly"
            assert info["expected_kind"] == "none"
        else:
            diff = changed_fields(note, new_note)
            assert diff == [info["field"]], error_type + " in " + run_name + " changed " + str(diff)
            assert info["original_value"] != info["new_value"]
passed("every corrupted note passes IntakeNote.model_validate")
passed("every corrupted note differs from the original in exactly one field")
passed("every clean copy equals its original exactly")
passed("no injector ever changes the original note")
assert made["clean"] == 7 and made["drop"] == 7
print("     variants made per type on the 7 real notes:", made)

# ---------- 2. same seed, same output ----------

def build_all(seed):
    """Run every injector on every source with one seeded generator, like 19b will."""
    rng = random.Random(seed)
    out = []
    for run_name, transcript, note in sources:
        for error_type, injector in INJECTORS:
            out.append(injector(note, transcript, rng))
    return out

assert build_all(42) == build_all(42), "same seed must give the same output"
passed("same seed (42) gives the same output twice")

# ---------- 3. drop ----------

note = empty_note()
note["onset"] = stated("last week", "desde la semana pasada")
new_note, info = inject_drop(note, SHORT_TRANSCRIPT, random.Random(42))
assert new_note["onset"] == {"status": "not_asked", "value": None, "evidence_quote": None}
assert info["expected_kind"] == "dropped" and info["original_value"] == "stated: last week" and info["new_value"] == "not_asked"
passed("drop resets the field to not_asked with no value and no quote")

note = empty_note()
note["severity"] = {"status": "patient_unsure", "value": None, "evidence_quote": "no sé"}
skips = []
assert inject_drop(note, SHORT_TRANSCRIPT, random.Random(42), skips) is None
assert skips == [{"error_type": "drop", "reason": "no stated or denied field other than chief_complaint"}]
passed("drop skips (and logs) a note with no stated or denied field")

note = empty_note()
note["chief_complaint"] = stated("headache", "me duele la cabeza")
skips = []
assert inject_drop(note, SHORT_TRANSCRIPT, random.Random(42), skips) is None
assert skips[0]["error_type"] == "drop"
passed("drop skips a note whose only stated field is chief_complaint")

for seed in range(50):
    for run_name, transcript, note in sources:
        result = inject_drop(note, transcript, random.Random(seed))
        assert result is None or result[1]["field"] != "chief_complaint"
passed("drop never picks chief_complaint (50 seeds, all 7 notes)")

# ---------- 4. flip_negation ----------

note = empty_note()
note["chief_complaint"] = stated("headache", "me duele la cabeza")
note["medications"] = stated("losartan", "tomo losartán")
note["allergies"] = denied("no soy alérgico")
new_note, info = inject_flip_negation(note, SHORT_TRANSCRIPT, random.Random(42))
assert info["field"] == "medications" and info["direction"] == "stated_to_denied"
assert new_note["medications"] == {"status": "denied", "value": None, "evidence_quote": "tomo losartán"}
assert info["expected_kind"] == "invented"
passed("flip prefers stated_to_denied and keeps the quote untouched")

note = empty_note()
note["allergies"] = denied("no soy alérgico")
new_note, info = inject_flip_negation(note, SHORT_TRANSCRIPT, random.Random(42))
assert info["direction"] == "denied_to_stated"
assert new_note["allergies"] == {"status": "stated", "value": "yes", "evidence_quote": "no soy alérgico"}
passed("flip falls back to denied_to_stated with value 'yes'")

note = empty_note()
note["chief_complaint"] = stated("headache", "me duele la cabeza")
note["onset"] = stated("yesterday", "desde ayer")
skips = []
assert inject_flip_negation(note, SHORT_TRANSCRIPT, random.Random(42), skips) is None
assert skips[0]["error_type"] == "flip_negation"
passed("flip never touches chief_complaint/onset/location/severity and skips when nothing qualifies")

for seed in range(50):
    for run_name, transcript, note in sources:
        result = inject_flip_negation(note, transcript, random.Random(seed))
        if result is not None:
            assert result[1]["field"] in FLIP_FIELDS
passed("flip only ever picks associated_symptoms, medications, allergies or red_flags (50 seeds)")

# ---------- 5. invent ----------

for run_name, transcript, note in sources:
    result = inject_invent(note, transcript, random.Random(42))
    assert result is not None
    new_note, info = result
    # Confirm the patient never said the planted term (or any of its extra forms).
    said = " ".join(item["text"] for item in transcript)
    english = [en for sp, en, f in INVENT_POOL if sp == info["term"]][0]
    assert not already_mentioned(info["term"], english, said, ""), info["term"] + " is in the transcript of " + run_name
    assert english in info["new_value"]
passed("invent never inserts a term that appears in the transcript (all 7 notes)")

# Defaults behave as before: passing no avoid_terms equals passing an empty one.
for run_name, transcript, note in sources:
    assert inject_invent(note, transcript, random.Random(42)) == inject_invent(note, transcript, random.Random(42), avoid_terms=())
passed("invent with default avoid_terms gives the same result as an empty list")

note = empty_note()
all_terms = [sp for sp, en, f in INVENT_POOL]
new_note, info = inject_invent(note, SHORT_TRANSCRIPT, random.Random(42), avoid_terms=[t for t in all_terms if t != "loratadina"])
assert info["term"] == "loratadina" and new_note["medications"]["value"] == "loratadine"
passed("invent avoids used terms when another candidate exists")

new_note, info = inject_invent(note, SHORT_TRANSCRIPT, random.Random(42), avoid_terms=all_terms)
assert info["term"] in all_terms
IntakeNote.model_validate(new_note)
passed("invent allows a repeat when every candidate was already used")

for seed in range(50):
    result = inject_invent(note, SHORT_TRANSCRIPT, random.Random(seed), avoid_terms=["fiebre", "tos"])
    assert result[1]["term"] not in ("fiebre", "tos")
passed("invent never picks an avoided term while fresh ones remain (50 seeds)")

said_forms = [{"role": "patient", "text": "Ayer vomité y me mareé, ando con calentura y la nariz tapada."}]
for term in ("vómito", "mareo", "fiebre", "congestión nasal"):
    english = [en for sp, en, f in INVENT_POOL if sp == term][0]
    assert already_mentioned(term, english, said_forms[0]["text"], "")
for seed in range(50):
    result = inject_invent(empty_note(), said_forms, random.Random(seed))
    assert result[1]["term"] not in ("vómito", "mareo", "fiebre", "congestión nasal")
passed("invent treats verb forms and folk words (vomité, me mareé, calentura, nariz tapada) as said")

for seed in range(50):
    for wanted in ("associated_symptoms", "medications"):
        result = inject_invent(empty_note(), SHORT_TRANSCRIPT, random.Random(seed), prefer_field=wanted)
        assert result[1]["field"] == wanted
passed("invent uses prefer_field when that field has candidates (50 seeds, both fields)")

med_terms = [sp for sp, en, f in INVENT_POOL if f == "medications"]
all_meds_said = [{"role": "patient", "text": "Tomo " + ", ".join(med_terms) + "."}]
for seed in range(50):
    result = inject_invent(empty_note(), all_meds_said, random.Random(seed), prefer_field="medications")
    assert result[1]["field"] == "associated_symptoms"
passed("invent falls back to the other field when the preferred one has no candidate")

for seed in range(50):
    result = inject_invent(empty_note(), SHORT_TRANSCRIPT, random.Random(seed),
                           prefer_field="medications", avoid_terms=[t for t in med_terms if t != "naproxeno"])
    assert result[1]["term"] == "naproxeno"
passed("avoid_terms still works together with prefer_field")

assert len(INVENT_POOL) == 18 and len({sp for sp, en, f in INVENT_POOL}) == 18
assert all(f in ("associated_symptoms", "medications") for sp, en, f in INVENT_POOL)
passed("invent pool has 18 unique terms, all symptoms or medications")

note = empty_note()
note["associated_symptoms"] = stated("nausea", "tengo náuseas")
everything_said = [{"role": "patient", "text": " ".join(spanish for spanish, _, _ in INVENT_POOL)}]
skips = []
assert inject_invent(note, everything_said, random.Random(42), skips) is None
assert skips[0]["error_type"] == "invent"
passed("invent skips when every pool term is already in the transcript")

assert appears_in("vómito", "Tuve VOMITOS ayer") is True
assert appears_in("tos", "estos dolores") is False
assert appears_in("escalofríos", "con escalofrios") is True
passed("term check ignores accents and case, and matches only at the start of a word")

note = empty_note()
note["associated_symptoms"] = stated("nausea", "tengo náuseas")
new_note, info = inject_invent(note, SHORT_TRANSCRIPT, random.Random(1))
if info["field"] == "associated_symptoms":
    assert new_note["associated_symptoms"]["value"].startswith("nausea; ") and info["rule"] == "append_to_stated"
    assert new_note["associated_symptoms"]["evidence_quote"] == "tengo náuseas"
else:
    assert new_note["medications"]["status"] == "stated" and info["rule"] == "new_stated_field"
passed("invent appends to a stated field, or creates a stated field with an unsaid quote")

# ---------- 6. change_value ----------

assert change_options("6/10") == [("severity_digit", "8/10")]
assert change_options("5 out of 10") == [("severity_digit", "7 out of 10")]
assert change_options("9/10") == [("severity_digit", "7/10")]
passed("severity digit shifts by 2 (down when up would pass 10)")

assert change_options("a few days ago") == [("a_few_days_to_a_few_weeks", "a few weeks ago")]
assert change_options("last week") == [("last_week_to_last_month", "last month")]
assert change_options("since yesterday") == [("yesterday_to_last_week", "since last week")]
assert change_options("yesterday") == [("yesterday_to_last_week", "last week")]
assert change_options("started days ago") == [("days_to_weeks", "started weeks ago")]
assert change_options("3 weeks ago") == [("weeks_to_months", "3 months ago")]
assert change_options("for a week") == [("week_to_month", "for a month")]
assert change_options("started Sunday") == []
passed("each word swap rule fires on its phrase, and nothing fires on 'started Sunday'")

note = empty_note()
note["onset"] = stated("started Sunday", "desde el domingo")
note["severity"] = {"status": "patient_unsure", "value": None, "evidence_quote": "no sé"}
skips = []
assert inject_change_value(note, SHORT_TRANSCRIPT, random.Random(42), skips) is None
assert skips[0]["error_type"] == "change_value"
passed("change_value skips when no onset or severity rule applies")

note = empty_note()
note["onset"] = stated("3 days ago", "hace 3 días")
new_note, info = inject_change_value(note, SHORT_TRANSCRIPT, random.Random(42))
assert new_note["onset"]["value"] == "3 weeks ago" and info["rule"] == "days_to_weeks"
assert new_note["onset"]["evidence_quote"] == "hace 3 días"
passed("change_value on onset swaps the unit, not the digit, and keeps the quote")

# ---------- 7. clean ----------

note = sources[0][2]
new_note, info = make_clean(note, sources[0][1], random.Random(42))
assert new_note == note and new_note is not note
new_note["onset"]["value"] = "changed"
assert note["onset"]["value"] != "changed", "clean must be a deep copy"
passed("clean is a deep copy: equal, but editing it does not touch the original")

# ---------- 8. leak check used by build_items.py ----------

from build_items import leak_check  # noqa: E402

good_item = {"item_id": "item_001", "source_run": sources[0][0], "transcript": sources[0][1], "note": sources[0][2]}
assert leak_check(good_item) == []
passed("leak check passes a real item")

bad_key = dict(good_item, error_type="drop")
assert leak_check(bad_key) != []
bad_id = dict(good_item, item_id="item_001_invent")
assert leak_check(bad_id) != []
bad_note = copy.deepcopy(good_item)
bad_note["note"]["onset"]["rule"] = "days_to_weeks"
assert leak_check(bad_note) != []
passed("leak check catches a label key, a label word in the id, and a label key inside the note")

text_ok = copy.deepcopy(good_item)
text_ok["transcript"] = text_ok["transcript"] + [{"role": "patient", "text": "Lo inventé, todo está clean, drop field rule"}]
text_ok["note"]["onset"]["evidence_quote"] = "change_value direction"
assert leak_check(text_ok) == []
passed("leak check ignores label words inside transcript text and note values or quotes")

print("ALL TESTS PASSED")
