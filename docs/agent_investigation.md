# Conducting an agent-led investigation

You choose experiments. The software executes tools and enforces resource/material
boundaries. It does not supply candidate designs, rank them for you or replace
a failed model response with a search algorithm.

## Start from the real task

Separate the objective, scientific constraints, fixed conditions and resource caps.
Read every explicit numerical setting. If the task specifies 16 samples per cell
and 6 ms, submitting an unchanged 8-sample, 3-ms example violates the task even if
that example solves successfully. Construct the complete requested configuration.
The exact submitted request, preview fingerprint and executed inputs are retained.

Preserve the material law. Treat numerical settings and loading as fixed scientific
instructions unless the task asks for a different investigation. Geometry choices
are yours within supported inputs and the user's stated preferences. In this mode
departures from baseline numerical/loading settings are warnings; the external
supervisor stops material/resource violations, not your scientific strategy.

## Form hypotheses, then use evidence

Read the last measurements and trial table before choosing another experiment.
Use histories/plots, logs or diagnosis when scalar metrics are insufficient.
An improvement hypothesis must name the controls being changed and expected tradeoff.
Multiple controls may change together. No predefined finite grid is required.
Do not assert the hypothesis has been established before observing the next result.

For example, with a force-reduction objective, testing a thinner wall may explore
more compliant response. If compression increases past the stated travel limit,
report the tradeoff and choose your own corrective experiment. This example does
not prescribe the actual thickness or guarantee the force trend. A poor result is
useful evidence. Repeating an experiment can be legitimate but consumes the budget.

Do not lower impact energy, shorten the event or coarsen the mesh merely to report
a better geometry score. If you do change those settings, explicitly explain the
departure; the interface will record it. Compare compatible conditions and name
the relevant limitations in the conclusion.

## Tools and records

preview_configuration returns exact mesh counts without running a native job.
propose_experiment accepts your complete request, public rationale, observations,
expected outcome and uncertainties. The worker preflights the same configuration,
launches it, waits, and supplies its genuine evidence to your next research turn.
The first request is authored by the chat agent; later ones by the persistent agent.

write_notebook saves a short Markdown working notebook. Record discoveries, invalid
hypotheses, unresolved issues and useful run IDs. Full saved evidence remains
retrievable; you do not need to copy all histories into the notebook. Summaries
cannot override actual measurements. The notebook is context, not hidden authority.

finish_study records the real stop reason and final interpretation. If declaring
a preferred design, provide its actual best_run_id and justify it from measurements.
The selected result is your assessment, not an external certification. Stop when
the task is sufficiently answered or explain why the budget prevented an answer.

## Failures and limits

The server permits one native study worker at a time and keeps its configured CPU
thread count. Count limits apply to all submitted jobs, including failed/retried
jobs. Full `validate_mesh` preparations do not submit solver jobs and are recorded
separately. New chat studies have only count, node and triangle budgets; optional
legacy time/output/disk caps apply only when positive.
Never attempt to raise your own limits. Material properties are fingerprinted.
Crossing a boundary stops work rather than asking a search algorithm to take over.

Malformed responses receive limited corrective feedback. Continued model failure
pauses the study without a substitute experiment. A server restart preserves the
study and requires an explicit resume. Do not claim a simulation ran without a
real run ID. Keep failures in the journal and distinguish hypotheses, measured
findings, numerical verification and physical validation.

## Evidence tools and exact proposals

Read `list_experiments` before repeating an unsuccessful design; `read_experiment`
provides the full saved request, checks and error. Use `compare_configurations`
to calculate exact changed paths. Include `declared_values` for each changed path
when proposing the next complete request. The software checks those declarations
against the submitted values; it does not choose or silently modify your design.
An intentional repeat requires `repeat_reason`. Read `failures` after a preparation
error and validate your own correction. Different wall thickness does not change
the underlying sampled surface. Keep failed validation evidence in your notebook.

Use `study_report` for measured timing, numerical checks, baseline-relative force
changes and the actual experiment ledger; it does not choose the best design for
you. Generate recorded history graphs with `plot_history` or `plot_histories` and
update `write_notebook` as observations accumulate. Finish with measured evidence,
an explicitly justified preferred tested result and the actual stop reason.
