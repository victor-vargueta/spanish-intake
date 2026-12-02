"""Step 23b: pure helper functions for the Streamlit front end. No streamlit import here.

The frozen code in src\\ is imported, never copied or edited.
"""

import sys
from pathlib import Path

APP_DIR = Path(__file__).resolve().parent
REPO = APP_DIR.parent
SRC = REPO / "src"
# The src modules import each other by bare name (from schema import ...), so src itself goes on the path.
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from schema import Finding, IntakeNote, Status  # noqa: E402
from redflags import strip_accents, find_red_flag  # noqa: E402

FIELD_NAMES = tuple(IntakeNote.model_fields)
STATUS_TEXT = {"stated": "Stated", "denied": "Denied", "not_asked": "Not asked yet", "patient_unsure": "Patient unsure"}


def patient_texts(transcript):
    """The patient messages in order; position 0 is patient turn 1."""
    return [item["text"] for item in transcript if item["role"] == "patient"]


def first_supported_turn(note, transcript):
    """Map each field to the 1 based patient turn whose text first contains the field's evidence quote.

    Matching is on strip_accents (lowercase, accents removed) of both sides. A field with no quote maps to None.
    A quote found in no patient turn maps to the last patient turn and its field name goes in the not_located set.
    Returns (supports, not_located).
    Trace: patient turns ["Me duele la cabeza", "No, no soy alérgico"], allergies quote "NO SOY ALERGICO":
    turn 1 does not contain it, turn 2 does after stripping, so supports["allergies"] == 2.
    """
    cleaned_turns = [strip_accents(text) for text in patient_texts(transcript)]
    last_turn = len(cleaned_turns) if cleaned_turns else None
    supports = {}
    not_located = set()
    for name in FIELD_NAMES:
        quote = getattr(note, name).evidence_quote
        if quote is None:
            supports[name] = None
            continue
        cleaned_quote = strip_accents(quote)
        found = next((i for i, text in enumerate(cleaned_turns, start=1) if cleaned_quote in text), None)
        if found is None:
            not_located.add(name)
            found = last_turn
        supports[name] = found
    return supports, not_located


def fields_visible_at(turn, supports, note):
    """For each field in schema order, return (name, finding, changed) as seen after `turn` patient turns.

    The real finding is shown once its support turn is <= turn; before that it is a not_asked placeholder.
    changed is True only when the support turn equals turn.
    Trace: supports {"severity": 3}; at turn 2 severity is not_asked and unchanged, at turn 3 it is the real
    finding and changed is True, at turn 4 it is the real finding and changed is False.
    """
    rows = []
    for name in FIELD_NAMES:
        support = supports.get(name)
        if support is not None and support <= turn:
            rows.append((name, getattr(note, name), support == turn))
        else:
            rows.append((name, Finding(status=Status.not_asked), False))
    return rows


def status_label(status):
    """Plain display text for a status; accepts a Status or a string. Unknown values come back unchanged."""
    raw = status.value if isinstance(status, Status) else status
    return STATUS_TEXT.get(raw, raw)


def transcript_until(transcript, turn):
    """The transcript items shown after `turn` patient turns: everything before patient turn turn + 1.
    Trace: [greeting, p1, a1, p2, a2] at turn 0 is [greeting]; at turn 1 is [greeting, p1, a1]; at turn 2 is all."""
    shown = []
    seen = 0
    for item in transcript:
        if item["role"] == "patient":
            if seen == turn:
                break
            seen += 1
        shown.append(item)
    return shown


def first_red_flag_turn(transcript):
    """Run the frozen find_red_flag on each patient turn in order; return (turn, category, pattern) for the
    first hit, or None. No model calls.
    Trace: p5's only patient turn says "presión en el pecho", so this returns (1, "chest_pain", ...)."""
    for turn, text in enumerate(patient_texts(transcript), start=1):
        hit = find_red_flag(text)
        if hit is not None:
            return turn, hit[0], hit[1]
    return None


def changed_fields(old_note, new_note):
    """Field names whose finding differs between two notes (used by Live mode to mark NEW THIS TURN)."""
    return {name for name in FIELD_NAMES if getattr(old_note, name) != getattr(new_note, name)}
