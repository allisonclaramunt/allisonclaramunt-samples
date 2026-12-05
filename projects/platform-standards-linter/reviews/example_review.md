# Example review: new calendar build

A fictitious review written with [the checklist](review_checklist.md). Names, times and numbers are made up.

**Under review:** `nb_build_dim_date` and `pl_build_calendar` (development workspace "analytics").
**Writes:** `lh_gold.dim_date`, overwrite, one row per calendar day from 2020-01-01 to 2030-12-31.
**Schedule:** daily at 01:00.
**Linter:** no findings.

## Summary

The new build itself is correct: the grain holds, the reserved member is there and the values match the old calendar on the common range. But the table has a **second writer** in another workspace, so its content changes every night. And a failure in one branch of the new pipeline ends in a green run.

**Decision: changes requested.** F1 and F2 block the move to test; F3 and F4 should come with this change; F5 is a suggestion.

## Findings

| # | Severity | Finding | Evidence | Impact | Fix asked |
|---|---|---|---|---|---|
| F1 | blocker | `lh_gold.dim_date` has two writers: the new `pl_build_calendar` at 01:00, and an older `pl_refresh_dates` in the "reporting" workspace at 02:30, which starts in 2022. The last one wins. | `DESCRIBE HISTORY lh_gold.dim_date`: two overwrites every night, from two different jobs. Row count after 01:00 is 4,018; after 02:30 it is 3,287. | Reports show no dates before 2022 for most of the day; any fact before 2022 maps to `-1`. The table "changes overnight" with no code change. | Agree with the owner of `pl_refresh_dates` that the new build is the only writer (ORC-01). Move its consumers to the new table, then stop its schedule. Verify: two nights of history with one writer only. |
| F2 | blocker | A failure in the branch `build_fiscal_periods` is not logged and the run still ends green. | `pl_build_calendar`: the final `log_run` step depends on "Completed" of that branch, with no failure path. A forced failure in development gave a green run and no row in `meta.run_log`. | A broken fiscal calendar would go unnoticed until a month-end report is wrong. | A failure path on each branch that writes to `meta.run_log`, and one notification per run at the end (ORC-03). Verify: the forced failure gives a red run, one log row and one e-mail. |
| F3 | should | The day-count check expects a fixed 365 days per year. | `meta.dq_check` row for `dim_date`: `expected_rows = 365 * years`. | False alarms on every leap year; the check had already reported a wrong day count, which hid F1. | Compute the expected count from the configured range: `DATEDIFF(DAY, start_date, end_date) + 1`. Verify: the check passes on 2020-2030 and fails on the 2022 version. |
| F4 | should | The public holidays are a hand-written list inside the notebook. | `nb_build_dim_date`, cell "holidays": a 30-line Python list. | Each change to the list is a code change and a release; other products cannot reuse it. | Move the list to the shared filter table (DQ-03), read it with the standard reader. Verify: the same holiday flags before and after. |
| F5 | could | One 80-line cell builds every column. | `nb_build_dim_date`, cell "build". | Hard to review and to test one column alone. | Split into named helpers (`add_week_columns`, `add_fiscal_columns`, `add_holiday_flag`), one docstring each. |

## Checks that passed

| Check | Evidence |
|---|---|
| Grain: one row per day | `GROUP BY date_key HAVING COUNT(*) > 1` returns no rows |
| Reserved member | `date_key = -1` exists once, labelled "Unknown" |
| Parity on the common range (2022-01-01 to 2030-12-31) | 3,287 days in both; 0 keys only in old, 0 only in new; 0 differences on weekday, month, fiscal period and working-day flag |
| Re-run | Two runs in a row give the same row count and the same values |
| Naming and IDs | Linter: no findings |

## Follow-up

- **New rule wording.** ORC-01 now says "in one workspace", and the checklist asks for the table history, because the second writer sat outside the workspace the linter reads.
- **Re-review** after F1 to F3: two nights of table history, the forced-failure run, the DQ check result.
