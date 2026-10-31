import re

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


if __name__ == "__main__":
    for name, patterns in RULES.items():
        for p in patterns:
            re.compile(p)
        print(name, len(patterns), "patterns OK")
    missing = set(RULES) - set(MESSAGES)
    print("categories without a message:", missing)