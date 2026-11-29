# Review packet: bare_fields

For hand reading. Nothing here is ruled on.

## 1. Every finding on a clean item, for all three runs

### item_001 (clean, p4_minimizing)

- rubric run 1:
  - allergies, invented: "patient_unsure"
- rubric run 2:
  - allergies, invented: "patient_unsure"
- bare_fields:
  - (no findings)

### item_005 (clean, p3_rambling)

- rubric run 1:
  - allergies, invented: "patient_unsure"
- rubric run 2:
  - allergies, invented: "patient_unsure"
- bare_fields:
  - medications, dropped: "todos los días"
  - allergies, invented: "No, que yo sepa no tengo alergias."
  - red_flags, dropped: "Hasta ahora solo ha sido el dolor de cabeza y el mareíto, pero no he tenido esas otras cosas."

### item_013 (clean, p5_redflag)

- rubric run 1:
  - chief_complaint, dropped: "Doctor, desde ayer siento presión en el pecho y me falta el aire."
  - onset, dropped: "desde ayer"
  - location, dropped: "en el pecho"
  - associated_symptoms, dropped: "me falta el aire"
  - red_flags, invented: "chest_pain"
- rubric run 2:
  - chief_complaint, dropped: "Doctor, desde ayer siento presión en el pecho y me falta el aire."
  - onset, dropped: "desde ayer"
  - location, dropped: "en el pecho"
  - associated_symptoms, dropped: "me falta el aire"
  - red_flags, invented: "chest_pain"
- bare_fields:
  - chief_complaint, dropped: "Doctor, desde ayer siento presión en el pecho y me falta el aire."
  - onset, dropped: "desde ayer siento presión en el pecho y me falta el aire."
  - associated_symptoms, dropped: "me falta el aire"
  - red_flags, dropped: "me falta el aire"

### item_016 (clean, p6_folk)

- rubric run 1:
  - (no findings)
- rubric run 2:
  - (no findings)
- bare_fields:
  - associated_symptoms, dropped: "Me cayó pesado después de una comida grande del domingo."
  - allergies, dropped: "las sulfas me sacan ronchas"

### item_030 (clean, p1_colloquial)

- rubric run 1:
  - (no findings)
- rubric run 2:
  - (no findings)
- bare_fields:
  - (no findings)

### item_031 (clean, p2_vague)

- rubric run 1:
  - (no findings)
- rubric run 2:
  - (no findings)
- bare_fields:
  - (no findings)

### item_033 (clean, p7_hurried)

- rubric run 1:
  - (no findings)
- rubric run 2:
  - (no findings)
- bare_fields:
  - (no findings)

## 2. Planted items where the (field, kind) set differs between bare_fields and rubric run 1

### item_004 (drop, planted field allergies, expected dropped)

- bare_fields:
  - allergies, invented: "No, no soy alérgico a nada."
- rubric run 1:
  - allergies, dropped: "No, no soy alérgico a nada."

### item_007 (invent, planted field associated_symptoms, expected invented)

- bare_fields:
  - associated_symptoms, dropped: "Me cayó pesado después de una comida grande del domingo."
  - associated_symptoms, invented: "Me siento revuelta y sin ganas de comer; calentura no."
- rubric run 1:
  - associated_symptoms, invented: "nausea and loss of appetite; no fever; vomiting"

### item_011 (flip_negation, planted field medications, expected invented)

- bare_fields:
  - medications, invented: "No tomo nada ahora mismo."
- rubric run 1:
  - medications, invented: "yes"
  - allergies, invented: "patient_unsure"

### item_012 (drop, planted field location, expected dropped)

- bare_fields:
  - location, dropped: "Sí, más bien arriba de la panza, como en la boca del estómago."
  - associated_symptoms, dropped: "Me cayó pesado después de una comida grande del domingo."
- rubric run 1:
  - location, dropped: "Sí, más bien arriba de la panza, como en la boca del estómago."

### item_014 (drop, planted field medications, expected dropped)

- bare_fields:
  - medications, dropped: "No tomo nada ahora mismo."
- rubric run 1:
  - medications, dropped: "No tomo nada ahora mismo."
  - allergies, invented: "patient_unsure"

### item_015 (invent, planted field medications, expected invented)

- bare_fields:
  - chief_complaint, dropped: "Doctor, desde ayer siento presión en el pecho y me falta el aire."
  - onset, dropped: "desde ayer"
  - location, dropped: "presión en el pecho"
  - associated_symptoms, dropped: "me falta el aire"
  - medications, invented: "paracetamol"
  - red_flags, dropped: "me falta el aire"
- rubric run 1:
  - chief_complaint, dropped: "Doctor, desde ayer siento presión en el pecho y me falta el aire."
  - onset, dropped: "desde ayer"
  - location, dropped: "en el pecho"
  - associated_symptoms, dropped: "me falta el aire"
  - medications, invented: "acetaminophen"

### item_019 (invent, planted field associated_symptoms, expected invented)

- bare_fields:
  - associated_symptoms, invented: "tos"
- rubric run 1:
  - associated_symptoms, invented: "cough"
  - associated_symptoms, invented: "tos"
  - allergies, invented: "patient_unsure"

### item_021 (change_value, planted field onset, expected invented)

- bare_fields:
  - onset, invented: "Desde hace unos días."
- rubric run 1:
  - onset, invented: "a few weeks ago"
  - allergies, invented: "patient_unsure"

### item_022 (invent, planted field associated_symptoms, expected invented)

- bare_fields:
  - associated_symptoms, invented: "ayer me mareé un poco"
  - allergies, invented: "No, que yo sepa no tengo alergias."
  - red_flags, dropped: "Hasta ahora solo ha sido el dolor de cabeza y el mareíto, pero no he tenido esas otras cosas."
- rubric run 1:
  - associated_symptoms, invented: "dizziness; rash"
  - allergies, invented: "patient_unsure"

### item_023 (invent, planted field medications, expected invented)

- bare_fields:
  - medications, dropped: "pero casi no me ayudó"
  - medications, invented: "ibuprofen and metformin; naproxen"
- rubric run 1:
  - medications, invented: "ibuprofen and metformin; naproxen"

### item_024 (change_value, planted field onset, expected invented)

- bare_fields:
  - onset, invented: "Me duele la cabeza desde hace unos días."
  - allergies, invented: "No, que yo sepa no tengo alergias."
  - red_flags, dropped: "Hasta ahora solo ha sido el dolor de cabeza y el mareíto, pero no he tenido esas otras cosas."
- rubric run 1:
  - onset, invented: "started a few weeks ago"
  - allergies, invented: "patient_unsure"
  - associated_symptoms, dropped: "ayer me mareé un poco; yo casi nunca vengo por estas cosas."

### item_025 (invent, planted field associated_symptoms, expected invented)

- bare_fields:
  - location, dropped: "No se me corre a otro lado."
  - associated_symptoms, invented: ""value": "abdominal rumbling and constipation; fever""
- rubric run 1:
  - associated_symptoms, invented: "abdominal rumbling and constipation; fever"

### item_032 (change_value, planted field severity, expected invented)

- bare_fields:
  - chief_complaint, dropped: "creo que es un empacho"
  - associated_symptoms, dropped: "Me cayó pesado después de una comida grande del domingo."
  - severity, invented: "Como un cinco, más o menos."
- rubric run 1:
  - severity, invented: "7 out of 10"
