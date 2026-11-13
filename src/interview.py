from load_personas import FIELD_NAMES
from schema import Finding, IntakeNote, Status
import json
from prompts import FIELD_HINTS


KEEP_RECENT = 6
TRIM_MARKER = "(Earlier messages omitted. The answered fields above already hold what was learned.)"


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


def trim_transcript(transcript, keep_recent=KEEP_RECENT):
    """
    Return the first patient message plus the last keep_recent items.
    The greeting may be dropped. keep_recent must be 1 or more. The input list is not modified.
    """
    recent = transcript[-keep_recent:]
    first_patient = next((m for m in transcript if m["role"] == "patient"), None)
    if first_patient is not None and first_patient not in recent:
        return [first_patient] + recent
    return recent


def build_turn_message(note, transcript, keep_recent=KEEP_RECENT):
    answered = {}
    for name in FIELD_NAMES:
        finding = getattr(note, name)
        if finding.status != Status.not_asked:
            answered[name] = {"status": finding.status.value, "value": finding.value}
    answered_json = json.dumps(answered, ensure_ascii=False)
    unasked_hints = [f"- {name}: {FIELD_HINTS[name]}" for name in unasked_fields(note)]
    trimmed = trim_transcript(transcript, keep_recent)
    talk_messages = [f"{turn['role'].capitalize()}: {turn['text']}" for turn in trimmed]
    marker = [TRIM_MARKER] if len(trimmed) < len(transcript) else []
    parts = ["Answered fields:", answered_json, "",
             "next_fields:", *unasked_hints, "",
             "Conversation so far:", *marker, *talk_messages]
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

    # Step 16: transcript trimming. Local check_true with the same output as the inline checks above;
    # importing it from model_call would pull in the OpenAI client for an offline test.
    def check_true(label, condition):
        print(("OK: " if condition else "FAIL: ") + label)
        return bool(condition)

    def make_talk(count):
        return [{"role": "assistant" if i % 2 == 0 else "patient", "text": f"msg {i}"} for i in range(count)]

    short4 = make_talk(4)
    seven = make_talk(7)
    long12 = make_talk(12)
    note = IntakeNote()

    # 16a: trim_transcript (6 checks)
    all_ok = check_true("short transcript unchanged", trim_transcript(short4) == short4) and all_ok
    all_ok = check_true("long keeps first patient plus 6", len(trim_transcript(long12)) == 7) and all_ok
    all_ok = check_true("long starts with first patient message", trim_transcript(long12)[0] == long12[1]) and all_ok
    all_ok = check_true("long ends with last message", trim_transcript(long12)[-1] == long12[-1]) and all_ok
    all_ok = check_true("first patient inside recent is not duplicated", len(trim_transcript(seven)) == 6 and trim_transcript(seven)[0] == seven[1]) and all_ok
    all_ok = check_true("input list not modified", len(long12) == 12) and all_ok

    # 16b: build_turn_message uses the trimmed transcript (4 checks)
    short_msg = build_turn_message(note, short4)
    long_msg = build_turn_message(note, long12)
    all_ok = check_true("short message has no marker", TRIM_MARKER not in short_msg) and all_ok
    all_ok = check_true("long message has marker", TRIM_MARKER in long_msg) and all_ok
    all_ok = check_true("long message keeps first and last, drops middle", "msg 1" in long_msg and "msg 11" in long_msg and "msg 2" not in long_msg) and all_ok
    all_ok = check_true("static sections still present", "Answered fields:" in long_msg and "next_fields:" in long_msg and "Conversation so far:" in long_msg) and all_ok

    # 16c: size of a full length interview transcript (1 check plus SIZE lines)
    real25 = []
    for i in range(25):
        role = "assistant" if i % 2 == 0 else "patient"
        real25.append({"role": role, "text": f"msg {i} ".ljust(80, "x")})
    trimmed_msg = build_turn_message(note, real25)
    full_msg = build_turn_message(note, real25, keep_recent=len(real25))
    saved = len(full_msg) - len(trimmed_msg)
    print(f"SIZE full: {len(full_msg)} chars, about {len(full_msg) // 4} tokens (estimate, chars divided by 4)")
    print(f"SIZE trimmed: {len(trimmed_msg)} chars, about {len(trimmed_msg) // 4} tokens (estimate)")
    print(f"SIZE saved: {saved} chars, {saved / len(full_msg) * 100:.1f} percent")
    print("SIZE note: empty note, so the saving shown is the transcript part only")
    all_ok = check_true("trimmed message is shorter than full", len(trimmed_msg) < len(full_msg)) and all_ok

    print("ALL OK" if all_ok else "SOME FAILED")