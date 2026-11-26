#!/usr/bin/env python3
"""Read-only data quality snapshot of one or more DHIS2 aggregate data sets.

Collects, for a fixed date range:
  - context: version, analytics state, DQ-related system settings, data set configuration
  - data recency: which periods in the range have any data value
  - reporting rates and on-time rates per sub-unit and period (needs analytics tables)
  - a completion-date check (are completion dates plausible, so timeliness means something?)
  - outliers (GET /api/outlierDetection), split by org unit and date range so that no call
    hits the result cap (system setting keyDataQualityMaxLimit, default 500)
  - validation rule violations (POST /api/dataAnalysis/validationRules, persist=false,
    notification=false), split the same way

Writes snapshot.json (everything) and snapshot.md (a summary to build a report from).
It never writes to the instance. Standard library only.

snapshot.json structure:
  context        version, lastAnalyticsTableSuccess, settings, resultCap
  range          start, end, root, level
  notes          warnings worth repeating in the report (stale data, timeliness, truncation)
  failedCalls    calls that failed; anything they cover is missing from the counts
  datasets[]     one entry per --dataset:
    meta             the data set (periodType, timelyDays, org unit count, elements)
    recency          periodsWithData, periodsWithout
    reporting        byUnit [{orgUnit, actual, expected, reportingRate}],
                     byUnitAndPeriod [{orgUnit, period, REPORTING_RATE, REPORTING_RATE_ON_TIME,
                     ACTUAL_REPORTS, EXPECTED_REPORTS}]   (null without analytics)
    completionDates  period, registrations, completedOnOrBeforePeriodEnd, medianDaysAfterPeriodEnd
    elementCompleteness (with --element-completeness) [{dataElement, name, orgUnitsWithValue,
                     actualReports, pct}] summed over the range
    outliers         algorithm, threshold, count, truncatedCalls, byUnit [[unit, n]],
                     values [{de, deName, coc, cocName, ou, ouName, pe, value, median|mean,
                     stdDev, absDev, zScore, lowerBound, upperBound, _unit}] (sorted by absDev)
  validation     group, rulesForDataSets, count, truncatedCalls, byRule [[rule, n]],
                 byUnit [[unit, n]], violations [{validationRuleId, validationRuleDescription,
                 organisationUnitId, organisationUnitDisplayName, periodId, leftSideValue,
                 operator, rightSideValue, importance, _unit}], allRulesCount

Example:
  python3 dq_snapshot.py --base-url https://dhis2.example.org --user admin --password district \
      --dataset BfMAe6Itzgt --start 2026-01-01 --end 2026-06-30 --out ./dq-snapshot

Credentials can also come from DHIS2_BASE_URL / DHIS2_USERNAME / DHIS2_PASSWORD, or a personal
access token from DHIS2_TOKEN.
"""
from __future__ import annotations

import argparse
import base64
import collections
import datetime as dt
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path


class Api:
    def __init__(self, base: str, user: str | None, password: str | None, token: str | None):
        self.base = base.rstrip("/")
        if token:
            self.auth = f"ApiToken {token}"
        else:
            self.auth = "Basic " + base64.b64encode(f"{user}:{password}".encode()).decode()
        self.calls = 0

    def _req(self, method: str, path: str, params=None, body=None, timeout=600):
        url = self.base + path
        if params:
            url += ("&" if "?" in url else "?") + urllib.parse.urlencode(params, doseq=True)
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(url, data=data, method=method)
        req.add_header("Authorization", self.auth)
        req.add_header("Accept", "application/json")
        if data is not None:
            req.add_header("Content-Type", "application/json")
        self.calls += 1
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                txt = r.read().decode()
                return r.status, (json.loads(txt) if txt.strip() else None)
        except urllib.error.HTTPError as e:
            txt = e.read().decode(errors="replace")
            try:
                return e.code, json.loads(txt)
            except ValueError:
                return e.code, {"message": txt[:500]}

    def get(self, path, params=None):
        return self._req("GET", path, params)

    def post(self, path, body):
        return self._req("POST", path, body=body)


def months_between(start: dt.date, end: dt.date) -> list[str]:
    out, y, m = [], start.year, start.month
    while (y, m) <= (end.year, end.month):
        out.append(f"{y}{m:02d}")
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return out


