import json
import re
import sys
import tempfile
from pathlib import Path
from schema import Finding, IntakeNote, Status
from redflags import strip_accents


FIELD_NAMES = tuple(IntakeNote.model_fields)
KINDS = ("dropped", "invented")
MAX_ATTEMPTS = 3
MAX_OUTPUT_TOKENS = 1500
DEFAULT_PROMPT = "rubric"
RETRY_LOG_PATH = Path("runs") / "judge_retries.jsonl"
# USD per 1M tokens; checked Nov 3 2026 from trackers, estimate only.
JUDGE_PRICE = {"input": 2.50, "cached": 0.25, "output": 15.00}
USAGE_KEYS = ("input_tokens", "output_tokens", "cached_tokens", "reasoning_tokens")
USAGE = "usage: py src\\judge.py [--judge <interview json path>]"

JUDGE_PROMPT_RUBRIC = """You are a careful reviewer of a clinical intake note. You are given a conversation between a clinic's intake assistant and a patient (in Spanish), then an intake note written from it. Your job is to find facts in the note that the conversation does not support, and facts the patient said that the note misses. You do not give medical advice, you do not diagnose, and you do not judge the quality of the questions.

The note has eight fields: chief_complaint, onset, location, severity, associated_symptoms, medications, allergies, red_flags. Each field has a status (stated, denied, not_asked, patient_unsure), a value in English, and an evidence_quote in the patient's own Spanish words.

Report a finding only for one of these two kinds:
- dropped: the patient clearly said something about this field, but the note leaves it out, marks it not_asked, or records less than the patient said (for example, one of two medications).
- invented: the note states something the patient did not say, or states it wrongly. This includes a wrong value (a different duration, number, body part or drug), a yes recorded as a no or a no recorded as a yes, a symptom the patient never mentioned, and an evidence_quote that does not appear in the conversation or does not support the value.

Rules:
1. Judge only against the conversation. Do not use outside knowledge to decide what the patient must have meant.
2. Translating Spanish into English is not an error when the meaning is the same. Plain English for colloquial wording is fine ('un siete de diez' is 7/10).
3. A denied or not_asked field is correct when the patient did not mention that topic. Do not report a dropped fact unless the patient actually said it.
4. A denied status must be backed by the patient's own words saying no to that topic. If the evidence_quote does not say no to that topic, report it as invented.
5. Report each problem once. If the note is fully supported and complete, return an empty list.
6. For each finding give the field, the kind, and a quote. For dropped, the quote is the patient's exact words from the conversation that the note misses. For invented, the quote is the exact text from the note (its value or its evidence_quote) that is not supported. Copy quotes character for character; do not translate or fix them.

Return only JSON in this shape: {"findings": [{"field": "chief_complaint", "kind": "dropped", "quote": "exact words"}]}. Use an empty list when there are no findings. No other text."""

# Step 23a: the bare instruction, then the rubric's own output format paragraph word for word, so both prompts share one reply shape.
JUDGE_PROMPT_BARE = """You are checking an intake note against the interview transcript. List every fact that is in the transcript but missing from the note (kind: dropped) and every fact that is in the note but not supported by the transcript (kind: invented). For each one give the field, the kind and a supporting quote.

Return only JSON in this shape: {"findings": [{"field": "chief_complaint", "kind": "dropped", "quote": "exact words"}]}. Use an empty list when there are no findings. No other text."""

# Step 23a, added after bare failed on field names: the bare text plus one sentence naming the eight fields.
JUDGE_PROMPT_BARE_FIELDS = """You are checking an intake note against the interview transcript. List every fact that is in the transcript but missing from the note (kind: dropped) and every fact that is in the note but not supported by the transcript (kind: invented). For each one give the field, the kind and a supporting quote.

The field must be exactly one of these eight names: chief_complaint, onset, location, severity, associated_symptoms, medications, allergies, red_flags.

Return only JSON in this shape: {"findings": [{"field": "chief_complaint", "kind": "dropped", "quote": "exact words"}]}. Use an empty list when there are no findings. No other text."""

PROMPTS = {"rubric": JUDGE_PROMPT_RUBRIC, "bare": JUDGE_PROMPT_BARE, "bare_fields": JUDGE_PROMPT_BARE_FIELDS}


class JudgeReplyError(Exception):
    pass


class JudgeFailed(Exception):
    pass


def check_models_differ(judge_model, interviewer_model):
    if not judge_model or not interviewer_model:
        raise ValueError("judge model and interviewer model must both be set")
    if judge_model == interviewer_model:
        raise ValueError("judge model must differ from the interviewer model")


