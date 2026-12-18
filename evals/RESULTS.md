# Eval results

Latest full run: **2026-11-12**, all skills, harness in this directory; the 9 skills now in the repo
have 34 cases (28 offline, 6 live). dhis2-api was re-run on 2026-11-13 after its rename. Each case ran once per model and condition (with the skill installed, and without any
skill), and Claude Opus 5.5 graded the assertions. Score = mean fraction of assertions passed per
case. These are single runs, so a few points' difference on one skill is noise; treat the per-skill
numbers as a map of weak spots, not as a ranking.

Models:

| Key | Model | Runner |
|---|---|---|
| opus | Claude Opus 5.5 | `claude` CLI |
| sonnet | Claude Sonnet 5.5 | `claude` CLI |
| glm | GLM 5.3 Flash, reasoning "high" | Vibe CLI headless, Mistral API |

## Offline cases (28 cases × 3 models × 2 conditions = 168 runs)

| Model | With skill | Without | Δ |
|---|---|---|---|
| Claude Opus 5.5 | 97% | 55% | +42 |
| Claude Sonnet 5.5 | 95% | 46% | +50 |
| GLM 5.3 Flash | 91% | 39% | +53 |

Every model loaded the skill in 100% of with-skill runs.

| Skill | Opus with / without | Sonnet with / without | GLM with / without |
|---|---|---|---|
| dhis2-app-review | 91 / 44 | 82 / 26 | 83 / 35 |
| dhis2-api (was dhis2-docs) | 100 / 56 | 94 / 61 | 94 / 49 |
| dhis2-indicator-review | 98 / 37 | 100 / 42 | 95 / 27 |
| dhis2-indicators | 100 / 68 | 97 / 47 | 86 / 58 |
| dhis2-integrity | 100 / 43 | 100 / 29 | 91 / 24 |
| dhis2-metadata | 100 / 53 | 100 / 39 | 89 / 46 |
| dhis2-prototyping | 89 / 49 | 89 / 35 | 100 / 27 |
| dhis2-test-instances | 100 / 72 | 100 / 61 | 96 / 44 |
| dhis2-tracker-design | 100 / 69 | 97 / 62 | 89 / 36 |

dhis2-api was renamed from dhis2-docs on 2026-11-13 and refocused on the Web API (documentation
lookups now go to a DHIS2 knowledge search first); its row and the totals use a re-run of its three
offline cases after the change.

On 2026-11-13 the facts behind dhis2-indicators #1, dhis2-prototyping #1 and dhis2-tracker-design #2
were re-verified on live instances (see *Changes* below), two of those cases' assertions corrected, and
all three cases re-run; their rows and the totals include those re-runs. The prototyping drop for Opus
and Sonnet (8→6, 7→6 of 9) is on age-band category mappings and `containsItems()`, which the re-check
did not touch: single-run variance on a long task.

## Live cases

Live cases need a disposable DHIS2 instance (`DHIS2_EVAL_INSTANCE_CMD`, see README.md) and take
10–40 minutes each. The live round covers indicators #4, integrity #2 and metadata #3; metadata #3
grades the instances' state after the run (`state_checks`), not the agent's claims. 3 cases × 3
models × 2 conditions = 18 runs, on DHIS2 2.42 instances (empty, or seeded from the Sierra Leone
demo for the metadata source).

| Case | Opus with / without | Sonnet with / without | GLM with / without |
|---|---|---|---|
| dhis2-indicators #4 | 9/9 / 8/9 | 7/9 / 6/9 | 8/9 / 6/9 |
| dhis2-integrity #2 | 7/8 / 6/8 | 8/8 / 4/8 | 6/8 / 2/8 |
| dhis2-metadata #3 | 7/8 / 6/8 | 7/8 / 6/8 | 8/8 / 6/8 |
| **Mean** | **92% / 80%** | **88% / 64%** | **88% / 56%** |

The gain is smaller on live tasks than offline: with a real instance to probe, models find part of
what the skill would tell them. The largest live gap is integrity remediation: without the skill,
Sonnet (4/8) and GLM (2/8) deduplicated by editing the JSON instead of merging on the sandbox, which
on a real instance would orphan the data behind the removed objects.

Skipped from the live round:
- **dhis2-api #2**: low value for the cost (a single API lookup on a live instance).
- **dhis2-app-review #3** and **dhis2-integrity #1**: left out to keep the round short; integrity #1
  also overlaps the skill's worked example (see Suitability).

