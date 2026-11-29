# Configured data quality metrics

The expressions behind the three metrics that need metadata per assessed data element. They
are the same whether the Data Quality Configuration Tool generates them or you configure them
by hand.

Contents: 1. Overview and rules · 2. Data element completeness · 3. Facilities consistently
reporting · 4. Outlier threshold and outlier indicators · 5. Zeros · 6. Other period types ·
7. Scheduling · 8. Legacy predictor configurations · 9. Verifying a configuration

## 1. Overview and rules

| Metric | Measures | Metadata |
|---|---|---|
| Data element completeness (%) | 100 × values reported / expected reports | 1 indicator |
| Facilities consistently reporting (%) | 100 × facilities reporting in *all* of the last 12 months / facilities with reporting history reporting in *any* of them | 1 indicator |
| Values that are outliers (%) | 100 × values above the threshold / assessable values | 3 indicators + 1 predictor + 1 data element, shared by the three outlier rows |
| Excluding outliers (%) | 100 × sum of non-outlier values / sum of assessable values | (shared) |
| Outlier values | The value when above the threshold, blank otherwise | (shared) |

Total per variable: **5 indicators, 1 predictor, 1 data element.**

How it works: `subExpression(...)` is evaluated **per org unit where data is registered and per
period of the query**, before aggregation up the hierarchy. In a quarterly or yearly query it
therefore works on quarterly or yearly totals, and gives wrong values (not blanks) unless the
expression is guarded; see section 6. (Source: `JdbcSubexpressionQueryGenerator`, 2.41-2.43,
groups by the query's dimensions and org unit, with the period column of the query's period
type.) A data element inside a
subExpression without a COC means the facility total across all disaggregations.
`#{DE}.periodOffset(-n)` reads the value *n* periods before the period being evaluated.

Requirements and limits:
- DHIS2 2.41+ (subExpression with several data elements and `periodOffset` was backported to
  2.40.2). Validate an expression with `GET /api/expressions/description?expression=<urlencoded>`:
  the body says `"status": "OK"` and `"message": "Valid"`, or names the problem (HTTP 200
  either way).
- Doris analytics backend: subExpression indicators need 2.42.7.1, 2.43.3 or later (earlier
  versions generate PostgreSQL-specific SQL and fail with HTTP 500, DHIS2-21793). Verified:
  2.42.7.1 with Doris gives the same values as PostgreSQL; 2.43.2.1 with Doris fails. A new
  attribute category can take two analytics runs before Doris knows its column (see section 6).
- Indicators are not annualised. Percentages use a Percentage type (factor 100).
- Query cost, measured with 8,783 facilities and three years of monthly data (2.42.7.1): national
  or province × 12 months under 1 s for completeness and outliers, **5–10 s for consistency** (24
  lookups per facility); facilities × 12 months 9–20 s for outliers and consistency, under 1 s for
  completeness; facilities × 1 month up to 2 s. Threshold predictor: about 67 s per data element
  for 2 years. Keep facility-level tables to one month or one district.

The rule for missing data:

> Blank when the metric's required inputs are missing; 0 only when the metric is computed and
> genuinely zero.

A facility that cannot be assessed (no value, or no threshold yet) shows nothing, not 0% or
100%. Facilities in their first year are left out of the consistency metric.

## 2. Data element completeness

Indicator, Percentage, not annualised.

**Numerator: values received.** Choose what "reported" means for a disaggregated element
(`TWWbtMMWD51` is the data element, `JKuWbG5bWAu`/`UIQxmxgioxH` its COCs, `tQc4Gv2Jwco` the
data set; example UIDs):

| Approach | Numerator | Denominator |
|---|---|---|
| No disaggregation | `#{TWWbtMMWD51}.aggregationType(COUNT)` | `R{tQc4Gv2Jwco.EXPECTED_REPORTS}` |
| One COC (monitored alone, or as proxy for the total, e.g. BCG < 1 year) | `#{TWWbtMMWD51.JKuWbG5bWAu}.aggregationType(COUNT)` | `R{tQc4Gv2Jwco.EXPECTED_REPORTS}` |
| Any COC counts | `subExpression( if( isNotNull(#{TWWbtMMWD51}), 1, 0))` | `R{tQc4Gv2Jwco.EXPECTED_REPORTS} * if([days] <= 31, 1, 0)` |
| All COCs must have a value | `subExpression( if( isNotNull(#{TWWbtMMWD51.JKuWbG5bWAu}) && isNotNull(#{TWWbtMMWD51.UIQxmxgioxH}), 1, 0))` | as for "any", with the guard |
| Count each COC with a value | `#{TWWbtMMWD51}.aggregationType(COUNT)` | `R{tQc4Gv2Jwco.EXPECTED_REPORTS} * 2` (number of COCs) |

