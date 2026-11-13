from load_personas import FIELD_NAMES
from schema import Finding, IntakeNote, Status
import json
from prompts import FIELD_HINTS


def unasked_fields(note):
    """
    Given an IntakeNote, return a list of fields that have not been asked yet.
    """
    return [name for name in FIELD_NAMES if getattr(note, name).status == Status.not_asked]


def pick_next_field(note):
    """
    Given an IntakeNote, return the next field that needs to be filled in.
    If all fields are filled in, return None.
    """
    for field in FIELD_NAMES:
        finding = getattr(note, field)
        if finding.status == Status.not_asked:
            return field
    return None


FALLBACK_QUESTIONS = {
    "chief_complaint": "¿Qué problema principal le trae hoy?",
    "onset": "¿Desde cuándo le pasa esto?",
    "location": "¿En qué parte del cuerpo lo siente?",
    "severity": "Del 0 al 10, ¿qué tan fuerte es? Cero es nada y diez es lo peor.",
    "associated_symptoms": "¿Ha notado algún otro síntoma, como fiebre, vómito o mareo?",
    "medications": "¿Está tomando algún medicamento?",
    "allergies": "¿Es alérgico a algún medicamento o alimento?",
    "red_flags": "¿Ha tenido dolor de pecho, falta de aire, desmayos o sangrado fuerte?",
}


def fallback_question(note):
    """
    Given an IntakeNote, return the fixed Spanish question for the next unasked field.
    If all fields are filled in, return None.
    """
    field = pick_next_field(note)
    return None if field is None else FALLBACK_QUESTIONS[field]


def build_turn_message(note, transcript):
    answered = {}
    for name in FIELD_NAMES:
        finding = getattr(note, name)
        if finding.status != Status.not_asked:
            answered[name] = {"status": finding.status.value, "value": finding.value}
    answered_json = json.dumps(answered, ensure_ascii=False)
    unasked_hints = [f"- {name}: {FIELD_HINTS[name]}" for name in unasked_fields(note)]
    talk_messages = [f"{turn['role'].capitalize()}: {turn['text']}" for turn in transcript]
    parts = ["Answered fields:", answered_json, "",
             "next_fields:", *unasked_hints, "",
             "Conversation so far:", *talk_messages]
    return "\n".join(parts)
    

if __name__ == "__main__":
    print(pick_next_field(IntakeNote()))
    print(pick_next_field(IntakeNote(chief_complaint=Finding(status=Status.stated, value="stomach ache", evidence_quote="me duele la panza"))))
    print(pick_next_field(IntakeNote(**{name: Finding(status=Status.patient_unsure, evidence_quote="no se") for name in FIELD_NAMES})))
    
    # Test 1: empty note lists the chief_complaint hint
    msg = build_turn_message(IntakeNote(), [])
    ok = FIELD_HINTS["chief_complaint"] in msg
    all_ok = ok
    print("OK: empty note lists chief_complaint hint" if ok else "FAIL: empty note lists chief_complaint hint")

    # Test 2: answered field shown, its hint and evidence quote omitted
    note = IntakeNote(chief_complaint=Finding(status=Status.stated, value="stomach ache", evidence_quote="my belly hurts"))
    msg = build_turn_message(note, [])
    ok = ("stomach ache" in msg
          and FIELD_HINTS["chief_complaint"] not in msg
          and "my belly hurts" not in msg)
    all_ok = all_ok and ok
    print("OK: answered field shown, hint and quote omitted" if ok else "FAIL: answered field shown, hint and quote omitted")

    # Test 3: transcript labels and order
    talk = [{"role": "patient", "text": "first words"},
            {"role": "assistant", "text": "second words"}]
    msg = build_turn_message(IntakeNote(), talk)
    ok = ("Patient: first words" in msg
          and "Assistant: second words" in msg
          and msg.index("Patient: first words") < msg.index("Assistant: second words"))
    all_ok = all_ok and ok
    print("OK: transcript labels and order" if ok else "FAIL: transcript labels and order")

    # Test 4: fallback keys match the schema fields
    ok = set(FALLBACK_QUESTIONS) == set(IntakeNote.model_fields)
    all_ok = all_ok and ok
    print("OK: fallback keys match schema fields" if ok else "FAIL: fallback keys match schema fields")

    # Test 5: empty note falls back to the chief_complaint question
    ok = fallback_question(IntakeNote()) == FALLBACK_QUESTIONS["chief_complaint"]
    all_ok = all_ok and ok
    print("OK: fallback on empty note is chief_complaint" if ok else "FAIL: fallback on empty note is chief_complaint")

    # Test 6: stated chief_complaint falls back to the onset question
    note = IntakeNote(chief_complaint=Finding(status=Status.stated, value="stomach ache", evidence_quote="me duele la panza"))
    ok = fallback_question(note) == FALLBACK_QUESTIONS["onset"]
    all_ok = all_ok and ok
    print("OK: fallback after chief_complaint is onset" if ok else "FAIL: fallback after chief_complaint is onset")

    # Test 7: no fallback when every field is filled
    note = IntakeNote(**{name: Finding(status=Status.denied, evidence_quote="no") for name in FIELD_NAMES})
    ok = fallback_question(note) is None
    all_ok = all_ok and ok
    print("OK: fallback on full note is None" if ok else "FAIL: fallback on full note is None")

    print("ALL OK" if all_ok else "SOME FAILED")