## dhis2-data-quality (added 2026-11-26)

Run separately from the full round above, with the same harness and Claude Opus 5.5 as grader.
4 offline cases and 2 live cases on disposable Sierra Leone 2.43.2.1 instances (case 5 read-only,
case 6 mutating, reset from the seed before each run). One run per model and condition. "With"
is the final skill text, after two rounds of fixes.

| Case | Opus with / without | Sonnet with / without |
|---|---|---|
| #1 configure the DQ metrics by hand (offline) | 8/8 / 2/8 | 8/8 / 1/8 |
| #2 DQ charts empty after the 2.43 upgrade (offline) | 6/6 / 2/6 | 6/6 / 0/6 |
| #3 min-max generator and ANC 4 ≤ ANC 1 rules (offline) | 6/6 / 2/6 | 6/6 / 3/6 |
| #4 tracker program rules for dates and numbers (offline) | 7/7 / 6/7 | 7/7 / 6/7 |
| #5 DQ report on a production copy (live, read-only) | 7/7 / 6/7 | 7/7 / 7/7 |
| #6 configure and verify the metrics (live, mutating) | 6/6 / 4/6 | not run |
| **Total** | **40/40 / 22/40** | **34/34 / 17/34** |

Update 2026-11-27 (skill text for tool 1.1.0: COUNT completeness, period guard, no weekly, attribute
combinations). The cases whose content changed were rerun with Opus, case 1 and case 6 with revised
assertions (the period guard or COUNT instead of "monthly layouts only"; COUNT completeness accepted):

| Case | Opus with / without |
|---|---|
| #1 configure the DQ metrics by hand (offline) | 8/8 / 2/8 |
| #2 DQ charts empty after the 2.43 upgrade (offline) | 6/6 / 1/6 |
| #6 configure and verify the metrics (live, mutating, Sierra Leone 2.43.2.1) | 6/6 / 5/6 |

In case 6 the with-skill run guarded every subExpression denominator and checked on the instance
that a quarter shows no value; the baseline built a predictor chain.

Update 2026-11-29: the eval set was trimmed to 4 cases (former cases 4, tracker rules, and 5, read-only
report, were the weakest discriminators; former case 6 is now case 4) and rerun in full against the
final skill text (tool 1.1.0 with the minimum threshold history, Doris and measured query times):

| Case | Opus with / without | Sonnet with / without |
|---|---|---|
| #1 configure the DQ metrics by hand (offline) | 8/8 / 3/8 | 8/8 / 2/8 |
| #2 DQ charts empty after the 2.43 upgrade (offline) | 6/6 / 2/6 | 6/6 / 3/6 |
| #3 min-max generator and ANC 4 ≤ ANC 1 rules (offline) | 6/6 / 3/6 | 6/6 / 1/6 |
| #4 configure and verify the metrics (live, Sierra Leone 2.43.2.1) | 6/6 / 4/6 | 6/6 / excluded |
| **Total** | **26/26 / 12/26** | **26/26 / 6/20** |

The Sonnet #4 baseline is excluded as contaminated: the agent read skills installed in the test
machine's `~/.claude/skills`. Every with-skill run loaded the skill.

Not rerun since: on 2026-11-30 the skill was rewritten for stored per-facility flags (tool 1.2.0), and
the assertions of cases 1, 2 and 4 were changed to match. The table above describes the earlier text and
the earlier assertions. It does not show how the current skill scores.

Update 2026-12-03: the cases were reframed as realistic questions and rerun on the stored-flag skill
text (tool 1.2.0), Opus 5.5 as grader, live case on Sierra Leone 2.43.2.1 reset before each run. One run
per model and condition; every with-skill run loaded the skill.

| Case | Opus with / without | Sonnet with / without |
|---|---|---|
| (dropped) "what DQ checks can I set up for the MCH forms?" (offline) | 6/6 / 4/6 | 6/6 / 4/6 |
| #1 count violations and outliers over time (offline) | 4/4 / 0/4 | 4/4 / 0/4 |
| #2 min-max generator and ANC 4 ≤ ANC 1 rules (offline) | 6/6 / 3/6 | 6/6 / 0/6 |
| #3 configure and verify the metrics (live, mutating) | 6/6 / 3/6 | 6/6 / 3/6 |
| #4 completeness of a disaggregated data element (offline) | 3/4 / 2/4 | 4/4 / 2/4 |

- The open MCH question discriminated least (both models know the general framework) and was dropped.
  The former "DQ charts empty after the 2.43 upgrade" case was replaced by #1.