- **COUNT where there is at most one value per facility and period.** `.aggregationType(COUNT)`
  counts stored values (rows), so it counts facility-months in any period: in a quarter it is
  the pooled completeness of the three months. Verified against SQL on Sierra Leone and Lao data,
  2.41-2.43. Plain COUNT on a disaggregated element counts each COC (wrong for "any").
- **The subExpression forms** count facilities per *query* period: correct in months, wrong in
  quarters and years (22 % instead of 56 %). Hence the period guard on their denominator: no
  value in longer periods. `[days]` is the number of days of the query period; keep it outside
  the subExpression, where it never works. Use `92` for quarterly data.
- **Attribute combinations** (partners, nationality): expected reports count each facility once
  per attribute option **assigned to it** (none if the options are not assigned to org units).
  COUNT counts rows per option, so it matches; the subExpression forms count facilities and are
  too low (a facility reporting for both of its partners shows 50 %).
- **A data element in two data sets**: the numerator counts every value, the denominator only the
  chosen data set's expected reports. Completeness can exceed 100 % (866 % on Lao data). Check
  `dataSetElements` first.
- **Nothing reported** in a period: the numerator has no rows, so the indicator is blank, not 0 %.

The Configuration Tool (1.1.0+) supports the first three and generates exactly these forms.

**Denominator: expected values.** Four options; the choice depends on how good the data set
assignment is and what you want to measure:

1. **Expected reports of the data set**: `R{tQc4Gv2Jwco.EXPECTED_REPORTS}`. Same logic as
   reporting rates. Assumes the assignment is correct. Unreliable when the same org unit has
   two data sets containing the element.
2. **Actual reports**: `R{tQc4Gv2Jwco.ACTUAL_REPORTS}`. Completeness *within submitted forms*.
3. **Count of values of another data element** that is almost always reported, or the
   denominator of the core indicator the element feeds:
   `subExpression( if( isNotNull(#{comparisonDE}), 1, 0))`.
4. **Facilities that reported the element in any of the last 12 months** (the "any of last 12"
   expression in section 3). Good when the assignment is poor; misses facilities that should
   report but have not for a year.

Tell users in the description that 100% is not always expected.

## 3. Facilities consistently reporting

Indicator, Percentage, not annualised. Monthly example.

Numerator: reported in **all** of the previous 12 months.

```
subExpression(
    if( if(isNotNull(#{DE_UID}.periodOffset(-1)), 1, 0)
      + if(isNotNull(#{DE_UID}.periodOffset(-2)), 1, 0)
      + ... one term per offset ...
      + if(isNotNull(#{DE_UID}.periodOffset(-12)), 1, 0) == 12,
    1, 0))
```

Denominator: a reporting history (any value at offsets −12 to −24) **and** reported in any of
the previous 12 months.

```
subExpression(
    if( if(isNotNull(#{DE_UID}.periodOffset(-12)), 1, 0)
      + ... offsets -13 to -23 ...
      + if(isNotNull(#{DE_UID}.periodOffset(-24)), 1, 0) > 0
     && if(isNotNull(#{DE_UID}.periodOffset(-1)), 1, 0)
      + ... offsets -2 to -11 ...
      + if(isNotNull(#{DE_UID}.periodOffset(-12)), 1, 0) > 0,
    1, 0))
* if([days] <= 31, 1, 0)
```

The last line is the period guard (section 6). Write out every term; there is no loop syntax. The windows overlap at −12, so a facility that
reported in all 12 months always passes the history probe and the numerator can never exceed
the denominator. Facilities with no history 12–24 months back are blank (new facilities do
not drag the value down). Facilities with history but no report in the last 12 months are also
excluded; completeness metrics cover them.

## 4. Outlier threshold and outlier indicators

### Threshold data element

Aggregate, value type *Positive or zero integer*, a name that states the method (for example
"DQ - ANC 1st visit outlier threshold (modified-Z 3.5)") and a description saying it is
generated.

### Threshold predictor

