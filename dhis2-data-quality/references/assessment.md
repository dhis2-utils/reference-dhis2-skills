# Assessing data quality (read-only)

How to measure the quality of data already in DHIS2, through the apps and through the API.
API behaviour below was checked on 2.43.2.1 (Sierra Leone demo) unless another version is
named. Every call here is a read; the few that can write say so.

Contents: 1. Procedure · 2. Completeness and timeliness · 3. Data element completeness ·
4. Outliers · 5. Consistency of related data · 6. Consistency over time · 7. The result cap ·
8. Report structure · 9. Apps for users

## 1. Procedure

With `curl`, use `-g` (or URL-encode `[` and `]`) whenever `fields=` contains brackets, or curl
treats them as a glob and the request fails before it reaches DHIS2.

1. **Context.** `GET /api/system/info` (`version`, `lastAnalyticsTableSuccess`). The data
   set: `GET /api/dataSets/<id>?fields=name,periodType,timelyDays,organisationUnits~size,dataSetElements[dataElement[id,name,aggregationType,zeroIsSignificant,categoryCombo[name]]]`.
2. **Data recency.** Find the newest period with data. Without database access, query
   analytics for a few years by month, or `/api/dataValueSets?dataSet=..&orgUnit=<root>&children=true&startDate=..&endDate=..`
   for a recent window. Use fixed periods inside the data. Relative periods on an old copy
   return nothing, and an empty result is not "no problems".
3. **Completeness and timeliness**, then **outliers**, then **consistency** (validation rules,
   related variables), then **consistency over time**.
4. Report by DQA dimension (section 8).

If analytics has not run, reporting rates and indicators are unavailable. Say so. Do not run
analytics on a production server without asking: it is heavy and can take hours. The
outlier detection API and validation rule analysis read raw data values and work without
analytics.

## 2. Completeness and timeliness (data sets)

Analytics data items for a data set `<ds>`:

| Item | Meaning |
|---|---|
| `<ds>.REPORTING_RATE` | actual / expected reports × 100 |
| `<ds>.REPORTING_RATE_ON_TIME` | on-time reports / expected × 100 |
| `<ds>.ACTUAL_REPORTS` | reports marked complete |
| `<ds>.ACTUAL_REPORTS_ON_TIME` | complete within the timeliness window |
| `<ds>.EXPECTED_REPORTS` | org units assigned × periods; with an attribute combination, × attribute options assigned to each org unit (none if no option is assigned) |

```
GET /api/analytics?dimension=dx:<ds>.REPORTING_RATE;<ds>.REPORTING_RATE_ON_TIME;<ds>.ACTUAL_REPORTS;<ds>.EXPECTED_REPORTS
    &dimension=ou:<root>;LEVEL-2&dimension=pe:202601;202602;...&displayProperty=NAME
```

Facility-level lists (who did not report): use `ou:<district>;LEVEL-<facility level>` with
`REPORTING_RATE` and look for 0 or blank, or read the completeness registrations:
`GET /api/completeDataSetRegistrations?dataSet=<ds>&period=<pe>&orgUnit=<parent>&children=true`
(each record has `date` and `storedBy`).

Interpreting:
- **Expected reports come from the data set assignment.** If a data set is assigned to org
  units that do not provide the service, completeness can never reach 100% (185 assigned, 160
  provide it: maximum 86%). If facilities that should report were removed from the assignment,
  completeness is too high. Check `organisationUnits~size` against the number of facilities
  that actually provide the service. A common case: the data set is also assigned to the
  district or national org unit, which adds expected reports that never come. Check the levels:
  `GET /api/dataSets/<ds>?fields=organisationUnits[level]` and count by level (on the Sierra Leone
  demo, Reproductive Health is assigned to Bo district and to Sierra Leone itself).
- **Actual reports depend on users pressing Complete.** A form with data but not marked
  complete counts as not reported. Compare with data element completeness (section 3).
- **Timeliness depends on `timelyDays`.** DHIS2 counts a report as on time when it was
  completed within `timelyDays` + 1 days after the period end (dhis2-core 2.43
  `JdbcCompletenessTableManager`). Read the setting before you judge timeliness.
- **Check that timeliness is real.** If the on-time rate equals the reporting rate everywhere,
  look at the completion dates. Imported or copied data often has completion dates set by the
  import, or even before the period ended (true of the Sierra Leone demo: every 2026 report is
  "completed" years earlier). Then timeliness cannot be assessed; say so rather than report
  100% timely.

