# Diagnosing this application's simulation failures

This reference describes the implemented pipeline, not a guarantee that a design
will work. Inspect exact tool results and saved logs. Sources: `geometry.py`,
`pipeline.py`, `config.py`, `agent_experiments.py` and the recorded experiment.

## Preparation is different from solving

`preview_configuration` samples the field and counts vertices/triangles. It does
not perform smoothing, projection, connectivity/element-quality checks, density
resolution or deck generation. `within_limits=true` means counts fit a resource
boundary. It does **not** mean a usable mesh exists.

`validate_mesh` runs the complete preparation path without calling the native
solver. A passed result means preparation and deck generation succeeded. It does
not prove convergence, stability during deformation, physical accuracy or safety.
The configuration fingerprint and mesh SHA256 identify reusable validated evidence.
The solver worker reuses that exact hash-verified mesh, regenerates decks for the
actual named request and records reuse in metadata. Changing inputs invalidates
the matching cache entry. No automatic solver run follows a validation call.

## Projection, orientation and disconnected surfaces

The implemented order is:
1. Sample the selected implicit TPMS field using topology, dimensions, cell counts,
   phase offsets and samples per cell.
2. Extract and smooth/project the zero-level midsurface.
3. Check triangle orientation, connectivity, element quality and field residual.
4. Apply the physical shell thickness or convert target density using surface area.
5. Generate the solver deck with the fixed material and loading.

Thus changing only thickness, material or loading cannot repair a projection error
in step 2 or 3. A thickness-only retry of the same surface has no new surface to
project. Compare `surface_key` and earlier failure signatures before such a retry.
This does not mean thickness is irrelevant to stiffness, mass or later stability.

Phase changes can alter how a periodic surface intersects specimen boundaries.
They can improve or worsen sampling and connectivity. The application's defaults
in `TOPOLOGY_PHASES` are Gyroid/Diamond [0.2, 0.4, 1.0] and Primitive [0.2, 0.4, 0.8].
These are reference cuts, not optimum designs or universal valid meshes. Explicitly
copying Gyroid phases to Primitive retains those phases instead of selecting the
Primitive defaults. Consult the task before changing phase; validate your choice.

If sampling is fixed by the user, do not silently increase it. Investigate other
permitted geometry, return to a known working topology, or explain the limitation.
Do not conclude that Primitive cannot be printed because one coarse mesh failed.

## Thickness and density errors

The shell model uses density approximately A*t/V. A thickness/density error after
surface generation can depend on physical wall thickness. Fixed thickness and
target relative density are alternative definitions, not simultaneous controls.
Do not change numerical settings to hide this failure. Check the resolved thickness
and compare actual mass when changing topology or cell counts.

## Solver and numerical-check failures

Successful preparation cannot establish a stable explicit simulation. Inspect
starter/engine logs, integration-step information, energy checks, geometry/contact
and the actual end time. Never treat missing output as zero or replace it with
a predicted result. An unfinished impact needs an explicit limitation; shortening
duration is not an improvement in the cushion design.

## Remember evidence and explain exact inputs

Use `list_experiments`, `read_experiment` and `compare_configurations`. A repeated
configuration may be scientifically useful, but explain an intentional repeat.
`declared_values` must match the actual request and cover its changed fields.
The generated change table is authoritative when free-text explanations disagree.
Retrieve `study_report` for facts and arithmetic; use plotting tools for histories.
Keep a concise notebook separating measured observations, hypotheses and limits.

Full mesh validations do not consume submitted-simulation attempts. Submitted
simulation jobs do count, including a failed preparation or solver job. Failed
validations remain recorded separately. Each agent decision has a bounded tool
loop; report or pause instead of retrying unusable configurations indefinitely.
