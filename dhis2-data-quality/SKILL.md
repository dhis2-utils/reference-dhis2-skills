---
name: dhis2-data-quality
description: "Use for any DHIS2 data quality task. Reviewing or reporting on data quality in an instance: reporting completeness and timeliness, facilities not reporting, outliers and mistyped values, validation rule violations, consistency, denominators. Configuring checks: validation rules, min-max values, the configured DQ metrics (Data Quality Configuration Tool, outlier threshold predictors), tracker program rules that reject bad dates or numbers. Planning DQ work: dashboards, SOPs, scheduling, minimum standards, replacing the WHO Data Quality Tool, DQ metrics that stopped after an upgrade. Follows the DHIS2 data quality toolkit and WHO DQA, checked on 2.41-2.43. Trigger even without the words 'data quality': 'how complete is reporting', 'which facilities haven't reported', 'find typos', 'generate min-max values', 'stop future dates in tracker', 'are these numbers plausible', 'prepare the annual data review'. Not for fixing broken metadata (dhis2-integrity) or writing one indicator (dhis2-indicators)."
---

# DHIS2 data quality

This skill follows the DHIS2 data quality toolkit (the "Data quality" chapters of the DHIS2
implementation guide) and the WHO Data Quality Assurance (DQA) framework. It does three kinds
of work, and each has its own rules about touching an instance:

| Mode | What you do | Writes to the instance? |
|---|---|---|
| **Advise** | Explain the method, recommend configuration, review a plan or a design | No |
| **Assess** | Measure the quality of data already in DHIS2 and report it | No. Read-only, always |
| **Configure** | Create DQ metadata: metrics, validation rules, min-max values, program rules, dashboards, scheduled jobs | Only on an instance you know is disposable, or after the user confirms each write |

A request can need all three ("review our malaria data and set up monitoring"). Do the
assessment first, then propose configuration, then configure after the user agrees.

## The framework in one screen

DHIS2 data quality work has four roles: **prevent** errors at entry (form design, validation
rules, min-max values, program rules), **identify** problems in reported data (completeness,
consistency, outliers), **monitor** quality over time (dashboards with configured metrics,
stored counts of outliers and violations), and **fix** problems in a controlled way (SOPs,
supervision, follow-up).

The WHO DQA framework measures four dimensions. Map every finding to one of them:

1. **Completeness and timeliness**: reporting rates of data sets, timeliness, data element
   completeness, facilities consistently reporting.
2. **Internal consistency**: outliers over time, consistency between related variables
   (scatter plots, validation rules, dropout rates), consistency over time (year-over-year).
3. **External consistency**: comparison with surveys and other sources.
4. **Consistency of denominators**: population estimates against each other and external
   sources.

The review frequencies differ: *routine* (monthly, by facility and district staff), *discrete*
(annual, before a planning cycle) and *periodic* (one programme, before its review). Routine
review is where implementations struggle most, and where the toolkit focuses.

## Before anything: establish the context

Get these facts first. Several answers change with them.

- **DHIS2 version** (`GET /api/system/info` → `version`). The Data Quality Configuration Tool,
  outlier tables and the min-max bulk endpoints need 2.41+. Two 2.43 predictor
  regressions, both silent: predictors set to `SELECTED` produce nothing (DHIS2-21966, fixed in
  2.43.3), and a group run or predictor job with several predictors stops after the first one
  that writes values (`no Session` in the job progress, job still `COMPLETED`; DHIS2-22657,
  2.43.0 to at least 2.43.3, not v41 or v42). On 2.43, run one predictor per job, in a queue.
- **Is the instance disposable?** Treat it as production unless you created it or the user
  says so. On production, assessment is fine (read-only) and configuration is a proposal plus
  an import file, not a write.
- **Data recency.** Find the newest period with data before you pick periods. A copy or demo
  database often stops months or years ago, so relative periods (`LAST_12_MONTHS`) return
  nothing. Use fixed periods that match the data, and say which ones you used.
- **Analytics state** (`lastAnalyticsTableSuccess` in system info). Reporting rates and every
  indicator come from analytics tables. If analytics has never run or is stale, those numbers
  are missing or old. A restored copy can report a date while its tables are missing, so confirm
  with one small analytics query. The outlier detection and validation analysis APIs read raw
  data values (except rules that use program indicators).