## 3. Data element completeness

Data set completeness says a form arrived, not that a key variable was filled in. Two ways:

**Configured metric** (one indicator per variable, counting values with
`.aggregationType(COUNT)` or a stored "reported" flag): see `metrics.md`. Use for core
variables on dashboards.

**Ad hoc, many elements at once.** Count reported values with `aggregationType=COUNT` next
to the actual or expected reports:

```
GET /api/analytics?dimension=dx:<de1>.<coc>;<de2>.<coc>;<ds>.ACTUAL_REPORTS&dimension=pe:<pe>
    &filter=ou:<ou>&aggregationType=COUNT
```

COUNT counts **data values, one per category option combo**, not facilities. A data element with
two COCs reported by 1,024 facilities gives a count of about 1,637 (checked on the SL demo,
ANC 1st visit, June 2026). Compare per COC (`<de>.<coc>`, or "Details only" in Data
Visualizer) against reports, or count distinct facilities from raw values. Never compare the
element total COUNT with the number of reports.

Zeros: if the element does not store zeros (`zeroIsSignificant: false`), a facility with
nothing to report and a facility that did not report look the same. Assess completeness only
for elements that nearly every facility reports as > 0, or say the limitation. Also see
`metrics.md` section 9 on zeros.

## 4. Outliers

### Outlier detection API (ad hoc, raw data)

```
GET /api/outlierDetection?ds=<ds>&ou=<ou>&startDate=2026-01-01&endDate=2026-06-30
    &algorithm=MOD_Z_SCORE&threshold=3&maxResults=500&orderBy=MEAN_ABS_DEV
```

- `ds=` for whole data sets (repeatable), `dx=` for data elements (`de=` is rejected, E2200).
  `ou=` is repeatable and includes all descendants.
- `algorithm`: `Z_SCORE` (**the default**), `MOD_Z_SCORE`, `MIN_MAX`. Pass `MOD_Z_SCORE`
  explicitly: the median and MAD are robust, while the mean and SD are inflated by the very
  outliers you look for.
- `threshold`: default 3. `orderBy`: `MEAN_ABS_DEV` (default, biggest effect on totals first),
  `Z_SCORE` (most extreme relative to the facility's own history: a small clinic can rank above a
  hospital).
- `startDate`/`endDate` pick the periods to flag. The statistics use **all** data for each
  combination unless `dataStartDate`/`dataEndDate` limit them.
- Each result has `de`, `deName`, `coc`, `cocName`, `ou`, `ouName`, `pe`, `value`, `median`
  (MOD_Z) or mean, `stdDev` (holds the MAD for MOD_Z), `absDev`, `zScore`, `lowerBound`,
  `upperBound`, `followup`.
- Capped at 500 results: see section 7.

### Outlier table API (analytics)

`GET /api/analytics/outlierDetection?dx=<de>&ou=<ou>&startDate=..&endDate=..&algorithm=MODIFIED_Z_SCORE&maxResults=..`
is what the Data Visualizer outlier table uses (2.41+). It reads outlier data built by the
analytics job (the job's outlier step; skip it with the job's *Skip outliers* parameter on
large databases). Its enum differs from the other API: `Z_SCORE` (default), `MODIFIED_Z_SCORE`,
`MIN_MAX` (`MOD_Z_SCORE` is rejected). Returns a grid (`headers`, `rows`).

### Interpreting outliers

- Typical entry errors: repeated digits (1540 where the median is 27), a year typed as a value,
  a value in the wrong field (a monthly total in a weekly field), a missing decimal point.
- A value far above a small median at a small facility is often real (a campaign, an outbreak,
  a catchment change). Seasonal programmes (malaria) produce high values that are real.
  Compare with neighbouring months, related variables and the same month last year before you
  call it an error.
- Rank follow-up by impact: absolute deviation tells you which errors distort district and
  national totals.
- Values below the lower bound are usually missing data rather than errors; z-scores are less
  useful for them.

## 5. Consistency of related data

**Validation rule analysis** (Data Quality app → *Run validation*, or the API):

```
POST /api/dataAnalysis/validationRules
{"ou":"<ou>","startDate":"2026-01-01","endDate":"2026-06-30","vrg":"<group>",
 "notification":false,"persist":false,"maxResults":500}
```