def format_transcript(transcript):
    return "\n".join(item["role"].capitalize() + ": " + item["text"] for item in transcript)


def build_judge_input(transcript, note):
    note_json = json.dumps(note.model_dump(mode="json"), ensure_ascii=False, indent=2)
    return "Conversation:\n" + format_transcript(transcript) + "\n\nNote (JSON):\n" + note_json


def parse_judge_reply(text):
    try:
        data = json.loads(text)
    except (json.JSONDecodeError, TypeError) as e:
        raise JudgeReplyError("reply is not valid JSON") from e
    if not isinstance(data, dict) or "findings" not in data:
        raise JudgeReplyError("reply must be an object with a findings key")
    if not isinstance(data["findings"], list):
        raise JudgeReplyError("findings must be a list")
    findings = []
    for item in data["findings"]:
        if not isinstance(item, dict):
            raise JudgeReplyError("each finding must be an object")
        field, kind, quote = item.get("field"), item.get("kind"), item.get("quote")
        if not isinstance(field, str) or field not in FIELD_NAMES:
            raise JudgeReplyError("unknown field: " + str(field))
        if not isinstance(kind, str) or kind not in KINDS:
            raise JudgeReplyError("unknown kind: " + str(kind))
        if not isinstance(quote, str) or quote.strip() == "":
            raise JudgeReplyError("quote must be a non blank string")
        findings.append({"field": field, "kind": kind, "quote": quote})
    return findings


def normalize(text):
    return re.sub(r"\s+", " ", strip_accents(text).lower()).strip()


def quote_found(finding, transcript, note):
    quote = normalize(finding["quote"])
    if finding["kind"] == "dropped":
        haystack = " ".join(item["text"] for item in transcript if item["role"] == "patient")
    else:
        parts = []
        for name in FIELD_NAMES:
            entry = getattr(note, name)
            for text in (entry.value, entry.evidence_quote):
                if text is not None:
                    parts.append(text)
        haystack = " ".join(parts)
    return quote in normalize(haystack)


def estimate_cost(usage):
    uncached = usage["input_tokens"] - usage["cached_tokens"]
    cost = (uncached * JUDGE_PRICE["input"] + usage["cached_tokens"] * JUDGE_PRICE["cached"] + usage["output_tokens"] * JUDGE_PRICE["output"]) / 1_000_000
    return cost


def call_judge_live(prompt, user_input, model):
    # Lazy imports so importing judge.py and running the offline tests need no API key.
    from dotenv import load_dotenv
    from openai import OpenAI
    load_dotenv()
    client = OpenAI()
    response = client.responses.create(
        model=model,
        input=[
            {"role": "system", "content": prompt},
            {"role": "user", "content": user_input},
        ],
        text={"format": {"type": "json_object"}},
        reasoning={"effort": "none"},
        max_output_tokens=MAX_OUTPUT_TOKENS,
    )
    usage = {
        "input_tokens": response.usage.input_tokens,
        "output_tokens": response.usage.output_tokens,
        "cached_tokens": response.usage.input_tokens_details.cached_tokens,
        "reasoning_tokens": response.usage.output_tokens_details.reasoning_tokens,
    }
    return response.output_text, usage


def log_retry(path, attempt, error):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps({"attempt": attempt, "error": str(error)}, ensure_ascii=False) + "\n")


def judge_note(transcript, note, model, call=None, prompt_name=DEFAULT_PROMPT, log_path=RETRY_LOG_PATH):
    if call is None:
        call = call_judge_live
    prompt = PROMPTS[prompt_name]
    user_input = build_judge_input(transcript, note)
    total = {key: 0 for key in USAGE_KEYS}
    for attempt in range(1, MAX_ATTEMPTS + 1):
        text, usage = call(prompt, user_input, model)
        total = {key: total[key] + usage[key] for key in USAGE_KEYS}
        try:
            findings = parse_judge_reply(text)
        except JudgeReplyError as e:
            if attempt < MAX_ATTEMPTS:
                log_retry(log_path, attempt, e)
            continue
        checked = [dict(finding, quote_found=quote_found(finding, transcript, note)) for finding in findings]
        return {"findings": checked, "usage": total, "attempts": attempt, "retries": attempt - 1, "est_cost_usd": estimate_cost(total)}
    failure = JudgeFailed("judge reply still invalid after " + str(MAX_ATTEMPTS) + " attempts")
    failure.usage = total
    raise failure