- **Period type of the data set** (monthly, quarterly, weekly). The configured DQ metrics and
  their windows depend on it. They support monthly and quarterly data sets.
- **Attribute combination of the data set** (partners, nationality, ...). It changes what
  expected reports count and how the configured metrics behave; see `references/metrics.md`.
- **Who will use the result** (national analysts, district officers, facility staff). This
  decides between proportions (analytical) and lists of values to follow up (operational).

## Choose the function for the question

| Question | DHIS2 function | Reference |
|---|---|---|
| Are forms being submitted, and on time? | Reporting rates (`<ds>.REPORTING_RATE`, `REPORTING_RATE_ON_TIME`, `ACTUAL_REPORTS`, `EXPECTED_REPORTS`) | `references/assessment.md` |
| Is a key variable filled in, consistently? | Data element completeness and facilities consistently reporting (configured metrics), or ad-hoc COUNT pivot | `references/metrics.md`, `references/assessment.md` |
| Which values are suspicious? | Outlier detection API / Data Quality app (ad hoc), outlier table (dashboards), configured outlier metrics (core variables) | `references/assessment.md`, `references/metrics.md` |
| Do related values agree? | Validation rule analysis, scatter plots, dropout rates | `references/prevention.md`, `references/assessment.md` |
| Stop errors at data entry | Validation rules, min-max values, form design | `references/prevention.md` |
| Stop errors in tracker / event data | Program rules (errors and warnings), checked with the server-side rule engine | `references/tracker.md` |
| Are population denominators plausible? | Comparisons with external estimates and implied rates | `references/denominators.md` |
| Make DQ part of routine work | Dashboards per user group, notifications, minimum standards, SOPs, scheduling | `references/implementation.md` |

Read the reference before you act on its topic. Each one holds expressions, payloads and
version notes that were checked on live instances.

## Assess (read-only)

Follow `references/assessment.md`. In brief:

1. Establish the context above. Record version, periods, data set, org unit scope.
2. **Completeness and timeliness first.** Every other number means little if half the
   facilities did not report. Read the data set's `timelyDays` before you interpret timeliness:
   DHIS2 counts a report as on time when it is completed within `timelyDays` + 1 days after the
   period ends, so `timelyDays: 0` makes almost every report late. Check that completion dates
   are real: copied or imported data often has dates set by the import, and then timeliness
   cannot be assessed at all.
3. **Outliers**: use the modified z-score (robust to the outliers themselves), threshold 3 or
   higher, ordered by absolute deviation to put the values with the biggest effect on totals
   first.
4. **Consistency**: validation rule violations (from the rule groups), plus related-variable
   checks the rules do not cover.
5. **Report** by dimension, with the numbers, the periods, the org units and the method. Name
   specific facilities and values to follow up. Separate "likely data entry error" from
   "unusual but possibly real" and say why.

Hard rules for assessment:

- **Never write during an assessment.** Validation analysis takes `persist` and `notification`
  flags: keep both `false`. `notification: true` sends real messages (DHIS2, email, SMS) to
  real users. `persist: true` writes validation results. Marking values for follow-up is also a
  write.
- **A failed call is not a zero.** Report checks that failed or timed out as not assessed.
- **Respect the result cap.** The outlier detection API and the validation rule analysis API
  return at most `keyDataQualityMaxLimit` results (system setting, default **500**). Asking for
  more fails (E2206 / E1003). A national query that returns exactly 500 is **truncated**, not
  complete: split by org unit (district or lower) and period until each call returns fewer
  than the cap, and say in the report that you did. `scripts/dq_snapshot.py` does this.
- **Data set completeness depends on configuration and behaviour.** It is only as good as the
  data set assignment (expected reports) and whether users press *Complete*. Check both before
  you blame facilities, and complement it with data element completeness.

