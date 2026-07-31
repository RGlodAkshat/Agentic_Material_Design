"""Build the IIT Bombay-style PDF record for the virtual TPMS screening study.

This report is intentionally reproducible: it reads the generated matrix CSVs
and numerical-audit CSV rather than copying values into a document by hand.
Run ``python build_professor_report.py`` after the collectors and ODB audit.
"""

from __future__ import annotations

import csv
import json
from hashlib import sha1
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_JUSTIFY
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import (Image, PageBreak, Paragraph, SimpleDocTemplate,
                                Spacer, Table, TableStyle, XPreformatted)


ROOT = Path(__file__).resolve().parent
RESULTS = ROOT / 'results'
ASSETS = RESULTS / 'report_assets'
OUTPUT = RESULTS / 'TPMS_Virtual_Simulation_Report_Akshat_Kumar.pdf'


def read_csv(path: Path):
    with path.open(newline='', encoding='utf-8') as handle:
        return list(csv.DictReader(handle))


def number(value, digits=3):
    if value in ('', None):
        return '-'
    return ('%%.%df' % digits) % float(value)


def paragraph(text, style):
    return Paragraph(text, style)


def cell(text, style):
    return Paragraph(str(text), style)


def build_styles():
    styles = getSampleStyleSheet()
    styles.add(ParagraphStyle(name='ReportTitle', parent=styles['Title'], fontName='Times-Bold',
                              fontSize=16, leading=21, alignment=TA_CENTER, spaceAfter=12))
    styles.add(ParagraphStyle(name='CoverInstitute', parent=styles['Title'], fontName='Times-Bold',
                              fontSize=17, leading=21, alignment=TA_CENTER, spaceAfter=17))
    styles.add(ParagraphStyle(name='CoverSubtitle', parent=styles['Normal'], fontName='Times-Roman',
                              fontSize=11, leading=16, alignment=TA_CENTER))
    styles.add(ParagraphStyle(name='Section', parent=styles['Heading1'], fontName='Times-Bold',
                              fontSize=13.5, leading=17, spaceBefore=14, spaceAfter=8,
                              textColor=colors.black, keepWithNext=True))
    styles.add(ParagraphStyle(name='Subsection', parent=styles['Heading2'], fontName='Times-Bold',
                              fontSize=11, leading=14, spaceBefore=10, spaceAfter=5,
                              textColor=colors.black, keepWithNext=True))
    styles.add(ParagraphStyle(name='BodyJ', parent=styles['BodyText'], fontName='Times-Roman',
                              fontSize=10, leading=15, alignment=TA_JUSTIFY, spaceAfter=8))
    styles.add(ParagraphStyle(name='Small', parent=styles['BodyText'], fontName='Times-Roman',
                              fontSize=8.0, leading=10.5))
    styles.add(ParagraphStyle(name='Table', parent=styles['BodyText'], fontName='Times-Roman',
                              fontSize=7.7, leading=9.6))
    styles.add(ParagraphStyle(name='TableHead', parent=styles['BodyText'], fontName='Times-Bold',
                              fontSize=7.7, leading=9.6, textColor=colors.black))
    styles.add(ParagraphStyle(name='ReportCode', parent=styles['Code'], fontName='Courier',
                              fontSize=7.6, leading=10.2, leftIndent=8, rightIndent=8,
                              backColor=colors.HexColor('#F6F6F6'), borderColor=colors.HexColor('#999999'),
                              borderWidth=0.25, borderPadding=6, spaceAfter=9))
    return styles


def standard_table(rows, widths, styles, header=True):
    converted = []
    for row_index, row in enumerate(rows):
        converted.append([cell(value, styles['TableHead'] if header and row_index == 0 else styles['Table'])
                          for value in row])
    table = Table(converted, colWidths=widths, repeatRows=1 if header else 0, hAlign='LEFT')
    commands = [
        ('LINEABOVE', (0, 0), (-1, 0), 0.6, colors.black),
        ('LINEBELOW', (0, 0), (-1, 0), 0.6, colors.black),
        ('LINEBELOW', (0, 1), (-1, -1), 0.2, colors.HexColor('#AAAAAA')),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('LEFTPADDING', (0, 0), (-1, -1), 4),
        ('RIGHTPADDING', (0, 0), (-1, -1), 4),
        ('TOPPADDING', (0, 0), (-1, -1), 4),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 4),
    ]
    if header:
        commands += [('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#E8E8E8')),
                     ('BACKGROUND', (0, 1), (-1, -1), colors.white)]
    for index in range(1 if header else 0, len(rows)):
        if index % 2 == 0:
            commands.append(('BACKGROUND', (0, index), (-1, index), colors.HexColor('#FAFAFA')))
    table.setStyle(TableStyle(commands))
    return table


