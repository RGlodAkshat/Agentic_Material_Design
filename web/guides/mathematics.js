import {buildMathematicsWalkthrough} from './mathematics-walkthrough.js';
// Preserve the detailed formulation and its source references below each plain-language step.
const equation = (label, body) => `<div class="equation"><math xmlns="http://www.w3.org/1998/Math/MathML" display="block" aria-label="${label}">${body}</math></div>`;
const formula = (label, text) => `<div class="equation" role="math" aria-label="${label}"><code>${text}</code></div>`;

const referenceChapter = {
  title: 'Simulation mathematics',
  description: 'A source-grounded explanation of the geometry, material laws, explicit dynamics, loading, output measures and numerical checks used by this application.',
  sections: [
    {
      id: 'scope-and-symbols',
      title: '1. What is being solved?',
      html: `
        <p>The interactive workbench runs two mechanical tests on a triangulated sheet: <strong>free inertial impact</strong> and <strong>prescribed compression</strong>. Gyroid, Diamond and Primitive select the specimen geometry; they do not select different equations of motion. Material selection changes the constitutive law. A custom case changes numerical or physical inputs while retaining the same solver workflow.</p>
        <p>Python creates the geometry and input files. The native OpenCourant solver calculates the mechanical response. Python then extracts actual time histories and deformed meshes, computes the reported measures, and passes those records to the browser. The website does not calculate deformation from an animation formula.</p>
        <p>This chapter describes the current <code>local_sim</code> implementation. The repository also contains legacy Abaqus workflows and bounded elastic reference problems. Those paths have distinct purposes and are explained in the reference section below. See the <a href="/guide/inputs">screen and input guide</a> for every control and the <a href="/guide/implementation">implementation guide</a> for the source-code pipeline.</p>
        <table><thead><tr><th>Symbol</th><th>Meaning here</th><th>Unit</th></tr></thead><tbody>
          <tr><td><var>L</var><sub>x</sub>, <var>L</var><sub>y</sub>, <var>L</var><sub>z</sub></td><td>External specimen dimensions</td><td>mm</td></tr>
          <tr><td><var>H</var>, <var>A</var><sub>0</sub></td><td>Initial height along the loading axis and envelope footprint perpendicular to it</td><td>mm; mm²</td></tr>
          <tr><td><var>A</var><sub>s</sub>, <var>t</var><sub>w</sub></td><td>Triangulated midsurface area and assigned shell-wall thickness</td><td>mm²; mm</td></tr>
          <tr><td><var>ρ</var><sub>s</sub>, <var>ρ̄</var></td><td>Solid material density and nominal relative density</td><td>kg/m³; dimensionless</td></tr>
          <tr><td><var>u</var>, <var>d</var>, <var>v</var></td><td>Signed solver displacement, positive compression displacement and positive downward/toward-support platen speed</td><td>mm; mm; mm/s</td></tr>
          <tr><td><var>F</var>, <var>σ</var>, <var>ε</var></td><td>Top contact resultant, stress and strain</td><td>N; MPa; dimensionless</td></tr>
          <tr><td><var>E</var>, <var>ν</var></td><td>Solid-material Young’s modulus and Poisson ratio</td><td>MPa; dimensionless</td></tr>
          <tr><td><var>τ</var>, <var>Δτ</var></td><td>Simulation time and integration time step</td><td>s</td></tr>
        </tbody></table>
        <p>Time is written as <var>τ</var> in this guide to distinguish it from wall thickness <var>t</var><sub>w</sub>. Simulation time is physical model time, not the wall-clock time needed by the CPU.</p>`
    },
    {
      id: 'units',
      title: '2. Units and coordinate conventions',
      html: `
        <h3>A consistent mechanical unit system</h3>
        <p>The solver decks use <strong>N–mm–tonne–s</strong>, with stress in N/mm², numerically equal to MPa. The input form accepts mass in kg and density in kg/m³. Conversion happens when the input files are written. An incorrect density conversion would change inertia and the stable time step, even if a static stress value looked plausible.</p>
        ${formula('Solver unit conversions', 'm_solver [tonne] = m_input [kg] / 1000;  ρ_solver [tonne/mm³] = ρ_input [kg/m³] × 10⁻¹²')}
        ${equation('One megapascal equals one newton per square millimetre; one newton millimetre equals one thousandth of a joule', '<mrow><mn>1</mn><mo> </mo><mi>MPa</mi><mo>=</mo><mn>1</mn><mo> </mo><mfrac><mi>N</mi><msup><mi>mm</mi><mn>2</mn></msup></mfrac><mo>,</mo><mspace width="1em"/><mn>1</mn><mo> </mo><mi>N</mi><mi>mm</mi><mo>=</mo><mn>0.001</mn><mo> </mo><mi>J</mi></mrow>')}
        <p>Raw solver energy histories are in N·mm; the extractor multiplies them by 0.001 to obtain joules. In a calculation performed directly with kg and velocity in mm/s, kinetic energy in joules is <code>0.5 × m × (v/1000)²</code>.</p>
        <h3>The loading axis and positive compression</h3>
        <p>The specimen occupies <code>0 ≤ x ≤ Lx</code>, and similarly for Y and Z. The selected loading axis can be X, Y or Z. The fixed support is at coordinate zero on that axis; the top plane starts at <var>H</var> for compression and <var>H</var> + gap for impact. The plane moves in the negative coordinate direction during loading.</p>
        ${formula('Compression displacement and speed convention', 'd(τ) = −u_top(τ) − gap;   v(τ) = −v_top,axis(τ)')}
        <p>Thus initial impact displacement is <strong>negative</strong> while the plane crosses the clearance. Displacement becomes zero at the fixture’s nominal contact plane. The reported top contact force is the actual signed wall-normal component; extraction does not replace it with the larger absolute value of the top and bottom reactions. The bottom resultant is retained separately.</p>
        <p>For Z loading, <code>H = Lz</code> and <code>A0 = Lx × Ly</code>. For X loading, <code>H = Lx</code> and <code>A0 = Ly × Lz</code>. Changing the loading axis changes the height, footprint and fixture direction together.</p>`
    },
    {
      id: 'tpms-fields',
      title: '3. From dimensions to a TPMS midsurface',
      html: `
        <h3>Physical coordinates become periodic angles</h3>
        <p>The geometry module samples an implicit scalar field. Its zero set, <code>f = 0</code>, defines the shell midsurface. It uses standard trigonometric approximations to the Gyroid, Diamond and Primitive families. These sampled level surfaces should not be interpreted as an exact numerical solution of the zero-mean-curvature minimal-surface problem.</p>
        ${equation('Physical coordinates mapped to periodic angles', '<mrow><mi>X</mi><mo>=</mo><mfrac><mrow><mn>2</mn><mi>π</mi><msub><mi>n</mi><mi>x</mi></msub></mrow><msub><mi>L</mi><mi>x</mi></msub></mfrac><mi>x</mi><mo>+</mo><msub><mi>φ</mi><mi>x</mi></msub><mo>,</mo><mspace width="1em"/><mi>Y</mi><mo>=</mo><mfrac><mrow><mn>2</mn><mi>π</mi><msub><mi>n</mi><mi>y</mi></msub></mrow><msub><mi>L</mi><mi>y</mi></msub></mfrac><mi>y</mi><mo>+</mo><msub><mi>φ</mi><mi>y</mi></msub><mo>,</mo><mspace width="1em"/><mi>Z</mi><mo>=</mo><mfrac><mrow><mn>2</mn><mi>π</mi><msub><mi>n</mi><mi>z</mi></msub></mrow><msub><mi>L</mi><mi>z</mi></msub></mfrac><mi>z</mi><mo>+</mo><msub><mi>φ</mi><mi>z</mi></msub></mrow>')}
        <p><var>n</var><sub>x</sub>, <var>n</var><sub>y</sub>, <var>n</var><sub>z</sub> are positive integer cell counts. The unit-cell lengths are <code>ai = Li/ni</code>. The phases <var>φ</var><sub>i</sub>, in radians, translate the periodic field relative to the specimen box. Phase changes which parts of a cell meet the boundaries; it does not change the total box dimensions. Unequal cell lengths stretch the geometry along different axes.</p>
        <h3>Gyroid</h3>
        ${equation('Gyroid implicit field', '<mrow><msub><mi>f</mi><mi>G</mi></msub><mo>=</mo><mi>sin</mi><mi>X</mi><mi>cos</mi><mi>Y</mi><mo>+</mo><mi>sin</mi><mi>Y</mi><mi>cos</mi><mi>Z</mi><mo>+</mo><mi>sin</mi><mi>Z</mi><mi>cos</mi><mi>X</mi><mo>=</mo><mn>0</mn></mrow>')}
        <p>This field contains three cyclic sine–cosine products. The implementation uses the phase vector <code>[0.2, 0.4, 1.0]</code> by default.</p>
        <h3>Diamond</h3>
        ${formula('Diamond implicit field', 'fD = sin X sin Y sin Z + sin X cos Y cos Z + cos X sin Y cos Z + cos X cos Y sin Z = 0')}
        <p>The four products define the Diamond-family midsurface used in the code. The default phase is again <code>[0.2, 0.4, 1.0]</code>.</p>
        <h3>Primitive</h3>
        ${equation('Primitive implicit field', '<mrow><msub><mi>f</mi><mi>P</mi></msub><mo>=</mo><mi>cos</mi><mi>X</mi><mo>+</mo><mi>cos</mi><mi>Y</mi><mo>+</mo><mi>cos</mi><mi>Z</mi><mo>=</mo><mn>0</mn></mrow>')}
        <p>The default phase is <code>[0.2, 0.4, 0.8]</code>. This different boundary cut was chosen because the conservative projection gate rejects the Gyroid phase for Primitive at six samples per cell. Arbitrary custom phases may create disconnected boundary fragments; the generator rejects invalid geometry rather than silently deleting fragments.</p>
        <p>All three options produce a <strong>single shell sheet</strong> with assigned thickness. The application does not use the solid region <code>f &gt; 0</code> or a finite implicit band <code>|f| &lt; constant</code> as its production volume mesh.</p>`
    },
    {
      id: 'sampling-and-thickness',
      title: '4. Sampling, meshing, thickness and mass',
      html: `
        <h3>Sampling-grid resolution</h3>
        <p>Let <var>s</var> be samples per cell, actually the number of sampling <strong>intervals</strong> in each cell. Each axis has <code>ni × s + 1</code> sample points, including both endpoints.</p>
        ${formula('Sampling grid and target spacing', 'Δxi = Li/(ni s);   Ngrid = (nx s + 1)(ny s + 1)(nz s + 1)')}
        <p>If a target mesh spacing <var>h</var> is entered instead, the resolver chooses <code>s = max(6, ceil(max(Li/ni)/h))</code>. Consequently all grid spacings are at most the requested target. Actual triangle edges can differ substantially from grid spacing; their measured minimum, mean and maximum are saved. The code requires at least six intervals per cell and limits the initial grid to 2,000,000 points.</p>
        <h3>Extracting and projecting the surface</h3>
        <p><code>skimage.measure.marching_cubes</code> extracts triangles at level zero. The library documents its default Lewiner method and the role of spacing in physical coordinates: <a href="https://scikit-image.org/docs/stable/api/skimage.measure.html#skimage.measure.marching_cubes" target="_blank" rel="noreferrer">scikit-image marching-cubes API</a>.</p>
        <p>The project then applies analytic projection and five conservative Laplacian smoothing steps. Projection uses the field and its physical-coordinate gradient:</p>
        ${equation('Projection of a candidate vertex to the implicit zero surface', '<mrow><msup><mi>r</mi><mrow><mi>k</mi><mo>+</mo><mn>1</mn></mrow></msup><mo>=</mo><msup><mi>r</mi><mi>k</mi></msup><mo>−</mo><mfrac><mrow><mi>f</mi><mo>(</mo><msup><mi>r</mi><mi>k</mi></msup><mo>)</mo></mrow><mrow><mo>‖</mo><mi>∇</mi><mi>f</mi><mo>(</mo><msup><mi>r</mi><mi>k</mi></msup><mo>)</mo><msup><mo>‖</mo><mn>2</mn></msup></mrow></mfrac><mi>∇</mi><mi>f</mi><mo>(</mo><msup><mi>r</mi><mi>k</mi></msup><mo>)</mo></mrow>')}
        <p><var>r</var> is a vertex coordinate and <var>k</var> is the projection iteration. At a specimen boundary, constrained coordinate components stay on their original box faces and those gradient components are suppressed. Each proposed update is checked against triangle orientation. A constrained stationary gradient or excessive residual is an error.</p>
        <h3>A thin shell, rather than a tessellated solid wall</h3>
        ${equation('Thin shell nominal relative density and thickness', '<mrow><mover><mi>ρ</mi><mo>¯</mo></mover><mo>≈</mo><mfrac><mrow><msub><mi>A</mi><mi>s</mi></msub><msub><mi>t</mi><mi>w</mi></msub></mrow><msub><mi>V</mi><mi>box</mi></msub></mfrac><mo>,</mo><mspace width="1em"/><msub><mi>t</mi><mi>w</mi></msub><mo>=</mo><mfrac><mrow><mover><mi>ρ</mi><mo>¯</mo></mover><msub><mi>V</mi><mi>box</mi></msub></mrow><msub><mi>A</mi><mi>s</mi></msub></mfrac></mrow>')}
        <p><code>Vbox = Lx Ly Lz</code>. You choose either fixed physical thickness or nominal relative density. For density control, the second equation computes the thickness from this mesh’s measured area. For thickness control, the first equation reports the resulting estimate. This is a sheet-volume approximation; finite-thickness boundary clipping and overlap corrections are not constructed.</p>
        ${formula('Specimen mass in kilograms', 'm_specimen = ρs [kg/m³] × As [mm²] × tw [mm] × 10⁻⁹')}
        <p>Refining a mesh changes its measured area. Recomputing thickness independently to maintain exactly the same nominal density also changes the physical wall. Mesh comparisons therefore freeze the resolved physical thickness. The pipeline warns when thickness exceeds 15% of the smallest cell length and rejects estimated relative density outside <code>(0, 1)</code>.</p>
        <h3>Geometry gates</h3>
        <p>Every generated mesh must be connected, have consistently oriented triangles, avoid nonmanifold edges and duplicate faces, touch all six box faces, and have free edges only on box boundaries. The mean-ratio quality for a triangle with area <var>A</var><sub>e</sub> and side lengths <var>l</var><sub>1</sub> to <var>l</var><sub>3</sub> is:</p>
        ${equation('Triangle mean-ratio quality', '<mrow><mi>q</mi><mo>=</mo><mfrac><mrow><mn>4</mn><msqrt><mn>3</mn></msqrt><msub><mi>A</mi><mi>e</mi></msub></mrow><mrow><msubsup><mi>l</mi><mn>1</mn><mn>2</mn></msubsup><mo>+</mo><msubsup><mi>l</mi><mn>2</mn><mn>2</mn></msubsup><mo>+</mo><msubsup><mi>l</mi><mn>3</mn><mn>2</mn></msubsup></mrow></mfrac></mrow>')}
        <p>Equilateral triangles have <var>q</var> = 1. Slivers approach zero. The code requires <code>qmin ≥ 0.05</code>, <code>minimum edge ≥ 0.005 × minimum sampling spacing</code>, <code>minimum area ≥ 10⁻⁵ × spacing²</code>, and maximum absolute implicit-field residual no larger than <code>10⁻⁵</code>. Passing these gates establishes mesh admissibility, not mesh independence.</p>`
    },
    {
      id: 'material-laws',
      title: '5. Elasticity, yielding and shell integration',
      html: `
        <h3>Isotropic elasticity</h3>
        <p>The selectable material laws treat the solid material as isotropic. Young’s modulus <var>E</var> controls elastic stiffness and Poisson ratio <var>ν</var> controls lateral elastic contraction or expansion. The familiar three-dimensional small-elastic-strain expression is:</p>
        ${equation('Isotropic linear elastic stress strain relation', '<mrow><mi>σ</mi><mo>=</mo><mn>2</mn><mi>G</mi><msup><mi>ε</mi><mi>e</mi></msup><mo>+</mo><mi>λ</mi><mi>tr</mi><mo>(</mo><msup><mi>ε</mi><mi>e</mi></msup><mo>)</mo><mi>I</mi></mrow>')}
        ${formula('Elastic constants in terms of Young modulus and Poisson ratio', 'G = E/[2(1 + ν)];   λ = Eν/[(1 + ν)(1 − 2ν)]')}
        <p><var>G</var> is the shear modulus; <var>λ</var> is the other Lamé parameter; <var>I</var> is the identity tensor; <code>tr</code> is the sum of diagonal tensor entries. This equation explains the material parameters. The actual shell formulation enforces its shell constitutive assumptions and the solver updates stresses as the mesh moves; this is not a claim that the whole specimen has infinitesimal displacement.</p>
        <p>A <code>linear_elastic</code> material is exported through <code>/MAT/LAW1</code>. It has no plastic yield curve: high computed stress does not automatically break or permanently deform that material. The elastic aluminium and steel choices are reference inputs, not complete models of metal crushing.</p>
        <h3>Tabulated isotropic plasticity</h3>
        <p>An <code>elastoplastic</code> material is exported through <code>/MAT/LAW36</code> with a table of yield stress against equivalent plastic strain. At an introductory level, strain consists of elastic and plastic parts, and yielding is governed by the von Mises equivalent stress:</p>
        ${formula('Equivalent stress and isotropic yielding', 'ε = εe + εp;   s = σ − tr(σ)I/3;   σeq = √[(3/2) s:s];   Φ = σeq − σy(ε̄p) ≤ 0')}
        <p><var>s</var> is deviatoric stress; <code>s:s</code> means the sum of the squared tensor components. <var>σ</var><sub>y</sub> is the table-defined yield stress, and <var>ε̄</var><sup>p</sup> is accumulated equivalent plastic strain. In associated isotropic J2 plasticity, <code>dε̄p = √[(2/3) dεp:dεp]</code>. These are explanatory constitutive relations; OpenCourant performs the integration, rather than a Python return-mapping routine in this repository.</p>
        <p>The exported table has one hardening curve; the interface does not supply a family of calibrated strain-rate curves. The first point must have zero plastic strain, later plastic strains strictly increase, and yield stress must stay positive and nondecreasing. The validator rejects softening because this workflow supplies no objective damage model. The <a href="https://help.altair.com/hwsolvers/rad/topics/solvers/rad/mat_law36_plas_tab_starter_r.htm" target="_blank" rel="noreferrer">LAW36 keyword reference</a> explains the underlying tabulated material model and its broader solver capabilities.</p>
        <p>The assumed PLA entry uses <code>ρs = 1240 kg/m³</code>, <code>E = 3000 MPa</code>, <code>ν = 0.36</code>, and the points <code>(0, 52), (0.02, 55), (1, 55)</code> in plastic-strain/MPa coordinates. A point such as <code>(0.02, 55)</code> means 2% <strong>equivalent plastic strain</strong> at a yield stress of 55 MPa; it is not a point on the total engineering strain curve of the porous specimen.</p>
        <h3>Through-thickness response</h3>
        <p>The production mesh uses DKT18 triangular shell elements with five integration points through the thickness. Membrane and bending contributions develop through the shell kinematics and material integration. A schematic shell resultant description is <code>N = ∫ σ dz</code> and <code>M = ∫ zσ dz</code>, integrated from <code>−tw/2</code> to <code>+tw/2</code>. Here <var>N</var> is membrane force per unit length and <var>M</var> is bending moment per unit length; these symbols are explanatory and are not extra UI histories.</p>
        <p>The local workflow does not introduce fracture, element erosion, damage, thermal coupling, FDM layer anisotropy, residual printing stress or material calibration. A case can finish successfully while those physical effects remain outside the selected model.</p>`
    },
    {
      id: 'explicit-dynamics',
      title: '6. Dynamic balance and explicit time integration',
      html: `
        <h3>Balance of forces</h3>
        ${equation('Discrete dynamic equilibrium', '<mrow><mi>M</mi><mover accent="true"><mi>u</mi><mo>¨</mo></mover><mo>=</mo><msub><mi>f</mi><mi>ext</mi></msub><mo>+</mo><msub><mi>f</mi><mi>contact</mi></msub><mo>−</mo><msub><mi>f</mi><mi>int</mi></msub><mo>−</mo><msub><mi>f</mi><mi>damp</mi></msub></mrow>')}
        <p><var>M</var> is the assembled mass matrix, <var>u</var> contains nodal degrees of freedom, and the terms on the right are applied loading, contact, internal resistance and damping forces. Shell rotations also have their corresponding inertial and moment balance. Internal forces follow from strains, stresses, thickness and element geometry. Contact forces enforce interactions with the rigid planes and, if selected, the specimen itself.</p>
        <h3>Central differences</h3>
        <p>For an explanatory constant-step version of the explicit central-difference scheme, velocities are staggered between displacement times:</p>
        ${formula('Explicit central difference updates for a constant time step', 'aⁿ = M⁻¹(fextⁿ + fcontactⁿ − fintⁿ − fdampⁿ);  vⁿ⁺½ = vⁿ⁻½ + Δτ aⁿ;  uⁿ⁺¹ = uⁿ + Δτ vⁿ⁺½')}
        <p>The superscript identifies a time level, not a power. Each update uses the current force state, avoiding a global nonlinear equilibrium solve at every increment. The native solver also handles variable time steps, shell rotations, constraints, contacts and constitutive updates. The display equation is a teaching form, not a reproduction of every engine implementation detail.</p>
        <h3>Stability and cost</h3>
        ${formula('Indicative explicit stability bounds', 'Δτcritical ≤ 2/ωmax;   Δτelement ~ ℓcharacteristic/c;   Δτused ~ α × min(Δτlimiting)')}
        <p><var>ω</var><sub>max</sub> is the highest relevant angular frequency, <var>ℓ</var> is an element characteristic length, <var>c</var> is an appropriate material wave speed, and <var>α</var> is the user’s time-step scale. A simple axial wave estimate is <code>c ≈ √(E/ρ)</code> in consistent units. The actual critical value depends on element formulation, deformation, contact and other active controls. The project delegates this calculation to the solver; it does not prescribe a fixed CPU time step from the sampling grid.</p>
        <p>The request validator allows <code>0 &lt; α ≤ 0.9</code>; the default is 0.3. A smaller scale usually adds more integration cycles. Fine meshes, short edges, high stiffness and contact can increase runtime. Neither a stable run nor a low scale alone establishes temporal accuracy. See the <a href="https://help.altair.com/hwsolvers/rad/topics/solvers/rad/time_step_r.htm" target="_blank" rel="noreferrer">solver time-step reference</a> for the stability and characteristic-length interpretation.</p>
        <p>History interval and animation interval are <strong>output sampling</strong> settings. They do not replace the solver’s integration step. The current production decks do not activate mass scaling. CPU thread count changes execution resources; it does not change the physical model or enable a GPU finite-element solver.</p>`
    },
    {
      id: 'impact-model',
      title: '7. Free inertial impact',
      html: `
        <h3>Equivalent drop height initializes velocity</h3>
        ${equation('Equivalent drop speed and initial kinetic energy', '<mrow><msub><mi>v</mi><mn>0</mn></msub><mo>=</mo><msqrt><mrow><mn>2</mn><mi>g</mi><mi>h</mi></mrow></msqrt><mo>,</mo><mspace width="1em"/><msub><mi>K</mi><mn>0</mn></msub><mo>=</mo><mfrac><mn>1</mn><mn>2</mn></mfrac><mi>m</mi><msubsup><mi>v</mi><mn>0</mn><mn>2</mn></msubsup></mrow>')}
        <p>In the speed calculation, <code>g = 9810 mm/s²</code> and <var>h</var> is the requested equivalent drop height in mm, so speed is in mm/s. For joules, use speed in m/s in the kinetic-energy equation. Alternatively enter the initial speed directly. The resolver rejects a request containing both speed and drop height.</p>
        <p><strong>Gravity remains off during the solve.</strong> The height is used only to initialize the incoming speed; the model does not simulate a falling object traversing the full drop height. The top plane starts a small clearance above the specimen and coasts at the initialized speed until contact changes its motion.</p>
        ${formula('Approximate time to first contact through the initial gap', 'τcontact ≈ gap/v0')}
        <p>The impact duration must exceed this clearance-crossing time. This check prevents a case that ends before nominal first contact, but does not ensure that the chosen duration captures the entire collision and rebound.</p>
        <h3>Moving mass and measured force</h3>
        <p>The guided top plane has the entered impactor mass and one permitted translational direction. Lateral translations and all rotations of its reference node are constrained. For the positive-toward-support sign convention, its one-dimensional balance is:</p>
        ${equation('Mass acceleration check in positive compression convention', '<mrow><mi>F</mi><mo>=</mo><mi>m</mi><mo>(</mo><mi>g</mi><mo>−</mo><mfrac><mrow><mi>d</mi><mi>v</mi></mrow><mrow><mi>d</mi><mi>τ</mi></mrow></mfrac><mo>)</mo></mrow>')}
        <p>Here <var>F</var> is the upward force magnitude represented as a positive compressive contact resultant. In this model <var>g</var> is zero during the solve. When <var>m</var> is in kg and acceleration is in mm/s², divide the right side by 1000 to obtain newtons. This relation underlies a force–acceleration consistency screen.</p>
        <h3>Rebound and restitution</h3>
        ${formula('End-time restitution estimate', 'eend = −vfinal/vinitial')}
        <p>This quantity is reported only if the recorded initial speed is positive, the final velocity is upward (negative), and final force is at most 1% of peak force, with a tiny absolute numerical floor. It is an estimate at the captured end time. A short run still in contact cannot supply a separated rebound coefficient.</p>
        <p>Initial impactor energy, final impactor energy and their difference are also reported. Energy lost by the impactor can reside in recoverable specimen strain energy, specimen motion, plastic work and contact mechanisms. The difference alone is not a measured dissipation partition.</p>`
    },
    {
      id: 'compression-model',
      title: '8. Displacement-controlled compression and hold',
      html: `
        <h3>Target compression</h3>
        ${equation('Target displacement from requested terminal engineering strain', '<mrow><msub><mi>d</mi><mi>max</mi></msub><mo>=</mo><msub><mi>ε</mi><mi>target</mi></msub><mi>H</mi></mrow>')}
        <p>You may enter target strain or target displacement. The resolver rejects both at once. It also requires more than 5% of the original height to remain between the planes, so actual target compression must be strictly less than <code>0.95 H</code>. The upper plane initially touches the nominal envelope and its motion is prescribed; its entered mass does not determine the compression speed.</p>
        <h3>A smooth quintic ramp</h3>
        <p>Let loading duration be <var>T</var> and normalized time be <code>s = τ/T</code>. An ideal continuous motion with smooth start and stop is:</p>
        ${formula('Ideal smooth ramp displacement, velocity and acceleration', 'd(τ) = dmax(10s³ − 15s⁴ + 6s⁵);  ḋ(τ) = (30dmax/T)s²(1 − s)²;  d̈(τ) = (60dmax/T²)s(1 − s)(1 − 2s)')}
        <p>At both endpoints, velocity and acceleration are zero. This reduces abrupt inertial excitation compared with starting an imposed platen at its full speed. The negative of <code>ḋ</code> is written to the solver’s selected coordinate component because the top plane moves toward coordinate zero.</p>
        <p>The actual implementation samples the velocity shape at <strong>201 equally spaced times</strong> and normalizes its trapezoidal integral so its piecewise-linear integral equals the requested displacement. Consequently the exported motion closely follows the ideal quintic but is a tabulated, normalized velocity function rather than an exact symbolic quintic.</p>
        ${formula('Actual velocity-table normalization', 'qj = −30 sj²(1 − sj)²;   vtable,j = qj × dmax/[−trapz(qj, τj)]')}
        <p>After loading, the speed stays zero for the requested hold. Total model time is <code>Ttotal = Tloading + Thold</code>. A hold allows the dynamically evolved force and energy to be observed at fixed platen position; it does not by itself guarantee equilibrium. A zero hold is permitted.</p>
        <h3>Quasi-static behavior is checked, not assumed</h3>
        <p>Although the test is often intended as compression with little inertia, it uses the same explicit dynamic equations as impact. Loading too quickly can produce a rate-dependent structural response even with a rate-independent material. The code screens time-matched kinetic/internal energy and retains the dynamic history. Slower loading, contact and mesh studies remain separate evidence.</p>`
    },
    {
      id: 'contact-and-damping',
      title: '9. Contact, friction and numerical damping',
      html: `
        <h3>Rigid-plane fixture</h3>
        <p>The fixed and moving platens are infinite rigid <strong>nodal contact planes</strong>. The wall acts on specimen nodes; its contact interpretation does not include the shell thickness offset. A midsurface node at the box boundary is therefore the fixture’s nominal first-contact reference. The finite rectangles shown in the viewer are the solver’s drawing representation of these planes.</p>
        <h3>Friction</h3>
        ${formula('Introductory Coulomb friction relation', '|Ft| ≤ μ Fn;   sliding limit |Ft| = μ Fn')}
        <p><var>F</var><sub>n</sub> is compressive normal force, <var>F</var><sub>t</sub> is tangential friction force and <var>μ</var> is the friction coefficient. The application has separate coefficients for platen friction and self-contact friction. The inequality explains a friction limit; actual constraint/contact updates are solver operations. Zero selects frictionless interaction for the corresponding pair.</p>
        <h3>Folded-sheet self-contact</h3>
        <p>When enabled, <code>/INTER/TYPE25</code> supplies rounded thickness gaps for specimen self-contact and explicitly excludes nearby pairs on the same continuous sheet. This retains full assigned shell thickness in the self-contact definition while avoiding false same-sheet corner contacts. The local deck does not model edge–edge contact. If self-contact is disabled, folded walls can pass through each other; the pipeline records that limitation.</p>
        <h3>Damping controls</h3>
        <p>The numerical controls set DKT18 shell damping <code>dn</code> (default 0.0001) and self-contact damping <code>VisS</code> (default 0.05). Both are constrained to <code>[0, 1]</code> by the application. They are solver coefficients, not measured material viscosity or a guaranteed percentage of critical damping. Their mechanical effects must be assessed through the exported histories and suitable sensitivity studies.</p>
        <p>Self-contact friction energy and self-contact damping energy have explicit sources. Self-contact friction energy excludes platen friction. The extractor also retains available global friction/damping outputs and global/part artificial energies separately; it does not relabel one as the other or invent an unreported contribution.</p>`
    },
    {
      id: 'reported-response',
      title: '10. Force, stress, strain, stiffness and work',
      html: `
        <h3>Engineering stress and strain</h3>
        ${equation('Engineering compression stress and strain', '<mrow><msub><mi>σ</mi><mi>eng</mi></msub><mo>=</mo><mfrac><mi>F</mi><msub><mi>A</mi><mn>0</mn></msub></mfrac><mo>,</mo><mspace width="1em"/><msub><mi>ε</mi><mi>eng</mi></msub><mo>=</mo><mfrac><mi>d</mi><mi>H</mi></mfrac></mrow>')}
        <p>The footprint is the <strong>external envelope</strong> area, not the amount of solid material visible in a cross-section. Engineering stress in MPa therefore describes specimen response. It differs from the local shell stress shown by the color map. Engineering strain uses original height and does not represent local plastic strain.</p>
        <h3>Apparent modulus and stiffness</h3>
        ${formula('Apparent compressive modulus and structural stiffness', 'Eapp = slope of σeng versus εeng over 0.02 ≤ εeng ≤ 0.05;   K = Eapp A0/H')}
        <p>The result analyzer requires monotonic compression, coverage of the full 2–5% strain window and at least one recorded interior point. It interpolates force at the endpoints, includes the interior data and uses a straight least-squares fit with an intercept. The modulus is the <strong>specimen’s fitted response</strong>, not the input solid-material modulus. <var>K</var> has units N/mm. A quick test stopping at 2% legitimately has no 2–5% modulus.</p>
        <h3>Impulse and contact work</h3>
        ${equation('Contact impulse and signed contact work', '<mrow><mi>J</mi><mo>=</mo><mo>∫</mo><mi>F</mi><mo> </mo><mi>d</mi><mi>τ</mi><mo>,</mo><mspace width="1em"/><mi>W</mi><mo>=</mo><mo>∫</mo><mi>F</mi><mo> </mo><mi>d</mi><mi>d</mi></mrow>')}
        <p>Impulse is in N·s. Contact work in joules is the force–displacement integral in N·mm divided by 1000. The implementation uses the trapezoidal increment:</p>
        ${formula('Discrete signed contact work increment', 'ΔWi [J] = (Fi + Fi+1)/2 × (di+1 − di) / 1000')}
        <p>The net contact work sums all signed increments, including unloading. Positive-loading work sums increments with increasing displacement; “positive” refers to the loading direction rather than clamping force or work values to zero. Work is energy transferred through contact and may be recoverable. It is not automatically permanently dissipated energy.</p>
        <h3>Work to a strain limit</h3>
        <p>For monotonic compression beginning at or below zero displacement, work to the recorded strain limit integrates from zero to the actual final displacement. Work to 50% strain is available only if the history reaches 50%. The code interpolates the force at exactly <code>d = 0.5 H</code> and integrates to that point; it does not extrapolate an incomplete loading curve.</p>
        ${formula('Mass and envelope volume normalization', 'Specific work = W/m_specimen [J/kg];   Envelope work density = W/(A0 H) [J/mm³]')}
        <p>The 50% measure and the current-limit measure remain distinct. The maximum force and maximum compression describe the captured time window. Final platen displacement is not permanent specimen deformation unless an unloaded equilibrium state has independently been demonstrated.</p>`
    },
    {
      id: 'energy-accounting',
      title: '11. Energy accounting and source provenance',
      html: `
        <h3>What is measured and what is derived?</h3>
        <table><thead><tr><th>Quantity</th><th>Meaning in this application</th></tr></thead><tbody>
          <tr><td>Internal energy, IE</td><td>Direct solver global internal energy. Contains constitutive contributions; it is not synonymous with dissipation.</td></tr>
          <tr><td>Plastic work, PW</td><td>Direct solver plastic-work history when exported. It is not fracture or damage energy.</td></tr>
          <tr><td>Elastic energy estimate</td><td>For the sole linear-elastic specimen, IE. For the sole elastoplastic specimen, IE − PW. This is derived under the current no-damage/no-thermal material assumptions.</td></tr>
          <tr><td>Kinetic and rotational energy</td><td>Global histories retained separately, with specimen-part kinetic energy also retained when exported.</td></tr>
          <tr><td>Impactor kinetic energy</td><td>Derived from the actual platen velocity and assigned mass: ½m(v/1000)² in joules.</td></tr>
          <tr><td>Contact, spring and artificial energies</td><td>Actual global histories, retained with their solver identities. Global and specimen-part hourglass outputs stay separate.</td></tr>
          <tr><td>External work</td><td>Signed cumulative solver external work, including imposed-motion work where relevant.</td></tr>
        </tbody></table>
        <p>Absent optional quantities remain unavailable. The extractor does not replace missing energies with zero. For the current solver export, its accounted stored-energy aggregate is:</p>
        ${formula('Source-defined stored-energy aggregate', 'Estored = IE + KEglobal + Erot + Econtact + Eartificial,global + Espring')}
        <p>This aggregate follows the selected source histories. Its components are not summed again when the analyzer uses the aggregate. Plastic work is already part of the constitutive internal-energy accounting; adding both IE and PW as separate stored terms would double count it. Likewise, an aggregate contact-energy history should not be blindly added to all of its subcomponents.</p>
        ${formula('Energy balance residual and normalization', 'R(τ) = Estored(τ) − E0 − [Wext(τ) − Wext(0)];   ηE = max|R| / max(|E0|, max|Wext − Wext(0)|, 10⁻¹²)')}
        <p><var>E</var><sub>0</sub> is the recorded initial model energy (the initialized impactor kinetic energy for impact). The numerical screen passes at <code>ηE ≤ 0.05</code>. For a prescribed compression starting at rest, external work supplies the main reference scale. If required stored terms or signed external work are missing, the balance is unavailable.</p>
        <p>The extractor records source CSV column names, conversion factors, original solver units, solver release and binary/input hashes. This makes an energy figure traceable. If global and specimen-part hourglass histories disagree, both are retained and the discrepancy is recorded; the code does not hide it by selecting the more favorable value.</p>`
    },
    {
      id: 'numerical-checks',
      title: '12. Numerical checks and their exact acceptance rules',
      html: `
        <p>These rules are the current application’s explicit screens in <code>results.py</code>, <code>geometry.py</code> and <code>verification.py</code>. They are not a universal standard for every TPMS test.</p>
        <table><thead><tr><th>Screen</th><th>Current code rule</th><th>Interpretation</th></tr></thead><tbody>
          <tr><td>Solver completion</td><td>Successful process exit and normal termination; actual history and animation files required</td><td>The engine completed and produced the expected outputs.</td></tr>
          <tr><td>Geometry quality</td><td>Recorded connectedness, normal, boundary and triangle gates must pass</td><td>Generated mesh is admissible under these checks.</td></tr>
          <tr><td>Energy balance</td><td>Maximum normalized residual ≤ 5%</td><td>Selected global accounting is sufficiently consistent for this screen.</td></tr>
          <tr><td>Artificial/internal energy</td><td>Maximum absolute global <em>or</em> specimen-part artificial energy, whichever is larger, divided by peak absolute global IE ≤ 5%</td><td>Conservative artificial-energy screen; no mesh convergence proof.</td></tr>
          <tr><td>Impact force–acceleration</td><td>Normalized RMS difference ≤ 15%; at least three active interior samples</td><td>Contact resultant agrees sufficiently with differentiated platen motion at the recorded sampling.</td></tr>
          <tr><td>Monotonic compression</td><td>Every displacement increment ≥ −10⁻⁸ mm</td><td>The compression postprocessing assumptions apply to the recorded path.</td></tr>
          <tr><td>Quasi-static compression screen</td><td>Maximum time-matched kinetic/internal ratio ≤ 5%, only where IE exceeds max(1% peak IE, 10⁻¹² J)</td><td>Inertia is limited under this energy criterion during resolved loading.</td></tr>
          <tr><td>Convergence evidence</td><td>Independent recorded evidence required; absent evidence is unavailable</td><td>A completed single run cannot assert its own convergence.</td></tr>
        </tbody></table>
        <h3>Force–acceleration screen</h3>
        ${formula('Impact consistency error', 'Fma,i = m(g − gradient(v, τ)i)/1000;   ηF = √mean[(Fma − F)²]active / max(Fpeak, 10⁻¹²)')}
        <p>The active set contains force above <code>max(0.05 Fpeak, 10⁻⁹ N)</code> and excludes the first and last records. Differentiation is sampling-sensitive. The screen is unavailable if too few active samples exist. It checks motion/resultant consistency; it does not establish material or contact-model validity.</p>
        <h3>Quasi-static screen</h3>
        ${formula('Time matched kinetic to internal energy ratio', 'ηQS = maxactive [Kspecimen/IE]')}
        <p>When available, the numerator uses specimen-part translational KE plus global rotational energy, because only the specimen rotates in the guided-plane fixture. This excludes the prescribed platen’s translational KE. Otherwise the analyzer uses conservative global KE and explicitly says so. Removing an initial low-IE interval prevents meaningless division by near-zero energy; the active criterion is recorded above.</p>
        <h3>Understanding a status label</h3>
        <p><code>checks_failed</code> means at least one check failed. <code>checks_incomplete</code> means no check failed but at least one required item is unavailable. <code>checks_passed</code> means all recorded checks passed. These labels concern numerical evidence; <code>experimental_validation</code> remains separate. A quick demonstration may finish and display useful results with incomplete convergence evidence.</p>`
    },
    {
      id: 'sensitivity-and-references',
      title: '13. Sensitivity studies and analytical reference problems',
      html: `
        <h3>Paired impact sensitivity</h3>
        <p><code>compare_impact_runs</code> compares actual completed histories. It demands the same physical model, solver/release and independently passing core numerical checks. A time-step comparison must retain identical original vertices/connectivity and change only the time-step scale. A mesh comparison must retain the time-step scale and change resolution, preserving physical wall thickness, phases, dimensions, cell counts, material, contact, damping and initial loading.</p>
        ${formula('Paired scalar relative difference', 'ηmetric = |metricA − metricB| / max(|metricA|, |metricB|, 10⁻¹²)')}
        <p>The three scalar measures are peak force, maximum compression and contact impulse. In addition, the entire force history is compared on the union of the actual sample times using interpolation inside their shared physical window:</p>
        ${formula('Force curve relative L2 difference', 'ηcurve = √{ ∫(FA − FB)² dτ / max[∫FA² dτ, ∫FB² dτ, 10⁻²⁴] }')}
        <p>The time-step limit is 5%; the mesh limit is 10%. Both runs must show separated rebound at the shared end: upward platen velocity and absolute final force no greater than 1% of their own peak. No time shifting, peak alignment, smoothing or extrapolation is used. This is a two-level sensitivity screen for a captured impact event, not an asymptotic convergence proof. The current comparison function is for impact; compression rate/contact sensitivity requires its own evidence.</p>
        <h3>Elastic axial coupon</h3>
        ${formula('Small strain elastic axial reference', 'k = EA/L;   F = kδ;   W = ½kδ²/1000 [J]')}
        <p>The independent compression benchmark uses a fully integrated, small-strain elastic cube with frictionless platens and free Poisson expansion. Its reference scope allows at most 1% compression. It checks measured stiffness, final force and contact/internal work against the analytical solution with 3% limits, and global energy balance with a 1% limit. It also verifies prescribed displacement and end-time coverage.</p>
        <h3>Lightweight elastic-cube impact</h3>
        ${formula('Elastic mass spring limit for the impact coupon', 'ω = √[k/(mkg/1000)];   δmax = v0/ω;   Fpeak = k v0/ω;   Tcontact = π/ω;   Jcontact = 2mkg v0/1000')}
        <p>Here <var>k</var> is in N/mm and <var>v</var><sub>0</sub> in mm/s. This reference approximates a light elastic cube as a spring under a heavier moving mass. The code requires cube mass at most 0.2% of platen mass and expected compression at most 1% of cube height. It uses 3% comparison tolerances and a 1% energy-balance limit. Actual contact duration is measured above 1% peak force, so the corresponding analytical active duration is <code>(π − 2 asin(0.01))/ω</code>, rather than the full contact duration.</p>
        <h3>Slender shell bending</h3>
        ${formula('Euler Bernoulli cantilever reference', 'I = b tw³/12;   ktip = 3EI/L³;   Ftip = ktip δtip;   W = ½Ftip δtip/1000 [J]')}
        <p>This benchmark uses the same DKT18 shell formulation on a narrow cantilever strip. <var>b</var> is width and <var>I</var> is second moment of area. The beam-limit guard requires <code>tw/L ≤ 0.02</code>, <code>b/L ≤ 0.1</code> and <code>δtip/L ≤ 0.01</code>. Force and internal-work limits are 5%, and energy balance is limited to 1%. Tip displacement and final time are checked too.</p>
        <p>The bounded reference suite contains two parameterized elastic compression cubes, one elastic impact cube and one shell cantilever. These jobs exercise units, material export, force conversion, shell bending and loading. They do not establish crushing accuracy, calibrated plasticity or experimental agreement for arbitrary TPMS cases.</p>
        <h3>Verification, calibration and validation answer different questions</h3>
        <dl><dt>Operational testing</dt><dd>Do the local server, native Windows tools, files, downloads and playback work?</dd><dt>Numerical verification</dt><dd>Do implementation checks, analytical references, resolution studies and energy/motion consistency support the computed solution?</dd><dt>Material calibration</dt><dd>Are constitutive inputs fitted to relevant measured material data?</dd><dt>Experimental validation</dt><dd>Does the model agree with physical tests for the intended geometry, loading and manufacturing process?</dd></dl>
        <p>Evidence for one question is not automatic evidence for the others. The application preserves this distinction in its output metadata.</p>`
    },
    {
      id: 'visualized-fields',
      title: '14. What the deformation and stress display represent',
      html: `
        <h3>Actual solver geometry</h3>
        <p>Animation frames come from the solver’s native animation files converted to legacy ASCII VTK. Extraction maps <code>NODE_ID</code> and <code>ELEMENT_ID</code> to the original specimen mesh and checks connectivity. Exported coordinates are already deformed. The extractor cross-checks those coordinates against the exported displacement vectors. It does not remesh the result or fabricate a final frame.</p>
        <p>Rigid-wall drawing nodes have zero specimen identity and are handled separately. Their finite drawing extents do not make the physical planes finite. History and animation are sampled independently, so the last animation time can differ slightly from the last history time.</p>
        <h3>Von Mises stress</h3>
        ${formula('Three dimensional von Mises equivalent stress', 'σVM = √{[(σxx − σyy)² + (σyy − σzz)² + (σzz − σxx)²]/2 + 3(τxy² + τyz² + τzx²)}')}
        <p>Von Mises stress is a scalar combination of the deviatoric stress state. It is useful for isotropic yielding, but is not a direct fracture criterion or a complete description of tension, compression and bending. The browser uses the <strong>actual exported shell von Mises scalar</strong>; it does not reconstruct a full tensor from this equation.</p>
        <h3>From element values to a continuous color map</h3>
        <p>The extractor takes the maximum of the available exported von Mises scalar fields per shell element, then projects those element values to shared vertices using the original triangle areas:</p>
        ${equation('Area weighted nodal display stress', '<mrow><msub><mi>σ</mi><mi>i,display</mi></msub><mo>=</mo><mfrac><mrow><munder><mo>∑</mo><mrow><mi>e</mi><mo>∋</mo><mi>i</mi></mrow></munder><msub><mi>A</mi><mi>e,0</mi></msub><msub><mi>σ</mi><mi>e,export</mi></msub></mrow><mrow><munder><mo>∑</mo><mrow><mi>e</mi><mo>∋</mo><mi>i</mi></mrow></munder><msub><mi>A</mi><mi>e,0</mi></msub></mrow></mfrac></mrow>')}
        <p>The sums run over triangles incident on vertex <var>i</var>; <var>A</var><sub>e,0</sub> is original triangle area. This creates a readable display projection, not a direct nodal solver stress. Averaging can smooth discontinuities and local element peaks. Through-thickness locations are identified only if field names explicitly say upper or lower; a generic scalar export cannot establish the maximum bending stress through all five integration points.</p>
        <p>The animation deck also requests equivalent plastic-strain fields, including upper/lower exports, and thickness where supported. Their availability depends on the actual converter output. A geometry or stress color map should always be read alongside the global force/energy histories, sampling rates and source-field notes.</p>`
    },
    {
      id: 'worked-example',
      title: '15. A worked example using the quick presets',
      html: `
        <h3>Geometry shared by the quick cases</h3>
        <p>The quick Gyroid presets use a <code>20 × 20 × 20 mm</code> box, one cell per axis, six intervals per cell and <code>0.5 mm</code> wall thickness. Default loading is Z. Thus <code>H = 20 mm</code>, <code>A0 = 400 mm²</code>, <code>Vbox = 8000 mm³</code>, sampling spacing is <code>20/6 ≈ 3.333 mm</code>, and the initial scalar grid contains <code>7³ = 343</code> points. Node/triangle counts and area come from meshing and must be read from the actual prepared mesh.</p>
        <p>If the prepared surface area is <var>A</var><sub>s</sub>, the nominal relative density is <code>As × 0.5/8000</code> and assumed-PLA mass is <code>1240 × As × 0.5 × 10⁻⁹ kg</code>. No surface area or mass is guessed here.</p>
        <h3>Quick impact</h3>
        <p>With a <code>0.1 kg</code> moving mass and <code>10 mm</code> equivalent drop height, <code>v0 = √(2 × 9810 × 10) ≈ 442.945 mm/s</code>. Initial kinetic energy is <code>0.5 × 0.1 × 0.442945² = 0.00981 J</code>. The <code>0.1 mm</code> gap takes approximately <code>0.1/442.945 ≈ 0.0002258 s</code>, or <code>0.226 ms</code>, to cross before nominal contact.</p>
        <p>The requested duration is <code>0.004 s</code>. It exceeds the gap-crossing time, but whether it captures rebound is determined from the actual force and velocity histories. With 2000 history intervals, the requested history spacing is <code>2 μs</code>; 30 animation intervals request about <code>0.133 ms</code> between frames. These are output intervals, not integration steps.</p>
        <h3>Quick compression</h3>
        <p>Target strain is <code>0.02</code>, meaning 2%, so target displacement is <code>0.4 mm</code>. The ramp lasts <code>0.025 s</code> and hold lasts <code>0.005 s</code>, totaling <code>0.030 s</code>. At the ideal ramp midpoint, displacement is <code>0.2 mm</code> and peak speed is <code>1.875 dmax/T = 30 mm/s</code>. The exported normalized velocity table closely follows this shape.</p>
        <p>At an illustrative contact force of <code>100 N</code>, engineering stress would be <code>100/400 = 0.25 MPa</code>. This is an example of unit conversion, not a predicted solver force. A constant 100 N acting through 0.4 mm would transfer <code>0.04 J</code>; a real run uses its entire force–displacement curve instead.</p>
        <p>Because this preset stops at 2% strain, it cannot produce the 2–5% apparent modulus or work to 50% strain. Those results correctly remain unavailable. Available results include the captured peak force, displacement, work to the current strain limit, real energy histories and their recorded numerical checks.</p>
        <p>To connect these equations to each screen control, continue to the <a href="/guide/inputs">input reference</a>. To follow the functions and artifacts that implement them, open the <a href="/guide/implementation">implementation guide</a>. For the native engine’s broader capabilities and source, see the <a href="https://github.com/OpenCourant/OpenCourant" target="_blank" rel="noreferrer">OpenCourant project</a>; the application intentionally exposes only the choices described here.</p>`
    }
  ]
};

export default buildMathematicsWalkthrough(referenceChapter);