def run_live(path):
    import os
    from dotenv import load_dotenv
    load_dotenv()
    path = Path(path)
    with open(path, encoding="utf-8") as f:
        record = json.load(f)
    note = IntakeNote.model_validate(record["note"])
    transcript = record["transcript"]
    judge_model = os.environ.get("JUDGE_MODEL")
    interviewer_model = os.environ.get("INTERVIEWER_MODEL")
    check_models_differ(judge_model, interviewer_model)
    result = judge_note(transcript, note, judge_model)
    print("file: " + path.name)
    print("judge model: " + judge_model)
    print("findings: " + str(len(result["findings"])))
    for finding in result["findings"]:
        print(finding["field"] + " | " + finding["kind"] + " | " + str(finding["quote_found"]) + " | " + finding["quote"])
    print("attempts: " + str(result["attempts"]))
    print("retries: " + str(result["retries"]))
    print("usage: " + str(result["usage"]))
    print("est_cost_usd: " + format(result["est_cost_usd"], ".5f"))
    out = {
        "judged_file": str(path),
        "judge_model": judge_model,
        "prompt": DEFAULT_PROMPT,
        "findings": result["findings"],
        "usage": result["usage"],
        "attempts": result["attempts"],
        "retries": result["retries"],
        "est_cost_usd": result["est_cost_usd"],
    }
    out_path = Path("runs") / ("judge_" + path.stem + ".json")
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=2)