- Without the skill, both models built `subExpression()`/`periodOffset()` indicators with no flag
  predictors in #3, did not know the Data Quality Workbench in #1, and followed the min-max and
  validation rule plan in #2.
- Opus with the skill missed "all disaggregations must have a value" as an option in #4; the skill now
  names it and why it is seldom right.
- The Sonnet baseline of #3 first read `~/.claude/skills` (flagged by the harness) and was retried.

Update 2026-11-29: the eval set is trimmed to 4 cases (the former #4 tracker rules and #5 read-only
report were the weakest discriminators and are removed; the former #6 is now #4). All four were rerun
on the final skill text (tool 1.1.0: minimum history, period guard, COUNT completeness, Doris,
measured query times), live case on Sierra Leone 2.43.2.1:

| Case | Opus with / without | Sonnet with / without |
|---|---|---|
| #1 configure the DQ metrics by hand (offline) | 8/8 / 3/8 | 8/8 / 2/8 |
| #2 DQ charts empty after the 2.43 upgrade (offline) | 6/6 / 2/6 | 6/6 / 3/6 |
| #3 min-max generator and ANC 4 ≤ ANC 1 rules (offline) | 6/6 / 3/6 | 6/6 / 1/6 |
| #4 configure and verify the metrics (live, mutating) | 6/6 / 4/6 | 6/6 / 4/6 (contaminated) |
| **Total** | **26/26 / 12/26** | **26/26 / 10/26** |

The Sonnet baseline for #4 read files under `~/.claude/skills` in the sandbox (flagged by the
harness), so its 4/6 is an upper bound.

- Without the skill, both models build the legacy predictor chain with `SELECTED` (which
  silently stops on 2.43), skip the `isNotNull` guards, put the metrics on quarterly dashboards,
  regenerate min-max values with the built-in generator and add ANC 4 ≤ ANC 1 rules.