| Field | Value |
|---|---|
| Output data element | the threshold data element |
| Period type | the data's period type (Monthly) |
| Organisation unit levels | the data collection level (usually facility) |
| Org units providing data | **`DESCENDANTS`** (works everywhere; `SELECTED` produces nothing on 2.43, DHIS2-21966, still in 2.43.2.1) |
| Sequential sample count | 12 (monthly); annual sample count 0; sequential skip count 0 |
| Generator, modified z-score (recommended, k = 3.5) | `if(count(#{DE}) >= 6, median(#{DE}) + 3.5 * (median(greatest(#{DE} - median(#{DE}), median(#{DE}) - #{DE})) / 0.6745), 0)` with missing value strategy **`SKIP_IF_ANY_VALUE_MISSING`** |
| Generator, mean + k·SD (k 2.0–4.0) | `if(count(#{DE}) >= 6, avg(#{DE}) + (3.0 * stddevPop(#{DE})), 0)` with **`SKIP_IF_ALL_VALUES_MISSING`** |

Why these settings:
- Modified z-score: median and MAD are barely moved by the outliers you want to detect. With
  mean + SD, one outlier of 4,243 in a facility that normally reports ~200 pushes next month's
  threshold to ~3,900 and hides any smaller repeat error. The modified-Z threshold stays ~250.
- `SKIP_IF_ANY_VALUE_MISSING` is required for the nested `median()`: otherwise missing months are
  filled with 0 and the MAD is wrong. Months without data are then left out of the window.
- **Minimum history:** the `if(count(#{DE}) >= 6, ..., 0)` wrapper writes a threshold only when
  6 of the 12 previous months have a value (4 of 8 quarters for quarterly data). The 0 is not
  stored (the threshold element does not store zeros), so the period is not assessable. Without
  it, thresholds from 1-5 months flagged 21.6 % of values against 4.0 % with 6+ months (SL
  2.43.2.1, ANC 1st visit). The wrapper writes identical thresholds otherwise; verified for both
  methods (`count()` ignores missing months under both missing value strategies).
- If all 12 values are identical, MAD = 0 and any increase is an outlier. Use mean + SD for
  such flat series. DHIS2's built-in outlier tools share this property.

Thresholds appear in analytics only after a predictor run **and then** an analytics run.

### Outlier indicators

`#{DE}` is the assessed element (or one COC of it), `#{THR}` the threshold element.

**Values that are outliers (%)**, Percentage
```
Numerator:   subExpression(if(isNotNull(#{DE}) && isNotNull(#{THR}), if(#{DE} > #{THR}, 1, 0), 0))
Denominator: subExpression(if(isNotNull(#{DE}) && isNotNull(#{THR}), 1, 0)) * if([days] <= 31, 1, 0)
```

**Excluding outliers (%)**, Percentage
```
Numerator:   subExpression(if(isNotNull(#{DE}) && isNotNull(#{THR}), if(#{DE} <= #{THR}, #{DE}, 0), 0))
Denominator: subExpression(if(isNotNull(#{DE}) && isNotNull(#{THR}), #{DE}, 0)) * if([days] <= 31, 1, 0)
```

**Outlier values**, indicator type with **factor 1** (a Percentage type shows 8 as 800)
```
Numerator:   subExpression(if(isNotNull(#{DE}) && isNotNull(#{THR}), if(#{DE} > #{THR}, #{DE}, 0), 0))
Denominator: subExpression(if(isNotNull(#{DE}) && isNotNull(#{THR}), if(#{DE} > #{THR}, 1, 0), 0)).aggregationType(MAX) * if([days] <= 31, 1, 0)
```

- The `isNotNull` guards are **required**. Inside subExpression DHIS2 substitutes 0 for a
  missing value in comparisons. Without the guards a missing threshold compares as 0, so every
  value counts as an outlier. Symptom: facilities show 100% outliers in their first months.
- `.aggregationType(MAX)` keeps the denominator at 1 when values are aggregated. With the
  default SUM the denominator becomes the number of outliers and districts show the *average*
  outlying value instead of the sum. Non-outlier months show blank (zero denominator).
- The configured metrics flag values **above** the threshold only (the usual entry error for
  count data). The outlier table and the Data Quality app flag both directions.

Example at one facility (ANC 1):

| | Jan | Feb | Mar | Apr | May | Jun | Jul |
|---|---|---|---|---|---|---|---|
| ANC 1 | 165 | 196 | 214 | 204 | 219 | 4243 | 195 |
| Threshold | 253 | 265 | 253 | 244 | 242 | 246 | 251 |
| Outliers (%) | 0 | 0 | 0 | 0 | 0 | 100 | 0 |
| Excluding outliers (%) | 100 | 100 | 100 | 100 | 100 | 0 | 100 |