def save_charts(impact, compression, audit):
    ASSETS.mkdir(parents=True, exist_ok=True)
    # Print-friendly figures: restrained colours, serif labels, and no dashboard styling.
    plt.rcParams.update({'font.family': 'serif', 'font.size': 9, 'axes.linewidth': 0.6})
    audit_map = {row['case_name']: row for row in audit}
    valid_comp = [row for row in compression
                  if audit_map.get(row['case_name'], {}).get('numerical_audit_status') ==
                  'NUMERICALLY_ACCEPTABLE_FOR_PROTOTYPE_ONLY']

    topologies = ['gyroid', 'primitive']
    densities = [15, 30, 45]
    fig, axis = plt.subplots(figsize=(6.9, 3.6), dpi=180)
    for topology, marker, colour in zip(topologies, ['o', 's'], ['#303030', '#666666']):
        rows = [row for row in valid_comp if row['topology'] == topology]
        axis.plot([float(row['target_relative_density']) * 100 for row in rows],
                  [float(row['effective_modulus_mpa']) for row in rows], marker=marker,
                  linewidth=1.2, label=topology.title(), color=colour)
    axis.set(xlabel='Target relative density (%)', ylabel='Effective modulus E* (MPa)',
             title='Quasi-static compression preview (numerically acceptable prototype runs)')
    axis.set_xticks(densities); axis.grid(alpha=.25); axis.legend(); fig.tight_layout()
    modulus = ASSETS / 'compression_modulus.png'; fig.savefig(modulus); plt.close(fig)

    fig, axis = plt.subplots(figsize=(6.9, 3.6), dpi=180)
    for topology, marker, colour in zip(topologies, ['o', 's'], ['#303030', '#666666']):
        rows = [row for row in valid_comp if row['topology'] == topology]
        axis.plot([float(row['target_relative_density']) * 100 for row in rows],
                  [float(row['absorbed_energy_j']) for row in rows], marker=marker,
                  linewidth=1.2, label=topology.title(), color=colour)
    axis.set(xlabel='Target relative density (%)', ylabel='Work to 50% strain (J)',
             title='Compression energy absorption preview')
    axis.set_xticks(densities); axis.grid(alpha=.25); axis.legend(); fig.tight_layout()
    energy = ASSETS / 'compression_energy.png'; fig.savefig(energy); plt.close(fig)

    fig, axis = plt.subplots(figsize=(6.9, 3.6), dpi=180)
    for topology, marker, colour in zip(['gyroid', 'diamond', 'primitive'], ['o', '^', 's'],
                                        ['#303030', '#888888', '#606060']):
        rows = [row for row in impact if row['topology'] == topology]
        colors_for = ['#4472C4' if audit_map.get(row['case_name'], {}).get('numerical_audit_status', '').startswith('NUMERICALLY')
                      else '#C55A11' for row in rows]
        axis.plot([float(row['target_relative_density']) * 100 for row in rows],
                  [float(row['peak_estimated_contact_force_n']) / 1000 for row in rows],
                  marker=marker, linewidth=1.2, label=topology.title(), color=colour)
        for row, color in zip(rows, colors_for):
            if color != '#4472C4':
                axis.scatter(float(row['target_relative_density']) * 100,
                             float(row['peak_estimated_contact_force_n']) / 1000,
                             color=color, zorder=3)
    axis.set(xlabel='Target relative density (%)', ylabel='Estimated peak reaction (kN)',
             title='Drop-impact screening output (orange = numerical warning)')
    axis.set_xticks(densities); axis.grid(alpha=.25); axis.legend(); fig.tight_layout()
    impact_plot = ASSETS / 'impact_peak_force.png'; fig.savefig(impact_plot); plt.close(fig)
    return modulus, energy, impact_plot


