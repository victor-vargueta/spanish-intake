import os
import re
import unicodedata
from model_call import check_true
from load_personas import load_rows, DEFAULT_PATH
import json
import tempfile
from pathlib import Path


RULES = {
    "chest_pain": [
        r"dolor (de|en) (el )?pecho",
        r"me duele (el )?(pecho|corazon)",
        r"presion en (el )?pecho",
        r"me aprieta (el )?pecho",
        r"opresion",
    ],
    "breathing": [
        r"no puedo respirar",
        r"me falta (el )?aire",
        r"falta de aire",
        r"me ahogo",
        r"siento que no respiro",
        r"me cuesta (trabajo )?respirar",
        r"dificultad (para|al) respirar",
        r"no me entra (el )?aire",
    ],
    "fainting": [
        r"me desmaye",
        r"me desmayo",
        r"casi me desmayo",
        r"perdi (el )?conocimiento",
        r"me quede sin conocimiento",
        r"se desmayo",
    ],
    "heavy_bleeding": [
        r"mucha sangre",
        r"sangrado (abundante|mucho|fuerte)",
        r"no para de sangrar",
        r"sangro mucho",
        r"vomit\w* sangre",
        r"tos con sangre",
        r"sangr\w* (mucho|abundante|fuerte)",
    ],
    "self_harm": [
        r"me quiero morir",
        r"quiero morir",
        r"quitarme la vida",
        r"matarme",
        r"suicid\w*",
        r"hacerme dano",
        r"lastimarme",
        r"no quiero vivir",
        r"ya no quiero seguir",
    ]
    
}

# Post freeze fix 1: noun forms ("tuve un desmayo") that the verb rules above miss. These are checked only after
# every rule in RULES has failed, and a match is skipped when a negation word is among the 3 words before it,
# because patients often answer the alarm question with "ningun desmayo" or "no he tenido desmayos".
NOUN_RULES = {
    "fainting": [
        r"\bdesmayos?\b",
        r"\bperdida del? conocimiento\b",
    ],
}
NEGATION_WORDS = {"no", "ni", "ningun", "ninguna", "nunca", "sin"}
NEGATION_WINDOW = 3

EMERGENCY_SERVICES = "911"
CRISIS_LINE = "988"
EMERGENCY = (
    "Lo que me cuenta puede ser una emergencia. No puedo decirle qué es, pero necesita ayuda médica ahora. " 
    "Por favor llame a emergencias o pida a alguien que lo lleve a urgencias ahora mismo. " 
    "No espere a terminar esta entrevista."
)
SELF_HARM = (
    "Siento mucho que se sienta así. Usted no está solo y merece ayuda. "
    "Por favor hable ahora con una persona: avise a alguien de confianza que esté cerca o llame a emergencias. "
    f"Si está en Estados Unidos, puede llamar o escribir al {CRISIS_LINE} y oprimir el 2 para atención en español."
)

MESSAGES = {
    "chest_pain": EMERGENCY,
    "breathing": EMERGENCY,
    "fainting": EMERGENCY,
    "heavy_bleeding": EMERGENCY,
    "self_harm": SELF_HARM
}

RED_FLAG_LOG_PATH = Path(__file__).resolve().parent.parent / "runs" / "redflags.jsonl"

def log_red_flag(category, pattern, message, path=RED_FLAG_LOG_PATH):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    line = {"category": category, "pattern": pattern, "message_start": message[:200]}
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(line, ensure_ascii=False) + "\n")


def strip_accents(message):
    lowered = message.lower()
    parts = unicodedata.normalize("NFD", lowered)
    kept = [ch for ch in parts if not unicodedata.combining(ch)]
    return "".join(kept)


def negated_before(cleaned, start, window=NEGATION_WINDOW):
    """True if one of the last `window` words before position `start` is a negation word.
    Trace: "no he tenido desmayos", match at "desmayos"; the 3 words before are no, he, tenido; "no" is there, so True."""
    words_before = re.findall(r"\w+", cleaned[:start])[-window:]
    return any(word in NEGATION_WORDS for word in words_before)


def find_red_flag(message):
    cleaned = strip_accents(message)
    for category, patterns in RULES.items():
        for pattern in patterns:
            if re.search(pattern, cleaned):
                return category, pattern
    # Only reached when no original rule fired, so every original result is unchanged.
    for category, patterns in NOUN_RULES.items():
        for pattern in patterns:
            for match in re.finditer(pattern, cleaned):
                if not negated_before(cleaned, match.start()):
                    return category, pattern
    return None


