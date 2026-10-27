# Impact interpretation and diagnosis

Reference: project config.py, results.py, verification.py, monitoring.py and saved
native histories. These notes define interpretation; they are not material data.

## Energy, force and travel

For ideal drop initialisation, E0 = m*g*h and v0 = sqrt(2*g*h), using metres for h,
kg for mass and seconds for time. The solver uses the resolved initial velocity;
this application's impact gravity is off during the subsequent solve. Read actual
resolved loading before comparing cases. mm/s and m/s differ by a factor of 1000.

Contact force is the recorded reaction/contact quantity. Its peak alone is not
proof of protection. Lower force may be accompanied by greater compression,
bottoming out, insufficient contact time or an unfinished event. Inspect the force
history and displacement history together, plus the task's available travel.

Loading work is the integral F du over the loading portion. In N and mm, divide
N*mm by 1000 to obtain J. Internal energy includes recoverable energy. Neither
peak internal energy nor positive loading work automatically measures irreversible
absorption. Inspect energy history, unloading, rebound and balance before making
a dissipation claim. Specific energy uses specimen mass, not impactor mass.

Restitution e is a velocity ratio after separation. Under matching mass/reference
conditions the kinetic-energy ratio is e^2. Null restitution means unavailable;
it must not be replaced with zero. A run ending with significant contact force
may not capture separation. Report this directly; do not declare the full impact
complete merely because the requested physical duration was reached.

## Interpreting the available checks

Read actual named checks and their configured limits. An energy-balance screen
does not replace convergence or experiments. Artificial/hourglass energy screens
identify possible numerical contamination, not printed-part survival. Missing
convergence remains missing even when the solver and all available screens pass.

Do not treat a failed result as a good measured design. Keep its inputs, logs and
failure evidence, then decide whether to investigate or try a different geometry.
The supervisor does not choose for you. If numerical settings are fixed in the
brief, explain when the necessary diagnostic experiment would require departing
from that brief. Such departures are explicitly recorded by the application.

## Material interpretation

The current PLA catalogue is isotropic, assumed, uncalibrated and rate independent.
Elastoplastic laws do model the supplied plastic hardening curve. Linear elasticity
does not. Neither currently supplies a calibrated printed-PLA fracture/damage law.
Do not say plasticity is absent from every model; distinguish plasticity from damage.

Global compression cannot establish a maximum local shell stress. Local stress
contours, when exported, still require applicable calibrated allowables. Contact
peaks can be mesh sensitive. No simulated breakage is not proof of fracture safety.
There is no universal good force or displacement independent of the application.

## Useful experiment questions

- Did the design reduce peak force under the SAME loading, without exceeding travel?
- Is the event sufficiently recorded to compare peaks and rebound?
- Did lower force come with lower stiffness, different mass or excessive deformation?
- Does the curve support the claimed collapse/plateau mechanism?
- Which quantities are actually unavailable, rather than zero?
- Would another design or a diagnostic comparison best reduce the uncertainty?