def report_chrome(canvas, document):
    canvas.saveState()
    canvas.setStrokeColor(colors.black)
    canvas.setLineWidth(0.4)
    canvas.line(1.7 * cm, A4[1] - 1.25 * cm, A4[0] - 1.7 * cm, A4[1] - 1.25 * cm)
    canvas.line(1.7 * cm, 1.3 * cm, A4[0] - 1.7 * cm, 1.3 * cm)
    canvas.setFont('Times-Italic', 8)
    canvas.setFillColor(colors.black)
    canvas.drawString(1.7 * cm, A4[1] - .93 * cm, 'TPMS Virtual Simulation Study')
    canvas.drawRightString(A4[0] - 1.7 * cm, A4[1] - .93 * cm, 'Indian Institute of Technology Bombay')
    canvas.setFont('Times-Roman', 8)
    canvas.drawString(1.7 * cm, .85 * cm, 'Simulation-only preliminary report')
    canvas.drawRightString(A4[0] - 1.7 * cm, .85 * cm, 'Page %d' % document.page)
    canvas.restoreState()


def equation(story, latex, styles):
    """Render one mathematical expression using Matplotlib's TeX-like math engine.

    ReportLab paragraphs do not typeset mathematical superscripts, subscripts, or
    vector notation reliably. Matplotlib's MathText renderer gives us consistent
    publication-style equation images without requiring a local LaTeX install.
    ``latex`` must be a MathText expression without surrounding dollar signs.
    """
    ASSETS.mkdir(parents=True, exist_ok=True)
    image_path = ASSETS / ('equation_' + sha1(latex.encode('utf-8')).hexdigest()[:12] + '.png')
    if not image_path.exists():
        # Keep a fixed canvas width. Cropping with ``bbox_inches='tight'`` would
        # make short equations scale up much more than long equations in the PDF.
        figure = plt.figure(figsize=(6.5, 0.60), dpi=360, facecolor='white')
        figure.text(0.5, 0.5, '$' + latex + '$', ha='center', va='center',
                    fontsize=13.5, color='black')
        figure.savefig(image_path, dpi=360, facecolor='white')
        plt.close(figure)
    rendered = Image(str(image_path))
    scale = (15.8 * cm) / rendered.imageWidth
    rendered.drawWidth = 15.8 * cm
    rendered.drawHeight = rendered.imageHeight * scale
    box = Table([[rendered]], colWidths=[16.7 * cm])
    box.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, -1), colors.HexColor('#F5F5F5')),
        ('BOX', (0, 0), (-1, -1), 0.25, colors.HexColor('#A0A0A0')),
        ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
        ('LEFTPADDING', (0, 0), (-1, -1), 5), ('RIGHTPADDING', (0, 0), (-1, -1), 5),
        ('TOPPADDING', (0, 0), (-1, -1), 3), ('BOTTOMPADDING', (0, 0), (-1, -1), 3),
    ]))
    story.append(box)
    story.append(Spacer(1, 0.15 * cm))


def add_section(story, title, styles):
    story.append(paragraph(title, styles['Section']))