## 5. Zeros

The indicators read the analytics tables. A stored zero reaches analytics only if the system
setting **Include zero data values in analytics tables** (`keyIncludeZeroValuesInAnalytics`) is
on **and** the data element has **Store zero data values** (`zeroIsSignificant`), or its
aggregation type is an average (`JdbcAnalyticsTableManager`, 2.41-2.43). The setting is off by
default. Check it: `GET /api/systemSettings?key=keyIncludeZeroValuesInAnalytics`.

Effect when zeros are left out: the completeness numerator counts **non-zero** values only. Completeness drops, and
consistency and outlier metrics quietly compute over the non-zero reporters only, with ratios
that still look plausible. Elements with aggregation type Average are not affected. Predictors
are not affected (they read stored values directly).

This matters for variables where zero is a normal report (stock-outs, notifiable diseases, HIV
cascade). Two options:

1. Turn on **Include zero data values in analytics tables** (and *Store zero data values* on the
   element). All metrics then count zero reporters. The setting is global: it grows the
   analytics tables (check the volume of stored zeros first), needs a full analytics rebuild,
   and can change any other indicator that distinguishes zero from blank.
2. Keep a **predictor for the completeness numerator**: output element plus predictor with
   generator `if( isNotNull(#{DE_UID}), 1, 0)`, the data's period type, the collection level
   with `DESCENDANTS`, all sample counts 0. Use the output element as numerator. Consistency
   and outlier metrics still see non-zero reporters only; say so in their descriptions.

For most variables, the practical choice is to assess completeness only for elements that
almost every facility reports as > 0, and say that in the description.

Quick check: compare the completeness numerator for a recent month with the count of stored
values for that element and month (`/api/dataValueSets` or SQL). A material gap means zeros
are being excluded.

## 6. Other period types and layouts

**Period must be on rows or columns.** An indicator that uses `periodOffset` cannot be queried
with the period as a filter: analytics answers HTTP 409 "Periods as filter not supported with
Indicator with period offset" (2.43.2.1). This affects the consistency indicator in single-value
charts and in pivots with the period in the filter. Put the period on rows or columns (a
single-value chart with one period on columns works), and query the API with
`dimension=pe:...`, not `filter=pe:...`.


**Longer periods than the data's.** A subExpression is evaluated per query period, so a monthly
metric in a quarterly or yearly layout is computed on quarterly or yearly totals: wrong values,
not blanks (outliers 67 % instead of 17 % in a quarter; consistency becomes "last 12 quarters").
The expressions above therefore carry the **period guard** `if([days] <= 31, 1, 0)` on every
denominator that contains a subExpression, and completeness counts values instead. Result,
verified against SQL on real data (Sierra Leone, Lao; 2.41.11, 2.42.7.1, 2.43.2.1):

| Indicator | In the data's period type | In longer periods (quarter, half-year, year, financial year) |
|---|---|---|
| Completeness, COUNT form | value | value: pooled reports / pooled expected reports |
| Completeness, "any disaggregation" | value | no value |
| Outliers (%), excluding outliers (%), outlier values, consistency | value | no value |

For an annual review of outliers, use a pivot of the months. Composite DQ indices (weighted sums
of `N{...}` indicators) read a blank component as 0: put the same guard on the index's
denominator, otherwise it shows a wrong low value.

Configurations made with the Configuration Tool 1.0.x lack the guard and use the subExpression
completeness numerator; the tool (1.1.0+) offers **Update expressions** on such cards. It
rewrites the indicators in place, so dashboards keep working.

The Configuration Tool 1.1.0+ adapts the windows and the guard to the data set's period type:

| Period type | Threshold window | Consistency window | History probe | Guard |
|---|---|---|---|---|
| Monthly | previous 12 months | last 12 months | 12–24 months back | `[days] <= 31` |
| Quarterly | previous 8 quarters | last 4 quarters | 4–8 quarters back | `[days] <= 92` |

Weekly and other period types are not supported by the tool. Weekly data is mostly surveillance
(IDSR), where a spike is an outbreak signal rather than a data error, and its low counts make the
modified z-score flag many values (MAD = 0 in 20 % of thresholds and 10.6 % of values flagged on
Lao IDSR data; mean + 3 SD flagged 2.7 %).

