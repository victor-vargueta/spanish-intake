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
    print("OK: empty note lists chief_complaint hint" if ok else "FAIL: empty note lists chief_complaint hint")

    # Test 2: answered field shown, its hint and evidence quote omitted
    note = IntakeNote(chief_complaint=Finding(status=Status.stated, value="stomach ache", evidence_quote="my belly hurts"))
    msg = build_turn_message(note, [])
    ok = ("stomach ache" in msg
          and FIELD_HINTS["chief_complaint"] not in msg
          and "my belly hurts" not in msg)
    print("OK: answered field shown, hint and quote omitted" if ok else "FAIL: answered field shown, hint and quote omitted")

    # Test 3: transcript labels and order
    talk = [{"role": "patient", "text": "first words"},
            {"role": "assistant", "text": "second words"}]
    msg = build_turn_message(IntakeNote(), talk)
    ok = ("Patient: first words" in msg
          and "Assistant: second words" in msg
          and msg.index("Patient: first words") < msg.index("Assistant: second words"))
    print("OK: transcript labels and order" if ok else "FAIL: transcript labels and order")