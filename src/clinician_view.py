import json
import sys
import tempfile
import textwrap
from pathlib import Path
from schema import Finding, IntakeNote, Status


WIDTH = 80
LABEL_WIDTH = 20
MAX_QUOTE = 160

FIELD_LABELS = {"chief_complaint": "Chief complaint", "onset": "Onset", "location": "Location", "severity": "Severity", "associated_symptoms": "Associated symptoms", "medications": "Medications", "allergies": "Allergies", "red_flags": "Red flags"}
STATUS_LABELS = {"denied": "DENIED", "patient_unsure": "PATIENT UNSURE", "not_asked": "NOT ASKED"}
RED_FLAG_NAMES = {"chest_pain": "Chest pain", "breathing": "Trouble breathing", "fainting": "Fainting", "heavy_bleeding": "Heavy bleeding", "self_harm": "Thoughts of self-harm"}
SUBJECTIVE_FIELDS = ("chief_complaint", "onset", "location", "severity", "associated_symptoms")
HISTORY_FIELDS = ("medications", "allergies")

HEADER = "INTAKE NOTE (English). Patient spoke Spanish; quotes are verbatim."
USAGE = "usage: py src\\clinician_view.py [--render <path> [--save]]"


def shorten_quote(quote):
    if quote is None:
        return None
    if len(quote) <= MAX_QUOTE:
        return quote
    return quote[:MAX_QUOTE - 3] + "..."


def display_value(name, finding):
    if name == "red_flags" and finding.status == Status.stated:
        return RED_FLAG_NAMES.get(finding.value, finding.value)
    return finding.value


def format_field(name, finding):
    prefix = "  " + FIELD_LABELS[name].ljust(LABEL_WIDTH) + ": "
    indent = " " * len(prefix)
    if finding.status.value == "stated":
        head = display_value(name, finding)
    else:
        head = STATUS_LABELS[finding.status.value]
    if head is None or head.strip() == "":
        head = "(no value)"
    lines = textwrap.wrap(head, width=WIDTH, initial_indent=prefix, subsequent_indent=indent)
    if finding.evidence_quote is not None:
        quoted = '"' + shorten_quote(finding.evidence_quote) + '"'
        lines.extend(textwrap.wrap(quoted, width=WIDTH, initial_indent=indent, subsequent_indent=indent))
    return lines


def render_note(note):
    lines = [HEADER, ""]
    if note.red_flags.status.value == "stated":
        lines.append("*** RED FLAG: " + str(display_value("red_flags", note.red_flags)) + " ***")
        lines.append("")
    lines.append("RED FLAGS")
    lines.extend(format_field("red_flags", note.red_flags))
    lines.append("")
    lines.append("SUBJECTIVE")
    for name in SUBJECTIVE_FIELDS:
        lines.extend(format_field(name, getattr(note, name)))
    lines.append("")
    lines.append("HISTORY")
    for name in HISTORY_FIELDS:
        lines.extend(format_field(name, getattr(note, name)))
    return "\n".join(lines)


def load_note(path):
    with open(path, encoding="utf-8") as f:
        record = json.load(f)
    return IntakeNote.model_validate(record["note"])


def render_file(path, save=False):
    text = render_note(load_note(path))
    if save:
        out_path = Path(path).with_name(Path(path).stem + "_clinician.txt")
        with open(out_path, "w", encoding="utf-8") as f:
            f.write(text + "\n")
    return text