`scripts/dq_snapshot.py` runs the standard read-only snapshot for one or more data sets and a
fixed date range: context and settings, data recency, reporting rates by unit, a completion-date
check, optional data element completeness, outliers and validation violations split under the
cap and counted per unit (violations limited to rules that use the data set's elements unless
`--all-rules` or `--vrg`). It writes `snapshot.json` (structure in the script's docstring) and
`snapshot.md`. Run `python3 scripts/dq_snapshot.py --help`. On a large
database, start at a lower `--level` and a shorter range; `--max-calls` stops runaway splitting
and reports what stayed truncated. Use its output, then add the judgement: which values are
errors, which rules misfire, what to do.

## Configure

### The configured DQ metrics (core variables)

Three metrics need metadata per assessed data element: data element completeness, facilities
consistently reporting, and the outlier metrics (outliers (%), outlier values, excluding
outliers (%)). They are built from an outlier threshold and per-facility flags that
predictors store; the indicators count or sum the flags, so every metric adds up correctly
in quarters and years. Per variable: a threshold predictor, flag predictors for outliers and
for "reported in all" and "reported in any" of the last N periods, a "reported" flag for some
completeness options, one output data element each, and 5 indicators.
`references/metrics.md` has the meaning of each metric, the generators, settings and
expressions; use them exactly.

Configure them with the **Data Quality Configuration Tool** (`dhis2-utils/tool-dq-helper`, a
DHIS2 app), which generates, previews, imports, tracks and removes the full set, or by hand
when the app cannot be installed. Monthly and quarterly data sets only, not weekly (weekly
data is mostly surveillance, where a spike is an outbreak signal). The details that are easy
to get wrong:

- The outlier generator must check **`isNotNull(#{THR})`**. In a predictor a missing threshold
  reads as 0, so without the check every value in a facility's first months is stored as an
  outlier.
- Every predictor uses **`organisationUnitDescendants: DESCENDANTS`** at the data collection
  level. `SELECTED` writes nothing on 2.43.0-2.43.2.1 (DHIS2-21966, fixed in 2.43.3).
- Threshold: modified z-score with `SKIP_IF_ANY_VALUE_MISSING`, 12 months (8 quarters),
  wrapped in `if(count(#{X}) >= 6, ..., 0)` (4 for quarterly) so that no threshold comes from a
  few months. The threshold data element is an integer type, so thresholds are whole numbers,
  also for decimal data: a threshold below 0.5 is stored as nothing, so no value is assessed
  for that facility and period. Stored outlier values keep 4 significant digits.
- Output data elements set `zeroIsSignificant: false` and stay out of data sets. Numerators
  that must show 0 % (completeness included) are wrapped in `firstNonNull(..., 0)`. *Outlier values* needs an
  indicator type with **factor 1**.
- Completeness of a disaggregated total needs the stored "reported" flag (or one COC as a
  proxy): COUNT on a disaggregated element counts each COC.
- **Jobs in order**, in one job queue: thresholds (relative start -365 days), then flags (-122
  days; -183 if any configured data set is quarterly, as all flags share one group), then
  analytics. On 16 December, -122 covers September to November; on 1 December, August to
  November. On 2.43, one job per predictor (thresholds first), because multi-predictor jobs
  stop after the first predictor that writes values (DHIS2-22657). Each Predictor job needs
  its own schedule on every version (`E7000` otherwise). A failed job stops the queue.
  Scheduled jobs write for all org units.
- **Backfill**: a new or converted configuration has no flags for past periods, so past
  quarters and years are blank or partial, and "any disaggregation" completeness shows 0 %.
  Run the threshold predictors, then the flag predictors, one year at a time, off-hours, then
  analytics. Predictors you run yourself write only within your data capture org units: use a
  user assigned at the top of the hierarchy. Check the number of predictions each run reports
  and the job progress for `ERROR`.
- Not supported: data elements with aggregation levels, weekly analysis periods (all blank),
  and a breakdown by the source element's categories (the flags are stored in the default
  COC; with completeness or reporting rates in the query, 2.43.3 refuses it with `E7154`).
- In a quarter or year the metrics are pooled shares of facility-months, not averages of
  monthly percentages. Stored flags outside the job windows go stale when data are edited
  late.
- **Zeros**: the metrics need no zero settings. A 0 that the source element does not store
  counts as not reported. Stored zeros count as reported in the flags; `COUNT` counts them only
  when the element stores zeros and *Include zero data values in analytics tables* is on. A
  country can choose to store and include zeros; see the reference.
- **Attribute combinations**: metrics are per attribute option, and per-option views work.
  A new attribute category can need two analytics runs before per-option queries return
  values.
  **A data element in two data sets** can push completeness over 100 %.
