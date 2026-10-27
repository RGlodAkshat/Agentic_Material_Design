# Geometry and manufacturing reference

This is conditional guidance for experiments, not a validated design recipe.
Source of truth: local_sim/config.py, geometry.py, materials.py and saved runs.

## What can actually change

Supported implicit surfaces are Gyroid, Diamond and Primitive. A change of topology
changes connectivity and surface area; there is no universal ranking independent
of density, loading direction, deformation and constraints. Inspect the actual mesh
and measured response. An invalid/disconnected coarse mesh is an observation about
that discretisation, not proof that the topology cannot be manufactured.

Dimensions [Lx,Ly,Lz] in mm define the envelope. Positive integer cell counts
[nx,ny,nz] define repeats; cell pitches are Li/ni. Changing an axis count changes
the architecture and directional response. Counts can change together. Keeping
the same wall thickness while changing topology/counts generally changes mass.
Changing dimensions can produce an unfair comparison when available space is fixed;
follow the study brief, and report any departure instead of hiding it.

The wall definition is either a positive physical shell thickness in mm OR a
target relative density. Never include both in schema_version 2. Density-based
thickness is approximately target_fraction * envelope_volume / surface_area.
This shell-area approximation differs from a watertight volumetric CAD measurement.
A density target may change the physical thickness when geometry changes; report
the resolved thickness and measured solver mass. Equal thickness is not equal mass.

Phase offsets are three angles in radians positioning the periodic field inside
the specimen. They affect intersections with outer faces and loaded boundaries.
Treat phase experiments as geometric hypotheses and check connectivity/contact.
Do not assume arbitrary phases are numerically well represented by coarse samples.
Use `validate_mesh` for full projection and quality checks, not just a count
preview. Shell thickness is applied after midsurface projection, so thickness-only
changes do not repair a midsurface projection failure. See the `failures` reference
for implementation order, topology-specific default phases and diagnostic tools.

## Conditional hypotheses

Thinner walls often reduce stiffness/mass and allow greater deformation. That may
lower transmitted peak force, but buckling, densification and changing contact can
reverse a trend. A low peak with excessive travel or a truncated impact is not an
established improvement. Thicker walls often increase load capacity and stiffness,
but no universal monotonic peak-force rule is guaranteed for dynamic lattices.

Cell counts change curvature, surface area, cell pitch and possible collapse modes.
An anisotropic cell layout may produce different responses along different axes.
Changing several controls can be useful exploration; it makes causal attribution
harder. Follow with informative comparisons when the remaining budget allows.

## Printer relevance and numerical sampling

Envelope, topology, cells, phase and physical wall definition describe printable
CAD intent. Minimum feature thickness and printer envelope must come from the user's
printer information, not invented universal bounds. This shell model does not
predict layer bonding, nozzle effects, temperature, infill pattern, supports or
print orientation effects on material anisotropy. Do not claim to optimise those.

Samples per cell describes implicit-surface discretisation, not printer quality.
More cells at fixed samples per cell normally create more nodes. Keeping sampling
fixed therefore does NOT require identical node counts. A target mesh_size_mm is
another sampling policy; preserve the chosen policy rather than switching it to
obtain a favourable result. The resource supervisor checks actual mesh counts.

Physical geometry changes and mesh refinement are different investigations.
For refinement, preserve the physical specimen. Existing coarse runs can motivate
design hypotheses, but do not establish mesh-independent rankings.