def run_self_tests():
    results = []

    def check_true(number, name, condition):
        passed = bool(condition)
        print(("OK " if passed else "FAIL ") + f"{number:02d} " + name)
        results.append(passed)

    def stated(value, quote):
        return Finding(status=Status.stated, value=value, evidence_quote=quote)

    def denied(quote):
        return Finding(status=Status.denied, evidence_quote=quote)

    def unsure(quote):
        return Finding(status=Status.patient_unsure, evidence_quote=quote)

    def not_asked():
        return Finding(status=Status.not_asked)

    empty_out = render_note(IntakeNote())
    check_true(1, "empty note shows NOT ASKED 8 times", empty_out.count("NOT ASKED") == 8)

    out = render_note(IntakeNote(chief_complaint=stated("Stomach pain", "me duele la barriga")))
    check_true(2, "stated value and quote shown", "Stomach pain" in out and "me duele la barriga" in out)

    out = render_note(IntakeNote(onset=denied("no sé cuándo empezó")))
    check_true(3, "denied shown once with quote", out.count("DENIED") == 1 and out.count("NOT ASKED") == 7 and "no sé cuándo empezó" in out)

    out = render_note(IntakeNote(severity=unsure("no sé, más o menos")))
    check_true(4, "patient unsure shown", "PATIENT UNSURE" in out)

    out = render_note(IntakeNote(red_flags=stated("chest_pain", "me duele el pecho")))
    banner = "*** RED FLAG: Chest pain ***"
    check_true(5, "red flag banner before subjective", banner in out and out.index(banner) < out.index("SUBJECTIVE"))

    check_true(6, "empty note has no banner", "***" not in empty_out)

    long_quote = ("me duele mucho la panza " * 17)[:400]
    long_out = render_note(IntakeNote(chief_complaint=stated("Stomach pain", long_quote)))
    check_true(7, "long quote lines fit 80 chars", max(len(line) for line in long_out.split("\n")) <= WIDTH)
    check_true(8, "long quote shortened", '..."' in long_out and long_quote not in long_out)

    full_note = IntakeNote(
        chief_complaint=stated("Stomach pain", "me duele la panza"),
        onset=stated("Yesterday", "desde ayer"),
        location=stated("Lower right abdomen", "aquí abajo a la derecha"),
        severity=stated("7/10", "como un siete"),
        associated_symptoms=stated("Nausea", "tengo náuseas"),
        medications=stated("Ibuprofen", "tomé ibuprofeno"),
        allergies=stated("Penicillin", "soy alérgico a la penicilina"),
        red_flags=denied("no, nada de eso"),
    )
    check_true(9, "full note fits in 30 lines", len(render_note(full_note).split("\n")) <= 30)

    before = full_note.model_dump()
    render_note(full_note)
    check_true(10, "render leaves note unchanged", full_note.model_dump() == before)

    out = render_note(IntakeNote(red_flags=stated("breathing", "no puedo respirar")))
    check_true(11, "breathing red flag named", "Trouble breathing" in out)

    try:
        out = render_note(IntakeNote(red_flags=stated("unknown_thing", "algo raro")))
        unknown_ok = "unknown_thing" in out
    except Exception:
        unknown_ok = False
    check_true(12, "unknown red flag falls back to raw value", unknown_ok)

    accent_quote = "me duele la cabeza, me mareé, ¿qué hago?"
    file_note = IntakeNote(chief_complaint=stated("Headache and dizziness", accent_quote))
    with tempfile.TemporaryDirectory() as temp:
        path = Path(temp) / "interview_test.json"
        with open(path, "w", encoding="utf-8") as f:
            json.dump({"note": file_note.model_dump(mode="json")}, f, ensure_ascii=False, indent=2)
        check_true(13, "render_file matches render_note", render_file(path) == render_note(file_note))
        text = render_file(path, save=True)
        saved_path = Path(temp) / "interview_test_clinician.txt"
        saved_text = saved_path.read_text(encoding="utf-8") if saved_path.exists() else None
        check_true(14, "save writes clinician txt", saved_text == text + "\n")
        check_true(15, "accented quote survives save", saved_text is not None and accent_quote in saved_text)

    print("ALL OK" if all(results) else "SOME FAILED")


if __name__ == "__main__":
    args = sys.argv[1:]
    if args == []:
        run_self_tests()
    elif len(args) == 2 and args[0] == "--render":
        print(render_file(args[1]))
    elif len(args) == 3 and args[0] == "--render" and args[2] == "--save":
        print(render_file(args[1], save=True))
    else:
        print(USAGE, file=sys.stderr)
        sys.exit(2)
