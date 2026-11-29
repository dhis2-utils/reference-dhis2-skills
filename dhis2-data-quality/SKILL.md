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

- **DHIS2 version** (`GET /api/system/info` → `version`). The configured metrics need
  `subExpression()` with `periodOffset()`: DHIS2 2.41+ (backported to 2.40.2). Outlier tables
  and the min-max bulk endpoints need 2.41+. A legacy predictor bug affects 2.43.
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
- **Period type of the data set** (monthly, quarterly, weekly). The configured metrics and
  their windows depend on it. The configuration tool supports monthly and quarterly data sets.
- **Attribute combination of the data set** (partners, nationality, ...). It changes what
  expected reports count and how outlier thresholds add up; see `references/metrics.md`.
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
consistently reporting, and the outlier metrics. The current design (DHIS2 2.41+) uses
**5 indicators, 1 predictor and 1 data element** per variable. Only the outlier threshold is a
stored predictor value. Everything else is computed at query time with `subExpression()` and
`periodOffset()`.

**Recommend the Data Quality Configuration Tool** (`dhis2-utils/tool-dq-helper`, a DHIS2
app) for creating them. It generates, previews, imports, tracks and removes the full set with
consistent names and groups. Version 1.1.0 and later handle monthly and quarterly data sets,
not weekly (weekly data is mostly surveillance, where a spike is an outbreak signal, and low
counts make outlier methods flag many normal values). Configurations from 1.0.x get an
**Update expressions** button in the app. Configure by hand only when the app cannot be
installed, and then use the expressions in `references/metrics.md` exactly. The details that
are easy to get wrong:

- Guard every outlier expression with `isNotNull(#{DE}) && isNotNull(#{THR})`. Inside a
  subExpression, a missing value compares as 0, so without the guard a facility with no
  threshold yet shows 100% outliers.
- The *Outlier values* indicator needs an indicator type with **factor 1**, and its
  denominator needs `.aggregationType(MAX)`.
- The threshold predictor uses **`organisationUnitDescendants: DESCENDANTS`** at the data
  collection level. `SELECTED` silently produces nothing on 2.43 (DHIS2-21966, still present
  in 2.43.2.1).
- Modified z-score threshold: missing value strategy `SKIP_IF_ANY_VALUE_MISSING`,
  sequential sample count 12 (monthly).
  Wrap the generator in `if(count(#{DE}) >= 6, ..., 0)`: no threshold from fewer than 6 of the
  12 months (4 of 8 quarters). Thresholds from a few months flag many normal values.
- **Longer periods give wrong values, not blanks**, unless guarded. A subExpression is
  evaluated per facility per *query* period, so in a quarterly or yearly layout a monthly
  configuration works on quarterly totals (completeness 22 % instead of 56 % in a quarter).
  Two fixes, both verified on 2.41-2.43 with real data:
  - completeness numerator `#{DE}.aggregationType(COUNT)` (or `#{DE.COC}...` for one
    disaggregation or a proxy): correct in every period;
  - every other denominator that contains a subExpression is multiplied by the **period guard**
    `if([days] <= 31, 1, 0)` (92 for quarterly data), outside the subExpression: no value in
    longer periods instead of a wrong one. Inside a subExpression `[days]` does not work.
  The period must be on rows or columns for consistency: with the period as a filter,
  analytics rejects indicators that use `periodOffset` (HTTP 409, E7152).
- **Zeros**: analytics leaves out stored zeros unless the system setting *Include zero data
  values in analytics tables* (`keyIncludeZeroValuesInAnalytics`) is on *and* the data element
  stores zeros. The setting is off by default. Then the completeness numerator counts only
  non-zero values. For variables where zero is a
  normal report (stock-outs, notifiable diseases), say so and offer the two fixes in
  `references/metrics.md`.
- **Attribute combinations** (partners, nationality, ...): expected reports count each
  facility once per attribute option assigned to it, which COUNT completeness matches (the
  `isNotNull` form counts facilities and is too low). Outlier thresholds are stored per option
  and added up: if an option stops reporting (partner handover), its threshold continues for up
  to 12 periods and outliers in the total are missed. Viewing the outlier indicators by
  attribute option finds them (verified on 2.41-2.43).
- **A data element in two data sets**: completeness counts all its values against the expected
  reports of one data set and can exceed 100 % (866 % seen on real data). Check before you
  configure.
- Schedule a **job queue**: the threshold predictor job first, then the analytics job.
  Completeness and consistency indicators need only analytics.
- Choose core variables deliberately (WHO DQA core indicators plus national priorities). Each
  variable adds 7 objects that someone must maintain.

**Legacy configurations** (chains of up to 8 predictors and 8 intermediate data elements, from
the old guide or the old tool) keep working on 2.41–2.42. On 2.43 their `SELECTED` predictors
stop: consistency and outlier values disappear for new periods while thresholds continue
(the old tool already set the threshold predictor to `DESCENDANTS`, the others to `SELECTED`).
Find them with `GET /api/predictors?filter=organisationUnitDescendants:eq:SELECTED&fields=id,name,predictorGroups[name]&paging=false`.
Quick fix: switch those predictors to `DESCENDANTS`, re-run them for the missed months, then
run analytics. While the old chain is in use, its jobs must run in order in one job queue:
threshold predictors first, then the comparison predictors, then analytics. Durable fix:
remove the old set and re-create it with the Configuration Tool, trying it on a copy of the
database first (values change slightly, see `references/metrics.md` section 8).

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
