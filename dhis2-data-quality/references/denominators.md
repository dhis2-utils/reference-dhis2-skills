# Consistency of denominators

Coverage indicators are only as reliable as their population estimates, and the higher the
coverage, the more a denominator error matters: with a 10% overestimate of the target
population, a true 90% coverage shows as about 82%; with a 10% underestimate it shows as 100%.
Coverage above 100% is the most common sign of a wrong denominator.

References: WHO, *Assessing and improving the accuracy of target population estimates for
immunization coverage*; UN World Population Prospects (population.un.org/wpp); World Bank
data; IGME (childmortality.org).

## Checks

| Check | Method in DHIS2 | Flag |
|---|---|---|
| DHIS2 population vs an external source (e.g. UN WPP) | Import the external figures as data elements; indicator 100 × (pop1 − pop2) / pop1 (Percentage); pivot table with a legend | difference ≥ 10% |
| Implied rates (crude birth rate = live births / total population; infant share, etc.) vs external | Indicator from DHIS2 estimates; compare with WPP or survey rates | difference ≥ 20% |
| Annual growth rate | Indicator (pop year N − pop year N−1) / pop year N−1, with `periodOffset` or two yearly columns | difference ≥ 10% (against external growth rates or between years) |
| Routine coverage vs survey coverage (DHS, MICS) | Import survey coverage; compare with routine coverage for the survey year | difference ≥ 10% (a general rule; set a national threshold) |
| National target vs sum of sub-national targets | Pivot of the national value next to the aggregated value of the level below (stored, not aggregated, national value) | any difference |
| Trends of numerator and denominator | Line chart of both over years | inconsistent direction |

## Practical notes

- Match age and sex groups: external sources often use single-year groups; aggregate them
  to the DHIS2 disaggregation first.
- Compare at the lowest level both sources have (national is common, province is better).
- Population data is usually yearly; use yearly periods and check the data element's
  aggregation type over time (population must not be summed over months: use
  `AVERAGE_SUM_ORG_UNIT` or similar, and check that monthly indicators annualise correctly).
- The aim is to know how much confidence to place in the denominators and to give the
  statistics office and partners evidence. Revising estimates is a decision for the owners
  of the estimates, not a DHIS2 configuration change.
- Denominator checks change at most once a year: put them on an annual review dashboard.
