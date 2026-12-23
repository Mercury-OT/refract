# Decision requested. Execution errors and failed checks in report summaries

**Options only, 2026-12-11.** No change to reporting behavior is authorized
by this note. No option makes an incomplete run pass.

A failed field comparison and a driver exception both yield aggregate
`FAILED`. The steps still distinguish a negative check from an execution
error. A run may contain both. A skipped poll can retain a failed request
check. A single contract diff can cover several response constraints.

1. Keep the current aggregates and inspect steps when needed. No migration,
   but every consumer needs the same traversal and counting rules.
2. Retain the status vocabulary and add counts of execution errors and
   failed checks. This exposes both outcomes without changing existing
   strict gates or choosing which one wins.
3. Add an aggregate error status. This permits routing by status, requires
   precedence for mixed outcomes and changes existing status consumers.
   A status alone still cannot quantify a mixed run.

If option 2 is selected, a possible unit is one step with status `ERROR`
and one retained check with `ok == False`, respectively. Count a failed
group diff once and retained poll failures individually. Count an error
with failed checks in both categories. Count synthetic execution errors.
Do not count blocked steps, missing checks or skipped observations as
mismatches. Traverse only the stored hierarchy once, never also the derived
Flow aggregate. Separate projections may reflect the same evidence. The
numbers measure reports, not independent product faults.

The maintainer must choose the alternative and, for counts, confirm these
units, whether repeated projected errors should be counted separately, and
how to label grouped diffs. Until then existing aggregates are unchanged.
