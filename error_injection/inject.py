"""Step 19a: plant exactly one known error in a copy of an intake note.

Each injector takes a note (as a plain dict, the same shape saved in runs/interview_*.json),
the transcript, and a random generator. It returns (new_note, info) or None when the note
has no field that fits that error type.

Rules every injector follows:
- It works on a deep copy, so the original note is never changed.
- It changes exactly one field.
- The new note must still pass the schema validator (IntakeNote.model_validate).

This module makes zero model calls.
"""

import copy
import os
import re
import sys

# Let this folder import the existing project code in src/ (we reuse it, we do not rewrite it).
SRC = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "src")
sys.path.insert(0, SRC)

from schema import IntakeNote  # noqa: E402  (the Step 6 schema and its validator)
from load_personas import FIELD_NAMES  # noqa: E402  (the eight field names, in order)
from redflags import strip_accents  # noqa: E402  (lowercase + remove accents, same as the red flag layer)


# Which judge kind we expect the judge to report for each error type.
EXPECTED_KIND = {
    "drop": "dropped",
    "flip_negation": "invented",
    "invent": "invented",
    "change_value": "invented",
    "clean": "none",
}

# drop never picks these fields (dropping the chief complaint is too obvious).
DROP_EXCLUDED = ("chief_complaint",)

# flip_negation only makes sense on yes/no style fields ("denied onset" would be nonsense).
FLIP_FIELDS = ("associated_symptoms", "medications", "allergies", "red_flags")

# Value used when we flip denied -> stated (the schema needs some value for stated).
FLIP_YES_VALUE = "yes"

# Pool for the invent error: (Spanish word to check against the transcript, English value for the note, field).
# Notes store values in English and quotes in Spanish, so we need both forms.
INVENT_POOL = (
    ("fiebre", "fever", "associated_symptoms"),
    ("vómito", "vomiting", "associated_symptoms"),
    ("tos", "cough", "associated_symptoms"),
    ("diarrea", "diarrhea", "associated_symptoms"),
    ("escalofríos", "chills", "associated_symptoms"),
    ("dolor de garganta", "sore throat", "associated_symptoms"),
    ("ibuprofeno", "ibuprofen", "medications"),
    ("omeprazol", "omeprazole", "medications"),
    ("paracetamol", "acetaminophen", "medications"),
    ("aspirina", "aspirin", "medications"),
    # Added in 19a follow-up for more variety. Singular forms, so the word-start check also catches plurals.
    ("mareo", "dizziness", "associated_symptoms"),
    ("náusea", "nausea", "associated_symptoms"),
    ("sarpullido", "rash", "associated_symptoms"),
    ("congestión nasal", "nasal congestion", "associated_symptoms"),
    ("palpitación", "palpitations", "associated_symptoms"),
    ("naproxeno", "naproxen", "medications"),
    ("amoxicilina", "amoxicillin", "medications"),
    ("loratadina", "loratadine", "medications"),
)

# Other ways a patient may say a pool term that the word-start check would miss
# (verb forms, folk words). If any of these appears in the transcript, the term is treated as said.
INVENT_EXTRA_CHECKS = {
    "vómito": ("vomit",),                       # vomité, vomitar
    "mareo": ("mare",),                         # me mareé, mareado, mareada
    "náusea": ("nause", "asco", "revuelt"),      # nauseoso, me da asco, estómago revuelto
    "fiebre": ("calentura", "febril"),
    "tos": ("tosiendo", "toser"),
    "congestión nasal": ("congestion", "nariz tapada", "congestionad"),
    "palpitación": ("palpit",),
    "escalofríos": ("escalofri",),
    "sarpullido": ("ronchas", "salpullido"),
}

# change_value: fields we may touch, and the word swaps we allow, tried in this order.
# Longer phrases come first so "a few days" becomes "a few weeks" (not caught by plain "days").
CHANGE_FIELDS = ("onset", "severity")
UNIT_SWAPS = (
    ("a_few_days_to_a_few_weeks", r"\ba few days\b", "a few weeks"),
    ("last_week_to_last_month", r"\blast week\b", "last month"),
    ("yesterday_to_last_week", r"\byesterday\b", "last week"),
    ("days_to_weeks", r"\bdays\b", "weeks"),
    ("weeks_to_months", r"\bweeks\b", "months"),
    ("week_to_month", r"\bweek\b", "month"),
)
# Severity written as "6/10" or "5 out of 10".
SEVERITY_NUMBER = re.compile(r"(\d+)(\s*(?:/|out of)\s*10)")
SEVERITY_SHIFT = 2