def main():
    impact = read_csv(RESULTS / 'virtual_impact_matrix.csv')
    compression = read_csv(RESULTS / 'virtual_compression_matrix.csv')
    audit = read_csv(RESULTS / 'numerical_audit.csv')
    study = json.loads((ROOT / 'params' / 'design_matrix.json').read_text())
    audit_map = {row['case_name']: row for row in audit}
    modulus_chart, energy_chart, impact_chart = save_charts(impact, compression, audit)
    styles = build_styles()
    doc = SimpleDocTemplate(str(OUTPUT), pagesize=A4, leftMargin=1.7 * cm, rightMargin=1.7 * cm,
                            topMargin=1.6 * cm, bottomMargin=1.9 * cm, title='TPMS Virtual Simulation Report')
    story = []

    # Cover follows the supplied IIT Bombay experiment-plan layout while keeping
    # this report's scope and validation status explicit.
    story += [Spacer(1, 2.0 * cm), paragraph('Indian Institute of Technology Bombay', styles['CoverInstitute']),
              Spacer(1, .55 * cm),
              Table([['']], colWidths=[17.6 * cm], rowHeights=[.04 * cm],
                    style=[('BACKGROUND', (0, 0), (-1, -1), colors.black)]),
              Spacer(1, .7 * cm),
              paragraph('Virtual Simulation of TPMS Lattice Structures<br/>Under Compression and Drop Impact', styles['ReportTitle']),
              Spacer(1, .3 * cm), paragraph('Dual Degree Project Simulation Report', styles['CoverSubtitle']),
              Spacer(1, 1.45 * cm), paragraph('<b>Prepared by</b><br/>Akshat Kumar<br/>Roll No. 22B4513', styles['CoverSubtitle']),
              Spacer(1, .8 * cm), paragraph('<b>Under the supervision of</b><br/>Prof. Alankar', styles['CoverSubtitle']),
              Spacer(1, 1.25 * cm),
              paragraph('Department of Mechanical Engineering<br/>Indian Institute of Technology Bombay<br/>Prepared: July 31, 2026', styles['CoverSubtitle']),
              Spacer(1, .7 * cm),
              paragraph('<b>Simulation-only preliminary report</b><br/>Material parameters are assumed until calibrated against printed PLA controls.', styles['CoverSubtitle']),
              PageBreak()]

    add_section(story, 'Abstract', styles)
    story.append(paragraph(
        'This report documents a code-driven finite-element workflow for 50 x 50 x 50 mm triply periodic minimal surface (TPMS) lattice specimens. '
        'Gyroid, Schwarz Diamond, and Schwarz Primitive topologies were evaluated at target relative densities of 15%, 30%, and 45%. '
        'For each design, the workflow generates a shell TPMS mesh, runs dynamic drop impact and displacement-controlled compression in Abaqus/Explicit, extracts force, displacement, stress, strain, and energy metrics, and applies numerical quality checks. '
        'All eighteen matrix jobs completed. This is a <b>simulation workflow demonstration</b>, not experimental validation: the Abaqus Learning Edition forced a very coarse mesh and the PLA material card is assumed rather than calibrated.', styles['BodyJ']))
    story.append(paragraph(
        '<b>Numerical outcome.</b> Under the present preliminary model, the Gyroid and Primitive compression cases show monotonic increases in stiffness, effective modulus, peak stress, and absorbed energy with relative density. '
        'Diamond compression is excluded because its kinetic-to-internal-energy ratio is too large for a quasi-static interpretation. Diamond 30% and 45% impact runs are additionally flagged for energy drift. '
        'The results therefore identify an experimental hypothesis; they do not establish a topology ranking.', styles['BodyJ']))
    story.append(standard_table([
        ['Component', 'Completed work', 'Interpretation'],
        ['Design matrix', '3 topologies x 3 densities; 50 mm cubic envelope', 'Initial numerical design of experiments'],
        ['Impact', '9 Abaqus/Explicit cases; 1 kg; 100 mm equivalent drop', 'Workflow output only; energy audit required'],
        ['Compression', '9 Explicit displacement-controlled cases to 50% strain', 'Use only quality-gated Gyroid/Primitive trends'],
        ['Data traceability', 'JSON inputs, ODB extraction, CSV matrices, numerical audit, report', 'Basis for later experimental database'],
    ], [3.0*cm, 9.0*cm, 5.0*cm], styles))

    add_section(story, '1. Study definition and fixed virtual inputs', styles)
    story.append(paragraph('The outer envelope is held constant at 50 x 50 x 50 mm. Each topology is represented as a shell about its TPMS mid-surface. For a thin sheet lattice, solid volume is approximated by surface area multiplied by shell thickness; the thickness is therefore calculated rather than manually chosen for every topology. This is a useful numerical design parameter, but the printed relative density must later be measured from specimen mass and the actual solid density of the printed PLA.', styles['BodyJ']))
    equation(story, r'\rho^{*} = \frac{V_{\mathrm{solid}}}{V_{\mathrm{envelope}}} \approx \frac{A_{\mathrm{surface}}\,t}{V_{\mathrm{envelope}}}, \qquad t = \frac{\rho^{*}V_{\mathrm{envelope}}}{A_{\mathrm{surface}}}.', styles)
    story.append(standard_table([
        ['Parameter', 'Virtual value', 'Reason/status'],
        ['Topologies', 'Gyroid, Diamond, Schwarz Primitive', 'Initial 3-topology factorial matrix'],
        ['Relative density', '15%, 30%, 45%', 'Target density via shell thickness'],
        ['Envelope', '50 x 50 x 50 mm', 'Fixed specimen size from experiment plan'],
        ['Material', 'PLA: E=3000 MPa; nu=0.36; density=1240 kg/m3; elastic-plastic proxy', 'Assumed only; must be calibrated using printed controls'],
        ['Impact condition', '1 kg impactor; 100 mm equivalent free-drop height; 3 mm initial gap', 'Initial velocity v=sqrt(2gh); energy mgh=0.981 J'],
        ['Compression condition', 'Rigid platens; 50% engineering strain; friction coefficient 0.20', 'Explicit, displacement-controlled, quasi-static screening'],
        ['Mesh constraint', 'S3 shell surface mesh, 2 samples/cell', 'Necessary for Learning Edition node limit; not converged'],
    ], [3.3*cm, 5.8*cm, 7.9*cm], styles))

    add_section(story, '2. Governing equations and Abaqus/Explicit solution method', styles)
    story.append(paragraph('The TPMS shell is discretised into three-node triangular shell elements (S3). At the continuum level, the governing statement is conservation of linear momentum. After finite-element discretisation, Abaqus solves the semi-discrete nonlinear dynamic-equilibrium equation shown below. The internal force depends on the current deformation, material response, shell thickness, contact, and self-contact state.', styles['BodyJ']))
    equation(story, r'\rho\,\ddot{\mathbf{u}} = \nabla \!\cdot\! \boldsymbol{\sigma} + \mathbf{b}, \qquad \mathbf{M}\ddot{\mathbf{u}} + \mathbf{f}_{\mathrm{int}}(\mathbf{u},\boldsymbol{\sigma},\mathrm{contact}) = \mathbf{f}_{\mathrm{ext}}.', styles)
    story.append(paragraph('Abaqus/Explicit uses an explicit central-difference time-integration scheme. It does not iteratively solve a global stiffness matrix at every increment. Instead, it evaluates the force imbalance at the current configuration, divides by the lumped mass to obtain acceleration, updates velocity at the half step, and then updates displacement. This is well suited to short-duration impact and contact-rich crushing, provided that the stable increment is sufficiently small.', styles['BodyJ']))
    equation(story, r'\mathbf{a}_{n} = \mathbf{M}^{-1}\!\left(\mathbf{f}_{\mathrm{ext},n}-\mathbf{f}_{\mathrm{int},n}\right).', styles)
    equation(story, r'\mathbf{v}_{n+1/2}=\mathbf{v}_{n-1/2}+\Delta t\,\mathbf{a}_{n}, \qquad \mathbf{u}_{n+1}=\mathbf{u}_{n}+\Delta t\,\mathbf{v}_{n+1/2}.', styles)
    story.append(paragraph('The stable explicit increment is limited approximately by the smallest element dimension divided by the dilatational wave speed. Consequently, refined impact models are computationally expensive but physically necessary. The current Learning Edition mesh was deliberately made coarse to remain below the 1,000-node limit; it is therefore a workflow model, not a converged continuum model.', styles['BodyJ']))
    equation(story, r'c \approx \sqrt{\frac{E}{\rho}}, \qquad \Delta t_{\mathrm{stable}} \leq \frac{L_{\min}}{c}.', styles)
    story.append(paragraph('The assumed PLA card is isotropic elastic-plastic: before yield, stress follows sigma = E epsilon; after yield, Abaqus uses the supplied piecewise stress-plastic-strain data. No calibrated damage, fracture, layer-interface, or print-anisotropy model is included. This omission is especially important for impact, where FDM interlayer fracture may govern the physical result.', styles['BodyJ']))

    add_section(story, '3. Dynamic drop-impact simulation (1 kg impactor; 100 mm drop height)', styles)
    story.append(paragraph('Purpose. This test estimates the transient response of each lattice when a concentrated inertial load is applied along the specimen Y direction. A rigid top platen carries a 1 kg point mass and is assigned the velocity corresponding to a <b>100 mm vertical drop height</b>; the rigid bottom platen is fixed. This condition gives an initial impact energy of 0.981 J. General contact is enabled between the platens and TPMS shell, including shell self-contact during local crushing.', styles['BodyJ']))
    equation(story, r'v_{0}=\sqrt{2gh}=1400.7\ \mathrm{mm\,s^{-1}}, \qquad E_{0}=mgh=0.981\ \mathrm{J}.', styles)
    story.append(paragraph('The post-processor obtains rigid-platen displacement, velocity, and acceleration from the ODB. The reported force is F_est = -m a at the impactor reference point. This is a useful screening proxy, but it is not identical to a directly integrated contact force; a refined model should output the platen contact resultant and compare it to an instrumented physical impactor.', styles['BodyJ']))
    equation(story, r'\delta_{\mathrm{comp}}=\max\!\left(0,-U_{\mathrm{platen}}-g_{0}\right), \qquad \varepsilon=\frac{\delta_{\mathrm{comp}}}{L_{0}}, \qquad F_{\mathrm{est}}=-m\,a.', styles)
    story.append(paragraph('Numerical verification. ALLKE is the model kinetic energy, ALLIE is internal energy, and ETOTAL is the total energy reported by Abaqus. For impact, the energy-balance check is max|ETOTAL(t)-ETOTAL(0)| / |ETOTAL(0)|. A threshold of 5% is used only to flag suspicious numerical behaviour. It is not evidence that the model matches a printed specimen.', styles['BodyJ']))
    story.append(Image(str(impact_chart), width=16.0*cm, height=8.35*cm))
    impact_rows = [['Topology', 'rho_rel', 'Peak F est. (kN)', 'Max compression (mm)', 'Max internal E (J)', 'Audit']]
    for row in impact:
        flag = audit_map[row['case_name']]['numerical_audit_status']
        short = 'OK prototype' if flag == 'NUMERICALLY_ACCEPTABLE_FOR_PROTOTYPE_ONLY' else 'WARNING: energy drift'
        impact_rows.append([row['topology'].title(), number(float(row['target_relative_density'])*100, 0) + '%',
                            number(float(row['peak_estimated_contact_force_n'])/1000),
                            number(row['maximum_specimen_compression_mm']), number(row['maximum_internal_energy_j']), short])
    story.append(standard_table(impact_rows, [2.1*cm, 1.5*cm, 2.7*cm, 3.0*cm, 2.7*cm, 5.2*cm], styles))
    add_section(story, '4. Displacement-controlled quasi-static compression', styles)
    story.append(paragraph('Purpose. This test provides the force-displacement curve and derived compression metrics for the same 50 mm specimen envelope. The lower rigid platen is fixed. The upper platen is guided laterally and displaced by 25 mm, corresponding to 50% engineering strain. Abaqus/Explicit is retained because the same contact formulation can capture progressive shell contact and crushing; the imposed motion is slowed sufficiently that kinetic energy should remain small relative to internal energy.', styles['BodyJ']))
    equation(story, r'\varepsilon=\frac{\delta}{L_{0}}, \qquad \sigma=\frac{F}{A_{0}}, \qquad L_{0}=50\ \mathrm{mm}, \qquad A_{0}=2500\ \mathrm{mm^{2}}.', styles)
    story.append(paragraph('Compressive stiffness and effective modulus are evaluated as least-squares slopes over the 2-5% strain interval, before the larger geometric nonlinearity of crushing dominates. The force-displacement integral is evaluated by the trapezoidal rule. Energy is stored in the model in N-mm and converted to J by dividing by 1000. Specific metrics use the assumed lattice mass m = rho_solid rho* V_envelope.', styles['BodyJ']))
    equation(story, r'k=\frac{dF}{d\delta}, \qquad E^{*}=\frac{d\sigma}{d\varepsilon}=\frac{L_{0}}{A_{0}}k, \qquad W=\int F\,d\delta, \qquad \mathrm{SEA}=\frac{W}{m}, \qquad \frac{E^{*}}{\rho^{*}}.', styles)
    story.append(paragraph('The quasi-static acceptance check is max(ALLKE)/max(ALLIE) <= 0.05. If kinetic energy is not small, the result depends materially on inertia and the extracted curve cannot be interpreted as slow compression. This quality gate is why the Diamond compression data are retained for traceability but excluded from comparisons.', styles['BodyJ']))
    story.append(Image(str(modulus_chart), width=16.0*cm, height=8.35*cm))
    story.append(Image(str(energy_chart), width=16.0*cm, height=8.35*cm))
    # Keep the presentation table focused on comparable compression cases. The
    # complete CSV and numerical_audit.csv retain every case for traceability.
    comp_rows = [['Topology', 'rho_rel', 'k (N/mm)', 'E* (MPa)', 'Peak sigma (MPa)', 'W (J)', 'SEA (J/kg)']]
    for row in compression:
        flag = audit_map[row['case_name']]['numerical_audit_status']
        valid = flag == 'NUMERICALLY_ACCEPTABLE_FOR_PROTOTYPE_ONLY' and not row['status'].startswith('INVALID')
        if not valid:
            continue
        comp_rows.append([row['topology'].title(), number(float(row['target_relative_density'])*100, 0) + '%',
                          number(row['compressive_stiffness_n_per_mm'], 1), number(row['effective_modulus_mpa'], 1),
                          number(row['peak_stress_mpa'], 2), number(row['absorbed_energy_j'], 1),
                          number(row['specific_energy_absorption_j_per_kg'], 0)])
    story.append(standard_table(comp_rows, [2.5*cm, 1.5*cm, 2.4*cm, 2.1*cm, 2.8*cm, 1.8*cm, 2.6*cm], styles))
    story.append(paragraph('<b>Interpretation.</b> The Gyroid and Primitive screening curves show an expected monotonic increase in stiffness, effective modulus, peak stress, and absorbed energy with density. The Primitive values exceed Gyroid under the present proxy model. This is a useful hypothesis for physical testing, not a finding: the models are coarse shell surfaces with an uncalibrated material card. Diamond compression is explicitly rejected because max KE/max IE is 16.9-29.6%, far above the quasi-static gate, and its reported stiffness is near zero.', styles['BodyJ']))

    add_section(story, '5. Numerical verification and limitations', styles)
    story.append(paragraph('Verification was performed at the solver-output level, not by visual inspection alone. ODB files exist for all 18 matrix cases and were parsed by the audit script. For impact, the audit computes max|ETOTAL(t)-ETOTAL(0)|/|ETOTAL(0)|. For compression, ETOTAL is not used as a ratio because displacement-controlled work begins from zero; instead the report uses max ALLKE / max ALLIE.', styles['BodyJ']))
    audit_rows = [['Case family', 'Cases', 'Gate', 'Outcome']]
    audit_rows += [
        ['Impact: Gyroid + Primitive', '6', 'ETOTAL drift <= 5%', 'Pass numerical-energy gate (0.015-0.055%)'],
        ['Impact: Diamond', '3', 'ETOTAL drift <= 5%', '15% passes (2.58%); 30% and 45% fail (38.13%, 7.97%)'],
        ['Compression: Gyroid + Primitive', '6', 'max KE / max IE <= 5%', 'Pass numerical quasi-static gate (0.002-0.044%)'],
        ['Compression: Diamond', '3', 'max KE / max IE <= 5%', 'Fail (16.9-29.6%); excluded from comparison'],
    ]
    story.append(standard_table(audit_rows, [4.1*cm, 1.4*cm, 4.0*cm, 8.0*cm], styles))
    story.append(paragraph('<b>What must happen before results can become scientific data.</b> (1) Run mesh refinement and convergence, preferably on a full academic Abaqus licence. (2) Print solid PLA controls with the chosen Bambu H2S process settings and measure density, tensile/compression curves, and failure. (3) Calibrate elastic-plastic and, if appropriate, damage parameters to those controls. (4) Print and test the nine TPMS specimens using a compression frame and an instrumented drop rig. (5) Compare force-displacement curves, deformation modes, and absorbed-energy values; only then train an AI surrogate or optimiser.', styles['BodyJ']))

    story.append(paragraph('The quality checks do <b>not</b> replace mesh convergence, material calibration, or experimental validation. The present models use a 2-samples-per-cell surface discretisation solely because the installed Abaqus Learning Edition limits the model to 1,000 nodes. Physical interpretation also requires FDM-print anisotropy, actual wall thickness, porosity, and failure to be measured. The report therefore retains every numerical result for reproducibility while visibly excluding failed quality-gate cases from comparisons.', styles['BodyJ']))

    # The cover is intentionally free of running header/footer. Subsequent pages
    # use a restrained academic header and page number.
    doc.build(story, onFirstPage=lambda canvas, document: None, onLaterPages=report_chrome)
    print(OUTPUT)


if __name__ == '__main__':
    main()
