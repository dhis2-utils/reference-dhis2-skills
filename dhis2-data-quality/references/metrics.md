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
| Data element completeness (%) | 100 × org units reporting a value / expected reports | 1 indicator |
| Facilities consistently reporting (%) | 100 × facilities reporting in *all* of the last 12 months / facilities with reporting history reporting in *any* of them | 1 indicator |
| Values that are outliers (%) | 100 × values above the threshold / assessable values | 3 indicators + 1 predictor + 1 data element, shared by the three outlier rows |
| Excluding outliers (%) | 100 × sum of non-outlier values / sum of assessable values | (shared) |
| Outlier values | The value when above the threshold, blank otherwise | (shared) |

Total per variable: **5 indicators, 1 predictor, 1 data element.**

How it works: `subExpression(...)` is evaluated **per org unit and period at the level where
data is registered**, before aggregation over time and up the hierarchy. A data element inside a
subExpression without a COC means the facility total across all disaggregations.
`#{DE}.periodOffset(-n)` reads the value *n* periods before the period being evaluated.

Requirements and limits:
- DHIS2 2.41+ (subExpression with several data elements and `periodOffset` was backported to
  2.40.2). Validate an expression with `GET /api/expressions/description?expression=<urlencoded>`:
  the body says `"status": "OK"` and `"message": "Valid"`, or names the problem (HTTP 200
  either way).
- Not supported on the experimental Doris analytics backend (subExpression generates
  PostgreSQL-specific SQL, DHIS2-21793).
- Indicators are not annualised. Percentages use a Percentage type (factor 100).
- Query cost is small for monthly charts and single values. Large facility × month pivots of the
  outlier indicators can take seconds on big databases.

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

| Approach | Numerator |
|---|---|
| No disaggregation | `subExpression( if( isNotNull(#{TWWbtMMWD51}), 1, 0))` |
| One COC as proxy (e.g. BCG < 1 year) | `subExpression( if( isNotNull(#{TWWbtMMWD51.JKuWbG5bWAu}), 1, 0))` |
| Any COC counts | `subExpression( if( isNotNull(#{TWWbtMMWD51}), 1, 0))` |
| All COCs must have a value | `subExpression( if( isNotNull(#{TWWbtMMWD51.JKuWbG5bWAu}) && isNotNull(#{TWWbtMMWD51.UIQxmxgioxH}), 1, 0))` |
| Count each COC with a value | `subExpression( if(isNotNull(#{TWWbtMMWD51.JKuWbG5bWAu}),1,0) + if(isNotNull(#{TWWbtMMWD51.UIQxmxgioxH}),1,0))`, with denominator × number of COCs |

The Configuration Tool supports the first three.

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
```

Write out every term; there is no loop syntax. The windows overlap at −12, so a facility that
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
| Org units providing data | **`DESCENDANTS`** (works everywhere; `SELECTED` produces nothing on 2.43.0–2.43.1) |
| Sequential sample count | 12 (monthly); annual sample count 0; sequential skip count 0 |
| Generator, modified z-score (recommended, k = 3.5) | `median(#{DE}) + 3.5 * (median(greatest(#{DE} - median(#{DE}), median(#{DE}) - #{DE})) / 0.6745)` with missing value strategy **`SKIP_IF_ANY_VALUE_MISSING`** |
| Generator, mean + k·SD (k 2.0–4.0) | `avg(#{DE}) + (3.0 * stddevPop(#{DE}))` with **`SKIP_IF_ALL_VALUES_MISSING`** |

Why these settings:
- Modified z-score: median and MAD are barely moved by the outliers you want to detect. With
  mean + SD, one outlier of 4,243 in a facility that normally reports ~200 pushes next month's
  threshold to ~3,900 and hides any smaller repeat error. The modified-Z threshold stays ~250.
- `SKIP_IF_ANY_VALUE_MISSING` is required for the nested `median()`: otherwise missing months are
  filled with 0 and the MAD is wrong. Months without data are then left out of the window.
- If all 12 values are identical, MAD = 0 and any increase is an outlier. Use mean + SD for
  such flat series. DHIS2's built-in outlier tools share this property.

Thresholds appear in analytics only after a predictor run **and then** an analytics run.

### Outlier indicators

`#{DE}` is the assessed element (or one COC of it), `#{THR}` the threshold element.

**Values that are outliers (%)**, Percentage
```
Numerator:   subExpression(if(isNotNull(#{DE}) && isNotNull(#{THR}), if(#{DE} > #{THR}, 1, 0), 0))
Denominator: subExpression(if(isNotNull(#{DE}) && isNotNull(#{THR}), 1, 0))
```

**Excluding outliers (%)**, Percentage
```
Numerator:   subExpression(if(isNotNull(#{DE}) && isNotNull(#{THR}), if(#{DE} <= #{THR}, #{DE}, 0), 0))
Denominator: subExpression(if(isNotNull(#{DE}) && isNotNull(#{THR}), #{DE}, 0))
```

**Outlier values**, indicator type with **factor 1** (a Percentage type shows 8 as 800)
```
Numerator:   subExpression(if(isNotNull(#{DE}) && isNotNull(#{THR}), if(#{DE} > #{THR}, #{DE}, 0), 0))
Denominator: subExpression(if(isNotNull(#{DE}) && isNotNull(#{THR}), if(#{DE} > #{THR}, 1, 0), 0)).aggregationType(MAX)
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

The indicators read the analytics tables. For data elements with aggregation type Sum,
analytics leaves out stored zeros unless the system setting **Include zero data values in
analytics tables** (`keyIncludeZeroValuesInAnalytics`) is on. It is off by default. Check it:
`GET /api/systemSettings/keyIncludeZeroValuesInAnalytics`.

Effect: `isNotNull(#{DE})` counts facilities with a **non-zero** value. Completeness drops, and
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


The expressions above are monthly. `periodOffset` follows the period type of the **query**: a
monthly metric in a quarterly or yearly layout silently becomes "last 12 quarters/years". Use
the metrics in layouts of their own period type only, and say so in dashboard descriptions.

The Configuration Tool 1.1.0+ adapts the windows to the data set's period type:

| Period type | Threshold window | Consistency window | History probe |
|---|---|---|---|
| Monthly | previous 12 months | last 12 months | 12–24 months back |
| Quarterly | previous 8 quarters | last 4 quarters | 4–8 quarters back |
| Weekly (all weekly types) | previous 52 weeks | last 12 weeks | 12–24 weeks back |

Other period types are not supported by the tool.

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
- On **2.43 (as of 2.43.1)**, predictors with org units providing data set to "at selected
  level(s) only" (`SELECTED`) silently produce nothing. Sign: consistency and outlier values
  stop appearing for new periods after the upgrade, while thresholds continue (the old tool
  already used `DESCENDANTS` for the threshold predictor only).
- Workaround: change the affected predictors to `DESCENDANTS`
  (`organisationUnitDescendants`). Durable fix: remove the old set and re-create it with the
  Configuration Tool (the stored predictor values are then replaced by query-time indicators).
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