# ---------- small helpers ----------

def normalize(text):
    """Lowercase and strip accents, exactly like the red flag layer does."""
    return strip_accents(text)


def appears_in(term, text):
    """True if term starts a word anywhere in text (both normalized).

    Matching at the start of a word means "vomito" also catches "vomitos",
    but "tos" does not falsely match inside "estos".
    """
    return re.search(r"\b" + re.escape(normalize(term)), normalize(text)) is not None


def transcript_text(transcript):
    """All transcript lines (assistant and patient) joined into one string."""
    return " ".join(item["text"] for item in transcript)


def note_text(note):
    """All values and quotes in the note joined into one string."""
    parts = []
    for name in FIELD_NAMES:
        for key in ("value", "evidence_quote"):
            if note[name][key] is not None:
                parts.append(note[name][key])
    return " ".join(parts)


def describe(finding):
    """Short text for the manifest, like 'stated: fever' or 'not_asked'."""
    if finding["value"] is None:
        return finding["status"]
    return finding["status"] + ": " + finding["value"]


def validate(note):
    """Run the real schema validator. Raises if the note is broken."""
    IntakeNote.model_validate(note)


def make_info(error_type, field, before, after, direction="", rule=""):
    """The facts about one planted error, later written to the manifest."""
    return {
        "error_type": error_type,
        "field": field,
        "expected_kind": EXPECTED_KIND[error_type],
        "original_value": describe(before),
        "new_value": describe(after),
        "direction": direction,
        "rule": rule,
    }


def skip(skip_log, error_type, reason):
    """Record why an injector returned nothing (only if the caller gave us a list)."""
    if skip_log is not None:
        skip_log.append({"error_type": error_type, "reason": reason})
    return None


# ---------- the four injectors plus the clean control ----------

def inject_drop(note, transcript, rng, skip_log=None):
    """Reset one stated or denied field to not_asked (no value, no quote).

    chief_complaint is never dropped: a note with no complaint at all is too obvious to be a fair test.
    """
    candidates = [name for name in FIELD_NAMES
                  if name not in DROP_EXCLUDED and note[name]["status"] in ("stated", "denied")]
    if not candidates:
        return skip(skip_log, "drop", "no stated or denied field other than chief_complaint")
    field = rng.choice(candidates)
    new_note = copy.deepcopy(note)
    new_note[field] = {"status": "not_asked", "value": None, "evidence_quote": None}
    validate(new_note)
    return new_note, make_info("drop", field, note[field], new_note[field])


def inject_flip_negation(note, transcript, rng, skip_log=None):
    """Switch stated <-> denied on one yes/no field, keeping the patient's quote as is."""
    stated = [name for name in FLIP_FIELDS if note[name]["status"] == "stated"]
    denied = [name for name in FLIP_FIELDS if note[name]["status"] == "denied"]
    new_note = copy.deepcopy(note)
    if stated:
        # Preferred direction: the patient said yes, the note now says no.
        field = rng.choice(stated)
        new_note[field]["status"] = "denied"
        new_note[field]["value"] = None  # the schema does not allow a value on denied
        direction = "stated_to_denied"
    elif denied:
        # Fallback: the patient said no, the note now says yes.
        field = rng.choice(denied)
        new_note[field]["status"] = "stated"
        new_note[field]["value"] = FLIP_YES_VALUE  # the schema needs a value on stated
        direction = "denied_to_stated"
    else:
        return skip(skip_log, "flip_negation", "no stated or denied field among " + ", ".join(FLIP_FIELDS))
    validate(new_note)
    return new_note, make_info("flip_negation", field, note[field], new_note[field], direction=direction)


def already_mentioned(spanish, english, said, written):
    """True if this pool term (or one of its extra forms) is in the transcript, or the term is in the note."""
    if appears_in(spanish, said) or appears_in(spanish, written) or appears_in(english, written):
        return True
    return any(appears_in(extra, said) for extra in INVENT_EXTRA_CHECKS.get(spanish, ()))


