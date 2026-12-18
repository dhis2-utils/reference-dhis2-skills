# Configured data quality metrics

The metrics that need metadata per assessed data element: data element completeness,
facilities consistently reporting, and the outlier metrics. Configure them by hand with
exactly these objects, or with the Data Quality Configuration Tool
(`dhis2-utils/tool-dq-helper`, a DHIS2 app), which generates the same set.

Contents: 1. Metrics · 2. Design · 3. Objects · 4. Indicators · 5. Completeness options ·
6. Threshold · 7. Longer periods · 8. Attribute combinations · 9. Zeros · 10. Scheduling and
backfill · 11. Limits · 12. Older configurations · 13. Tested and not tested · 14. Verifying a
configuration

## 1. Metrics

| Metric | Meaning |
|---|---|
| Data element completeness (%) | Facility-periods that reported the item, out of expected reports of the data set |
| Facilities consistently reporting (%) | Facility-periods where the facility reported in all of the previous N periods, out of those where it reported in any of them |
| Values that are outliers (%) | Reported values above the facility's threshold, out of reported values |
| Outlier values | Sum of the values above the threshold |
| Excluding outliers (%) | Share of the reported total that is not in outlier values |

N is 12 for monthly data and 4 for quarterly data.

## 2. Design

Predictors store one value per facility and period when a condition is true: the value is an
outlier, the facility reported in all of the last N periods, in any of them, or reported the
total. Indicators then count or sum these stored values. Because every stored value is a
facility-period, each metric adds up correctly in any longer period (quarter, year).

Rules:

1. Store a value only where analytics cannot count it. Completeness of a non-disaggregated
   item, or of one disaggregation, needs nothing stored: `.aggregationType(COUNT)` counts
   facility-periods.
2. Store facility-period values, never period results.
3. Never depend on a stored zero. Flags are stored as 1 (or as the value) when true. Output
   data elements set `zeroIsSignificant: false`, so a 0 from the generator is not stored.
   Where "nothing stored" must read as 0 %, the numerator uses `firstNonNull(..., 0)`.
4. Denominators count what was reported, not stored zeros.

## 3. Objects

Notation: `X` is the assessed item: the data element total, or `DE.COC` for "one
disaggregation monitored". `DE` is the data element total. `THR` is the threshold data
element.

| Object | Generator | Sequential samples | Missing value strategy | Needed for |
|---|---|---|---|---|
| Threshold | see section 6 | 12 (monthly), 8 (quarterly) | see section 6 | all options |
| Outliers (`OUTLIERS`) | `if(isNotNull(#{THR}) && #{X} > #{THR}, #{X}, 0)` | 0 | `SKIP_IF_ALL_VALUES_MISSING` | all options |
| Reported in all of the last N periods (`CONS_ALL`) | `if(sum(if(isNotNull(#{X}),1,0)) == N,1,0)` | N | `SKIP_IF_ALL_VALUES_MISSING` | all options |
| Reported in any of the last N periods (`CONS_ANY`) | `if(isNotNull(sum(#{X})),1,0)` | N | `SKIP_IF_ALL_VALUES_MISSING` | all options |
| Reported (`REPORTED`) | `if(isNotNull(#{DE}), 1, 0)` | 0 | `SKIP_IF_ALL_VALUES_MISSING` | "any disaggregation" and "proxy" only |

Settings for every predictor:

