# Review checklist: a new notebook or pipeline

How I review another engineer's build before it moves from development to test. The linter covers the rules marked `automated` in [the rules](../standards/architecture_rules.md); this checklist covers the rest, and the things only a person sees.

**The rule of the review:** every finding has evidence (a query, a run, a file and line), an impact and a decision. "Looks fine" is not a result.

## 0. Before reading code

- [ ] **What it writes.** List every table the build writes, with layer and write mode (overwrite, append, merge).
- [ ] **Where and when it runs.** Workspace, pipeline, schedule, parameters.
- [ ] **Linter output.** Attached and empty, or every finding explained.

## 1. Scheduling and writers (ORC-01, ORC-04)

- [ ] **One writer per table.** For each target table, find every writer, not only the new one. Look in other workspaces too: the linter sees one workspace only.
- [ ] **Proof, not memory.** Read the table's history and check who wrote it and when:

  ```sql
  DESCRIBE HISTORY lh_gold.dim_date;   -- one writer should appear, at one time of day
  ```

- [ ] **No overlapping schedules.** Two schedules on the same tables must not overlap, including retries and the longest run seen.
- [ ] **Parameters, not copies.** A second schedule passes a parameter; the pipeline is not copied.

## 2. Concurrency (ORC-02)

- [ ] **Merges across systems.** A step that combines SYS_A and SYS_B runs after every Silver load of the run, never inside the per-table ForEach. Inside the loop it can run before the other system's table is ready.
- [ ] **Parallel writes.** No two iterations of a parallel ForEach write the same Delta table. If they must, they write different partitions, or the loop is sequential.
- [ ] **Dependencies.** "Succeeded" where the next step needs the data; "Completed" only for logging steps.
- [ ] **Re-runs.** Running the pipeline twice gives the same tables: no duplicates, no lost rows.

## 3. Grain and keys (KEY-01 to KEY-03, HIS-01)

- [ ] **Grain stated** in the notebook header, in words.
- [ ] **Grain proven** with a query on the output, with the result in the review:

  ```sql
  SELECT date_key, COUNT(*) AS rows_per_key
  FROM lh_gold.dim_date
  GROUP BY date_key
  HAVING COUNT(*) > 1;               -- expected: no rows
  ```

- [ ] **Reserved members.** `-1` and `-2` exist in each dimension; facts have no NULL surrogate keys.
- [ ] **Versions.** For versioned dimensions: no overlapping validity ranges, one current version per member.

## 4. Parity evidence (DQ-02)

When a build replaces an older one:

- [ ] **Counts** per period or partition, old against new.
- [ ] **Key sets** both ways: keys only in old, keys only in new.
- [ ] **Values** per column on the common keys: number of differences, with examples.
- [ ] **Switch plan.** Consumers move first, the old writer stops, then the old table is renamed; deletion comes last (DEP-03).

## 5. Failure handling (ORC-03)

- [ ] Every branch has a failure path that writes to `meta.run_log`.
- [ ] A run sends one notification, and its links open the right run.
- [ ] A failed branch cannot end in a green run.

## 6. Control tables and shared assets (CFG-01, CFG-03, CFG-04)

- [ ] Changes to shared control tables only add rows; no existing row is edited.
- [ ] Write scripts check the database they run on and carry their rollback.
- [ ] A change to a shared procedure or notebook is tested for the other products that use it.

## 7. Readability

- [ ] Small named helpers, one job each, with a short docstring and a tiny example.
- [ ] A short comment per step; no clever one-liners.
- [ ] No hand-written value lists in code (DQ-03).
- [ ] Names follow the rules; no environment IDs in the code.

## Writing the review

One row per finding:

| # | Severity | Finding | Evidence | Impact | Fix asked |
|---|---|---|---|---|---|
| F1 | blocker / should / could | what is wrong, in one line | query, run or file:line | what breaks, for whom | the change, and how it will be verified |

- **blocker:** must be fixed before test. **should:** fixed in this change unless agreed otherwise. **could:** a suggestion.
- Checks that passed are listed too, with their evidence: they are part of the proof.
- The review ends with a decision: approved, approved with conditions, or changes requested.