- Keep **`notification: false` and `persist: false`**. `notification: true` sends the rules'
  notifications to real recipients; `persist: true` stores results.
- `vrg` limits to a validation rule group (omit for all rules). Read the groups first:
  `GET /api/validationRuleGroups?fields=id,name,validationRules~size`.
- Each violation has `validationRuleId`, `validationRuleDescription`, `organisationUnitId`,
  `organisationUnitDisplayName`, `organisationUnitAncestorNames`, `periodId`, `importance`,
  `leftSideValue`, `operator`, `rightSideValue`.
- Dates must fully cover the periods you want (monthly June–August: 1 June to 1 September or
  later).
- Capped: see section 7.
- **One failing rule fails the whole request.** A rule that uses a program indicator (`I{...}`)
  is evaluated through analytics; when the analytics tables are missing, the request returns
  HTTP 500 "Transaction silently rolled back because it has been marked as rollback-only"
  (seen on 2.41.11, Sierra Leone demo, Malaria group). Run group by group (`vrg`) to find the
  group, report the others, and say which rules could not be evaluated. Never report a failed
  call as zero violations.
- One org unit, one period, one data set (what data entry runs):
  `GET /api/validation/dataSet/<ds>?pe=<pe>&ou=<ou>`.

Before counting violations as data errors, read the rules. A rule on a relationship that only
holds on average (ANC 1 ≥ ANC 4 per month) produces violations on correct data. A rule with
missing value strategy `NEVER_SKIP` counts a blank as 0, so a facility that reported one side
only "violates" it. Report such rules as rule problems (see `prevention.md`).

**Scatter plots** (Data Visualizer, *Scatter*, two related items, Options → Outliers: IQR,
z-score or modified z-score) find facilities whose *combination* of values breaks the pattern
of the others in one period. **Dropout rates** (for example (Penta1 − Penta3) / Penta1) that are
negative or above plausible levels show inconsistency over a year, not per month.

## 6. Consistency over time

- **Year-over-year line chart** (Data Visualizer): one line per year over the months. Spots
  months that break the pattern of their own and previous years. Relative periods only.
- **Configured outlier metrics** over time (`metrics.md`).
- Annual totals per district against previous years: a change of more than about a third
  without an explanation (new facilities, campaigns) needs follow-up.

## 7. The result cap

`/api/outlierDetection` and `POST /api/dataAnalysis/validationRules` return at most the value of
the system setting `keyDataQualityMaxLimit` (**default 500**). Asking for more fails:
E2206 (outliers, HTTP 409) and E1003 (validation, HTTP 400). A call that returns exactly the cap
is **truncated**: a national query for a large data set always is. To count:

- Split by org unit (each district, or chiefdom/facility level when a district still hits the
  cap) and by period range, until every call returns fewer than the cap.
- Record in the report that you split, and the totals per unit.
- Do not raise `keyDataQualityMaxLimit` on someone else's server to avoid splitting; it is a
  system setting (a write) and affects every user.

`scripts/dq_snapshot.py` does the splitting and flags any call that still hits the cap.

## 8. Report structure

1. **Scope**: instance version, data set(s), periods (fixed), org unit scope, date of analytics
   tables, what was not assessed and why.
2. **Completeness and timeliness**: reporting rate and on-time rate by district, the trend,
   districts below about 80%, facilities not reporting; whether timeliness is meaningful.
3. **Data element completeness** for key variables, with the method.
4. **Outliers**: method and threshold, number per district (after splitting), the top values by
   absolute deviation with value, median and facility; likely error vs possibly real.
5. **Consistency**: violations per rule and district, rules that misfire on correct data.
6. **Follow-up list**: facility, period, element, value, why, suggested action. Short.
7. **Recommendations**: configuration (metrics for core variables, validation rules, min-max,
   dashboards) and process (SOPs, who reviews what and when).

Use names, not UIDs, for people who will act on it; keep UIDs in an annex or a CSV.

## 9. Apps for users

- **Data Quality app** (core): validation rule analysis, outlier detection (z-score, modified
  z-score, min-max), follow-up analysis.
- **Data Visualizer**: reporting rates, outlier table (2.41+), scatter plots, year-over-year.
- **Reports app**: Reporting rate summary per data set and org unit.
- **Data Quality Annual Report app** (App Hub): annual DQ report in the WHO DQR format.
- **WHO Data Quality Tool**: no longer maintained. Do not add it to new implementations; move
  existing users to the functions above.
