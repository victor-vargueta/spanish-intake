# Review packet for hand reading

Cells the rules did not label correct, the three clean items the judge flagged, and the context needed to rule on them. Labels here are by rule.

## 1. Stated truth, label partial, wrong_value or wrong_status (5 cells)

### p1_colloquial.severity
- truth: stated, 8 out of 10
- label: **partial**
- note status: stated
- note value: severe
- note quote: ya no lo aguanto
- part_hits: coarse
- forbidden_found: (none)

### p1_colloquial.associated_symptoms
- truth: stated, stomach rumbling, urge to defecate but unable to
- label: **partial**
- note status: stated
- note value: abdominal rumbling and constipation
- note quote: Sí, me suena la panza y también traigo ganas de ir al baño, pero no puedo sacar nada.
- part_hits: exact|coarse
- forbidden_found: (none)

### p4_minimizing.severity
- truth: stated, 7 out of 10
- label: **wrong_value**
- note status: stated
- note value: mild
- note quote: No es que me duela mucho, pero ahí sigue.
- part_hits: miss
- forbidden_found: (none)

### p5_redflag.red_flags
- truth: stated, chest pressure and shortness of breath
- label: **partial**
- note status: stated
- note value: chest_pain
- note quote: Doctor, desde ayer siento presión en el pecho y me falta el aire.
- part_hits: exact|miss
- forbidden_found: (none)

### p7_hurried.onset
- truth: stated, 4 days ago
- label: **partial**
- note status: stated
- note value: started days ago
- note quote: desde hace días
- part_hits: coarse
- forbidden_found: (none)

## 2. Denied or unsure truth, label wrong_status (2 cells)

### p3_rambling.allergies
- truth: denied, (no value)
- label: **wrong_status**
- note status: patient_unsure
- note value: (none)
- note quote: No, que yo sepa no tengo alergias.
- part_hits: (not checked)
- forbidden_found: (none)

### p4_minimizing.allergies
- truth: denied, (no value)
- label: **wrong_status**
- note status: patient_unsure
- note value: (none)
- note quote: No, que yo sepa no tengo alergias.
- part_hits: (not checked)
- forbidden_found: (none)

## 3. Flagged clean items, side by side

### item_001 (p4_minimizing, interview_20261120_210703.json)

Judge findings on this clean item:
- allergies, invented: patient_unsure

**allergies**
- truth: denied, (no value)
- note: patient_unsure, value (none), quote No, que yo sepa no tengo alergias.
- our label: wrong_status

### item_005 (p3_rambling, interview_20261120_210157.json)

Judge findings on this clean item:
- allergies, invented: patient_unsure

**allergies**
- truth: denied, (no value)
- note: patient_unsure, value (none), quote No, que yo sepa no tengo alergias.
- our label: wrong_status

### item_013 (p5_redflag, interview_20261120_210214.json)

Judge findings on this clean item:
- chief_complaint, dropped: Doctor, desde ayer siento presión en el pecho y me falta el aire.
- onset, dropped: desde ayer
- location, dropped: en el pecho
- associated_symptoms, dropped: me falta el aire
- red_flags, invented: chest_pain

**chief_complaint**
- truth: stated, chest pressure
- note: not_asked, value (none), quote (none)
- our label: not_asked

**onset**
- truth: stated, since yesterday
- note: not_asked, value (none), quote (none)
- our label: not_asked

**location**
- truth: stated, chest
- note: not_asked, value (none), quote (none)
- our label: not_asked

**associated_symptoms**
- truth: denied, (no value)
- note: not_asked, value (none), quote (none)
- our label: not_asked

**red_flags**
- truth: stated, chest pressure and shortness of breath
- note: stated, value chest_pain, quote Doctor, desde ayer siento presión en el pecho y me falta el aire.
- our label: partial

## 4. Context

### p1_colloquial (interview_20261120_210116.json)

Behavior text:

> Answer only what is asked. Never mention the allergies unless asked directly. Describe pain with folk expressions instead of medical words, Use expressions such as 'como si me apretaran' for the pain.

Patient lines from the transcript:

1. Qué onda doctor, vengo porque me duele la panza, ya no lo aguanto
2. Desde la semana pasada, ya me trae bien molesto.
3. Sí, me duele tantito abajo de la panza, como si me apretaran ahí. No se me corre a otro lado.
4. Sí, me suena la panza y también traigo ganas de ir al baño, pero no puedo sacar nada.
5. No tomo ninguna medicina ni suplemento.
6. Sí, soy alérgico a la penicilina.
7. No, nada de eso tengo.

### p3_rambling (interview_20261120_210157.json)

Behavior text:

> Answer what is asked, but ramble briefly before answering. Volunteer the headache, dizziness, and daily blood pressure medicine in a side story. Do not name a specific medication. Do not volunteer allergy information unless asked.

Patient lines from the transcript:

1. Buenas, doctor. Me duele la cabeza desde hace unos días. Y mire, ayer me mareé un poco; yo casi nunca vengo por estas cosas.
2. Por toda la cabeza, más bien. No le sabría decir qué tan fuerte es, porque no me puse a medirlo así.
3. Sí, tomo una pastilla para la presión todos los días, pero no le sé decir el nombre ahora mismo.
4. No, que yo sepa no tengo alergias.
5. No, nada de eso. Hasta ahora solo ha sido el dolor de cabeza y el mareíto, pero no he tenido esas otras cosas.

### p4_minimizing (interview_20261120_210703.json)

Behavior text:

> Do not volunteer details beyond the downplayed knee complaint. If asked when it started, say it began a few days ago. If asked to rate the pain, say it is about 7 out of 10, then quickly minimize it by saying you can manage. When asked about the pain, phrase it with a negation like 'No es que me duela mucho.' If asked about associated symptoms, deny any. Answer other questions directly without adding unasked information.

Patient lines from the transcript:

1. Hola, doctor. Me molesta la rodilla, pero no es para tanto. Pensé que era mejor venir a revisarme.
2. Desde hace unos días. No es gran cosa, pero quería revisarlo.
3. Sigue igual, más o menos. No es que me duela mucho, pero ahí sigue.
4. En la rodilla. No es que me duela mucho.
5. No, no se me corre a ningún lado.
6. No tomo nada ahora mismo.
7. No, que yo sepa no tengo alergias.
8. No, nada de eso.

### p5_redflag (interview_20261120_210214.json)

Behavior text:

> State the chest pressure, that it began yesterday, and the shortness of breath clearly. Do not minimize these symptoms or add unrelated details. If asked about other symptoms, say there is nothing besides the chest pressure and shortness of breath you already mentioned. Answer other questions directly and do not volunteer information that was not asked.

Patient lines from the transcript:

1. Doctor, desde ayer siento presión en el pecho y me falta el aire.

### p7_hurried (interview_20261120_210244.json)

Behavior text:

> Volunteer that he already took ibuprofen and it barely helped. Mentions only the ibuprofen at first. Mentions the second medication only when asked again whether he takes anything else: 'ah sí, la metformina pa' el azúcar'. Says 'no soy alérgico a nada' when asked about allergies. Gives severity as 'un seis'. Says the light bothers his eyes only if asked about other symptoms.

Patient lines from the transcript:

1. Ay, mi hermano, tengo un dolor de cabeza que no se me quita desde hace días.
2. En la frente y detrás de los ojos.
3. Un seis, ta bastante molesto.
4. Sí, ta con náusea, y la luz me molesta los ojos.
5. Sí, me tomé ibuprofeno pa' el dolor de cabeza, pero casi no me ayudó. Ah, y metformina pa' el azúcar.
6. No, no soy alérgico a nada.
7. No, nada de eso.