def period_end(pe: str) -> dt.date:
    y, m = int(pe[:4]), int(pe[4:6])
    nxt = dt.date(y + 1, 1, 1) if m == 12 else dt.date(y, m + 1, 1)
    return nxt - dt.timedelta(days=1)


def halve(start: dt.date, end: dt.date):
    mid = start + (end - start) // 2
    return (start, mid), (mid + dt.timedelta(days=1), end)


class Snapshot:
    def __init__(self, api: Api, args):
        self.api, self.a = api, args
        self.notes: list[str] = []
        self.cap = 500
        self.children_cache: dict[str, list[dict]] = {}
        self.ds_meta: list[dict] = []
        self.failed: list[str] = []
        self.bad_groups: collections.Counter = collections.Counter()
        self.group_mode = False

    # ------------------------------------------------------------------ helpers
    def children(self, ou: str) -> list[dict]:
        if ou not in self.children_cache:
            st, d = self.api.get(f"/api/organisationUnits/{ou}",
                                 {"fields": "children[id,name,level]"})
            self.children_cache[ou] = (d or {}).get("children", []) if st == 200 else []
        return self.children_cache[ou]

    def split_call(self, fetch, ou: dict, start: dt.date, end: dt.date, label: str):
        """Call fetch(ou_id, start, end) -> (status, rows); split by children, then by date range,
        until each call returns fewer rows than the cap. Returns (rows, truncated_calls)."""
        st, rows = fetch(ou["id"], start, end)
        if st != 200:
            msg = (f"{label}: HTTP {st} for {ou.get('name', ou['id'])} {start}..{end}: "
                   f"{str(rows)[:200]}")
            self.notes.append(msg)
            self.failed.append(msg)
            return [], []
        if len(rows) < self.cap:
            return rows, []
        if self.api.calls >= self.a.max_calls:
            return rows, [f"{ou.get('name', ou['id'])} {start}..{end} (call budget reached)"]
        print(f"  {label}: {ou.get('name', ou['id'])} {start}..{end} hit the cap of {self.cap}; "
              f"splitting (calls so far {self.api.calls})", file=sys.stderr, flush=True)
        kids = self.children(ou["id"])
        out, trunc = [], []
        if kids:
            # Values stored on the parent itself are not covered by its children; DQ data
            # is normally at the lowest level, so note it rather than double-query.
            for k in kids:
                r, t = self.split_call(fetch, k, start, end, label)
                out += r
                trunc += t
            return out, trunc
        if (end - start).days >= 27:
            for s, e in halve(start, end):
                r, t = self.split_call(fetch, ou, s, e, label)
                out += r
                trunc += t
            return out, trunc
        return rows, [f"{ou.get('name', ou['id'])} {start}..{end}"]

    def units(self, root: dict) -> list[dict]:
        """Org units at the split level under root (root itself if it is at or below it)."""
        if root.get("level", 1) >= self.a.level:
            return [root]
        st, d = self.api.get("/api/organisationUnits", {
            "filter": [f"path:like:{root['id']}", f"level:eq:{self.a.level}"],
            "fields": "id,name,level", "paging": "false"})
        return (d or {}).get("organisationUnits", []) or [root]

    def per_unit(self, fetch, root, start, end, label):
        rows, trunc = [], []
        for u in self.units(root):
            r, t = self.split_call(fetch, u, start, end, label)
            for x in r:
                x["_unit"] = u["name"]
            rows += r
            trunc += t
        return rows, trunc

    # ------------------------------------------------------------------ sections
    def context(self) -> dict:
        _, info = self.api.get("/api/system/info")
        info = info or {}
        settings = {}
        for k in ("keyDataQualityMaxLimit", "keyIncludeZeroValuesInAnalytics",
                  "keyAnalysisRelativePeriod"):
            st, v = self.api.get(f"/api/systemSettings/{k}")
            if st == 200 and isinstance(v, dict):
                settings[k] = v.get(k)
        try:
            self.cap = int(settings.get("keyDataQualityMaxLimit") or 500)
        except (TypeError, ValueError):
            self.cap = 500
        ctx = {
            "version": info.get("version"), "revision": info.get("revision"),
            "lastAnalyticsTableSuccess": info.get("lastAnalyticsTableSuccess"),
            "serverDate": info.get("serverDate"), "settings": settings, "resultCap": self.cap,
        }
        if not ctx["lastAnalyticsTableSuccess"]:
            self.notes.append("Analytics tables have never been generated: reporting rates and "
                              "indicators are unavailable. Outlier and validation analysis "
                              "read raw data and still work.")
        return ctx

    def datasets(self) -> list[dict]:
        out = []
        for ds in self.a.dataset:
            st, d = self.api.get(f"/api/dataSets/{ds}", {"fields": (
                "id,name,periodType,timelyDays,expiryDays,organisationUnits~size,"
                "dataSetElements[dataElement[id,name,aggregationType,zeroIsSignificant,"
                "valueType,categoryCombo[name,categoryOptionCombos~size]]]")})
            if st != 200:
                sys.exit(f"Data set {ds}: HTTP {st} {d}")
            st2, lv = self.api.get(f"/api/dataSets/{ds}", {"fields": "organisationUnits[level]"})
            levels = collections.Counter(o.get("level") for o in (lv or {}).get("organisationUnits", []))
            d["assignmentByLevel"] = dict(sorted(levels.items()))
            if len(levels) > 1:
                low = max(levels)
                extra = {k: v for k, v in levels.items() if k != low}
                self.notes.append(f"{d['name']}: also assigned to org units above level {low} "
                                  f"({extra}). Each adds expected reports; check that they really report.")
            out.append(d)
            self.ds_meta.append(d)
            if d.get("periodType") != "Monthly":
                self.notes.append(f"{d['name']}: period type {d.get('periodType')}. Recency "
                                  "and reporting-rate sections assume monthly periods.")
            if not d.get("timelyDays"):
                self.notes.append(f"{d['name']}: timelyDays is {d.get('timelyDays')}: a report "
                                  "is on time only if completed within 1 day after the period.")
        return out

    def recency(self, ds: dict, root: str, months: list[str]) -> dict:
        res = {}
        for pe in months:
            st, d = self.api.get("/api/dataValueSets", {
                "dataSet": ds["id"], "period": pe, "orgUnit": root, "children": "true",
                "limit": 1})
            res[pe] = bool(st == 200 and d and d.get("dataValues"))
        have = [p for p, v in res.items() if v]
        if not have:
            self.notes.append(f"{ds['name']}: no data values in the range. Pick periods "
                              "inside the data (copies and demos stop at their snapshot date).")
        return {"periodsWithData": have, "periodsWithout": [p for p, v in res.items() if not v]}

    def reporting(self, ds: dict, root: str, level: int, months: list[str], has_analytics: bool):
        if not has_analytics:
            return None
        items = [f"{ds['id']}.{m}" for m in ("REPORTING_RATE", "REPORTING_RATE_ON_TIME",
                                             "ACTUAL_REPORTS", "EXPECTED_REPORTS")]
        st, d = self.api.get("/api/analytics", {
            "dimension": [f"dx:{';'.join(items)}", f"pe:{';'.join(months)}",
                          f"ou:{root};LEVEL-{level}"],
            "displayProperty": "NAME", "skipMeta": "false"})
        if st != 200:
            self.notes.append(f"{ds['name']}: reporting-rate query HTTP {st}: {str(d)[:200]}")
            return None
        names = {k: v.get("name") for k, v in d["metaData"]["items"].items()}
        table = collections.defaultdict(dict)
        for dx, pe, ou, val in d.get("rows", []):
            table[(names.get(ou, ou), pe)][dx.split(".")[1]] = float(val)
        rows = []
        for (ou, pe), v in sorted(table.items()):
            rows.append(dict(orgUnit=ou, period=pe, **v))
        # whole range per unit
        per_unit = collections.defaultdict(lambda: collections.Counter())
        for r in rows:
            for k in ("ACTUAL_REPORTS", "EXPECTED_REPORTS"):
                per_unit[r["orgUnit"]][k] += r.get(k, 0.0)
        summary = []
        for ou, c in per_unit.items():
            rr = 100 * c["ACTUAL_REPORTS"] / c["EXPECTED_REPORTS"] if c["EXPECTED_REPORTS"] else None
            summary.append({"orgUnit": ou, "actual": c["ACTUAL_REPORTS"],
                            "expected": c["EXPECTED_REPORTS"],
                            "reportingRate": round(rr, 1) if rr is not None else None})
        summary.sort(key=lambda x: (x["reportingRate"] is None, x["reportingRate"] or 0))
        on_time_equal = all(abs(r.get("REPORTING_RATE", 0) - r.get("REPORTING_RATE_ON_TIME", 0)) < 0.01
                            for r in rows if "REPORTING_RATE" in r)
        if rows and on_time_equal:
            self.notes.append(f"{ds['name']}: the on-time rate equals the reporting rate in every "
                              "cell. Check completion dates before reporting timeliness.")
        return {"byUnitAndPeriod": rows, "byUnit": summary}

    def completion_dates(self, ds: dict, root: str, months: list[str]) -> dict | None:
        if not months:
            return None
        pe = months[-1]
        st, d = self.api.get("/api/completeDataSetRegistrations", {
            "dataSet": ds["id"], "period": pe, "orgUnit": root, "children": "true"})
        regs = (d or {}).get("completeDataSetRegistrations", []) if st == 200 else []
        if not regs:
            return {"period": pe, "registrations": 0}
        end = period_end(pe)
        before = sum(1 for r in regs if r.get("date") and dt.date.fromisoformat(r["date"][:10]) <= end)
        lag = sorted((dt.date.fromisoformat(r["date"][:10]) - end).days for r in regs if r.get("date"))
        res = {"period": pe, "registrations": len(regs), "completedOnOrBeforePeriodEnd": before,
               "medianDaysAfterPeriodEnd": lag[len(lag) // 2] if lag else None,
               "storedBy": collections.Counter(r.get("storedBy") for r in regs).most_common(3)}
        if before > 0.5 * len(regs):
            self.notes.append(f"{ds['name']}: {before}/{len(regs)} reports for {pe} are dated on or "
                              "before the period end. Completion dates look imported or wrong; "
                              "timeliness cannot be assessed from them.")
        return res

    def outliers(self, ds: dict, root: dict, start, end) -> dict:
        def fetch(ou, s, e):
            st, d = self.api.get("/api/outlierDetection", {
                "ds": ds["id"], "ou": ou, "startDate": s.isoformat(), "endDate": e.isoformat(),
                "algorithm": self.a.algorithm, "threshold": self.a.threshold,
                "maxResults": self.cap, "orderBy": "MEAN_ABS_DEV"})
            return st, (d or {}).get("outlierValues", []) if st == 200 else d
        rows, trunc = self.per_unit(fetch, root, start, end, f"{ds['name']} outliers")
        seen, uniq = set(), []
        for r in rows:
            key = (r["de"], r["coc"], r["ou"], r["pe"], r.get("aoc"))
            if key not in seen:
                seen.add(key)
                uniq.append(r)
        uniq.sort(key=lambda r: -abs(r.get("absDev") or 0))
        by_unit = collections.Counter(r["_unit"] for r in uniq)
        return {"algorithm": self.a.algorithm, "threshold": self.a.threshold,
                "count": len(uniq), "truncatedCalls": trunc, "byUnit": by_unit.most_common(),
                "values": uniq}

    def rule_groups(self) -> list[dict]:
        if not hasattr(self, "_groups"):
            st, d = self.api.get("/api/validationRuleGroups", {"fields": "id,name", "paging": "false"})
            self._groups = (d or {}).get("validationRuleGroups", []) if st == 200 else []
        return self._groups

    def rules_for_datasets(self) -> set[str]:
        """Validation rules whose left or right side references an element of the data sets."""
        des = {e["dataElement"]["id"] for ds in self.ds_meta for e in ds.get("dataSetElements", [])}
        st, d = self.api.get("/api/validationRules", {
            "fields": "id,leftSide[expression],rightSide[expression]", "paging": "false"})
        ids = set()
        for r in (d or {}).get("validationRules", []):
            text = (r.get("leftSide") or {}).get("expression", "") + " " + \
                   (r.get("rightSide") or {}).get("expression", "")
            if any(de in text for de in des):
                ids.add(r["id"])
        return ids

    def element_completeness(self, ds: dict, root: dict, start, end) -> list[dict]:
        """Org units with any value per data element (summed over periods) against actual reports."""
        have = collections.Counter()
        for u in self.units(root):
            st, d = self.api.get("/api/dataValueSets", {
                "dataSet": ds["id"], "orgUnit": u["id"], "children": "true",
                "startDate": start.isoformat(), "endDate": end.isoformat()})
            if st != 200:
                self.notes.append(f"{ds['name']}: dataValueSets HTTP {st} for {u['name']}")
                continue
            seen = {(v["dataElement"], v["orgUnit"], v["period"]) for v in (d or {}).get("dataValues", [])
                    if v.get("value") not in (None, "") and not v.get("deleted")}
            have.update(de for de, _, _ in seen)
        st, regs = self.api.get("/api/completeDataSetRegistrations", {
            "dataSet": ds["id"], "startDate": start.isoformat(), "endDate": end.isoformat(),
            "orgUnit": root["id"], "children": "true"})
        actual = len((regs or {}).get("completeDataSetRegistrations", [])) if st == 200 else 0
        out = []
        for e in ds.get("dataSetElements", []):
            de = e["dataElement"]
            n = have.get(de["id"], 0)
            out.append({"dataElement": de["id"], "name": de.get("name"), "orgUnitsWithValue": n,
                        "actualReports": actual,
                        "pct": round(100 * n / actual, 1) if actual else None})
        out.sort(key=lambda x: (x["pct"] is None, x["pct"] or 0))
        return out

    def validation(self, root: dict, start, end) -> dict:
        def fetch(ou, s, e):
            body = {"ou": ou, "startDate": s.isoformat(), "endDate": e.isoformat(),
                    "notification": False, "persist": False, "maxResults": self.cap}
            if self.a.vrg:
                body["vrg"] = self.a.vrg
            if self.group_mode:
                st, d = 500, None
            else:
                st, d = self.api.post("/api/dataAnalysis/validationRules", body)
            if st != 200 and not self.a.vrg:
                self.group_mode = True
                # One failing rule (for example a rule using a program indicator when the
                # analytics tables are missing) fails the whole request. Retry group by group.
                rows, bad = [], []
                for g in self.rule_groups():
                    if self.bad_groups[g["name"]] >= 2:
                        continue  # failed twice already; it is reported once at the end
                    st2, d2 = self.api.post("/api/dataAnalysis/validationRules", dict(body, vrg=g["id"]))
                    if st2 == 200 and isinstance(d2, list):
                        rows += d2
                    else:
                        bad.append(g["name"])
                for g in bad:
                    self.bad_groups[g] += 1
                return 200, rows
            return st, d if (st == 200 and isinstance(d, list)) else (d or [])
        rows, trunc = self.per_unit(fetch, root, start, end, "validation")
        seen, uniq = set(), []
        for r in rows:
            key = (r.get("validationRuleId"), r.get("organisationUnitId"), r.get("periodId"),
                   r.get("attributeOptionComboId"))
            if key not in seen:
                seen.add(key)
                uniq.append(r)
        for g, n in self.bad_groups.items():
            msg = (f"validation: rule group '{g}' failed and is not counted. A rule "
                   "that fails (for example one using a program indicator I{...} when the "
                   "analytics tables are missing) fails the whole request; run that group's "
                   "rules separately once the cause is fixed")
            self.notes.append(msg)
            self.failed.append(msg)
        all_count = len(uniq)
        rule_ids = None
        if not self.a.vrg and not self.a.all_rules:
            rule_ids = self.rules_for_datasets()
            uniq = [r for r in uniq if r.get("validationRuleId") in rule_ids]
        by_rule = collections.Counter(r.get("validationRuleDescription") or r.get("validationRuleId")
                                      for r in uniq)
        by_unit = collections.Counter(r["_unit"] for r in uniq)
        return {"group": self.a.vrg, "rulesForDataSets": rule_ids is not None,
                "allRulesCount": all_count, "count": len(uniq), "truncatedCalls": trunc,
                "byRule": by_rule.most_common(), "byUnit": by_unit.most_common(),
                "violations": uniq}


def write_md(path: Path, snap: dict, top: int) -> None:
    c = snap["context"]
    L = ["# Data quality snapshot", "",
         f"- Instance: DHIS2 {c['version']} (revision {c.get('revision')})",
         f"- Analytics tables generated: {c.get('lastAnalyticsTableSuccess') or 'never'}",
         f"- Range: {snap['range']['start']} to {snap['range']['end']}; root org unit "
         f"{snap['range']['root']}; split level for rates {snap['range']['level']}",
         f"- Result cap (keyDataQualityMaxLimit): {c['resultCap']}; include zeros in analytics: "
         f"{c['settings'].get('keyIncludeZeroValuesInAnalytics')}",
         f"- API calls made: {snap['apiCalls']} (all read-only)", ""]
    if snap.get("failedCalls"):
        L += ["## INCOMPLETE: some calls failed", "",
              "Counts below leave out what these calls would have returned. Do not report them as zero.", ""]
        L += [f"- {f}" for f in snap["failedCalls"][:30]] + [""]
    if snap["notes"]:
        L += ["## Notes and warnings", ""] + [f"- {n}" for n in snap["notes"]] + [""]
    for ds in snap["datasets"]:
        m = ds["meta"]
        L += [f"## {m['name']} ({m['id']})", "",
              f"- Period type {m.get('periodType')}, timelyDays {m.get('timelyDays')}, "
              f"assigned to {m.get('organisationUnits')} org units, "
              f"{len(m.get('dataSetElements', []))} data elements",
              f"- Periods with data: {', '.join(ds['recency']['periodsWithData']) or 'none'}",
              f"- Periods without data: {', '.join(ds['recency']['periodsWithout']) or 'none'}", ""]
        rep = ds.get("reporting")
        if rep:
            L += ["### Reporting rate over the range, by unit (lowest first)", "",
                  "| Org unit | Actual | Expected | Rate % |", "|---|---|---|---|"]
            for r in rep["byUnit"]:
                L.append(f"| {r['orgUnit']} | {r['actual']:.0f} | {r['expected']:.0f} | "
                         f"{r['reportingRate']} |")
            L.append("")
        cd = ds.get("completionDates")
        if cd:
            L += [f"### Completion dates ({cd['period']})", "", f"```\n{json.dumps(cd, default=str)}\n```", ""]
        ec = ds.get("elementCompleteness")
        if ec:
            L += ["### Data element completeness (org units with a value / reports marked complete, "
                  "whole range; zeros not stored count as missing)", "",
                  "| Data element | With value | Reports | % |", "|---|---|---|---|"]
            L += [f"| {x['name']} | {x['orgUnitsWithValue']} | {x['actualReports']} | {x['pct']} |" for x in ec]
            L.append("")
        o = ds["outliers"]
        L += [f"### Outliers ({o['algorithm']}, threshold {o['threshold']}): {o['count']} values", ""]
        if o["truncatedCalls"]:
            L.append(f"**Still truncated after splitting:** {', '.join(o['truncatedCalls'])}")
            L.append("")
        L += ["| Unit | Outliers |", "|---|---|"] + [f"| {u} | {n} |" for u, n in o["byUnit"]] + [""]
        L += [f"Top {top} by absolute deviation:", "",
              "| Data element | COC | Org unit | Period | Value | Median/mean | Score |",
              "|---|---|---|---|---|---|---|"]
        for v in o["values"][:top]:
            centre = v.get("median", v.get("mean"))
            L.append(f"| {v['deName']} | {v.get('cocName')} | {v['ouName']} | {v['pe']} | "
                     f"{v['value']:g} | {centre:g} | {v.get('zScore', 0):.1f} |")
        L.append("")
    val = snap.get("validation")
    if val:
        scope = (f"group {val['group']}" if val["group"] else
                 "rules that use elements of the data set(s)" if val.get("rulesForDataSets") else "all rules")
        L += [f"## Validation rule violations: {val['count']} ({scope}; all rules: {val['allRulesCount']})", ""]
        if val["truncatedCalls"]:
            L += [f"**Still truncated after splitting:** {', '.join(val['truncatedCalls'])}", ""]
        L += ["| Unit | Violations |", "|---|---|"] + [f"| {u} | {n} |" for u, n in val["byUnit"]] + [""]
        L += ["| Rule | Violations |", "|---|---|"]
        for rule, n in val["byRule"]:
            L.append(f"| {rule} | {n} |")
        L.append("")
    path.write_text("\n".join(L))


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--base-url", default=os.environ.get("DHIS2_BASE_URL"))
    p.add_argument("--user", default=os.environ.get("DHIS2_USERNAME"))
    p.add_argument("--password", default=os.environ.get("DHIS2_PASSWORD"))
    p.add_argument("--token", default=os.environ.get("DHIS2_TOKEN"))
    p.add_argument("--dataset", action="append", required=True, help="data set UID (repeatable)")
    p.add_argument("--start", required=True, help="first day of the range, YYYY-MM-DD")
    p.add_argument("--end", required=True, help="last day of the range, YYYY-MM-DD")
    p.add_argument("--root", help="root org unit UID (default: the user's first org unit)")
    p.add_argument("--level", type=int, default=2, help="org unit level for reporting rates (default 2)")
    p.add_argument("--algorithm", default="MOD_Z_SCORE", choices=["MOD_Z_SCORE", "Z_SCORE", "MIN_MAX"])
    p.add_argument("--threshold", type=float, default=3.0)
    p.add_argument("--vrg", help="validation rule group UID (default: all rules)")
    p.add_argument("--all-rules", action="store_true",
                   help="report violations of every validation rule, not only rules that use "
                        "elements of the data sets (ignored with --vrg)")
    p.add_argument("--element-completeness", action="store_true",
                   help="count org units with a value per data element against actual reports "
                        "(downloads the data values per unit; slow on large databases)")
    p.add_argument("--skip-validation", action="store_true")
    p.add_argument("--max-calls", type=int, default=600,
                   help="stop splitting after this many API calls; remaining parts are reported "
                        "as truncated (default 600)")
    p.add_argument("--top", type=int, default=25, help="outliers listed in the Markdown summary")
    p.add_argument("--out", default="dq-snapshot")
    a = p.parse_args()
    if not a.base_url or not (a.token or (a.user and a.password)):
        sys.exit("Need --base-url and --user/--password or --token (or DHIS2_* variables).")

    api = Api(a.base_url, a.user, a.password, a.token)
    snap_tool = Snapshot(api, a)
    start, end = dt.date.fromisoformat(a.start), dt.date.fromisoformat(a.end)
    ctx = snap_tool.context()
    if a.root:
        st, r = api.get(f"/api/organisationUnits/{a.root}", {"fields": "id,name,level"})
    else:
        st, me = api.get("/api/me", {"fields": "organisationUnits[id,name,level]"})
        r = (me or {}).get("organisationUnits", [{}])[0]
    if not r or not r.get("id"):
        sys.exit("Could not resolve the root org unit.")
    root = r
    months = months_between(start, end)
    out = {"context": ctx, "range": {"start": a.start, "end": a.end, "root": root.get("name"),
                                     "level": a.level}, "datasets": []}
    for ds in snap_tool.datasets():
        print(f"[{ds['name']}] recency, reporting, completion dates, outliers ...", file=sys.stderr, flush=True)
        entry = {"meta": ds}
        entry["recency"] = snap_tool.recency(ds, root["id"], months)
        entry["reporting"] = snap_tool.reporting(ds, root["id"], a.level, months,
                                                 bool(ctx["lastAnalyticsTableSuccess"]))
        entry["completionDates"] = snap_tool.completion_dates(
            ds, root["id"], entry["recency"]["periodsWithData"] or months)
        if a.element_completeness:
            entry["elementCompleteness"] = snap_tool.element_completeness(ds, root, start, end)
        entry["outliers"] = snap_tool.outliers(ds, root, start, end)
        out["datasets"].append(entry)
    if not a.skip_validation:
        print("[validation] rule analysis (persist=false, notification=false) ...", file=sys.stderr, flush=True)
        out["validation"] = snap_tool.validation(root, start, end)
    out["notes"] = snap_tool.notes
    out["failedCalls"] = snap_tool.failed
    out["apiCalls"] = api.calls
    od = Path(a.out)
    od.mkdir(parents=True, exist_ok=True)
    (od / "snapshot.json").write_text(json.dumps(out, indent=1, default=str))
    write_md(od / "snapshot.md", out, a.top)
    print(f"Wrote {od / 'snapshot.json'} and {od / 'snapshot.md'}", file=sys.stderr)
    for n in snap_tool.notes:
        print("NOTE:", n, file=sys.stderr)


if __name__ == "__main__":
    main()