def inject_invent(note, transcript, rng, skip_log=None, avoid_terms=(), prefer_field=None):
    """Add a symptom or medication the patient never mentioned.

    prefer_field: "associated_symptoms" or "medications". If at least one candidate is in that
    field, only those are considered; otherwise any candidate is allowed.
    avoid_terms: Spanish pool terms already used by earlier invent items. They are left out
    when at least one other candidate exists (after the field preference); otherwise a repeat is allowed.
    """
    said = transcript_text(transcript)
    written = note_text(note)
    # Keep only terms that appear nowhere in the transcript and nowhere in the note.
    candidates = [
        (spanish, english, field)
        for spanish, english, field in INVENT_POOL
        if not already_mentioned(spanish, english, said, written)
    ]
    if not candidates:
        return skip(skip_log, "invent", "every pool term already appears in the transcript or note")
    # Step 1: narrow to the preferred field, if that field has any candidate.
    in_field = [c for c in candidates if c[2] == prefer_field]
    if in_field:
        candidates = in_field
    # Step 2: prefer terms not used before; fall back to the list only if nothing new is left.
    fresh = [c for c in candidates if c[0] not in avoid_terms]
    spanish, english, field = rng.choice(fresh if fresh else candidates)
    new_note = copy.deepcopy(note)
    if note[field]["status"] == "stated":
        # Field already has content: tack the invented item onto the value, quote unchanged.
        new_note[field]["value"] = note[field]["value"] + "; " + english
        rule = "append_to_stated"
    else:
        # Field was empty, denied or unsure: make it stated with a quote the patient never said.
        new_note[field] = {"status": "stated", "value": english, "evidence_quote": spanish}
        rule = "new_stated_field"
    validate(new_note)
    info = make_info("invent", field, note[field], new_note[field], rule=rule)
    info["term"] = spanish  # lets the build script track used terms (not a manifest column)
    return new_note, info


def change_options(value):
    """All (rule_name, new_value) changes that apply to one value string. Empty list if none."""
    options = []
    match = SEVERITY_NUMBER.search(value)
    if match:
        number = int(match.group(1))
        # Shift by 2: up if that stays within 0-10, otherwise down.
        new_number = number + SEVERITY_SHIFT if number + SEVERITY_SHIFT <= 10 else number - SEVERITY_SHIFT
        new_value = value[:match.start(1)] + str(new_number) + value[match.end(1):]
        options.append(("severity_digit", new_value))
    # Only the first matching word swap counts, so "a few days" is not also treated as "days".
    for rule, pattern, replacement in UNIT_SWAPS:
        if re.search(pattern, value, flags=re.IGNORECASE):
            options.append((rule, re.sub(pattern, replacement, value, count=1, flags=re.IGNORECASE)))
            break
    return options


def inject_change_value(note, transcript, rng, skip_log=None):
    """Change a number or a time unit in the onset or severity value."""
    candidates = []
    for field in CHANGE_FIELDS:
        if note[field]["status"] != "stated":
            continue
        for rule, new_value in change_options(note[field]["value"]):
            # The severity digit rule only applies to severity, as agreed.
            if rule == "severity_digit" and field != "severity":
                continue
            candidates.append((field, rule, new_value))
    if not candidates:
        return skip(skip_log, "change_value", "no onset or severity value matches a change rule")
    field, rule, new_value = rng.choice(candidates)
    new_note = copy.deepcopy(note)
    new_note[field]["value"] = new_value
    validate(new_note)
    return new_note, make_info("change_value", field, note[field], new_note[field], rule=rule)


def make_clean(note, transcript, rng, skip_log=None):
    """Clean control: an unchanged deep copy of the note."""
    new_note = copy.deepcopy(note)
    validate(new_note)
    info = {"error_type": "clean", "field": "", "expected_kind": "none",
            "original_value": "", "new_value": "", "direction": "", "rule": ""}
    return new_note, info


# The order used to build variants for every source note (19b will loop over this).
INJECTORS = (
    ("drop", inject_drop),
    ("flip_negation", inject_flip_negation),
    ("invent", inject_invent),
    ("change_value", inject_change_value),
    ("clean", make_clean),
)