- Values verified on 2.41.11, 2.42.7.1 and 2.43.2.1, including per-option values, financial
  years and the period as a filter; Doris on 2.42.7.1 and 2.43.2.1 (`references/metrics.md`
  section 13).
- Choose core variables deliberately (WHO DQA core indicators plus national priorities). Each
  variable adds 13-15 objects and a share of the nightly jobs.

**Older configurations** (`references/metrics.md` section 12). Recognise them by their
features:

- **Predictor chains** (up to 8 predictors and 8 intermediate data elements per variable),
  often with `SELECTED` predictors and outlier generators without `isNotNull(#{THR})`. On
  2.43.0-2.43.2.1 the `SELECTED` predictors stop: consistency and outlier values disappear for
  new periods while thresholds continue. Find them with
  `GET /api/predictors?filter=organisationUnitDescendants:eq:SELECTED&fields=id,name,predictorGroups[name]&paging=false`.
  Fix by adopting them by hand, which keeps the stored history: set `DESCENDANTS`, add
  the threshold check, point the indicators at them with the current expressions, re-run
  the missed periods, then retire the other intermediates.
- **Query-time indicators** (one threshold predictor; indicators with `subExpression()` and
  `periodOffset()`, often with a `[days]` guard): wrong or blank in quarters and years. Fix by
  converting them to stored flags (the tool's **Update configuration** action, or by hand),
  then backfill.

### Validation rules and min-max values

See `references/prevention.md`. The two judgement calls users most often get wrong:

- **Do not generate min-max values with the built-in generator** (Data Administration). It uses
  mean ± SD over all data, so it produces ranges that are too narrow for small facilities and
  seasonal data, and it trains staff to "fix" correct values. Use the Data Quality Workbench
  (`dhis2-utils/tool-dq-workbench`) or compute ranges yourself and load them with
  `POST /api/minMaxDataElements/upsert` (2.41+). Review the ranges on a test instance first.
- **Do not create validation rules for relationships that only hold on average**, such as
  ANC 1 ≥ ANC 4 per facility-month. Visits spread over months and facilities, so the rule fires
  on correct data and staff edit correct values to clear it. Use a scatter plot or a dropout
  indicator for those relationships instead.

### Tracker and event data

Program rules are the data-entry check for tracker and event programs. Read
`references/tracker.md` before you write one: the condition must describe the **violation**,
`d2:addMonths`/`d2:addYears` do not exist (DHIS2 saves the rule anyway and it never fires),
an empty number evaluates as 0, and several rule types show nothing on Android. Test every rule
with values on both sides of its boundary (yesterday / today / tomorrow for dates) through a
tracker import, which runs the server-side rule engine. The Tracker Validation Tool
(`dhis2-utils/tool-tracker-validation-generator`, experimental) generates these rules.

## Advise on implementation

For planning, dashboards, SOPs, minimum standards and scheduling, use
`references/implementation.md`. Recommend DHIS2 configuration before custom tools, and name
who will maintain each piece. Before you recommend a tool, check its maturity and who maintains
it. The WHO Data Quality Tool app is no longer maintained: move users to core functions and the
Data Quality Annual Report app.

## Deliverables

- An **assessment** ends with a report: scope (version, data set, periods, org units),
  findings per DQA dimension with numbers, a short list of values and facilities to follow up,
  method notes (algorithm, threshold, truncation handling), and what you could not assess.
- A **configuration** ends with an importable metadata file (real UIDs, no placeholders) or
  the record of what you created, the scheduling it needs, and how you verified it (values
  checked in analytics after the predictor and analytics jobs ran).
- Write files into the output folder the user or environment uses.

## Composition with other skills

- **`dhis2-integrity`**: broken or duplicate metadata (integrity checks failing, orphaned
  objects). Metadata problems cause data quality problems, but fixing them is that skill's job.
- **`dhis2-indicators`**: authoring or debugging one indicator or program indicator expression.
- **`dhis2-indicator-review`**: auditing a whole set of indicators with a programme team.
- **`dhis2-metadata`**: exporting, transforming and importing metadata in bulk.
- **`dhis2-test-instances`**: getting a disposable instance to configure and verify on.
- **`dhis2-api`**: endpoint details beyond the recipes here.
- **`dhis2-tracker-design`**: when a tracker data quality problem is really a design problem.