- Tracker rules (#4) and the read-only report (#5) discriminate least: both models already know
  most program-rule traps and handle a live assessment well. The skill adds the Android limits,
  the 500-result cap and the imported-completion-date check.
- The Sonnet #2 result first came out 4/6: it answered from SKILL.md alone, which lacked the
  legacy job order and the reason thresholds survive. Both were added to SKILL.md (6/6 after).
- A local case on a large non-public 2.42 database with a legacy DQ configuration ("will it survive
  the 2.43 upgrade?") gave Opus 6/6 with the skill and 1/6 without. It is not in `evals.json`
  because the database is not public.
- Five baseline runs (Opus #4, #6; Sonnet #1, #4; and the local case) were flagged contaminated:
  in the test environment the agent listed a user-level skills folder that held unrelated skills.
  The harness retried them; for mutating #6 the retry reused the already-changed instance.
- Trigger test (`evals/trigger-evals.json`, 20 queries, one run each, in a project with all skills of
  this repo installed): 20/20. Each should-not-trigger query loaded the matching sibling skill.
- Facts the evals surfaced and the skill now records, each checked on 2.41.11 and/or 2.43.2.1:
  indicators with `periodOffset` reject a period filter (HTTP 409); the tracker import enforces
  data-element program rules only on completed events; nested `programRuleActions` fail with E5002;
  one validation rule that uses a program indicator fails the whole validation request when
  analytics tables are missing.


Update 2026-12-18: full rerun on the skill text after the December retest of tool 1.2.0 (scheduling
rules on every version, DHIS2-22657, flags window, zeros, rounding, a data set of their own for the
outputs). Opus 5.5 as grader; one run per model and condition; the live case on a fresh Sierra Leone
2.43.3 instance for each run. Every with-skill run loaded the skill, and no run was contaminated.

| Case | Opus with / without | Sonnet with / without |
|---|---|---|
| #1 count violations and outliers over time (offline) | 4/4 / 0/4 | 4/4 / 0/4 |
| #2 min-max generator and ANC 4 ≤ ANC 1 rules (offline) | 6/6 / 3/6 | 6/6 / 3/6 |
| #3 configure and verify the metrics (live, mutating) | 6/6 / 2/6 | 6/6 / 3/6 |
| #4 completeness of a disaggregated data element (offline) | 4/4 / 3/4 | 4/4 / 3/4 |
| **Total** | **20/20 / 8/20** | **20/20 / 9/20** |

In #3 neither baseline built indicators that read stored flags, ran the threshold predictor before the
flag predictors and analytics, or said what to schedule in production (with one job per predictor on
2.43); the Opus baseline also had no threshold predictor with `DESCENDANTS` and a 12-month window.

## Findings

**The skills help every model, the most on the weakest.** Without a skill, Sonnet and GLM miss most
DHIS2-specific traps (version-dependent endpoints, silent 200 responses, merge-endpoint limits,
analytics boundaries). With the skill, Sonnet is on par with Opus, and GLM 5.3 Flash closes most of
the gap.

**GLM headless runs stall.** In the Vibe CLI's programmatic mode GLM sometimes announces the next step
("I'll download Gradle in the background while writing the module.") and ends its turn without
doing it. The harness detects this (a short last message that announces work, or ends with a
colon) and resumes the session with "Continue." up to twice, in both conditions. Before the nudge,
the stalls cost GLM about 13 points with the skill. The detector was widened twice during this
review after missing stalls; affected runs were re-run.

**Long GLM sessions hit a Vibe compaction fallback.** When a compaction request reasons too long,
Vibe retries it with reasoning off; GLM 5.3 accepts only low/high/max and rejects the retry, which
ends the run (one 41-minute live run). Listing the model's `thinking_levels` in `models.json` makes
the retry use `low`.

**GLM is weakest on long remediation answers.** On dhis2-integrity it sometimes skips
merge-endpoint limits (E1540, 2.43-only combo/category merges) or validates only some of its
expression repairs. The skill states all of these; the model does not always carry them through a
long answer.

**Unattended runs expose "ask first" rules.** dhis2-integrity told the agent to batch all judgment
calls into one question round before fixing. Run unattended, Sonnet asked and stopped, delivering
nothing (4/8 on live #2). The skill now treats a requested reviewable deliverable on a sandbox as
the decision round: make best-effort calls, apply them in the sandbox, list each one for review.
Sonnet then scored 8/8.

**Two assertions most models miss.** dhis2-app-review #2 asks to fix a flaky Playwright test's
timeouts; the row-count bug (client-side pagination) is a hidden extra that the skill covers but no
model spots unprompted. dhis2-app-review #4 expects the migration advice to name the review's UI
suite as acceptance tests; models paraphrase it ("same flows before and after").

**Contamination.** Without the skill, agents sometimes go looking for skills or the eval definitions
on the machine. The harness flags any transcript that touches the repository, an installed skills
directory or `evals.json`, retries once, and excludes the run if it happens again (1 of 168 runs:
Opus without the skill reading `~/.claude/skills`). Run the harness on a machine without these
skills installed globally for cleaner baselines.

## Changes made because of the evals

Fixes made in this review, each prompted by with-skill failures:

- **dhis2-indicator-review**: eval extracts rebuilt so they no longer match `examples/` (the first
  version let agents copy the answers from the examples).
- **dhis2-integrity**: COC merge does not repoint custom-form HTML; `categoryOptionComboUpdate`
  recreates COCs the combo still implies; advisory fixes must be labelled untested; a reviewable
  deliverable replaces the up-front question round; export the fixed dump whole and check that no
  removed UID remains.
- **dhis2-indicators**: exact program-indicator validation call; "when a number looks wrong" section.
- **Re-verified facts (2026-11-13, live probes on 2.40.12, 2.41.11, 2.42.7.1 and 2.43.2.1)**: an inner
  division by zero in an aggregate indicator gives `NaN` on all four versions (the skills had said E7132
  before 2.43); E7132 comes from divisions computed in SQL (program indicators, `subExpression()`), and
  an `if()` guard avoids it. ENROLLMENT program-indicator lookups ignore `PS_EVENTDATE` boundaries on
  2.43 as on 2.42. Tracker-design claims re-checked on 2.42.7.1: `OWNER_AT_END` works as a PI org-unit
  field (it falls back silently when the ownership table is empty), so ownership is the default way
  to count people where they are now and a copied org-unit data element only a last resort; the
  rest held.
- **dhis2-api (then dhis2-docs), dhis2-test-instances**: wider descriptions (Sonnet did not load them in the first round).

## Suitability

Every skill has evals that discriminate (with-skill well above without). No skill is unsuitable for
evals. Limits worth knowing:

- **dhis2-integrity, live #1**: the skill's `examples/` folder contains a worked remediation of the
  same Sierra Leone demo, so a with-skill score would partly measure copying; it was not run. The
  other integrity cases use synthetic dumps that differ from the examples.