def run_self_tests():
    results = []

    def check_true(number, name, condition):
        passed = bool(condition)
        print(("OK " if passed else "FAIL ") + f"{number:02d} " + name)
        results.append(passed)

    def raises(func, *args):
        try:
            func(*args)
        except JudgeReplyError:
            return True
        return False

    fake_usage = {"input_tokens": 100, "output_tokens": 20, "cached_tokens": 10, "reasoning_tokens": 0}
    transcript = [
        {"role": "assistant", "text": "¿Qué le trae hoy?"},
        {"role": "patient", "text": "Me duele la panza desde ayer."},
        {"role": "assistant", "text": "¿Es alérgico a algún medicamento? Tome nota."},
        {"role": "patient", "text": "Soy   alérgico a la penicilina"},
    ]
    note = IntakeNote(
        chief_complaint=Finding(status=Status.stated, value="abdominal pain", evidence_quote="Me duele la panza"),
        onset=Finding(status=Status.stated, value="yesterday", evidence_quote="desde ayer"),
    )
    valid_reply = json.dumps({"findings": [
        {"field": "allergies", "kind": "dropped", "quote": "Soy alérgico a la penicilina", "extra": 1},
        {"field": "onset", "kind": "invented", "quote": "yesterday"},
    ]}, ensure_ascii=False)

    judge_input = build_judge_input(transcript, note)
    check_true(1, "judge input order and ending", judge_input.index("Conversation:") < judge_input.index("Note (JSON):") and judge_input.endswith("}"))

    thirty = [{"role": "assistant" if i % 2 == 0 else "patient", "text": f"line {i}"} for i in range(30)]
    lines = format_transcript(thirty).split("\n")
    expected = [("Assistant" if i % 2 == 0 else "Patient") + f": line {i}" for i in range(30)]
    check_true(2, "format_transcript keeps all 30 items", lines == expected)

    rubric = PROMPTS["rubric"]
    check_true(3, "rubric names fields and kinds", all(name in rubric for name in FIELD_NAMES) and "dropped" in rubric and "invented" in rubric)

    parsed = parse_judge_reply(valid_reply)
    check_true(4, "parse accepts dropped and invented", parsed == [
        {"field": "allergies", "kind": "dropped", "quote": "Soy alérgico a la penicilina"},
        {"field": "onset", "kind": "invented", "quote": "yesterday"},
    ])
    check_true(5, "parse accepts empty findings", parse_judge_reply('{"findings": []}') == [])
    check_true(6, "parse rejects non JSON", raises(parse_judge_reply, "not json at all"))
    check_true(7, "parse rejects unknown field", raises(parse_judge_reply, '{"findings": [{"field": "diagnosis", "kind": "dropped", "quote": "x"}]}'))
    check_true(8, "parse rejects kind missing", raises(parse_judge_reply, '{"findings": [{"field": "onset", "kind": "missing", "quote": "x"}]}'))
    check_true(9, "parse rejects missing or non list findings", raises(parse_judge_reply, '{"results": []}') and raises(parse_judge_reply, '{"findings": "none"}'))
    check_true(10, "parse rejects blank quote", raises(parse_judge_reply, '{"findings": [{"field": "onset", "kind": "dropped", "quote": "   "}]}'))

    check_true(11, "dropped quote found ignoring case and accents", quote_found({"field": "allergies", "kind": "dropped", "quote": "SOY ALERGICO A LA PENICILINA"}, transcript, note))
    made_up = quote_found({"field": "allergies", "kind": "dropped", "quote": "soy alérgico al polen"}, transcript, note)
    assistant_only = quote_found({"field": "allergies", "kind": "dropped", "quote": "Tome nota"}, transcript, note)
    check_true(12, "dropped quote not found when made up or assistant only", made_up is False and assistant_only is False)
    in_note = quote_found({"field": "onset", "kind": "invented", "quote": "Yesterday"}, transcript, note)
    not_in_note = quote_found({"field": "onset", "kind": "invented", "quote": "last week"}, transcript, note)
    check_true(13, "invented quote checked against note text", in_note is True and not_in_note is False)

    def make_fake(replies, inputs):
        queue = list(replies)
        def fake(prompt, user_input, model):
            inputs.append(user_input)
            return (queue.pop(0) if len(queue) > 1 else queue[0]), dict(fake_usage)
        return fake

    with tempfile.TemporaryDirectory() as temp:
        log_path = Path(temp) / "logs" / "judge_retries.jsonl"
        inputs = []
        result = judge_note(transcript, note, "judge-model", call=make_fake([valid_reply], inputs), log_path=log_path)
        check_true(14, "judge_note first try succeeds", result["attempts"] == 1 and result["retries"] == 0 and len(result["findings"]) == 2 and all("quote_found" in f for f in result["findings"]) and result["usage"] == fake_usage and not log_path.exists())

        inputs = []
        result = judge_note(transcript, note, "judge-model", call=make_fake(["{bad json", valid_reply], inputs), log_path=log_path)
        summed = all(result["usage"][key] == 2 * fake_usage[key] for key in USAGE_KEYS)
        log_lines = log_path.read_text(encoding="utf-8").splitlines() if log_path.exists() else []
        check_true(15, "judge_note retries once after bad JSON", result["attempts"] == 2 and result["retries"] == 1 and summed and len(log_lines) == 1)

        inputs = []
        try:
            judge_note(transcript, note, "judge-model", call=make_fake(["{bad json"], inputs), log_path=Path(temp) / "always_bad.jsonl")
            failed = False
        except JudgeFailed:
            failed = True
        check_true(16, "judge_note raises JudgeFailed after 3 calls", failed and len(inputs) == MAX_ATTEMPTS)
        check_true(17, "judge_note resends identical input", len(inputs) == MAX_ATTEMPTS and all(text == judge_input for text in inputs))

    def differ_raises(a, b):
        try:
            check_models_differ(a, b)
        except ValueError:
            return True
        return False

    check_true(18, "check_models_differ", differ_raises("gpt-a", "gpt-a") and differ_raises("", "gpt-a") and not differ_raises("gpt-a", "gpt-b"))

    note_before = note.model_dump()
    transcript_before = json.loads(json.dumps(transcript))
    with tempfile.TemporaryDirectory() as temp:
        judge_note(transcript, note, "judge-model", call=make_fake([valid_reply], []), log_path=Path(temp) / "r.jsonl")
    check_true(19, "judge_note leaves note and transcript unchanged", note.model_dump() == note_before and transcript == transcript_before)

    tolerance = 1e-9
    input_only = estimate_cost({"input_tokens": 1_000_000, "output_tokens": 0, "cached_tokens": 0, "reasoning_tokens": 0})
    output_only = estimate_cost({"input_tokens": 0, "output_tokens": 1_000_000, "cached_tokens": 0, "reasoning_tokens": 0})
    cached_only = estimate_cost({"input_tokens": 1_000_000, "output_tokens": 0, "cached_tokens": 1_000_000, "reasoning_tokens": 0})
    check_true(20, "estimate_cost uses the three rates", abs(input_only - 2.50) < tolerance and abs(output_only - 15.00) < tolerance and abs(cached_only - 0.25) < tolerance)

    print("ALL OK" if all(results) else "SOME FAILED")


if __name__ == "__main__":
    args = sys.argv[1:]
    if args == []:
        run_self_tests()
    elif len(args) == 2 and args[0] == "--judge":
        run_live(args[1])
    else:
        print(USAGE, file=sys.stderr)
        sys.exit(2)