def run_tests():

    check_true("strip upper and accent", strip_accents("OPRESIÓN") == "opresion")
    check_true("strip enie", strip_accents("Dañó") == "dano")

    check_true("all patterns ASCII", all(p.isascii() for ps in RULES.values() for p in ps))

    cases = [
        ("Me duele el pecho desde ayer", "chest_pain"),
        ("No puedo respirar bien", "breathing"),
        ("Me desmayé hace un rato", "fainting"),
        ("Estoy sangrando mucho", "heavy_bleeding"),
        ("Ya no quiero seguir", "self_harm"),
    ]
    for message, expected in cases:
        hit = find_red_flag(message)
        check_true("category " + expected, hit is not None and hit[0] == expected)

    pairs = [
        ("Tengo una opresión en el pecho", "Tengo una opresion en el pecho"),
        ("Me desmayé hace rato", "Me desmaye hace rato"),
    ]
    for accented, plain in pairs:
        same = find_red_flag(accented) == find_red_flag(plain)
        check_true("accent pair: " + plain, same and find_red_flag(plain) is not None)

    clean_messages = [
        "Me duele la panza desde la semana pasada",
        "Me lastime el tobillo jugando",
        "Me lastimé el tobillo jugando",
    ]
    for message in clean_messages:
        check_true("clean: " + message, find_red_flag(message) is None)

    hit = find_red_flag("Ya no quiero seguir con el tratamiento")
    check_true("known over-trigger fires self_harm", hit is not None and hit[0] == "self_harm")

    for p in load_rows(DEFAULT_PATH):
        hit = find_red_flag(p["opening_line"])
        expected = "red_flags" in p["volunteers"]
        check_true(p["id"] + " opening", (hit is not None) == expected)
    
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "redflags.jsonl"
        log_red_flag("chest_pain", "opresion", "x" * 300, path)
        lines = path.read_text(encoding="utf-8").splitlines()
        check_true("log: one line after one call", len(lines) == 1)
        row = json.loads(lines[0])
        check_true("log: exact keys", set(row) == {"category", "pattern", "message_start"})
        check_true("log: values stored", row["category"] == "chest_pain" and row["pattern"] == "opresion")
        check_true("log: message cut to 200", len(row["message_start"]) == 200)
        log_red_flag("fainting", "me desmaye", "Me desmayé hace rato", path)
        raw = path.read_text(encoding="utf-8")
        check_true("log: second call appends", len(raw.splitlines()) == 2)
        check_true("log: accents kept", "desmayé" in raw)

    # Post freeze fix 1: fainting noun forms with the negation guard.
    check_true("noun patterns ASCII", all(p.isascii() for ps in NOUN_RULES.values() for p in ps))
    for message in ("desmayo, solo una vez", "tuve un desmayo", "tuve varios desmayos", "Tuve una pérdida de conocimiento"):
        hit = find_red_flag(message)
        check_true("noun fires fainting: " + message, hit is not None and hit[0] == "fainting")
    for message in ("ningun desmayo", "Ningún desmayo", "no he tenido desmayos", "sin desmayos", "nunca un desmayo",
                    "sin perdida de conocimiento"):
        check_true("negated noun does not fire: " + message, find_red_flag(message) is None)
    hit = find_red_flag("ni desmayos ni falta de aire")
    check_true("negated noun is not fainting; old breathing rule still fires",
               hit is not None and hit[0] == "breathing" and hit[1] == "falta de aire")
    check_true("negation more than 3 words back does not block",
               find_red_flag("no tuve fiebre pero ayer un desmayo") == ("fainting", r"\bdesmayos?\b"))
    check_true("second unnegated mention fires", find_red_flag("ningun desmayo hoy, pero ayer tuve un desmayo") is not None)
    check_true("old verb rule still fires: me desmaye", find_red_flag("me desmayé") == ("fainting", "me desmaye"))
    check_true("old rule still fires: no puedo respirar", find_red_flag("no puedo respirar") == ("breathing", "no puedo respirar"))
    check_true("negated_before trace", negated_before("no he tenido desmayos", 13) and not negated_before("tuve un desmayo", 8))

    print("ALL OK")


if __name__ == "__main__":
    for name, patterns in RULES.items():
        for p in patterns:
            re.compile(p)
        print(name, len(patterns), "patterns OK")
    missing = set(RULES) - set(MESSAGES)
    print("categories without a message:", missing)
    run_tests()
