import json
from pydantic import ValidationError
from load_personas import FIELD_NAMES
from schema import Finding, IntakeNote, Status
from dotenv import load_dotenv
from openai import OpenAI
import os
from interview import build_turn_message
import sys
from prompts import SYSTEM_PROMPT


load_dotenv()


class ReplyError(Exception):
    pass


def parse_reply(text):
    try:
        data = json.loads(text)
    except json.JSONDecodeError as e:
        raise ReplyError(f"Failed to parse JSON: {text[:200]}") from e

    if not isinstance(data, dict):
        raise ReplyError(f"Parsed data is not a dictionary: {text[:200]}")

    if "updates" not in data or not isinstance(data["updates"], dict):
        raise ReplyError("Parsed data must contain an 'updates' dictionary")

    updates = data["updates"]
    question = data.get("question")
    if question is not None and not isinstance(question, str):
        raise ReplyError("'question' must be a string or None")

    return updates, question


def apply_updates(note, updates):
    changes = {}
    for name, entry in updates.items():
        if name not in FIELD_NAMES:
            raise ReplyError(f"Unknown field name: {name}")
        if not isinstance(entry, dict):
            raise ReplyError(f"Entry for field '{name}' must be a dictionary")
        try:
            finding = Finding(
                status=entry.get("status"),
                value=entry.get("value"),
                evidence_quote=entry.get("evidence_quote"),
            )
        except ValidationError as e:
            raise ReplyError(f"{name}: {e.errors()[0]['msg']}") from e

        if finding.status == Status.not_asked:
            raise ReplyError(f"{name}: status must not be not_asked")

        changes[name] = finding

    return note.model_copy(update=changes)


def process_reply(note,text):
    updates, question = parse_reply(text)
    new_note = apply_updates(note, updates)
    return new_note, question


def call_raw(note, transcript):
    message = build_turn_message(note, transcript)
    client = OpenAI()
    response = client.responses.create(
        model=os.environ["INTERVIEWER_MODEL"],
        input=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": message},
        ],
        text={"format": {"type": "json_object"}},
        max_output_tokens=1000,
    )
    text = response.output_text

    usage = {
        "input_tokens": response.usage.input_tokens,
        "output_tokens": response.usage.output_tokens,  
        "cached_tokens": response.usage.input_tokens_details.cached_tokens,
        "reasoning_tokens": response.usage.output_tokens_details.reasoning_tokens,
    }
    return text, usage
    
    
def call_model(note, transcript):
    text, usage = call_raw(note, transcript)
    new_note, question = process_reply(note, text)
    return new_note, question, usage

    
def check_true(label, condition):
    if condition:
        print("OK:", label)
        return True
    print("FAIL:", label)
    return False


def check_raises(label, func, *args):
    try:
        func(*args)
    except ReplyError:
        print("OK:", label)
        return True
    print("FAIL:", label, "(no error raised)")
    return False


def live_smoke():
    note = IntakeNote()
    transcript = [
        {"role": "patient", "text": "Hola, me duele la panza desde la semana pasada."}
    ]
    try:
        new_note, question, usage = call_model(note, transcript)
    except ReplyError as e:
        print("FAIL: bad reply from model:", e)
        return False

    print("chief_complaint:", new_note.chief_complaint)
    print("onset:", new_note.onset)
    print("question:", question)
    print("usage:", usage)

    ok = check_true(
        "chief_complaint stated",
        new_note.chief_complaint.status == Status.stated,
    )
    ok &= check_true(
        "question is a non-empty string",
        isinstance(question, str) and question.strip() != "",
    )
    ok &= check_true("usage has input tokens", usage["input_tokens"] > 0)
    return ok


if __name__ == "__main__":
    ok = True
    empty = IntakeNote()

    good = {
        "updates": {
            "chief_complaint": {
                "status": "stated",
                "value": "stomach ache",
                "evidence_quote": "Me duele la panza",
            }
        },
        "question": "Desde cuando le duele?",
    }
    good_text = json.dumps(good, ensure_ascii=False)
    updates, question = parse_reply(good_text)
    new_note = apply_updates(empty, updates)
    others = [f for f in FIELD_NAMES if f != "chief_complaint"]

    # 1. valid reply is applied, other fields untouched
    ok &= check_true(
        "valid reply applied, other fields still not_asked",
        new_note.chief_complaint.status == Status.stated
        and new_note.chief_complaint.value == "stomach ache"
        and question == "Desde cuando le duele?"
        and all(getattr(new_note, f).status == Status.not_asked for f in others),
    )

    # 2. original note is not modified
    ok &= check_true(
        "original note unchanged",
        empty.chief_complaint.status == Status.not_asked,
    )

    # 3. unknown field name
    bad_name = {
        "dolor": {"status": "stated", "value": "pain", "evidence_quote": "me duele"}
    }
    ok &= check_raises("unknown field name", apply_updates, empty, bad_name)

    # 4. stated without a quote
    no_quote = {
        "onset": {"status": "stated", "value": "last week", "evidence_quote": None}
    }
    ok &= check_raises("stated without quote", apply_updates, empty, no_quote)

    # 5. denied with a value
    denied_value = {
        "allergies": {
            "status": "denied",
            "value": "penicillin",
            "evidence_quote": "no soy alergico",
        }
    }
    ok &= check_raises("denied with a value", apply_updates, empty, denied_value)

    # 6. text that is not JSON
    ok &= check_raises("invalid JSON", parse_reply, "esto no es json")

    # 7. empty updates and null question
    ok &= check_true(
        "empty updates and null question parse",
        parse_reply('{"updates": {}, "question": null}') == ({}, None),
    )

    # 8. one good entry plus one bad entry: whole reply rejected
    mixed = {
        "chief_complaint": good["updates"]["chief_complaint"],
        "dolor": {"status": "stated", "value": "pain", "evidence_quote": "me duele"},
    }
    ok &= check_raises("good plus bad entry rejected", apply_updates, empty, mixed)

    # 9. two good entries: both applied (catches the loop indentation bug)
    two = {
        "chief_complaint": good["updates"]["chief_complaint"],
        "onset": {
            "status": "stated",
            "value": "last week",
            "evidence_quote": "desde la semana pasada",
        },
    }
    n2 = apply_updates(empty, two)
    ok &= check_true(
        "two updates both applied",
        n2.chief_complaint.status == Status.stated
        and n2.onset.status == Status.stated,
    )

    # 10. empty updates: note comes back equal, no crash
    ok &= check_true("empty updates leave note equal", apply_updates(empty, {}) == empty)

    # 11. model sends not_asked as a status: rejected
    sends_not_asked = {
        "onset": {"status": "not_asked", "value": None, "evidence_quote": None}
    }
    ok &= check_raises("not_asked status rejected", apply_updates, empty, sends_not_asked)
    GOOD_TEXT = '{"updates": {"chief_complaint": {"status": "stated", "value": "abdominal pain", "evidence_quote": "me duele la panza"}}, "question": "Desde cuando le duele?"}'

    new_note, question = process_reply(IntakeNote(), GOOD_TEXT)
    ok &= check_true("process_reply applies a good reply", new_note.chief_complaint.status == Status.stated and question == "Desde cuando le duele?")

    ok &= check_raises("process_reply rejects non JSON", process_reply, IntakeNote(), "esto no es json")

    _, question = process_reply(IntakeNote(), '{"updates": {}, "question": null}')
    ok &= check_true("process_reply allows a null question", question is None)
    
    if "--live" in sys.argv:
        ok &= live_smoke()    
    
    print("ALL OK" if ok else "SOME FAILED")
    sys.exit(0 if ok else 1)