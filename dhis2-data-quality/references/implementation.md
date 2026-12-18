# Making data quality work routine

Functions are not used just because they exist. This covers dashboards, notifications,
minimum standards, SOPs, scheduling and the external tools.

Contents: 1. Dashboards · 2. Minimum standards · 3. SOPs · 4. Scheduling ·
5. Tools: what to recommend · 6. Supervision

## 1. Dashboards

The main way to push DQ analysis to users. Plan them by:

- **Core variables.** Configured metrics cost 13-15 objects and a share of the nightly predictor jobs per variable, so pick a deliberate
  set: the core indicators recommended in the WHO DQA toolkit for the programmes concerned,
  plus national priority indicators. Take the list from the current WHO DQA material rather
  than from memory.
- **Operational vs analytical.** Facility and district users need lists: facilities not yet
  reported this period, specific outlying values. National analysts need proportions: reporting
  rate trends, % of values that are outliers, % of the total unaffected by outliers.
- **User groups.** Level (national, region, district, facility) × health area. Share
  dashboards with user groups, not as public. A district malaria focal point belongs to both
  the "district" and the "malaria" groups.
- **Relative org units and periods** (user org unit, last 12 months) so one dashboard serves
  every district.

A typical national-to-district DQ dashboard per core variable:
- Line charts, last 12 months: data set reporting rate; facilities consistently reporting.
- Single values for the last month: data element completeness; consistency.
- Tables by sub-unit for the last month with a legend (completeness bands).
- Scatter plot of related variables (ANC 1 vs ANC 4) with outlier detection.
- Year-over-year line chart.
- Outlier table for the last 3–6 months.
- Configured outlier metrics: % outliers trend; outlier values pivot by facility.

The configured metrics also work in quarterly and annual layouts, as pooled shares of
facility-months, once past periods are backfilled (`metrics.md` sections 7 and 10). Older
query-time configurations work only in their own period type (`metrics.md` section 12).
Denominator and external consistency checks change at most yearly and belong on a separate
annual review dashboard, not the routine one.

Limits of DHIS2 configuration alone: validation violations cannot be charted, and outlier
counts across whole data sets are not stored. The Data Quality Workbench fills that gap
(section 5).

## 2. Minimum standards (HISP Centre)

**Data entry**
- Validation rules for every data set in use, covering all elements with a sound logical
  relationship (toolkit rule sets as reference).
- Min-max values for data sets in routine use for at least a year with reasonable completeness,
  generated with a method other than the built-in generator.

**Dashboards and indicators**
- Data element completeness, facilities consistently reporting and the outlier metrics for at
  least the high-priority indicators (Configuration Tool or manual).
- DQ dashboards for all user groups, according to their needs.

**User roles and access**
- The Data Quality app for everyone who enters, validates or analyses data.

**Other**
- Data Quality Annual Report app installed and configured for the annual review.
- Validation rule notifications considered case by case (not part of the minimum), with email
  or SMS configured if used.

**Training, job aids and SOPs**
- Training material and job aids cover the DQ functions.
- SOPs for data quality exist and are available to users, as a dedicated SOP or embedded in
  data collection and analysis SOPs.

## 3. SOPs

An SOP says **who** does **what**, **when** and **how**. At minimum:
- What to do with a validation or min-max warning during entry (check the source document;
  never change a value only to clear a warning).
- Reporting deadlines and review deadlines per level.
- The review steps at facility, district, region and national level, and which dashboard each
  uses.
- What to do when a wrong value or outlier is found at each level: who corrects it, with what
  evidence, and how the correction is recorded (comment, follow-up flag, audit).

The toolkit links a DQ SOP template (Google Doc) as a starting point.

## 4. Scheduling