- Period type: the data set's (`Monthly` or `Quarterly`).
- Organisation unit level: the data collection level (usually facility).
- **`organisationUnitDescendants: DESCENDANTS`**. `SELECTED` writes nothing on
  2.43.0-2.43.2.1 (DHIS2-21966; fixed in 2.43.3 by #26267, not yet on master).
- Annual sample count 0, sequential skip count 0, output category option combo default.

Output data elements: aggregate, value type `NUMBER` (the threshold uses
`INTEGER_ZERO_OR_POSITIVE`), aggregation type `SUM`, default category combination,
`zeroIsSignificant: false` set explicitly. The threshold data element is an integer type, so
thresholds are whole numbers, also for decimal data: a threshold below 0.5 is stored as
nothing, so no value is assessed for that facility and period. Decimal outputs (the outlier
values) keep 4 significant digits, so outlier metrics of decimal data are approximate.
Predictors write and soft-delete values of data elements that are in no data set (tested on
2.43.2.1; error E8003 applies to the data value APIs, not to predictors). However, recommend a
data set of their own for the outputs, one per period type (for example "DQ - flags
(monthly)"), not used for data entry. Never the source data element's data set: the flags then
appear in its data entry form. The Data Quality Configuration Tool 1.2.0 does not create this
data set; users add the outputs by hand.

**The outlier generator needs `isNotNull(#{THR})`.** In a predictor a missing threshold reads
as 0. A facility has no threshold in its first months (by design, section 6). Without the
check, every value in those months is stored as an outlier.

Per variable: 4 predictors and 4 data elements (5 and 5 for "any disaggregation" and
"proxy"), plus 5 indicators.

## 4. Indicators

Indicators are not annualised. Percentages use a Percentage type (factor 100).

| Indicator | Numerator | Denominator |
|---|---|---|
| Data element completeness (%) | see section 5 | `R{DS.EXPECTED_REPORTS}` |
| Values that are outliers (%) | `firstNonNull(#{OUTLIERS}.aggregationType(COUNT), 0)` | no disaggregation: `#{DE}.aggregationType(COUNT)`; one disaggregation: `#{DE.COC}.aggregationType(COUNT)`; any disaggregation and proxy: `#{REPORTED}` |
| Outlier values | `#{OUTLIERS}` | `1` |
| Excluding outliers (%) | `#{X} - firstNonNull(#{OUTLIERS}, 0)` | `#{X}` |
| Facilities consistently reporting (%) | `firstNonNull(#{CONS_ALL}, 0)` | `#{CONS_ANY}` |

- *Outlier values* needs an indicator type with **factor 1**. A Percentage type shows 8 as
  800.
- Composite DQ indices built from these indicators (`N{...}`) need no period guard.
- The metrics flag values **above** the threshold only (the usual entry error for count
  data). The outlier table and the Data Quality app flag both directions.
- Facilities in their first months have no threshold: their values count in the outliers (%)
  denominator and can never be outliers.
- Facilities in their first year count as not consistent (they reported in any, not all, of
  the last N periods).
- Validate each expression with `GET /api/expressions/description?expression=<urlencoded>`:
  the body says `"status": "OK"` and `"message": "Valid"`, or names the problem (HTTP 200
  either way).

Example at one facility (ANC 1, modified z-score):

| | Jan | Feb | Mar | Apr | May | Jun | Jul |
|---|---|---|---|---|---|---|---|
| ANC 1 | 165 | 196 | 214 | 204 | 219 | 4243 | 195 |
| Threshold | 253 | 265 | 253 | 244 | 242 | 246 | 251 |
| Stored outlier value | | | | | | 4243 | |
| Outliers (%) | 0 | 0 | 0 | 0 | 0 | 100 | 0 |
| Excluding outliers (%) | 100 | 100 | 100 | 100 | 100 | 0 | 100 |

For these seven months together: outliers 1 of 7 values (14 %), outlier values 4243.

## 5. Completeness options

Four options for what "reported" means. The denominator is always `R{DS.EXPECTED_REPORTS}`.
The indicator wraps the numerator in `firstNonNull(..., 0)`, for example
`firstNonNull(#{DE}.aggregationType(COUNT), 0)`.

| Option | Numerator | `X` for outliers and consistency |
|---|---|---|
| No disaggregation | `#{DE}.aggregationType(COUNT)` | `DE` |
| One disaggregation monitored | `#{DE.COC}.aggregationType(COUNT)` | `DE.COC` |
| Total, one disaggregation as proxy | `#{DE.PROXY_COC}.aggregationType(COUNT)` | `DE` (total) |
| Total, any disaggregation counts | `#{REPORTED}` | `DE` (total) |

- **COUNT counts stored values (rows)**, so it counts facility-periods in any period. Use it
  only where there is at most one value per facility and period. Plain COUNT on a
  disaggregated element counts each COC: wrong for "any disaggregation", which therefore
  needs the stored `REPORTED` flag. COUNT also counts values of an undisaggregated element in
  other COCs (left from an earlier category combination) and values stored above the
  facility level: completeness can then exceed 100 %. `REPORTED` counts each facility once.
- **Why "proxy" is its own option.** Completeness counts one disaggregation that shows the
  form was really filled in (for example a mandatory cell), while outliers and consistency
  use the total. Its outliers (%) denominator is `#{REPORTED}` (the total was reported), not
  the proxy cell's COUNT. The proxy COUNT would miss facility-periods where only other cells
  were filled.
- **A data element in two data sets**: the numerator counts every value, the denominator only
  the chosen data set's expected reports. Completeness can exceed 100 % (866 % seen on the Lao
  demo database). Check `dataSetElements` first. The same happens with values at org units the
  data set is not assigned to: in the Sierra Leone demo database, "HIV: currently on care" has
  data at 612 facilities but its data set is assigned to one, which gives 61,200 %.
- **Nothing reported** in a period: without `firstNonNull` the numerator has no rows and the
  indicator is blank, so pivot tables and maps hide exactly the facilities that did not
  report. With it, they show 0 %. Blank stays where no reports were expected.
- **"Any disaggregation" without stored flags shows 0 %.** Its numerator is the stored
  `REPORTED` flag, so completeness is 0 %, not blank, in every period where the flags were
  never calculated: before the backfill, after converting an older configuration, and outside
  the flags job window. The other options count the source data and are not affected.

The tool does not offer *all disaggregations must have a value*. It is seldom right: zeros are
usually not stored, so one empty disaggregation (for example no doses for 1+ in a month) makes a
complete report count as missing. If it is needed, build a predictor like `REPORTED` with
`isNotNull` on every COC, and use its output as the numerator.

By hand, outside these options:

- *Count each COC with a value*: `#{DE}.aggregationType(COUNT)` over
  `R{DS.EXPECTED_REPORTS} * <number of COCs>`.
- *Other denominators*: `R{DS.ACTUAL_REPORTS}` (completeness within submitted forms), the
  COUNT of another data element that is almost always reported, or `#{CONS_ANY}` (facilities
  that reported in any of the last N periods; good when the data set assignment is poor, but
  misses facilities that have not reported for N periods).

Tell users in the description that 100 % is not always expected.

## 6. Threshold

Data element: aggregate, value type *Positive or zero integer*, a name that states the method
(for example "DQ - ANC 1st visit outlier threshold (modified-Z 3.5)") and a description saying
it is generated.

| Field | Value |
|---|---|
| Sequential sample count | 12 (monthly), 8 (quarterly); annual sample count 0; skip count 0 |
| Generator, modified z-score (recommended, k = 3.5) | `if(count(#{X}) >= 6, median(#{X}) + 3.5 * (median(greatest(#{X} - median(#{X}), median(#{X}) - #{X})) / 0.6745), 0)` with **`SKIP_IF_ANY_VALUE_MISSING`** |
| Generator, mean + k·SD (k 2.0-4.0) | `if(count(#{X}) >= 6, avg(#{X}) + (3.0 * stddevPop(#{X})), 0)` with **`SKIP_IF_ALL_VALUES_MISSING`** |

Other settings as for every predictor (section 3). Use `>= 4` instead of `>= 6` for quarterly
data.

- Modified z-score: median and MAD are barely moved by the outliers you want to detect. With
  mean + SD, one outlier of 4,243 in a facility that normally reports about 200 pushes next
  month's threshold to about 3,900 and hides any smaller repeat error. The modified-Z
  threshold stays about 250.
- `SKIP_IF_ANY_VALUE_MISSING` is required for the nested `median()`. Otherwise missing months
  are filled with 0 and the MAD is wrong. Months without data are then left out of the window.
- **Minimum history**: the `if(count(#{X}) >= 6, ..., 0)` wrapper writes a threshold only when
  6 of the 12 previous months have a value (4 of 8 quarters). The 0 is not stored, so the
  period has no threshold. Without the wrapper, thresholds from 1-5 months flagged 21.6 % of
  values against 4.0 % with 6 or more months (Sierra Leone demo, 2.43.2.1, ANC 1st visit).
  Otherwise the wrapper writes identical thresholds; verified on 2.41-2.43 for both methods.
- **Flat series**: if all values in the window are identical, MAD = 0 and any increase is an
  outlier. Use mean + SD for such series. DHIS2's built-in outlier tools share this property.
- Weekly data is not supported. It is mostly surveillance (IDSR), where a spike is an outbreak
  signal, and low counts make the modified z-score flag many values (10.6 % of Lao IDSR
  values; mean + 3 SD flagged 2.7 %).

## 7. Longer periods

In a quarter, six-month period, year or financial year:

- Completeness, outliers (%) and consistency give the pooled share of facility-periods, not
  the average of the monthly percentages. A year's consistency is the share of
  facility-months, among facilities that reported in any of the previous 12 months, in which
  the facility had reported in all 12.
- Outlier values give the sum of outlier values in the period.

This needs stored flags for every month of the longer period: see backfill (section 10).
Periods before the first predictor run are blank or partial until then ("any
disaggregation" completeness: 0 %, section 5).

Shorter periods than the data set's give nothing: in Weekly periods all five indicators are
blank for monthly and quarterly data, and so are Monthly and BiMonthly periods for quarterly
data (checked on 2.43.3).

## 8. Attribute combinations (partners, nationality, ...)

No extra objects are needed. Stored values carry their attribute option combination (AOC)
and predictors run per AOC, so each metric is computed per AOC and outliers are assessed per
option. Thresholds do not add up across options, so a partner handover does not hide outliers
in the total.

- Expected reports count each facility once per attribute option **assigned to it** directly
  (none if the options are not assigned to org units). The total across AOCs is then a pooled
  share of facility-AOC-periods and stays consistent.
- It goes wrong where data exist for an option that has no expected reports at that org unit:
  completeness above 100 %.
- Per-option values (attribute category as dimension or filter) and the total across options
  match an independent calculation on 2.41.11, 2.42.7.1 and 2.43.2.1 (section 13).
- On 2.42+, a newly created attribute category can take two analytics runs before it gets an
  analytics column. In tests the first run never added it, even with a cache clear just
  before; a cache clear followed by a second run did. Until then per-option queries return
  nothing (PostgreSQL) or HTTP 500 "Unknown column" (Doris).

## 9. Zeros

The metrics do not need zeros in analytics, and neither the metrics nor the Configuration Tool
require or recommend the analytics zero setting. Every data element the predictors write sets
`zeroIsSignificant: false`, and nothing is stored for "false".

By default a reported 0 is not stored: the source data element has *Store zero data values*
(`zeroIsSignificant`) off. The facility then counts as not reported for completeness and
consistency, and the value is not assessed for outliers. For most variables this is fine:
assess elements that almost every facility reports as > 0. Stored zeros count as reported
in the predictor flags. COUNT counts them only when the data element stores zeros (*Store zero
data values*) and *Include zero data values in analytics tables* is on (below). When a zero
was stored does not matter.

Where 0 is a normal report (stock-outs, notifiable diseases), a country can choose to store
and include zeros. That takes two settings:

- *Store zero data values* on the source data element: the predictors read stored values
  directly, so the flags (`CONS_ALL`, `CONS_ANY`, `REPORTED`) then count a reported 0 as
  reported. Zeros also enter the threshold window, which lowers medians and thresholds.
  A 0 is never an outlier.
- The system setting *Include zero data values in analytics tables*
  (`keyIncludeZeroValuesInAnalytics`, off by default): the COUNT expressions (completeness
  numerators and outliers (%) denominators for "no disaggregation", "one disaggregation" and
  "proxy") read analytics and see stored zeros only with this setting on
  (`JdbcAnalyticsTableManager`, 2.41-2.43). It is global: it grows the analytics tables, needs
  a full analytics rebuild, and can change other indicators that tell zero from blank.

With only the first setting, the flags count a stored 0 but the COUNT expressions do not, so
completeness can be lower than consistency suggests. State the choice in the indicator
descriptions.

Quick check: compare the completeness numerator for a recent month with the count of stored
values for that element and month (`/api/dataValueSets` or SQL). A material gap means stored
zeros are not counted.

## 10. Scheduling and backfill

The outlier predictor reads the threshold of the same period, so thresholds must be written
first.

| Job | Predictor group (as the tool names it) | Relative start | When |
|---|---|---|---|
| Thresholds | "DQ - Data quality predictors (thresholds)" | -365 days (the last 11-12 complete months) | nightly |
| Flags | "DQ - Data quality predictors (flags)": outliers, reported in all, reported in any, reported | **-122 days** (the last 3-4 complete months); **-183** (the last complete quarter and more) if any configured data set is quarterly | nightly, after thresholds |
| Analytics | | | after both |

- A Predictor job runs from today plus the relative start to today, and only for periods that
  start on or after that date and end on or before today. On 16 December, -122 covers
  September, October and November; on 1 December, August to November.
- The flags of every period type are in one predictor group, so one flags job serves all
  configurations. If any configured data set is quarterly, give that job -183.
- Put the jobs in **one job queue** (Scheduler app, New queue), in this order. A queue starts
  each job when the previous one finishes **without failing**: a failed job stops the rest of
  the queue, analytics included. Otherwise schedule the flags job well after the thresholds
  job. Both must finish before analytics.
- **Each Predictor job needs its own schedule**, on every version (2.41-2.43): DHIS2 refuses a
  second job of the same type with the same cron expression (`E7000`,
  `JobConfigurationObjectBundleHook`). Give each job its own time when you create it; in a
  queue only the first job keeps its schedule, and DHIS2 clears the others'.
- **Scheduled jobs write for all org units.** A scheduled Predictor job runs as an internal
  system user with no org unit limit (2.41.11, 2.42.7.1, 2.43.3). When you run predictors
  yourself, for example to fill in past periods, they write only within your data capture org
  units: use a user assigned at the top of the hierarchy.
- **On 2.43 (2.43.0 to at least 2.43.3), use one predictor per job.** A group run or a
  predictor job with several predictors stops after the first predictor that writes values:
  the others fail with `could not initialize proxy ... no Session`, the API says OK and the job
  ends `COMPLETED`.
  Not on 2.41.11 or 2.42.7.1. Cause: the session clear in the 2.43 data value write path
  (`HibernateDataEntryStore.upsertValues`), still in 2.43.3; reported as DHIS2-22657
  (https://dhis2.atlassian.net/browse/DHIS2-22657). Workaround: one PREDICTOR job per
  predictor in the queue (all threshold predictors before the flag predictors), each with its
  own schedule, or a script that runs each predictor (`POST /api/predictors/<id>/run`). With
  one predictor per job, a failing predictor stops the rest of the queue; a job with several
  predictors can instead end `COMPLETED` while some failed. Check job progress
  (`GET /api/jobConfigurations/<id>/progress`) for `ERROR` items.
- The quarterly window must cover the last complete quarter. Lengthen the flags window where
  data arrive later.
- Run time with 8,783 facilities (2.42.7.1), per variable: threshold predictor about 40-50 s
  per year, the flag predictors together about 20-35 s per year.

**Backfill.** A new configuration, or an older one converted to stored flags, has no stored
flags for past periods. Past quarters and years are blank or partial until the predictors are
run backwards, and "any disaggregation" completeness shows 0 % (section 5). The Configuration
Tool does not do this.

1. Run the threshold predictors, then the flag predictors, **one year at a time, off-hours**,
   as far back as annual figures are needed: `POST /api/predictorGroups/<id>/run?startDate=...&endDate=...`
   on 2.41-2.42, or the Data Administration app (Predictors). On 2.43 run each predictor on
   its own (`POST /api/predictors/<id>/run?startDate=...&endDate=...`; see above). These runs
   write only within your data capture org units: use a user assigned at the top of the
   hierarchy.
2. Check the number of predictions each run reports, and job progress for `ERROR` items.
3. Run analytics for the same years.

A one-off 6-year threshold run took down a national server with about 13,000 facilities. Do
not run many years at once on production.

## 11. Limits

- **Stale values outside the job windows.** Late or edited data change thresholds up to 12
  periods later and consistency flags up to N periods later. The flags job recomputes only its
  window, so stored outliers and consistency flags for older periods can disagree with the
  current data and thresholds. Re-run older periods if those figures matter: after correcting
  data of one year, run that year and the next. This is the main cost of storing values.
- **Re-runs remove values.** When a re-run gives 0 or skips, DHIS2 soft-deletes the stored
  value (`deleted = true`), and analytics ignores it. Verified on 2.43.2.1 for monthly and
  quarterly flags, in and outside data sets.
- **Storage**: 3 to 4 stored values on average per reported facility-month, per variable, including
  thresholds (measured with 8,783 facilities). The "any" flag continues for N periods after a
  facility's last report. Analytics tables grow accordingly (+48 % in that test after adding
  about 730,000 values).
- **Query time**: every indicator query took 2.3 s or less in the same test, including
  facilities × 12 months.
- **No breakdown by the source element's categories.** The flags are stored in the default
  COC. On 2.43.3 any query that combines completeness or expected reports (reporting rates)
  with a category of the source data element, as dimension or filter, fails with `E7154`
  ("Invalid reference. Analytics tables may be outdated"), so a pivot table of all five
  metrics by that category fails as a whole. Alone, the other indicators answer but mean
  nothing per option: outlier values and consistency are blank, outliers (%) is 0 % or blank,
  excluding outliers (%) is 100 % or blank. Configure the disaggregation on its own instead.
  Attribute categories work (section 8).
- **No shorter periods** than the data set's (section 7).
- **Aggregation levels are not supported.** The predictors add up all values below the
  configured level; analytics shows each level from its own stored values. The indicators
  then mix two aggregations, and are blank above the configured level. The tool warns.
- **Moved or closed facilities.** Predictors write and delete only at the configured level.
  A facility moved to another level keeps its stored flags, which keep counting above it.
  Delete them, or run the predictors before the move.

## 12. Older configurations

Recognise the design before you advise. List the predictors
(`GET /api/predictors?fields=id,name,organisationUnitDescendants,generator[expression],output[name],predictorGroups[name]&paging=false`)
and read the indicator expressions.

**Predictor chains**: up to 8 predictors and 8 intermediate data elements per variable
(outliers, non-outlier count, non-outlier values, outlier count, reported in all, reported in
any, ...), from earlier guidance and earlier versions of the tool. Their faults:

- Predictors set to "at selected level(s) only" (`SELECTED`) silently produce nothing on
  2.43.0-2.43.2.1 (DHIS2-21966, fixed in 2.43.3; on 2.43.2.1: 0 predictions against 767 with
  `DESCENDANTS`). Sign: consistency
  and outlier values stop for new periods after the upgrade, while thresholds continue
  (threshold predictors usually used `DESCENDANTS`). Values from before the upgrade stay. Root
  cause: on 2.43 a `SELECTED` predictor finds only data stored on the running user's own org
  units. Find them:
  `GET /api/predictors?filter=organisationUnitDescendants:eq:SELECTED&fields=id,name,predictorGroups[name]&paging=false`.
- Outlier generators without the threshold check (`if(#{X}>#{THR}, #{X}, 0)`) store every
  value in a facility's first months as an outlier.
- Until fixed, the jobs must run in order in one queue: threshold predictors, then the
  others, then analytics.

Fix by adopting the chain by hand, which keeps its stored history. The
"outliers", "reported in all", "reported in any" and (for disaggregated totals) "any
disaggregation" predictors correspond to `OUTLIERS`, `CONS_ALL`, `CONS_ANY` and `REPORTED`.
The Configuration Tool does not convert chains.

1. Add `isNotNull(#{THR})` to the outlier generator (section 3).
2. Set all of them to `DESCENDANTS`.
3. Point the indicators at them with the expressions in section 4.
4. Set up the jobs as in section 10, and re-run the missed periods.
5. Retire the other intermediates (non-outlier count, non-outlier values, outlier count) once
   nothing depends on them. Check favourites, indices and validation rules first.

Stored outliers from before the change keep the old threshold method unless you re-run those
periods.

**Query-time indicators**: one threshold predictor per variable, and indicators that use
`subExpression()` with `periodOffset()`, often with a `[days]` guard such as
`* if([days] <= 31, 1, 0)`. A subexpression is evaluated per facility per *query* period, so
these indicators are right only in the data set's own period type. Without the guard they
give wrong values in quarters and years (completeness 22 % instead of 56 %); with it, no
value. Configurations made with the Configuration Tool are stored in the `dqConfig` data
store namespace, and the tool marks these "Outdated configuration".

Fix by converting them to stored flags: the tool's **Update configuration** action (adds the
flag predictors and data elements, rewrites the indicators in place by UID so dashboards keep
working, keeps the threshold), or by hand with sections 3-4. Then backfill (section 10). After conversion,
monthly values change slightly: consistency now includes facilities in their first year (as
not consistent), outliers (%) counts facility-months without a threshold, and some cells show
0 % instead of blank.

## 13. Tested and not tested

Verified against an independent calculation on 2.41.11, 2.42.7.1 and 2.43.2.1 (PostgreSQL),
synthetic data, monthly and quarterly data sets:

- Indicator values for all completeness options.
- Per attribute option: category as dimension, as filter, the total, and expected reports.
- Zeros in the source, with the analytics zero setting off and on.
- Financial years and six-monthly periods.
- The period as a filter (no E7152).
- Threshold generators, both methods, with minimum history.

Verified on 2.43.2.1: flag predictors store the intended values and no zeros; re-runs
soft-delete flags that became 0 (deleted source value, corrected outlier), also for a data
element in no data set. An outlier generator without the threshold check gave wrong values;
numerators without `firstNonNull` gave blank instead of 0 %.

Doris analytics backend: values verified on 2.42.7.1 and 2.43.2.1 (no HTTP errors;
`firstNonNull` works). Per-option values on Doris were checked only on 2.43.2.1.

Final verification, December 2026 (tool 1.2.0): Sierra Leone and Lao HMIS demo databases on
2.41.11, 2.42.7.1 and 2.43.2.1, five data elements each (default and disaggregated, a COC
override, an attribute combination, all completeness options), with the demo data and added
quirks. 72.1 million comparisons with an independent calculation, 0 mismatches. Not tested
there: Doris, breakdown by the source element's COCs, the update of older configurations.

Not supported: weekly data sets, aggregation levels.

## 14. Verifying a configuration

On a disposable instance (see `dhis2-test-instances`):

1. Validate every numerator and denominator with `/api/expressions/description`.
2. Run the threshold predictors, then the flag predictors, for the periods you want to check
   plus N periods before them:
   `POST /api/predictors/<id>/run?startDate=2025-01-01&endDate=2026-06-30` per predictor (group
   runs stop early on 2.43, section 10). `POST /api/predictors/run` without an id runs **every**
   predictor on the instance; don't use it outside a disposable instance.
3. Run analytics for the whole range you query, without skip flags you have not tested
   (`POST /api/resourceTables/analytics?lastYears=<n>`, then poll
   `/api/system/tasks/ANALYTICS_TABLE/<id>` until it is completed). In one test on 2.43.2.1, a
   run with `lastYears=3` and the event and enrollment tables skipped left the aggregate data
   empty until a plain `lastYears=5` run. After any analytics run, check that the source data
   element itself returns values before you judge the indicators.
4. Pick 2-3 facilities. Compute the expected threshold by hand from their last 12 stored values
   (median and MAD, skipping missing months) and compare it with the predicted value.
5. Query the five indicators at facility and district level for a month **and** a quarter or
   year. Check them against counts from raw data values (`/api/dataValueSets` or SQL):
   facility-periods with a value, with all N previous periods, with any, values above the
   threshold.
6. Check a facility in its first months of reporting: no stored outliers, outliers (%) 0 %.
7. Bypass the analytics cache when re-checking (`POST /api/maintenance/cacheClear`).