**Attribute combinations and outliers.** The threshold predictor writes one threshold per
attribute option, and the outlier indicators add values and thresholds across options. While all
options report every period, the total is fine. When an option stops (partner handover) or
reports irregularly, its threshold continues for up to 12 periods and is added to the others:
outliers in the total are missed (threshold 243 instead of 118). View the outlier indicators **by
attribute option** (category as dimension or filter) to find them; verified on 2.41-2.43. On 2.42+, a newly created attribute category can take two analytics runs before it gets an
analytics column: in our tests the first run after creating it never added the column, even with a
cache clear just before; a cache clear followed by a second run did. Until then per-option queries
return nothing (PostgreSQL) or HTTP 500 "Unknown column" (Doris).

## 7. Scheduling

- The threshold predictor needs a scheduled **predictor job** (one job for the predictor group;
  the tool maintains the group "DQ - Data quality predictors (thresholds)"). Threshold
  predictors have no ordering constraints between them.
- The **analytics table job** must run **after** it. Put both in a **job queue** (Scheduler
  app → New queue): predictor job first, analytics second, at night.
- Completeness and consistency indicators need only analytics.
- Add the validation rule monitoring job at the end if validation notifications are used.

## 8. Legacy predictor configurations

The earlier guide and tool built each metric from chains of up to 8 predictors and 8
intermediate data elements (about 20 objects per variable). Facts to tell users:

- They keep working on 2.41–2.42 and give the same aggregated values. No urgency there.
- On **2.43** (DHIS2-21966; still present in 2.43.2.1: 0 predictions against 767 with `DESCENDANTS`), predictors with org units providing data set to "at selected
  level(s) only" (`SELECTED`) silently produce nothing. Sign: consistency and outlier values
  stop appearing for new periods after the upgrade, while thresholds continue (the old tool
  already used `DESCENDANTS` for the threshold predictor only).
- To check an instance: compare the newest period with values from these predictors with the
  upgrade date. Values from before the upgrade stay; nothing new is added. (Root cause: on 2.43 a
  `SELECTED` predictor finds only data stored on the running user's own org units.)
- Workaround: change the affected predictors to `DESCENDANTS`
  (`organisationUnitDescendants`). Durable fix: remove the old set and re-create it with the
  Configuration Tool (the stored predictor values are then replaced by query-time indicators).
- Legacy metrics are stored facility-month flags and counts, so they sum correctly over quarters
  and years: annual reviews built on them show pooled values. The current indicators show no
  value there (section 6). Before replacing a legacy set, find favourites that use its
  indicators in quarterly or yearly layouts, and tell their owners.
- Legacy chains also need ordered jobs (threshold predictor first, then the others, then
  analytics). Stored values go stale when source data is edited, and facilities that stop
  reporting keep their last predictions.

Find them: `GET /api/predictors?fields=id,name,organisationUnitDescendants,output[name]&filter=organisationUnitDescendants:eq:SELECTED&paging=false`.

Differences users will notice after migrating (expected, not errors): explicit 0% rows where the
old predictors stored nothing; slightly higher outlier percentages (non-reporting facilities no
longer count as non-outliers); blank outlier values in a facility's first months (the old tool
showed 100%); blank consistency for facilities in their first year.

## 9. Verifying a configuration

On a disposable instance (see `dhis2-test-instances`):

1. Validate every numerator and denominator with `/api/expressions/description`.
2. Run the threshold predictor for the periods you want to check:
   `POST /api/predictors/<id>/run?startDate=2025-01-01&endDate=2026-06-30` (or the predictor
   group job). `POST /api/predictors/run` without an id runs **every** predictor on the
   instance; don't use it outside a disposable instance. Then run analytics covering those
   years **plus the history window** (24 months back for consistency).
3. Pick 2–3 facilities. Compute the expected threshold by hand from their last 12 stored values
   (median and MAD, skipping missing months) and compare it with the predicted value.
4. Query the five indicators at facility level for a month and at district level, and check
   them against a count from raw data values (`/api/dataValueSets` or SQL): facilities with a
   value, facilities with all 12 months, values above the threshold.
5. Check a facility in its first months of reporting: outlier indicators must be blank, not 100%.
6. Bypass the analytics cache when re-checking (`POST /api/maintenance/cacheClear`).
7. Run analytics for the whole range you query, without skip flags you have not tested
   (`POST /api/resourceTables/analytics?lastYears=<n>`, then poll `/api/system/tasks/ANALYTICS_TABLE/<id>`
   until it is completed). In one eval run on 2.43.2.1, a run with `lastYears=3` and the
   event/enrollment tables skipped left the aggregate data empty until a plain `lastYears=5` run.
   After any analytics run, check that the source data element itself returns values before
   you judge the indicators.
