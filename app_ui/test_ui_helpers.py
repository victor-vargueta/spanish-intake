"""Step 23b tests: plain asserts, zero model calls, no API key needed.

Run from the repo root:  py app_ui\\test_ui_helpers.py
Part 1 tests the pure helpers in ui_helpers.py. Part 2 drives app.py with streamlit.testing.v1.AppTest in Replay
mode (p7 and p5) and in Live mode up to the point where a model call would happen. The OpenAI client is replaced by
a stub that raises, so any attempted model call shows up as a warning or a failed check, never as a real request.
"""

import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from ui_helpers import (  # noqa: E402
    REPO, FIELD_NAMES, changed_fields, fields_visible_at, first_red_flag_turn, first_supported_turn,
    status_label, transcript_until,
)
from schema import Finding, IntakeNote, Status  # noqa: E402

RUNS = REPO / "runs"
P7_FILE = RUNS / "interview_20261120_210244.json"
APP = Path(__file__).resolve().parent / "app.py"
PASSED = []


def passed(name):
    PASSED.append(name)
    print("PASS", name)


def stated(value, quote):
    return Finding(status=Status.stated, value=value, evidence_quote=quote)


TRANSCRIPT = [
    {"role": "assistant", "text": "Hola"},
    {"role": "patient", "text": "Me duele la cabeza desde ayer"},
    {"role": "assistant", "text": "¿Qué tan fuerte?"},
    {"role": "patient", "text": "Como un siete"},
    {"role": "assistant", "text": "¿Alergias?"},
    {"role": "patient", "text": "No, NO SOY ALÉRGICO a nada"},
    {"role": "assistant", "text": "Gracias"},
]


# Part 1: helpers

def test_accent_and_case_matching():
    note = IntakeNote(allergies=Finding(status=Status.denied, evidence_quote="no soy alergico"))
    supports, not_located = first_supported_turn(note, TRANSCRIPT)
    assert supports["allergies"] == 3 and not_located == set()
    passed("accent and case matching")


def test_quote_in_turn_1_vs_turn_3():
    note = IntakeNote(chief_complaint=stated("headache", "me duele la cabeza"),
                      allergies=Finding(status=Status.denied, evidence_quote="a nada"))
    supports, _ = first_supported_turn(note, TRANSCRIPT)
    assert supports["chief_complaint"] == 1 and supports["allergies"] == 3
    passed("quote in turn 1 vs turn 3")


def test_first_turn_wins_when_quote_repeats():
    transcript = [{"role": "patient", "text": "no"}, {"role": "patient", "text": "no"}]
    supports, _ = first_supported_turn(IntakeNote(red_flags=Finding(status=Status.denied, evidence_quote="no")), transcript)
    assert supports["red_flags"] == 1
    passed("first matching turn wins")


def test_quote_not_found():
    note = IntakeNote(severity=stated("8/10", "como un ocho"))
    supports, not_located = first_supported_turn(note, TRANSCRIPT)
    assert supports["severity"] == 3 and not_located == {"severity"}
    passed("quote not found maps to last patient turn and is flagged")


def test_assistant_text_is_not_searched():
    note = IntakeNote(severity=stated("unknown", "que tan fuerte"))
    supports, not_located = first_supported_turn(note, TRANSCRIPT)
    assert not_located == {"severity"}
    passed("assistant text is not searched")


def test_not_asked_fields_map_to_none():
    supports, not_located = first_supported_turn(IntakeNote(), TRANSCRIPT)
    assert supports == {name: None for name in FIELD_NAMES} and not_located == set()
    passed("not_asked fields map to None")


def test_fields_visible_at_and_changed_flag():
    note = IntakeNote(chief_complaint=stated("headache", "me duele la cabeza"), severity=stated("7/10", "como un siete"))
    supports, _ = first_supported_turn(note, TRANSCRIPT)
    at0 = fields_visible_at(0, supports, note)
    assert [row[0] for row in at0] == list(FIELD_NAMES)
    assert all(f.status == Status.not_asked and not changed for _, f, changed in at0)
    at1 = {name: (f, c) for name, f, c in fields_visible_at(1, supports, note)}
    assert at1["chief_complaint"] == (note.chief_complaint, True)
    assert at1["severity"][0].status == Status.not_asked and at1["severity"][1] is False
    at2 = {name: (f, c) for name, f, c in fields_visible_at(2, supports, note)}
    assert at2["chief_complaint"] == (note.chief_complaint, False)
    assert at2["severity"] == (note.severity, True)
    at3 = {name: (f, c) for name, f, c in fields_visible_at(3, supports, note)}
    assert at3["severity"] == (note.severity, False)
    assert at3["onset"][0].status == Status.not_asked and at3["onset"][1] is False
    passed("fields_visible_at order, placeholder and changed flag")


def test_status_label():
    assert status_label("stated") == "Stated"
    assert status_label("denied") == "Denied"
    assert status_label("not_asked") == "Not asked yet"
    assert status_label("patient_unsure") == "Patient unsure"
    assert status_label(Status.patient_unsure) == "Patient unsure"
    assert status_label("something_else") == "something_else"
    passed("status_label four statuses plus unknown")


def test_transcript_until():
    assert transcript_until(TRANSCRIPT, 0) == TRANSCRIPT[:1]
    assert transcript_until(TRANSCRIPT, 1) == TRANSCRIPT[:3]
    assert transcript_until(TRANSCRIPT, 3) == TRANSCRIPT
    passed("transcript_until")


