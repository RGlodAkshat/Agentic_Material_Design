// Teaching narrative for the production local_sim model. Technical details,
// exact acceptance rules and existing anchors remain in mathematics.js.
const formula=(label,text)=>`<div class="equation" role="math" aria-label="${label}"><code>${text}</code></div>`;
const math=(label,body)=>`<div class="equation"><math xmlns="http://www.w3.org/1998/Math/MathML" display="block" aria-label="${label}">${body}</math></div>`;
const simple=text=>`<div class="math-in-plain-terms"><p><strong>In plain terms.</strong> ${text}</p></div>`;
const example=text=>`<div class="math-worked-note"><p><strong>Example.</strong> ${text}</p></div>`;
const terms=items=>`<dl class="math-symbols">${items.map(([name,meaning])=>`<dt>${name}</dt><dd>${meaning}</dd>`).join('')}</dl>`;

const steps=[
  {
    id:'scope-and-symbols',title:'Choose the physical question and understand the model',
    lead:'Before calculating anything, decide what you want to do to the specimen: strike it with a moving mass, or compress it by a prescribed amount.',
    html:`
      <p>A <strong>specimen</strong> is the lattice sample being tested. A <strong>platen</strong> is the loading surface above or below it. Our model places a sheet-based TPMS specimen between a fixed lower plane and a guided upper plane.</p>
      <table><thead><tr><th>Loading path</th><th>What we prescribe</th><th>What the solver finds</th></tr></thead><tbody>
        <tr><td>Impact</td><td>Impactor mass and initial speed, or an equivalent drop height</td><td>Contact force, compression, motion, energies and captured rebound</td></tr>
        <tr><td>Compression</td><td>A target platen displacement or nominal strain, loading duration and optional hold</td><td>The force and deformation needed to follow that motion, plus energies</td></tr>
      </tbody></table>
      ${simple('We tell the model what the specimen is made of, how it is shaped and how it is loaded. We do not enter the answer, the force curve or a deformation animation.')}
      <h3>The FEM model we actually use</h3>
      <p><strong>FEM means finite element method.</strong> It replaces a continuous structure with connected mathematical pieces called elements. Our production model uses <strong>three-node DKT18 triangular shell elements with five integration points through the thickness</strong>. OpenCourant performs a <strong>nonlinear explicit dynamic analysis</strong>.</p>
      <p><strong>Nonlinear</strong> means the response can change as the lattice rotates, deforms, yields or makes new contact. <strong>Dynamic</strong> means mass and acceleration matter. <strong>Explicit</strong> describes how the solver advances the motion through small time increments.</p>
      <h3>Who does which calculation?</h3>
      <ol class="math-workflow"><li>Python validates the inputs and generates the geometry and solver files.</li><li>OpenCourant calculates the finite-element response.</li><li>Python reads the actual solver output and computes summary metrics.</li><li>The browser displays the saved graphs and deformed shapes.</li></ol>
      <p>The chat agent can request and inspect these operations. It does not replace the FEM solver or invent its numerical results.</p>
      <p class="math-reading-note">Read the following steps in order. Steps 7 and 8 are <strong>alternative loading paths</strong>: one run uses its selected test, not both. Each step explains the idea first; expandable technical details retain the full formulation and its limitations.</p>`
  },
  {
    id:'units',title:'Validate the inputs and make the units consistent',
    lead:'A correct equation gives the wrong answer if millimetres, metres and kilograms are mixed without conversion.',
    html:`
      <p>The input form accepts dimensions in millimetres, mass in kilograms and material density in kg/m³. The solver input uses a consistent <strong>N–mm–tonne–s</strong> system. Python performs the conversions when writing the solver files.</p>
      ${formula('Mass, density, stress and energy conversions','1 tonne = 1000 kg\nρsolver [tonne/mm³] = ρinput [kg/m³] × 10⁻¹²\n1 N/mm² = 1 MPa\n1 N·mm = 0.001 J')}
      ${terms([['Force F, in N','A push or pull.'],['Stress σ, in MPa','Force per unit area; 1 MPa equals 1 N/mm².'],['Displacement u or d, in mm','A change in position.'],['Strain ε, dimensionless','Relative deformation; for example, 0.01 means 1%.'],['Time τ, in s','Physical time represented by the model. It is not the CPU runtime.']])}
      <p>We use <strong>τ for time</strong> and <strong>t<sub>w</sub> for wall thickness</strong> so the two are not confused. The selected loading axis also defines the specimen height H and its perpendicular envelope area A₀.</p>
      ${example('With Z loading on a 20 × 20 × 20 mm specimen, H = 20 mm and A₀ = 20 × 20 = 400 mm². For X loading, height becomes Lx and the perpendicular area becomes Ly × Lz.')}
      <p>The resolver rejects invalid or conflicting inputs: for example, non-positive dimensions, or specifying both fixed thickness and target relative density. It saves the original request and the resolved case so the calculation can be traced later.</p>`
  },
  {
    id:'tpms-fields',title:'Describe the repeating lattice as a mathematical surface',
    lead:'The gyroid is first a formula describing a curved surface. It is not yet a finite-element mesh.',
    html:`
      <p>A <strong>unit cell</strong> is one repeating portion of the pattern. If an axis has length L and contains n repeats, its unit-cell length is:</p>
      ${math('Unit cell length equals specimen length divided by repeat count','<mrow><mi>a</mi><mo>=</mo><mfrac><mi>L</mi><mi>n</mi></mfrac></mrow>')}
      ${example('A 30 mm specimen with three repeats along X has a 10 mm cell length along X. Increasing to six repeats makes the cells 5 mm long inside the same outer box; it changes the physical design.')}
      <p>The code converts physical coordinates into periodic angles:</p>
      ${formula('Periodic coordinates in each axis','X = 2π nx x/Lx + φx\nY = 2π ny y/Ly + φy\nZ = 2π nz z/Lz + φz')}
      ${terms([['Lx, Ly, Lz','The outer specimen dimensions in mm.'],['nx, ny, nz','Positive integer repeat counts along the three axes.'],['φx, φy, φz','Phase offsets in radians: shifts of the pattern relative to the bounding box.']])}
      <p>For the gyroid, points on the sheet satisfy:</p>
      ${formula('Gyroid midsurface','fG = sin X cos Y + sin Y cos Z + sin Z cos X = 0')}
      <p><strong>f = 0 is an implicit surface:</strong> a point belongs to the surface when its coordinates make the equation zero. Diamond and Primitive use different functions, but the same downstream mechanical workflow.</p>
      ${simple('Imagine a curved patterned sheet fitted inside a box. Cell counts control its repetitions; phase offsets slide the pattern inside the box. Neither setting is the material stiffness.')}
      <p>These trigonometric level surfaces approximate TPMS families. The generator does not solve an exact zero-mean-curvature problem. It extracts one midsurface and later assigns shell thickness.</p>`
  },
  {
    id:'sampling-and-thickness',title:'Generate the mesh, check it and assign wall thickness',
    lead:'The computer samples the surface equation and turns it into connected triangles. Those triangles become the pieces used by FEM.',
    html:`
      <p><strong>Sampling</strong> means evaluating the surface formula at a grid of positions. With s sampling intervals per unit cell:</p>
      ${formula('Sampling intervals and grid-point count','Δxi = Li/(ni s)\nNgrid = (nx s + 1)(ny s + 1)(nz s + 1)')}
      ${example('For a 20 mm cube with one cell per axis and s = 6, grid spacing is 20/6 ≈ 3.333 mm and the initial sampling grid has 7³ = 343 points. These are sampling points, not the final FEM node count.')}
      <p>Marching cubes extracts a triangle surface. The code projects and smooths it conservatively, then checks connectivity, triangle orientation, edge quality and boundary coverage. Actual node counts, triangle counts and surface area come from the generated mesh; they cannot be inferred from s alone.</p>
      <h3>Nodes, elements and shells</h3>
      <p>A <strong>node</strong> is a mesh location where motion is represented. An <strong>element</strong> connects nodes and describes how that piece resists stretching and bending. Our shell mesh represents the sheet midsurface with an assigned thickness; it does not require multiple solid elements stacked across that thickness.</p>
      ${simple('Increasing samples per cell refines the representation of a chosen design. Increasing cells per axis changes the design itself. These are different experiments.')}
      <h3>Two ways to define the walls</h3>
      ${formula('Thin-sheet volume, nominal relative density and mass','Vbox = Lx Ly Lz\nVsheet ≈ As tw\nρrelative ≈ As tw/Vbox\nm [kg] ≈ ρsolid [kg/m³] × As [mm²] × tw [mm] × 10⁻⁹')}
      ${terms([['As','Measured area of the triangulated midsurface, in mm².'],['tw','Assigned physical sheet thickness, in mm.'],['ρrelative','An estimated material-volume fraction; 0.30 means approximately 30% material.'],['ρsolid','Density of the constituent material, not the porous lattice as a whole.']])}
      <p>With <strong>fixed thickness</strong>, you enter t<sub>w</sub> and the program estimates density and mass. With <strong>target relative density</strong>, it computes t<sub>w</sub> ≈ ρ<sub>relative</sub>V<sub>box</sub>/A<sub>s</sub>. These are thin-sheet estimates; finite-thickness overlap and boundary clipping are not reconstructed as a solid volume.</p>
      <p>For a mesh-refinement study, keep the cell counts and physical thickness fixed. Otherwise, a changed response could come from a changed specimen rather than a better numerical representation.</p>`
  },
  {
    id:'material-laws',title:'Tell each shell element how the material behaves',
    lead:'Geometry says where the material is. The constitutive law says how stress develops when it deforms.',
    html:`
      <p>A <strong>constitutive law</strong> is a mathematical material description. The simplest elastic analogy is a spring: deformation stores energy and unloading can recover it. For one-dimensional elastic loading:</p>
      ${math('One dimensional Hooke law','<mrow><mi>σ</mi><mo>=</mo><mi>E</mi><mi>ε</mi></mrow>')}
      ${terms([['Young’s modulus E','Elastic stiffness of the solid material, in MPa. It is not automatically the apparent stiffness of the whole lattice.'],['Poisson ratio ν','Coupling between longitudinal and transverse elastic deformation.'],['Yield stress σy','Stress level defining the onset of plastic flow under the selected yield criterion.'],['Plastic strain εp','The irreversible part of deformation represented by the material law.']])}
      <p>The full shell calculation has multiple stress and strain components. A schematic elastoplastic relation is:</p>
      ${formula('Schematic elastic and plastic strain split','ε = εe + εp\nσ = C : (ε − εp)')}
      <p>C represents elastic coupling and “:” means a tensor contraction. This explains the material idea; the native solver handles the actual shell stress integration as the geometry moves and rotates.</p>
      <p>The default assumed PLA is <strong>isotropic</strong> (the same material response in every direction) and <strong>rate-independent elastoplastic</strong> (no explicitly calibrated speed-dependent strength). It uses LAW36 with E = 3000 MPa, ν = 0.36, density 1240 kg/m³ and a tabulated hardening curve starting at 52 MPa.</p>
      ${example('The curve point (0.02, 55) means a yield stress of 55 MPa at 2% equivalent plastic strain. It does not mean that the entire lattice is compressed by 2%.')}
      <p>The alternative linear-elastic option uses LAW1. Five material integration points through shell thickness help represent stretching and bending. They are not five separate physical layers or a model of FDM print layers.</p>
      <p><strong>Current limits:</strong> the assumed material is not calibrated printed PLA. The production model has no calibrated fracture/damage law, print anisotropy or thermal coupling. Small overall compression does not rule out local yielding.</p>`
  },
  {
    id:'contact-and-damping',title:'Place the support and platen, and define contact',
    lead:'Before loading, the model must know what is held, what may move and which surfaces are allowed to touch.',
    html:`
      <p><strong>Boundary conditions</strong> describe motion restrictions and supports. Our fixed bottom plane supports the specimen. The top plane is guided along the selected loading axis; its lateral translations and reference-node rotations are constrained.</p>
      <p><strong>Contact</strong> transmits force when objects meet. The contact force is calculated during the run, not supplied as an input force curve. Before contact, a separated impactor does not push on the specimen.</p>
      <h3>Friction and self-contact</h3>
      ${formula('Introductory Coulomb friction limit','|Ft| ≤ μ Fn')}
      ${terms([['Fn','Normal compressive contact force.'],['Ft','Tangential friction force resisting sliding.'],['μ','Friction coefficient; μ = 0 gives frictionless contact for the selected interaction.']])}
      <p>There are separate platen-friction and self-contact-friction settings. <strong>Self-contact</strong> lets folded parts of the lattice interact with each other during deformation. Disabling it can let folded walls pass through one another.</p>
      <p>The production fixture uses infinite rigid nodal contact planes. Their finite rectangles in the viewer are drawing representations. The plane-contact approximation acts on midsurface nodes without a shell-thickness offset. Enabled TYPE25 self-contact uses the assigned thickness but does not model edge–edge contact in this workflow.</p>
      <h3>Damping</h3>
      <p>Damping controls influence oscillatory and contact behaviour. The shell and contact damping coefficients are solver settings, not measured PLA viscosity or a stated percentage of energy absorbed. Their effects must be assessed from the energy histories and sensitivity checks.</p>
      ${simple('Think of the lower plane as a support, the upper plane as a guided loading tool, contact as their mechanical interaction with the specimen, and friction as resistance to sliding.')}`
  },
  {
    id:'impact-model',title:'Loading path A — initialise an impact',
    lead:'In an impact run, we give the upper plane a mass and an initial velocity, then let contact determine its subsequent motion.',
    html:`
      <p>Enter either initial speed or equivalent drop height. Drop height is converted into speed using the free-fall energy relation:</p>
      ${math('Equivalent drop speed and initial kinetic energy','<mrow><msub><mi>v</mi><mn>0</mn></msub><mo>=</mo><msqrt><mrow><mn>2</mn><mi>g</mi><mi>h</mi></mrow></msqrt><mo>,</mo><mspace width="1em"/><msub><mi>K</mi><mn>0</mn></msub><mo>=</mo><mfrac><mn>1</mn><mn>2</mn></mfrac><mi>m</mi><msubsup><mi>v</mi><mn>0</mn><mn>2</mn></msubsup></mrow>')}
      ${terms([['h','Equivalent drop height; use metres with g = 9.81 m/s², or mm with g = 9810 mm/s².'],['m','Impactor mass, not specimen mass.'],['v0','Initial incoming speed. Use m/s with mass in kg to calculate energy in J.'],['K0','Initial impactor kinetic energy.']])}
      ${example('The quick preset has m = 0.1 kg and h = 0.01 m. Therefore v₀ ≈ 0.442945 m/s and K₀ = 0.00981 J.')}
      <p><strong>Gravity is off during this solve.</strong> The model starts the impactor close to the specimen with that equivalent speed. It does not numerically simulate the full fall from h.</p>
      ${formula('Travel through the initial clearance','τfirst contact ≈ initial gap/v0')}
      <p>Before contact, the impactor coasts across the clearance. After contact, the force decelerates it. With downward motion positive and gravity off:</p>
      ${formula('One dimensional impactor force balance','m dv/dτ = −Fcontact')}
      <p><strong>Impact duration is the observation window.</strong> It does not prescribe how long physical contact lasts. Too short a window can miss peak compression, unloading or rebound. A longer window generally adds solver work.</p>
      <p>If this is the selected test, continue to the explicit solver in Step 9. Step 8 describes the alternative compression path.</p>`
  },
  {
    id:'compression-model',title:'Loading path B — prescribe compression and hold',
    lead:'In a compression run, we control the top-plane movement instead of giving it a free initial impact velocity.',
    html:`
      <p>You can specify the target travel directly or specify a fraction of the original specimen height:</p>
      ${math('Target platen compression from engineering strain','<mrow><msub><mi>d</mi><mi>target</mi></msub><mo>=</mo><msub><mi>ε</mi><mi>target</mi></msub><mi>H</mi></mrow>')}
      ${example('For H = 20 mm and target strain 0.02, the target travel is 0.4 mm. This is 2% compression, not 20%.')}
      <p>The motion starts and stops smoothly rather than jumping instantly to full speed. For normalized time s = τ/T, an ideal smooth displacement ramp is:</p>
      ${formula('Ideal quintic compression ramp','d(τ) = dtarget (10s³ − 15s⁴ + 6s⁵)\ns = τ/T, for 0 ≤ τ ≤ T')}
      ${terms([['T','Loading duration: the time allowed to reach the target displacement.'],['s','Normalized time, running from 0 to 1 during loading.'],['Hold duration','Additional time at fixed platen position after the loading ramp.']])}
      <p>The implementation writes a normalized table of 201 velocity values whose integrated motion gives the requested travel. The quintic equation explains the intended shape; the actual input is a tabulated motion.</p>
      <p>The quick compression preset reaches 0.4 mm over 0.025 s and holds for 0.005 s, giving 0.030 s total. The force is an output: the solver calculates what is needed to follow that motion.</p>
      ${simple('Impact asks “what happens after this moving mass hits?” Compression asks “what force develops while the platen follows this movement?”')}
      <p>Compression still uses explicit dynamic equations. Calling it <strong>quasi-static</strong> requires evidence that inertia is sufficiently small. A slow-looking animation or a hold period alone is not that evidence.</p>`
  },
  {
    id:'explicit-dynamics',title:'Run the explicit FEM solver, one small increment at a time',
    lead:'The prepared geometry, material, supports, contact and loading now become solver input files. OpenCourant Starter prepares the numerical model; Engine advances its motion.',
    html:`
      <h3>The governing equation: Newton’s law for the whole mesh</h3>
      ${math('Discrete dynamic force balance','<mrow><mi>M</mi><mover accent="true"><mi>u</mi><mo>¨</mo></mover><mo>=</mo><msub><mi>f</mi><mi>external</mi></msub><mo>+</mo><msub><mi>f</mi><mi>contact</mi></msub><mo>−</mo><msub><mi>f</mi><mi>internal</mi></msub><mo>−</mo><msub><mi>f</mi><mi>damping</mi></msub></mrow>')}
      ${terms([['M','Mass matrix: the distribution of inertia over the mesh degrees of freedom.'],['u, v, a','Nodal displacement, velocity and acceleration. Shells also have rotational motion.'],['Internal forces','The resistance developed by element stresses as the lattice stretches and bends.'],['Contact and external forces','Interactions with other surfaces and any other applied loading.']])}
      <p>A <strong>degree of freedom</strong> is an independent motion variable. FEM approximates motion within an element from its nodal variables. Schematically, u(x) ≈ Σ Nᵢ(x)uᵢ, where Nᵢ are interpolation functions. The actual DKT18 shell also represents its bending and rotational behaviour.</p>
      ${formula('Schematic assembly of element internal forces','fint = Σelements ∫ Beᵀ σe dVe')}
      <p>B relates element deformation to strain; σ is material stress. The integral and element sum convert local material resistance into forces acting on the connected mesh. This is an explanatory finite-element expression, not an assertion that Python assembles and solves these forces itself.</p>
      <h3>What happens inside one increment?</h3>
      <ol><li>Evaluate the current deformation and contact state.</li><li>Update material stresses and the associated element forces.</li><li>Calculate nodal accelerations from the unbalanced forces.</li><li>Update velocities and positions, including the shell’s relevant rotations and constraints.</li><li>Update energy accounting, choose the next stable increment and continue.</li></ol>
      ${formula('Constant-step teaching form of central differences','an = M⁻¹ (fexternal,n + fcontact,n − finternal,n − fdamping,n)\nvn+½ = vn−½ + an Δτ\nun+1 = un + vn+½ Δτ')}
      <p>n labels a time level, not an exponent. Half-level velocities are part of the integration scheme. The engine also handles variable steps and nonlinear shell/contact updates; the equations above illustrate the method.</p>
      <h3>Why can milliseconds of physics take minutes to calculate?</h3>
      ${formula('Indicative stability and runtime relationships','Δτcritical ≤ 2/ωmax\nΔτelement ~ characteristic element length/material wave speed\nNumber of increments ~ simulated duration/typical Δτ')}
      <p>ωmax represents the highest relevant angular frequency. Small elements and active contact can limit the stable increment. The time-step scale applies a safety factor to the solver’s stability estimate; it is not a prescribed fixed time step.</p>
      <p>For illustration, a 0.004 s event with a constant 2 × 10⁻⁸ s increment would need 200,000 increments. This is an arithmetic example, not a measured step size or ETA for your run. More history frames do not replace those internal increments.</p>
      <p>The native mechanics runs on the CPU in this setup. A GPU used by the local LLM or browser does not mean the finite-element calculation is GPU-accelerated.</p>`
  },
  {
    id:'reported-response',title:'Read the recorded histories and calculate force and compression',
    lead:'After the engine runs, Python reads actual time histories. The result cards are calculated from those records, not from the chat model’s predictions.',
    html:`
      <p>A <strong>history</strong> is a sequence of saved values at successive times: force F(τ), platen displacement d(τ), velocity v(τ), and available energies. The extractor converts the native outputs into consistent units and signs.</p>
      ${formula('Positive compression measured from the nominal contact plane','d(τ) = −utop,axis(τ) − initial gap')}
      <p>The subtraction prevents empty-space travel through the impact clearance from being counted as specimen compression. Compression is initially negative during clearance travel, zero at the nominal contact plane, and positive as the platen moves past it.</p>
      ${math('Peak recorded contact force and maximum positive platen compression','<mrow><msub><mi>F</mi><mi>peak</mi></msub><mo>=</mo><munder><mo>max</mo><mi>i</mi></munder><mi>F</mi><mo>(</mo><msub><mi>τ</mi><mi>i</mi></msub><mo>)</mo><mo>,</mo><mspace width="1em"/><msub><mi>d</mi><mi>max</mi></msub><mo>=</mo><mi>max</mi><mo>(</mo><mn>0</mn><mo>,</mo><munder><mo>max</mo><mi>i</mi></munder><mi>d</mi><mo>(</mo><msub><mi>τ</mi><mi>i</mi></msub><mo>)</mo><mo>)</mo></mrow>')}
      <p>The cards show the largest values in the recorded histories. A coarsely saved history can miss a peak between outputs even if the solver used much smaller internal steps.</p>
      ${example('For a card reading dmax = 0.1836808 mm on a 20 mm specimen, nominal compression strain is 0.1836808/20 = 0.00918404, or about 0.9184%. This is overall platen travel, not the local strain of every shell element.')}
      ${formula('Engineering specimen stress and strain','σengineering = F/A₀\nεengineering = d/H')}
      <p>A₀ is the external envelope footprint, not the solid material area inside a porous section. Engineering stress differs from local shell stress. The ordinary compression report fits an apparent modulus over the full 2–5% strain window; a run stopping at 2% has insufficient data for that fitted quantity.</p>
      <p>Peak force and peak compression need not occur at the same instant. Their ratio is not automatically a material modulus or a fitted structural stiffness.</p>`
  },
  {
    id:'energy-accounting',title:'Calculate work, internal energy and rebound without confusing them',
    lead:'Force tells us the loading level. Energy tells us how motion and deformation exchange mechanical work.',
    html:`
      <h3>Work from the force–displacement history</h3>
      ${formula('Signed contact work and recorded trapezoidal increments','W = ∫ F dd\nΔWi [J] ≈ (Fi + Fi+1)/2 × (di+1 − di) × 0.001')}
      <p>The 0.001 converts N·mm into J. The integral adds work along the path. It is not Fpeak × dmax. Positive loading work adds the increments while the platen is advancing in compression; signed net work includes unloading contributions too.</p>
      <h3>Peak internal energy</h3>
      ${formula('Internal mechanical work rate and the reported peak','U̇ ~ ∫V σ : ε̇ dV\nUpeak = max recorded internal_energy_j')}
      <p>The first expression explains stress doing work as material deforms; the solver supplies the actual constitutive energy accounting. The card takes the maximum of the recorded global internal-energy history. Internal energy can include recoverable elastic energy and plastic work. A large peak is not automatically permanent absorption.</p>
      <h3>Rebound is a speed ratio</h3>
      ${math('Captured end-time rebound coefficient','<mrow><msub><mi>e</mi><mi>end</mi></msub><mo>=</mo><mfrac><mrow><mo>−</mo><msub><mi>v</mi><mi>final</mi></msub></mrow><msub><mi>v</mi><mi>initial</mi></msub></mfrac></mrow>')}
      <p>With downward speed positive, a rebounding impactor has a negative final velocity. The code reports this estimate only when it starts downward, finishes upward, and the final force is approximately zero under its 1%-of-peak screen. It is a captured-end-time measure, not a material constant.</p>
      ${formula('Kinetic energy and same-mass energy ratio','K = ½ mv²\nKfinal/Kinitial = eend²')}
      ${example('If eend = 0.90338, the final speed is about 90.34% of the initial speed and the final impactor kinetic energy is about 81.61% of its initial value. It does not mean 90.34% of the energy was returned.')}
      <p>Energy lost by the impactor may remain in specimen motion, recoverable strain energy, plastic work, friction or damping. Separate exported histories and a consistent energy balance are needed to identify those destinations. Unavailable contributions stay unknown rather than being filled with zero.</p>`
  },
  {
    id:'numerical-checks',title:'Check whether the numerical calculation is credible',
    lead:'A solver reaching the requested end time is necessary, but it does not establish accuracy, a complete collision or physical survival.',
    html:`
      <p>Python evaluates recorded evidence after extraction. The important questions are whether the solve terminated correctly, the mesh was admissible, the force and acceleration agree, and the energy accounting is reasonably consistent.</p>
      ${formula('Energy-balance screen, using non-overlapping recorded energy terms','Residual(τ) = Eaccounted(τ) − Einitial − Wexternal(τ)\nRelative error = max |Residual| / max(|Einitial|, max |Wexternal|, tiny floor)')}
      <p>Eaccounted is assembled from the appropriate non-overlapping solver terms, not by adding every available energy column. Otherwise the same energy could be counted twice. The project’s energy-balance screen uses a 5% limit.</p>
      ${formula('Impactor force–acceleration consistency, gravity off','Ffrom motion ≈ −m dv/dτ')}
      <p>This is independently compared with the recorded contact resultant over resolved contact, excluding endpoints and very low forces. Differentiating saved velocities is sensitive to output sampling. The current normalized RMS-error screen allows up to 15% of peak force.</p>
      <table><thead><tr><th>Check</th><th>What it tells us</th><th>What it does not establish</th></tr></thead><tbody>
        <tr><td>Solver completed</td><td>The native solver reached successful termination.</td><td>The whole physical event was captured.</td></tr>
        <tr><td>Geometry quality</td><td>The mesh passed the implemented admissibility gates.</td><td>Mesh-independent results.</td></tr>
        <tr><td>Energy balance / artificial energy</td><td>Recorded accounting and numerical-energy screens are acceptable.</td><td>Experimental agreement or fracture resistance.</td></tr>
        <tr><td>Quasi-static compression screen</td><td>The relevant recorded kinetic/internal-energy ratio is small under the implemented rule.</td><td>All loading-rate and contact effects are negligible.</td></tr>
        <tr><td>Convergence unavailable</td><td>A required refinement comparison has not been supplied.</td><td>Either a passed or a failed refinement study.</td></tr>
      </tbody></table>
      <p>These percentages are the project’s numerical screens, not universal material safety limits. Expand the technical details for the exact active intervals, denominator choices and missing-data behaviour.</p>`
  },
  {
    id:'sensitivity-and-references',title:'Repeat controlled checks before trusting a design comparison',
    lead:'To find out whether a result depends too much on numerical choices, change one numerical choice at a time while keeping the physical specimen and loading fixed.',
    html:`
      <h3>Mesh and time-step sensitivity</h3>
      <p>A mesh check increases sampling resolution while preserving cell counts, dimensions, material, loading and resolved physical wall thickness. A time-step check reduces the time-step scale while preserving the mesh and physical model.</p>
      ${formula('Implemented symmetric relative difference in a recorded quantity Q','Relative difference = |Qcandidate − Qreference|\n                      / max(|Qcandidate|, |Qreference|, tiny floor)')}
      ${example('If two otherwise matched runs give peak forces of 100 N and 103 N, the implemented difference is 3/103 ≈ 2.91%. It uses the larger absolute value in the denominator. This is an arithmetic illustration, not a newly executed comparison.')}
      <p>The implemented impact comparison also checks matching physical inputs and whether the shared observation interval captures separation. It compares time histories at common physical times, without shifting peaks to force agreement. Its current screens use 10% for a mesh change and 5% for a time-step change.</p>
      <p>A single successful refinement pair is a <strong>finite sensitivity screen</strong>, not proof of asymptotic convergence. Changing cells per axis or independently changing thickness changes the specimen and is not a clean mesh-refinement test.</p>
      <h3>Verification is different from validation</h3>
      <dl><dt>Verification</dt><dd>Are the chosen equations and numerical implementation behaving consistently? Analytical reference problems and refinement studies address parts of this question.</dd><dt>Validation</dt><dd>Does the model represent a real manufactured specimen under the intended conditions? This requires suitable experimental evidence and calibrated inputs.</dd></dl>
      <p>The <a href="/guide/validation">Validation &amp; evidence chapter</a> retains reference comparisons, recorded differences and limitations. Passing numerical checks cannot remove a mismatch with experiments. The current material law cannot certify crack initiation, delamination or fracture survival.</p>`
  },
  {
    id:'visualized-fields',title:'Turn saved results into graphs and deformation colours',
    lead:'The animation and charts are a view of saved solver output. They are not a second physics calculation performed by the website.',
    html:`
      <p>Three time scales matter: the engine’s internal increments, saved history intervals, and saved animation intervals. They have different purposes.</p>
      ${formula('Requested output spacing','Δτhistory = T/Nhistory\nΔτanimation = T/Nanimation')}
      ${example('The quick impact preset requests 2000 history intervals and 30 animation intervals over 0.004 s. That is 2 μs between requested history outputs and about 0.133 ms between requested animation frames, giving about 31 frames including the initial frame. These are not the engine’s integration increments; actual saved output can vary.')}
      <h3>Displacement and deformation scale</h3>
      ${formula('Displaced coordinates and displacement magnitude','xdeformed = xoriginal + u\n|u| = √(ux² + uy² + uz²)')}
      <p>The converted coordinates already contain the actual deformation; the viewer does not add the displacement twice. At scale 1× the geometry is not artificially exaggerated. A colour legend in mm shows displacement, not stress.</p>
      <p>The greatest nodal displacement can differ from platen compression. The former describes motion of a point on the lattice; the latter describes travel of the loading plane past its contact reference.</p>
      <h3>Von Mises stress</h3>
      ${formula('Equivalent von Mises stress from a stress tensor','σVM = √{[(σxx − σyy)² + (σyy − σzz)² + (σzz − σxx)²]/2\n        + 3(τxy² + τyz² + τzx²)}')}
      <p>This combines stress components into an equivalent-stress scalar useful for isotropic yielding. Our display uses actual exported scalar values; it does not reconstruct a missing stress tensor using this formula.</p>
      <p>Element values are projected to shared vertices using area-weighted averaging for display. That can smooth peaks. If only a generic shell scalar is exported, the plot cannot establish the maximum upper/lower bending stress through the wall. A colourful stress plot is not proof of fracture resistance.</p>
      <p>Charts connect selected recorded samples and retain source and sampling notes. Read those notes and the full-history statistics before interpreting the shape or apparent peaks.</p>`
  },
  {
    id:'worked-example',title:'Follow one quick case from inputs to an explainable result',
    lead:'Use this final example to connect the whole sequence. The input-derived calculations are separate from any measured solver response.',
    html:`
      <h3>Before the solver: quantities calculated from the quick-impact inputs</h3>
      <table><thead><tr><th>Step</th><th>Calculation</th><th>Meaning</th></tr></thead><tbody>
        <tr><td>Outer geometry</td><td>20 × 20 × 20 mm; one cell per axis</td><td>H = 20 mm, A₀ = 400 mm², Vbox = 8000 mm³</td></tr>
        <tr><td>Sampling</td><td>s = 6; 7³ = 343 sampling points</td><td>Sampling grid before triangle extraction; final mesh counts must be measured</td></tr>
        <tr><td>Wall and material</td><td>tw = 0.5 mm; assumed PLA</td><td>Mass follows the actual generated area, not a guessed node count</td></tr>
        <tr><td>Incoming impactor</td><td>m = 0.1 kg; h = 0.01 m</td><td>v₀ ≈ 0.442945 m/s; K₀ = 0.00981 J</td></tr>
        <tr><td>Clearance</td><td>0.1 mm / 442.945 mm/s</td><td>About 0.226 ms to reach the nominal contact plane</td></tr>
        <tr><td>Observation</td><td>T = 0.004 s</td><td>A 4 ms model window; complete rebound must still be checked in the output</td></tr>
      </tbody></table>
      <p>Next, Starter prepares the finite-element model and Engine advances the explicit dynamic equations. Contact, deformation and material response determine the histories. No initial-input formula alone supplies the true peak force.</p>
      <h3>After the solver: interpreting example card values</h3>
      <p>If the recorded cards read <strong>103.51 N</strong>, <strong>0.1836808 mm</strong>, <strong>0.0086482 J</strong> and <strong>0.90338</strong>, interpret them as follows. These values are an illustration using the quick-impact cards discussed with this application; they are not analytical targets or a promise that every new run reproduces the same numbers.</p>
      <ol><li><strong>Peak contact force:</strong> the maximum recorded platen contact resultant, approximately 103.51 N. It is not local stress.</li><li><strong>Maximum compression:</strong> 0.1836808/20 ≈ 0.9184% nominal compression. It does not establish the local shell strain or absence of yielding.</li><li><strong>Peak internal energy:</strong> approximately 0.0086482 J at its own peak time. It can include recoverable energy and is not a measured permanent dissipation value.</li><li><strong>Rebound:</strong> e = 0.90338 implies Kfinal/Kinitial ≈ e² ≈ 0.8161 for the same mass. The remaining impactor kinetic energy is about 0.008006 J, compared with about 0.00981 J initially.</li></ol>
      <p>The peaks need not be simultaneous. Do not add peak energies from different times to claim an energy balance. Use time-matched recorded histories and their actual numerical checks.</p>
      <h3>A short explanation for a professor</h3>
      <blockquote><p>We generate an implicit TPMS midsurface, discretise it with DKT18 triangular shells and assign thickness and a constitutive law. We define rigid-plane supports and contact, then apply either an initial impact velocity or a prescribed compression motion. OpenCourant solves the nonlinear explicit dynamic equations. Python extracts the recorded histories, calculates metrics and numerical checks, and displays the saved deformation. Numerical verification and experimental validation are assessed separately.</p></blockquote>
      <p>Continue to the <a href="/guide/inputs">input reference</a> to connect these ideas to the controls, or the <a href="/guide/implementation">implementation chapter</a> to follow the code. Use the <a href="/guide/validation">validation chapter</a> when discussing experimental evidence and reported discrepancies.</p>`
  }
];

export function buildMathematicsWalkthrough(reference){
  const originals=new Map(reference.sections.map(section=>[section.id,section]));
  return {...reference,
    readingMode:'walkthrough',
    description:'Follow one simulation from inputs to results, in order. Learn the FEM model, understand each equation in plain language, and distinguish measured outputs from numerical checks and physical validation.',
    sections:steps.map((step,index)=>{
      const original=originals.get(step.id);
      if(!original)throw Error('Missing mathematics reference: '+step.id);
      return {id:step.id,title:`${index+1}. ${step.title}`,
        html:`<p class="math-step-lead">${step.lead}</p>${step.html}<details class="math-technical"><summary>Technical formulation, exact rules and source references</summary><div class="math-technical-content">${original.html}</div></details>`};
    })};
}
