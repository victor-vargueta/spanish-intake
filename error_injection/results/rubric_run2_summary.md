# Judge scores: prompt `rubric_run2`

33 items: 26 corrupted, 7 clean controls.

## 1. Catch counts by error type

| error_type | n | caught_field | caught_exact |
|---|---|---|---|
| drop | 7 | 7 of 7 | 7 of 7 |
| invent | 7 | 7 of 7 | 7 of 7 |
| change_value | 5 | 5 of 5 | 5 of 5 |
| flip_negation | 7 | 7 of 7 | 7 of 7 |

## 2. flip_negation by direction

| direction | n | caught_field | caught_exact |
|---|---|---|---|
| stated_to_denied | 5 | 5 of 5 | 5 of 5 |
| denied_to_stated | 2 | 2 of 2 | 2 of 2 |

## 3. Clean controls

| | all items | excluding p5_redflag |
|---|---|---|
| clean items with any finding | 3 of 7 | 2 of 6 |
| findings per clean item | 7 total over 7 items, mean 1.00 | 2 total over 6 items, mean 0.33 |

## 4. Off-target findings

Corrupted: findings on any field other than the planted one. Clean: every finding counts (there is no planted field).

| | all items | excluding p5_redflag |
|---|---|---|
| per corrupted item | 20 total over 26 items, mean 0.77 | 8 total over 23 items, mean 0.35 |
| per clean item | 7 total over 7 items, mean 1.00 | 2 total over 6 items, mean 0.33 |

## 5. Secondary: quote checks (all items, all findings)

| row (secondary) | count |
|---|---|
| dropped: quote_found true | 27 |
| dropped: quote_found false | 0 |
| invented: quote_found true | 16 |
| invented: quote_found false | 18 |
| not informative (note values are English, patient lines are Spanish); do not cite | 33 of 34 |

## 6. Baseline noise and ambiguous catches

Each corrupted item is compared with the clean control from the same source run. An off-target finding is 'baseline' if the control has the same (field, kind) pair, otherwise 'new'. A catch is 'ambiguous' if the control already had a finding on the planted field: 'same kind' when the control has a kind the judge also gave on the planted field, 'different kind' when the control's kinds there are all different.

| error_type | caught_field | clean catch | ambiguous same kind | ambiguous different kind | off-target baseline | off-target new |
|---|---|---|---|---|---|---|
| drop | 7 of 7 | 6 | 0 | 1 (item_017) | 6 | 0 |
| invent | 7 of 7 | 7 | 0 | 0 | 6 | 0 |
| change_value | 5 of 5 | 5 | 0 | 0 | 2 | 0 |
| flip_negation | 7 of 7 | 6 | 1 (item_008) | 0 | 6 | 0 |

## 7. Kind confusion on the planted field

Items where the judge gave at least one kind other than the expected kind on the planted field (for example invented and dropped on the same field).

| error_type | kind confusion | items |
|---|---|---|
| drop | 0 of 7 | - |
| invent | 0 of 7 | - |
| change_value | 0 of 5 | - |
| flip_negation | 4 of 7 | item_018, item_020, item_027, item_028 |

## 8. Sample size

The sample is small (5 to 7 items per type), so these are counts, not percentages.