def test_first_red_flag_turn():
    assert first_red_flag_turn(TRANSCRIPT) is None
    flagged = TRANSCRIPT[:3] + [{"role": "patient", "text": "Me desmayé ayer"}]
    hit = first_red_flag_turn(flagged)
    assert hit is not None and hit[0] == 2 and hit[1] == "fainting"
    passed("first_red_flag_turn")


def test_changed_fields():
    old = IntakeNote()
    new = old.model_copy(update={"onset": stated("yesterday", "desde ayer")})
    assert changed_fields(old, new) == {"onset"} and changed_fields(new, new) == set()
    passed("changed_fields")


def test_real_p7_run():
    record = json.loads(P7_FILE.read_text(encoding="utf-8"))
    note = IntakeNote.model_validate(record["note"])
    supports, not_located = first_supported_turn(note, record["transcript"])
    assert set(supports) == set(FIELD_NAMES)
    assert all(value is None or isinstance(value, int) for value in supports.values())
    assert supports == {"chief_complaint": 1, "onset": 1, "location": 2, "severity": 3, "associated_symptoms": 4,
                        "medications": 5, "allergies": 6, "red_flags": 7}, supports
    assert not_located == set()
    passed("real p7 run: all 8 fields get a turn, none unlocated")


# Part 2: AppTest, offline

class StubClient:
    calls = 0

    def __init__(self, *args, **kwargs):
        import openai
        StubClient.calls += 1
        raise openai.OpenAIError("test stub: no model calls allowed")


def block_model_calls():
    import openai
    import model_call
    openai.OpenAI = StubClient
    model_call.OpenAI = StubClient


def new_app():
    from streamlit.testing.v1 import AppTest
    at = AppTest.from_file(str(APP), default_timeout=60)
    at.run()
    assert not at.exception, at.exception
    return at


def test_app_replay_p7():
    at = new_app()
    at.sidebar.selectbox[0].set_value("p7_hurried").run()
    assert not at.exception
    assert at.header[0].value == "This tool does not diagnose. A clinician reviews every note."
    assert len(at.chat_message) == 1 and at.session_state.replay_turn == 0
    at.button(key="next_turn").click().run()
    assert not at.exception and at.session_state.replay_turn == 1
    assert len(at.chat_message) == 3
    assert any("NEW THIS TURN" in box.value for box in at.info)
    assert len(at.error) == 0
    for _ in range(6):
        at.button(key="next_turn").click().run()
    assert not at.exception and at.session_state.replay_turn == 7
    assert at.button(key="next_turn").disabled
    assert any(s.value == "Interview complete" for s in at.success)
    passed("AppTest replay p7: Next turn advances to the end, no exceptions")


def test_app_replay_p5_red_flag():
    import redflags
    at = new_app()
    at.sidebar.selectbox[0].set_value("p5_redflag").run()
    assert not at.exception and len(at.error) == 0
    at.button(key="next_turn").click().run()
    assert not at.exception
    assert len(at.error) == 1 and at.error[0].value == redflags.MESSAGES["chest_pain"]
    assert at.button(key="next_turn").disabled
    passed("AppTest replay p5: red flag banner at turn 1, no more turns")


def test_app_replay_damaged_item():
    at = new_app()
    at.sidebar.checkbox[0].check().run()
    assert not at.exception
    for _ in range(7):
        at.button(key="next_turn").click().run()
    assert not at.exception
    assert any("**Allergies**: Not asked yet" in md.value for md in at.markdown)
    passed("AppTest replay damaged item_004: allergies shows not asked")


def test_app_live_red_flag_and_no_key():
    import redflags
    with tempfile.TemporaryDirectory() as temp:
        saved_path = redflags.RED_FLAG_LOG_PATH
        redflags.RED_FLAG_LOG_PATH = Path(temp) / "redflags.jsonl"
        try:
            at = new_app()
            at.sidebar.radio[0].set_value("Live").run()
            assert not at.exception
            at.chat_input[0].set_value("Doctor, siento presión en el pecho").run()
            assert not at.exception
            assert len(at.error) == 1 and at.error[0].value == redflags.MESSAGES["chest_pain"]
            assert any(s.value == "Interview complete" for s in at.success)
            assert at.chat_input[0].disabled
            lines = redflags.RED_FLAG_LOG_PATH.read_text(encoding="utf-8").splitlines()
            assert len(lines) == 1 and json.loads(lines[0])["category"] == "chest_pain"
        finally:
            redflags.RED_FLAG_LOG_PATH = saved_path
    assert StubClient.calls == 0
    passed("AppTest live red flag: banner, logged, ended, no client created")

    at = new_app()
    at.sidebar.radio[0].set_value("Live").run()
    at.chat_input[0].set_value("me duele la panza").run()
    assert not at.exception
    assert len(at.warning) == 1 and "Could not reach the model" in at.warning[0].value
    assert len(at.chat_message) == 1 and not at.chat_input[0].disabled
    assert StubClient.calls == 1
    passed("AppTest live without a model: friendly warning, state unchanged")


if __name__ == "__main__":
    test_accent_and_case_matching()
    test_quote_in_turn_1_vs_turn_3()
    test_first_turn_wins_when_quote_repeats()
    test_quote_not_found()
    test_assistant_text_is_not_searched()
    test_not_asked_fields_map_to_none()
    test_fields_visible_at_and_changed_flag()
    test_status_label()
    test_transcript_until()
    test_first_red_flag_turn()
    test_changed_fields()
    test_real_p7_run()
    block_model_calls()
    test_app_replay_p7()
    test_app_replay_p5_red_flag()
    test_app_replay_damaged_item()
    test_app_live_red_flag_and_no_key()
    print(f"ALL TESTS PASSED ({len(PASSED)} passed)")