Scheduler app:
- **Job queue** at night: threshold predictor job → flag predictor job (configured DQ
  metrics) → analytics table job → (optional) monitoring job for validation notifications. A
  queue starts each job when the previous one finishes without failing; a failed job stops
  the rest. Each Predictor job needs its own schedule (`E7000`). Relative start windows, which
  org units the jobs write for and backfill of past periods: `metrics.md` section 10.
- The analytics job has an **outlier step** that builds the data for outlier tables. On large
  databases it can take about as long as the aggregate tables. If the nightly job would run
  into working hours, set *Skip outliers* in the nightly job and run a separate analytics job
  with outliers weekly.
- The Data Quality Workbench `dq-monitor` runs **outside** DHIS2 (cron on its server). Its
  output is data values, so time it to finish before the analytics job.
- Older predictor chains need their predictor jobs in order (threshold first) in the same
  queue.
- **Predictor jobs on 2.43 (2.43.0 to at least 2.43.3)**: a job or group run with several
  predictors stops after the first predictor that writes values. The others fail with `could
  not initialize proxy ... no Session`, and the job still ends `COMPLETED` (not on 2.41 or
  2.42; DHIS2-22657). Use one PREDICTOR job per predictor in a queue, or a script
  that runs each predictor, and check job progress
  (`GET /api/jobConfigurations/<id>/progress`) for `ERROR` items. This applies to every
  predictor job, not only the DQ metrics.
- Time every job on a test server with a copy of production before you set the schedule.

## 5. Tools: what to recommend

Check maturity and maintenance before recommending any of these, and prefer core DHIS2
functions where they do the job.

| Tool | What it is | Use for |
|---|---|---|
| Data Quality app (core) | Validation analysis, outlier detection, follow-up | Ad hoc review by DQ staff |
| Data Visualizer (core) | Reporting rates, outlier tables (2.41+), scatter, year-over-year | Dashboards |
| Data Quality Configuration Tool (`dhis2-utils/tool-dq-helper`) | DHIS2 app; generates the configured metrics (4-5 predictors, 4-5 data elements, 5 indicators per variable); 2.41+; monthly and quarterly data sets | Core variable metrics |
| Data Quality Workbench (`dhis2-utils/tool-dq-workbench`) | Python tool: web interface (no login) + scheduled `dq-monitor` command. Stores counts of outliers (per data set) and validation violations (per rule group) as data values; generates min-max values; stores daily snapshots of integrity check results | Trends in counts on dashboards; min-max generation |
| Tracker Validation Tool (`dhis2-utils/tool-tracker-validation-generator`) | DHIS2 app, experimental; generates program rules for dates and numbers | Tracker validation baselines |
| Data Quality Annual Report app (App Hub) | Annual DQ report | Discrete (annual) review |
| WHO Data Quality Tool | Legacy app, no longer maintained | Do not install; migrate users |
| Supervision App (web and Android) | Plans and records DQ supervision visits | Fixing at source |

Workbench details that affect advice:
- Validation counts are per **validation rule group** and stored against each violation's
  period, so a monitoring group must not mix period types.
- On **2.43+**, DHIS2 rejects the whole import if any target org unit is not assigned to the
  data set of the count data elements, or is closed for the period. Assign that data set to all
  monitored org units, or set an **aggregation level** on validation rule stages (for example
  district). Outlier stages store at the facility and have no aggregation level.
- Min-max stages run only from the web interface, not in `dq-monitor`.
- The web interface has no login: own computer or trusted network only.

WHO Data Quality Tool migration map: completeness and timeliness → Data Visualizer and the
configured metrics; outliers → outlier table, Data Quality app, configured outlier metrics;
consistency of related data and dropout → Data Visualizer; year-over-year → Data Visualizer;
annual report → Data Quality Annual Report app.

## 6. Supervision

DQ supervision visits verify reported data against source documents (registers) and give
feedback. The Supervision App (web and Android) supports planning (direct, performance-based
or random scheduling), the visit form, and a dashboard of results. Recommend performance-based
selection: facilities with low completeness or many outliers get visited first.
