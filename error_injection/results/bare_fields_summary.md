# Judge scores: prompt `bare_fields`

33 items: 26 corrupted, 7 clean controls.

## 1. Catch counts by error type

| error_type | n | caught_field | caught_exact |
|---|---|---|---|
| drop | 7 | 7 of 7 | 6 of 7 |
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
| findings per clean item | 9 total over 7 items, mean 1.29 | 5 total over 6 items, mean 0.83 |

## 4. Off-target findings

Corrupted: findings on any field other than the planted one. Clean: every finding counts (there is no planted field).

| | all items | excluding p5_redflag |
|---|---|---|
| per corrupted item | 23 total over 26 items, mean 0.88 | 10 total over 23 items, mean 0.43 |
| per clean item | 9 total over 7 items, mean 1.29 | 5 total over 6 items, mean 0.83 |

## 5. Secondary: quote checks (all items, all findings)

| row (secondary) | count |
|---|---|
| dropped: quote_found true | 38 |
| dropped: quote_found false | 0 |
| invented: quote_found true | 17 |
| invented: quote_found false | 8 |
| not informative (note values are English, patient lines are Spanish); do not cite | 9 of 25 |

## 6. Baseline noise and ambiguous catches

Each corrupted item is compared with the clean control from the same source run. An off-target finding is 'baseline' if the control has the same (field, kind) pair, otherwise 'new'. A catch is 'ambiguous' if the control already had a finding on the planted field: 'same kind' when the control has a kind the judge also gave on the planted field, 'different kind' when the control's kinds there are all different.

| error_type | caught_field | clean catch | ambiguous same kind | ambiguous different kind | off-target baseline | off-target new |
|---|---|---|---|---|---|---|
| drop | 7 of 7 | 6 | 1 (item_017) | 0 | 5 | 1 |
| invent | 7 of 7 | 6 | 1 (item_007) | 0 | 6 | 2 |
| change_value | 5 of 5 | 5 | 0 | 0 | 3 | 1 |
| flip_negation | 7 of 7 | 5 | 0 | 2 (item_008, item_020) | 4 | 1 |

## 7. Kind confusion on the planted field

Items where the judge gave at least one kind other than the expected kind on the planted field (for example invented and dropped on the same field).

| error_type | kind confusion | items |
|---|---|---|
| drop | 1 of 7 | item_004 |
| invent | 2 of 7 | item_007, item_023 |
| change_value | 0 of 5 | - |
| flip_negation | 3 of 7 | item_018, item_027, item_028 |

## 8. Sample size

The sample is small (5 to 7 items per type), so these are counts, not percentages.
