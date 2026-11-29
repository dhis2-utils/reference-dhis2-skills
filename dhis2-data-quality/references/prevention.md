# Preventing errors at data entry (aggregate)

Form design, validation rules and min-max values. For tracker and event programs, see
`tracker.md`.

Contents: 1. Form design · 2. Validation rules · 3. Validation rule notifications ·
4. Min-max values

## 1. Form design

Data passes through registers, tally sheets and paper forms before anyone enters it. Many
errors start there. In DHIS2:
- Match the entry form to the paper form (same order, same disaggregation) so staff transcribe
  rather than translate. Section forms are easier to maintain than custom HTML forms.
- Use the right value types (positive integer for counts, zero or positive where 0 is allowed)
  so impossible values are rejected outright.
- Only store zeros (`zeroIsSignificant`) where a zero carries meaning, and tell users where
  it is expected.
- Keep forms as short as the programme allows. Long forms get partial entry.

## 2. Validation rules

A validation rule compares a left side and a right side with an operator, per org unit, period
and attribute option combo, at the period type and levels it defines.

### Fields that matter

| Field | Guidance |
|---|---|
| Left / right expression | Data elements, COCs, constants, `greatest()`, arithmetic. For a disaggregated element, listing each COC (rather than the total) makes the analysis show which one is wrong. |
| Missing value strategy (per side) | `NEVER_SKIP` (default; blank = 0), `SKIP_IF_ANY_VALUE_MISSING`, `SKIP_IF_ALL_VALUES_MISSING`. Use `NEVER_SKIP` with the compulsory pair and exclusive pair operators. |
| Operator | `equal_to`, `not_equal_to`, `greater_than`, `greater_than_or_equal_to`, `less_than`, `less_than_or_equal_to`, `compulsory_pair` (both sides or neither), `exclusive_pair` (never both). |
| Instruction | What the user sees in data entry and analysis. Always write one, telling the user what to check. |
| Period type | Not more frequent than the data. |
| Importance | High / Medium / Low: shown to users, changes nothing else. |
| Org unit levels | Empty = all levels (the usual choice). |
| Skip form validation | Leave off, so data entry users see the rule. |

Group rules in **validation rule groups** by programme or data set; analysis and notifications
work by group. Validation rules do not run offline in the web data entry app; they do run
offline in the Android app.

Example: RDT positive ≤ RDT tested, where tested = positive + negative:
`#{RDTpos}` `less_than_or_equal_to` `#{RDTpos} + #{RDTneg}`, left side
`SKIP_IF_ALL_VALUES_MISSING`.

Validate expressions with `GET /api/expressions/description?expression=<urlencoded>` (HTTP 200
even when invalid; read `status`).

### What not to make a validation rule

A rule that fires on correct data teaches staff to change correct values until the warning
goes away. That is worse than no rule. Do not create rules for relationships that only hold
on average or over a longer time:

- **ANC 1 ≥ ANC 4 per facility-month.** Visits are spread over months and facilities: 100 ANC
  1 and 74 ANC 4 in a year can include a month with 8 ANC 1 and 9 ANC 4. Use a scatter plot,
  a yearly comparison or a dropout indicator instead.
- Likewise Penta 1 ≥ Penta 3 per month, deliveries ≥ live births at facilities that refer,
  and so on.

If such a rule is kept anyway, make it Low importance and say in the instruction that it can
be correct data.

Good candidates: part ≤ whole (positive ≤ tested, deaths ≤ admissions, < 5 cases ≤ all
cases), stock balance arithmetic, compulsory pairs (a value for treated requires a value for
diagnosed). The WHO health data toolkits (metadata packages) include rule sets per programme.

### Upper-limit rule for a whole form

`greatest()` checks many elements in one rule. Example (yearly school census): left side
`greatest(#{de1},#{de2},...,#{de41})` with `SKIP_IF_ALL_VALUES_MISSING`, operator
`less_than_or_equal_to`, right side `3000` with `NEVER_SKIP`. An element without a COC means its
total. Advantages over min-max: one rule, no history needed, works for yearly data. Limits: one
limit for all org units (set it above the largest one), and the user is not told which table
is wrong, so the instruction must say how to find it.

## 3. Validation rule notifications

Notifications send a message (DHIS2 message, plus email/SMS when configured and enabled by each
user) when a rule is violated. Use them for severe, rare violations (outbreak thresholds,
critical events), not for routine rules: a flood of notifications gets ignored. The
*monitoring* job evaluates rules and sends notifications; schedule it after the analytics job if
it depends on predictor output. Email needs SMTP in System Settings; SMS needs a gateway.

## 4. Min-max values

Min-max values are per data element, COC and org unit. Data entry highlights a value outside the
range and asks the user to confirm; the value can still be saved. They work for any numeric
element with enough history, even without a logical relationship for a validation rule. For
data sets with an attribute combo, they apply to all attribute option combos.

### Do not use the built-in generator

Data Administration → Min-Max Value Generation computes mean ± k·SD (system setting *Data
analysis std dev factor*, default 2) over **all** existing values, for every combination with
any data. It fails on real health data:

- Small facilities: values of 2 and 3 give a range of 1.5–3.5, so 1 or 4 is flagged.
- Seasonal and trending data (malaria, anything linked to births) is not normally distributed.
- New facilities get ranges from one or two months.
- The mean is pulled by existing outliers.

The result is too many false flags, and staff learn to change values to fit.

### Recommended: Data Quality Workbench or custom generation

The **Data Quality Workbench** (`dhis2-utils/tool-dq-workbench`) generates ranges from its web
interface (min-max stages), with parameters per facility size group (by median), a minimum
completeness of history before a range is generated (or fixed fallback values for sparse
combinations), and methods suited to health data: previous maximum, z-score, MAD, IQR,
Box-Cox, constant. Min-max stages are not part of the scheduled `dq-monitor` run: re-run them
when ranges need updating (for example yearly). The web interface has **no login**: run it on
your own computer or a trusted network and stop it afterwards.

Custom generation: compute ranges outside DHIS2 and load them in bulk (2.41+):

```
POST /api/minMaxDataElements/upsert
{"dataSet": "<ds>", "values": [
  {"dataElement": "<de>", "orgUnit": "<ou>", "categoryOptionCombo": "<coc>",
   "minValue": 0, "maxValue": 250}
]}
```

The body is an object (a bare array is rejected with a JSON parse error, checked on 2.43.2.1).
`minValue` and `maxValue` are integers; `optionCombo` is accepted as an alias of
`categoryOptionCombo` (dhis2-core 2.43 `MinMaxValue`). CSV is accepted with
`Content-Type: text/csv`. `POST /api/minMaxDataElements/delete` takes `{"dataSet": ..., "values":
[{"dataElement", "orgUnit", "categoryOptionCombo"}]}` to remove values. Before 2.41,
min-max values can only be saved one at a time.

Read existing values: `GET /api/minMaxDataElements?filter=dataElement.id:in:[...]&fields=min,max,generated,source[id],dataElement[id],optionCombo[id]`.
`generated: true` marks values from the built-in generator.

Before loading generated ranges into production: generate on a test instance with a copy of
the data, check a sample (small facility, seasonal element, new facility), and count how many
existing values would be flagged (`/api/outlierDetection?...&algorithm=MIN_MAX`). If more
than a few percent of last year's values fall outside, the ranges are too tight.

### Reviewing min-max violations

Data Quality app → Outlier detection with algorithm Min-max, or
`GET /api/outlierDetection?ds=..&ou=..&startDate=..&endDate=..&algorithm=MIN_MAX`.
