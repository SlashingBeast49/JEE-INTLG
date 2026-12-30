from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import hash_password
from app.models.auth import StudentProfile, User
from app.models.intelligence import MockTest, ModelEvaluation
from app.models.knowledge import Chapter, Concept, Question, QuestionOption, QuestionSource, Subject, Topic
from app.models.common import utcnow


SYLLABUS_TREE: list[dict] = [
    {
        "code": "PHY",
        "name": "Physics",
        "description": "JEE Main & Advanced Physics spanning Classical Mechanics, Thermodynamics, Electromagnetism, Optics, and Modern Physics.",
        "chapters": [
            ("PHY-KIN", "Kinematics", [("PHY-KIN-1D", "Motion in One Dimension", "1D equations of motion and v-t graphs"), ("PHY-KIN-PROJ", "Projectile Motion", "Range, time of flight, and trajectory")]),
            ("PHY-NLM", "Laws of Motion", [("PHY-NLM-FBD", "Newton's Laws & FBD", "Equilibrium, tension, and friction")]),
            ("PHY-WEP", "Work, Energy and Power", [("PHY-WEP-CONS", "Conservation of Energy", "Work-energy theorem and conservative forces")]),
            ("PHY-ROT", "Rotational Motion", [("PHY-ROT-MOI", "Moment of Inertia & Torque", "Parallel/perpendicular axis theorems and rolling"), ("PHY-ROT-ANG", "Angular Momentum", "Conservation of angular momentum")]),
            ("PHY-GRV", "Gravitation", [("PHY-GRV-ORB", "Orbital Mechanics", "Escape velocity, Kepler's laws, and potential")]),
            ("PHY-THM", "Thermodynamics", [("PHY-THM-FIRST", "First Law & Processes", "Isothermal, adiabatic, and cyclic processes")]),
            ("PHY-OSC", "Oscillations", [("PHY-OSC-SHM", "Simple Harmonic Motion", "Energy, phase, and time period of pendulums/springs")]),
            ("PHY-WAV", "Waves", [("PHY-WAV-STD", "Standing Waves & Beats", "Organ pipes, strings, and Doppler effect")]),
            ("PHY-ELC", "Electrostatics", [("PHY-ELC-GAUSS", "Electric Field & Gauss's Law", "Flux, potential, and capacitance")]),
            ("PHY-CUR", "Current Electricity", [("PHY-CUR-CIR", "DC Circuits & Kirchhoff's Laws", "Equivalent resistance, RC circuits, and bridges")]),
            ("PHY-MAG", "Magnetism", [("PHY-MAG-LOR", "Moving Charges & Magnetism", "Biot-Savart, Ampere's law, and Lorentz force")]),
            ("PHY-EMI", "Electromagnetic Induction", [("PHY-EMI-FAR", "Faraday & Lenz's Law", "Motional EMF, self/mutual inductance")]),
            ("PHY-OPT", "Ray Optics & Optical Instruments", [("PHY-OPT-RAY", "Reflection, Refraction & Lenses", "Snell's law, lens maker formula, prisms, instruments")]),
            ("PHY-WOPT", "Wave Optics (Class 12)", [("PHY-WOPT-YDSE", "Interference, Diffraction & Polarization", "YDSE fringe width, single slit diffraction, Malus law")]),
            ("PHY-AC", "Alternating Current (Class 12)", [("PHY-AC-LCR", "LCR Resonance & Power Factor", "Impedance, phasors, quality factor, transformers")]),
            ("PHY-EMW", "Electromagnetic Waves (Class 12)", [("PHY-EMW-DISP", "Displacement Current & EM Spectrum", "Maxwell's equations and wave propagation")]),
            ("PHY-MAGM", "Magnetism and Matter (Class 12)", [("PHY-MAGM-MAT", "Bar Magnets & Magnetic Materials", "Dia-, para-, and ferromagnetic properties")]),
            ("PHY-MOD", "Modern Physics: Dual Nature, Atoms & Nuclei", [("PHY-MOD-PHO", "Photoelectric Effect, Bohr Model & Nuclei", "Einstein's equation, de Broglie wavelength, binding energy")]),
            ("PHY-SEMI", "Semiconductor Electronics (Class 12)", [("PHY-SEMI-DIG", "Diodes, Zener & Logic Gates", "p-n junction bias, rectifiers, Boolean gates")]),
            ("PHY-FLUID", "Fluid Mechanics & Surface Tension (JEE Adv Exclusive)", [("PHY-FLUID-BER", "Bernoulli, Viscosity & Capillarity", "Excess pressure in bubbles, Stokes' law, terminal velocity")]),
            ("PHY-HEAT", "Thermal Physics & Heat Transfer (JEE Adv Exclusive)", [("PHY-HEAT-RAD", "Conduction, Radiation & Cooling", "Thermal resistance, Stefan-Boltzmann, Wien's law")]),
            ("PHY-RAD", "Radioactivity & Nuclear Decay (JEE Adv Exclusive)", [("PHY-RAD-DEC", "Decay Law, Mean Life & Q-Value", "Sequential decay and nuclear energy balance")]),
            ("PHY-EXP", "Errors, Experiments & Instruments (JEE Adv Exclusive)", [("PHY-EXP-ERR", "Error Propagation & Lab Apparatus", "Vernier caliper, screw gauge, meter bridge, uncertainty")]),
        ],
    },
    {
        "code": "CHE",
        "name": "Chemistry",
        "description": "Physical, Organic, and Inorganic Chemistry structured for JEE Main & Advanced mastery.",
        "chapters": [
            ("CHE-PHY-MOLE", "Physical Chemistry: Mole Concept & Stoichiometry", [("CHE-MOLE-STO", "Stoichiometry & Equivalents", "Limiting reagent and redox balancing")]),
            ("CHE-PHY-THM", "Physical Chemistry: Chemical Thermodynamics", [("CHE-THM-GIB", "Enthalpy, Entropy & Gibbs Energy", "Spontaneity and Hess's law")]),
            ("CHE-PHY-EQM", "Physical Chemistry: Equilibrium", [("CHE-EQM-ION", "Chemical & Ionic Equilibrium", "Kp, Kc, pH, buffers, and Ksp")]),
            ("CHE-PHY-SOL", "Physical Chemistry: Solutions & Colligative Properties (Class 12)", [("CHE-SOL-COL", "Raoult's Law & van 't Hoff Factor", "Vapor pressure lowering, boiling/freezing point, osmosis")]),
            ("CHE-PHY-KIN", "Physical Chemistry: Chemical Kinetics (Class 12)", [("CHE-KIN-ORD", "Rate Laws & Arrhenius Equation", "Zero/first-order half-lives and activation energy")]),
            ("CHE-PHY-ELC", "Physical Chemistry: Electrochemistry (Class 12)", [("CHE-ELC-NER", "Nernst Equation & Conductance", "Cell EMF and Faraday's laws")]),
            ("CHE-PHY-SOLID", "Physical Chemistry: Solid State (JEE Adv Exclusive)", [("CHE-SOLID-FCC", "Unit Cells, Packing & Defects", "BCC/FCC lattices, density, Bragg's equation")]),
            ("CHE-PHY-SURF", "Physical Chemistry: Surface Chemistry (JEE Adv Exclusive)", [("CHE-SURF-COL", "Adsorption, Colloids & Catalysis", "Freundlich isotherm and Hardy-Schulze rule")]),
            ("CHE-ORG-GOC", "Organic Chemistry: General Organic Chemistry", [("CHE-GOC-ELE", "Electronic Effects & Acidity", "Resonance, inductive, hyperconjugation, aromaticity")]),
            ("CHE-ORG-HYD", "Organic Chemistry: Hydrocarbons & Mechanisms", [("CHE-HYD-ADD", "Substitution, Elimination & Addition", "SN1, SN2, E1, E2 and regioselectivity")]),
            ("CHE-ORG-HAL", "Organic Chemistry: Haloalkanes & Haloarenes (Class 12)", [("CHE-HAL-SN", "Stereochemistry & Nucleophilic Substitution", "SN1/SN2/SNAr and Grignard reagents")]),
            ("CHE-ORG-ALC", "Organic Chemistry: Alcohols, Phenols & Ethers (Class 12)", [("CHE-ALC-RXN", "Williamson, Reimer-Tiemann & Tests", "Lucas test, dehydration, electrophilic substitution")]),
            ("CHE-ORG-CAR", "Organic Chemistry: Aldehydes, Ketones & Acids (Class 12)", [("CHE-CAR-ALD", "Aldol, Cannizzaro & Functional Groups", "Nucleophilic addition and oxidation-reduction")]),
            ("CHE-ORG-AMI", "Organic Chemistry: Amines & Diazonium Salts (Class 12)", [("CHE-AMI-SYN", "Gabriel, Hoffmann & Sandmeyer", "Basicity trends and azo coupling")]),
            ("CHE-ORG-BIO", "Organic Chemistry: Biomolecules (Class 12)", [("CHE-BIO-CARB", "Carbohydrates, Amino Acids & DNA", "Mutarotation, peptides, nucleic acids")]),
            ("CHE-ORG-POL", "Organic Chemistry: Polymers & Everyday Chemistry (JEE Adv Exclusive)", [("CHE-POL-ADD", "Polymerization & Drug Classes", "Addition/condensation and biodegradable polymers")]),
            ("CHE-INO-PER", "Inorganic Chemistry: Chemical Bonding & Periodicity", [("CHE-PER-VSE", "VSEPR, Hybridization & MOT", "Bond order, dipole moment, and periodic trends")]),
            ("CHE-INO-DF", "Inorganic Chemistry: d- and f-Block Elements (Class 12)", [("CHE-DF-OX", "Lanthanoid Contraction & Oxo-ions", "KMnO4, K2Cr2O7, variable oxidation states")]),
            ("CHE-INO-COO", "Inorganic Chemistry: Coordination Compounds (Class 12)", [("CHE-COO-CFT", "Crystal Field Theory & Isomerism", "CFSE, magnetic moment, and spectrochemical series")]),
            ("CHE-INO-PBLK", "Inorganic Chemistry: p-Block Groups 13–18 (JEE Adv Exclusive)", [("CHE-PBLK-OXY", "Oxyacids, Interhalogens & Diborane", "Extended structural inorganic chemistry")]),
            ("CHE-INO-MET", "Inorganic Chemistry: Metallurgy & Isolation (JEE Adv Exclusive)", [("CHE-MET-ELL", "Ellingham Diagram & Refining", "Froth flotation, roasting, electrolytic extraction")]),
            ("CHE-INO-SALT", "Inorganic Chemistry: Qualitative Salt Analysis (JEE Adv Exclusive)", [("CHE-SALT-GRP", "Group I–VI Reagents & Flame Tests", "Cation/anion confirmation and brown ring test")]),
        ],
    },
    {
        "code": "MAT",
        "name": "Mathematics",
        "description": "Algebra, Trigonometry, Coordinate Geometry, Calculus, Vectors, 3D Geometry, Probability, and Statistics.",
        "chapters": [
            ("MAT-ALG", "Algebra", [("MAT-ALG-QUAD", "Quadratic Equations & Sequences", "Roots, Vieta's formulas, AP/GP/AM-GM"), ("MAT-ALG-MAT", "Matrices, Determinants & PnC", "Invertibility, Cramer's rule, combinatorics")]),
            ("MAT-REL", "Relations & Functions (Class 12)", [("MAT-REL-BIJ", "Equivalence & Bijective Functions", "Domain, range, inverses, and composition")]),
            ("MAT-TRG", "Trigonometry", [("MAT-TRG-IDN", "Identities & General Solutions", "Multiple angles and trigonometric equations")]),
            ("MAT-ITF", "Inverse Trigonometric Functions (Class 12)", [("MAT-ITF-PRN", "Principal Values & Identities", "Domain/range restrictions and piecewise graphs")]),
            ("MAT-MAT", "Matrices & Determinants (Class 12)", [("MAT-MAT-DET", "Determinants, Adjoint & Systems", "det(kA)=k^n det(A), rank, consistency")]),
            ("MAT-COG", "Coordinate Geometry", [("MAT-COG-CON", "Lines, Circles & Conics", "Tangents, normals, parabola, ellipse, hyperbola")]),
            ("MAT-CAL", "Calculus", [("MAT-CAL-LIM", "Limits, Continuity & Differentiation", "L'Hopital, Rolle's/LMVT, maxima/minima"), ("MAT-CAL-INT", "Integration & Differential Equations", "Definite integrals, King's property, linear ODEs")]),
            ("MAT-AOI", "Applications of Integrals (Class 12)", [("MAT-AOI-AREA", "Area Bounded by Curves", "Intersections and symmetric curve areas")]),
            ("MAT-VEC", "Vectors (Class 12)", [("MAT-VEC-DOT", "Dot, Cross & Scalar Triple Product", "Projections, area, and coplanarity")]),
            ("MAT-3DG", "Three-dimensional Geometry (Class 12)", [("MAT-3DG-LIN", "Lines, Planes & Shortest Distance", "Skew lines, angles, and foot of perpendicular")]),
            ("MAT-PRB", "Probability & Bayes (Class 12)", [("MAT-PRB-BAY", "Conditional Probability & Bayes", "Independent events and distributions")]),
            ("MAT-STA", "Statistics", [("MAT-STA-VAR", "Mean, Variance & Standard Deviation", "Measures of central tendency and dispersion")]),
            ("MAT-SOT", "Properties of Triangles (JEE Adv Exclusive)", [("MAT-SOT-RUL", "Sine/Cosine Rules & Circle Radii", "Circumradius, inradius, ambiguous SSA case")]),
            ("MAT-CMP", "Complex Numbers: Geometry & Roots (JEE Adv Exclusive)", [("MAT-CMP-ROT", "Rotation Theorem & Roots of Unity", "Argand plane locus, De Moivre's theorem")]),
            ("MAT-INEQ", "Inequalities & Special Series (JEE Adv Exclusive)", [("MAT-INEQ-AMGM", "AM-GM-HM & Cauchy-Schwarz", "Telescoping sums and sharp bounds")]),
        ],
    },
]


CONCEPT_DETAILS: dict[str, tuple[list[str], list[str]]] = {
    "PHY-KIN-PROJ": (["R = u^2 sin(2θ) / g", "H = u^2 sin^2(θ) / (2g)", "T = 2u sin(θ) / g"], ["Forgetting to resolve velocity into x and y components", "Confusing complementary angles"]),
    "PHY-ROT-MOI": (["τ = Iα", "I = I_cm + Md^2", "K = 1/2 mv^2 + 1/2 Iω^2"], ["Missing the rotational kinetic energy term", "Wrong reference axis in parallel axis theorem"]),
    "PHY-CUR-CIR": (["V = IR", "ΣI = 0", "ΣV = 0"], ["Sign convention errors in Kirchhoff loop rule", "Confusing series and parallel capacitor/resistor formulas"]),
    "CHE-KIN-ORD": (["k = (2.303/t) log([A]_0/[A])", "t_1/2 = ln(2)/k"], ["Mixing up ln and log10", "Using first-order formula for zero/second-order reactions"]),
    "MAT-CAL-INT": (["∫_a^b f(x)dx = ∫_a^b f(a+b-x)dx", "∫ x^n dx = x^(n+1)/(n+1)"], ["Omitting boundary substitution limits", "Sign error during integration by parts"]),
    "MAT-ALG-QUAD": (["α + β = -b/a", "αβ = c/a", "D = b^2 - 4ac"], ["Dropping sign of -b/a in Vieta's formulas", "Ignoring discriminant condition for real roots"]),
}


# 18 carefully verified, original curated questions (NEVER labeled as official JEE PYQs).
CURATED_QUESTIONS: list[dict] = [
    {
        "code": "JI-PHY-001",
        "subject": "PHY",
        "chapter": "PHY-KIN",
        "topic": "PHY-KIN-1D",
        "type": "numerical",
        "exam_level": "jee_main",
        "difficulty": 2.0,
        "expected_time": 90,
        "prompt": "A particle starts from rest with a constant acceleration of $4\\text{ m/s}^2$. What is the distance (in meters) it travels in $5\\text{ s}$?",
        "answer": {"value": "50"},
        "tolerance": 0.01,
        "sympy": "0.5 * 4 * 5**2",
        "solution": "Using $s = ut + \\frac{1}{2}at^2$ with $u = 0$, $a = 4\\text{ m/s}^2$, $t = 5\\text{ s}$:\n\n$$s = 0 + \\frac{1}{2}(4)(5^2) = 2 \\times 25 = 50\\text{ m}$$",
    },
    {
        "code": "JI-PHY-002",
        "subject": "PHY",
        "chapter": "PHY-KIN",
        "topic": "PHY-KIN-PROJ",
        "type": "mcq_single",
        "exam_level": "jee_main",
        "difficulty": 2.5,
        "expected_time": 120,
        "prompt": "A projectile is launched with speed $20\\text{ m/s}$ at an angle of $30^\\circ$ above the horizontal. Taking $g = 10\\text{ m/s}^2$, what is its maximum height?",
        "options": [("A", "$5\\text{ m}$", True), ("B", "$10\\text{ m}$", False), ("C", "$15\\text{ m}$", False), ("D", "$20\\text{ m}$", False)],
        "answer": {"value": "A"},
        "sympy": "((20*sin(pi/6))**2)/(2*10)",
        "solution": "Maximum height is $H = \\frac{u^2 \\sin^2\\theta}{2g} = \\frac{20^2 \\cdot (1/2)^2}{2(10)} = \\frac{100}{20} = 5\\text{ m}$.",
    },
    {
        "code": "JI-PHY-003",
        "subject": "PHY",
        "chapter": "PHY-NLM",
        "topic": "PHY-NLM-FBD",
        "type": "numerical",
        "exam_level": "jee_main",
        "difficulty": 2.2,
        "expected_time": 110,
        "prompt": "A block of mass $5\\text{ kg}$ rests on a rough horizontal surface with $\\mu_s = 0.4$ and $\\mu_k = 0.3$. Taking $g = 10\\text{ m/s}^2$, if a horizontal force of $30\\text{ N}$ is applied, what is the acceleration of the block (in $\\text{m/s}^2$)?",
        "answer": {"value": "3"},
        "tolerance": 0.01,
        "sympy": "(30 - 0.3*5*10)/5",
        "solution": "Maximum static friction is $f_{s,\\max} = 0.4 \\times 5 \\times 10 = 20\\text{ N} < 30\\text{ N}$, so the block slides. Kinetic friction is $f_k = 0.3 \\times 50 = 15\\text{ N}$. Thus $a = \\frac{30 - 15}{5} = 3\\text{ m/s}^2$.",
    },
    {
        "code": "JI-PHY-004",
        "subject": "PHY",
        "chapter": "PHY-WEP",
        "topic": "PHY-WEP-CONS",
        "type": "numerical",
        "exam_level": "jee_main",
        "difficulty": 2.3,
        "expected_time": 100,
        "prompt": "A spring of force constant $k = 200\\text{ N/m}$ is compressed by $0.2\\text{ m}$. What is the elastic potential energy (in Joules) stored in the spring?",
        "answer": {"value": "4"},
        "tolerance": 0.01,
        "sympy": "0.5 * 200 * 0.2**2",
        "solution": "Elastic potential energy $U = \\frac{1}{2}kx^2 = \\frac{1}{2}(200)(0.2)^2 = 100 \\times 0.04 = 4\\text{ J}$.",
    },
    {
        "code": "JI-PHY-005",
        "subject": "PHY",
        "chapter": "PHY-ROT",
        "topic": "PHY-ROT-MOI",
        "type": "mcq_single",
        "exam_level": "jee_advanced",
        "difficulty": 3.6,
        "expected_time": 180,
        "prompt": "A uniform solid sphere of mass $M$ and radius $R$ rolls without slipping down an incline of height $h$. Its translational speed at the bottom is:",
        "options": [
            ("A", "$\\sqrt{2gh}$", False),
            ("B", "$\\sqrt{\\frac{10}{7}gh}$", True),
            ("C", "$\\sqrt{\\frac{4}{3}gh}$", False),
            ("D", "$\\sqrt{gh}$", False),
        ],
        "answer": {"value": "B"},
        "solution": "By energy conservation: $Mgh = \\frac{1}{2}Mv^2 + \\frac{1}{2}I\\omega^2$. For a solid sphere $I = \\frac{2}{5}MR^2$ and $\\omega = v/R$. Therefore $Mgh = \\frac{7}{10}Mv^2 \\Rightarrow v = \\sqrt{\\frac{10}{7}gh}$.",
    },
    {
        "code": "JI-PHY-006",
        "subject": "PHY",
        "chapter": "PHY-CUR",
        "topic": "PHY-CUR-CIR",
        "type": "numerical",
        "exam_level": "jee_main",
        "difficulty": 2.4,
        "expected_time": 120,
        "prompt": "Two resistors of $6\\,\\Omega$ and $3\\,\\Omega$ are connected in parallel, and this combination is connected in series with a $4\\,\\Omega$ resistor across a $12\\text{ V}$ ideal battery. Find the total current (in Amperes) drawn from the battery.",
        "answer": {"value": "2"},
        "tolerance": 0.01,
        "sympy": "12 / ((6*3)/(6+3) + 4)",
        "solution": "Parallel equivalent: $R_p = \\frac{6 \\times 3}{6+3} = 2\\,\\Omega$. Total resistance: $R_{\\text{eq}} = 2 + 4 = 6\\,\\Omega$. Current: $I = \\frac{12}{6} = 2\\text{ A}$.",
    },
    {
        "code": "JI-PHY-007",
        "subject": "PHY",
        "chapter": "PHY-MOD",
        "topic": "PHY-MOD-PHO",
        "type": "numerical",
        "exam_level": "jee_main",
        "difficulty": 2.1,
        "expected_time": 90,
        "prompt": "Light of photon energy $5.2\\text{ eV}$ strikes a metal surface with work function $\\phi = 2.0\\text{ eV}$. What is the stopping potential (in Volts)?",
        "answer": {"value": "3.2"},
        "tolerance": 0.02,
        "sympy": "5.2 - 2.0",
        "solution": "By Einstein's photoelectric equation, $K_{\\max} = eV_s = h\\nu - \\phi = 5.2 - 2.0 = 3.2\\text{ eV}$. Hence $V_s = 3.2\\text{ V}$.",
    },
    {
        "code": "JI-PHY-008",
        "subject": "PHY",
        "chapter": "PHY-ELC",
        "topic": "PHY-ELC-GAUSS",
        "type": "mcq_multi",
        "exam_level": "jee_advanced",
        "difficulty": 3.8,
        "expected_time": 210,
        "prompt": "For an isolated spherical conducting shell of radius $R$ carrying total charge $+Q$ uniformly on its surface, which statements are correct? (Select all that apply.)",
        "options": [
            ("A", "Electric field at distance $r < R$ from center is zero.", True),
            ("B", "Electric potential at distance $r < R$ equals $\\frac{kQ}{R}$.", True),
            ("C", "Electric potential at distance $r < R$ is zero.", False),
            ("D", "Electric field just outside the surface is $\\frac{kQ}{R^2}$ radially outward.", True),
        ],
        "answer": {"values": ["A", "B", "D"]},
        "solution": "By Gauss's law, $E = 0$ inside the shell ($r < R$), so potential is constant and equal to the surface potential $V = kQ/R$. Just outside ($r \\to R^+$), $E = kQ/R^2$ radially outward.",
    },
    {
        "code": "JI-CHE-001",
        "subject": "CHE",
        "chapter": "CHE-PHY-MOLE",
        "topic": "CHE-MOLE-STO",
        "type": "numerical",
        "exam_level": "jee_main",
        "difficulty": 2.0,
        "expected_time": 100,
        "prompt": "How many moles of $\\text{H}_2\\text{O}$ are formed when $2\\text{ mol}$ of $\\text{H}_2$ react completely with $3\\text{ mol}$ of $\\text{O}_2$ according to $2\\text{H}_2 + \\text{O}_2 \\to 2\\text{H}_2\\text{O}$?",
        "answer": {"value": "2"},
        "tolerance": 0.01,
        "sympy": "2",
        "solution": "$2\\text{ mol H}_2$ require only $1\\text{ mol O}_2$. Thus $\\text{H}_2$ is the limiting reagent and produces $2\\text{ mol H}_2\\text{O}$.",
    },
    {
        "code": "JI-CHE-002",
        "subject": "CHE",
        "chapter": "CHE-PHY-EQM",
        "topic": "CHE-EQM-ION",
        "type": "numerical",
        "exam_level": "jee_main",
        "difficulty": 2.2,
        "expected_time": 90,
        "prompt": "What is the pH of a $0.001\\text{ M}$ aqueous solution of a strong monoprotic acid $\\text{HCl}$ at $298\\text{ K}$?",
        "answer": {"value": "3"},
        "tolerance": 0.01,
        "sympy": "-log(0.001, 10)",
        "solution": "$\\text{HCl}$ dissociates completely: $[\\text{H}^+] = 10^{-3}\\text{ M}$, so $\\text{pH} = -\\log_{10}(10^{-3}) = 3$.",
    },
    {
        "code": "JI-CHE-003",
        "subject": "CHE",
        "chapter": "CHE-PHY-KIN",
        "topic": "CHE-KIN-ORD",
        "type": "numerical",
        "exam_level": "jee_main",
        "difficulty": 2.6,
        "expected_time": 120,
        "prompt": "A first-order reaction has a half-life of $20\\text{ min}$. What percentage of the reactant remains after $60\\text{ min}$?",
        "answer": {"value": "12.5"},
        "tolerance": 0.05,
        "sympy": "100 / (2**3)",
        "solution": "$60\\text{ min}$ equals $3$ half-lives ($60/20 = 3$). Remaining fraction is $(1/2)^3 = 1/8 = 12.5\\%$.",
    },
    {
        "code": "JI-CHE-004",
        "subject": "CHE",
        "chapter": "CHE-ORG-GOC",
        "topic": "CHE-GOC-ELE",
        "type": "mcq_single",
        "exam_level": "jee_advanced",
        "difficulty": 3.4,
        "expected_time": 150,
        "prompt": "Which of the following species is aromatic according to Hückel's $(4n + 2)\\pi$ rule?",
        "options": [
            ("A", "Cyclobutadiene ($\\text{C}_4\\text{H}_4$)", False),
            ("B", "Cyclopentadienyl anion ($\\text{C}_5\\text{H}_5^-$)", True),
            ("C", "Cyclopentadienyl cation ($\\text{C}_5\\text{H}_5^+$)", False),
            ("D", "Cyclooctatetraene ($\\text{C}_8\\text{H}_8$)", False),
        ],
        "answer": {"value": "B"},
        "solution": "The cyclopentadienyl anion is cyclic, planar, fully conjugated, and has $6\\pi$ electrons ($n = 1$ in $4n + 2$), making it aromatic.",
    },
    {
        "code": "JI-CHE-005",
        "subject": "CHE",
        "chapter": "CHE-INO-PER",
        "topic": "CHE-PER-VSE",
        "type": "mcq_single",
        "exam_level": "jee_main",
        "difficulty": 2.4,
        "expected_time": 90,
        "prompt": "According to VSEPR theory, what is the molecular geometry of $\\text{XeF}_4$?",
        "options": [
            ("A", "Tetrahedral", False),
            ("B", "See-saw", False),
            ("C", "Square planar", True),
            ("D", "Trigonal bipyramidal", False),
        ],
        "answer": {"value": "C"},
        "solution": "$\\text{XeF}_4$ has $4$ bond pairs and $2$ lone pairs ($sp^3d^2$, steric number 6). The two lone pairs occupy axial positions to minimize repulsion, yielding a square planar geometry.",
    },
    {
        "code": "JI-MAT-001",
        "subject": "MAT",
        "chapter": "MAT-ALG",
        "topic": "MAT-ALG-QUAD",
        "type": "numerical",
        "exam_level": "jee_main",
        "difficulty": 2.1,
        "expected_time": 90,
        "prompt": "If $\\alpha$ and $\\beta$ are the roots of $2x^2 - 10x + 6 = 0$, find the value of $\\alpha^2 + \\beta^2$.",
        "answer": {"value": "19"},
        "tolerance": 0.01,
        "sympy": "5**2 - 2*3",
        "solution": "By Vieta's formulas, $\\alpha + \\beta = 10/2 = 5$ and $\\alpha\\beta = 6/2 = 3$. Therefore $\\alpha^2 + \\beta^2 = (\\alpha + \\beta)^2 - 2\\alpha\\beta = 25 - 6 = 19$.",
    },
    {
        "code": "JI-MAT-002",
        "subject": "MAT",
        "chapter": "MAT-CAL",
        "topic": "MAT-CAL-LIM",
        "type": "numerical",
        "exam_level": "jee_main",
        "difficulty": 2.2,
        "expected_time": 90,
        "prompt": "Evaluate the limit: $\\lim_{x \\to 0} \\frac{\\sin(5x)}{x}$.",
        "answer": {"value": "5"},
        "tolerance": 0.01,
        "sympy": "5",
        "solution": "Rewrite as $5 \\cdot \\lim_{x \\to 0} \\frac{\\sin(5x)}{5x} = 5 \\cdot 1 = 5$.",
    },
    {
        "code": "JI-MAT-003",
        "subject": "MAT",
        "chapter": "MAT-CAL",
        "topic": "MAT-CAL-INT",
        "type": "numerical",
        "exam_level": "jee_main",
        "difficulty": 2.7,
        "expected_time": 120,
        "prompt": "Evaluate the definite integral: $\\int_0^2 (3x^2 + 2x)\\,dx$.",
        "answer": {"value": "12"},
        "tolerance": 0.01,
        "sympy": "2**3 + 2**2",
        "solution": "An antiderivative is $x^3 + x^2$. Evaluating from $0$ to $2$: $(8 + 4) - 0 = 12$.",
    },
    {
        "code": "JI-MAT-004",
        "subject": "MAT",
        "chapter": "MAT-VEC",
        "topic": "MAT-VEC-DOT",
        "type": "numerical",
        "exam_level": "jee_main",
        "difficulty": 2.3,
        "expected_time": 90,
        "prompt": "If $\\vec{a} = 2\\hat{i} - 3\\hat{j} + \\hat{k}$ and $\\vec{b} = \\hat{i} + 2\\hat{j} + 4\\hat{k}$, find $\\vec{a} \\cdot \\vec{b}$.",
        "answer": {"value": "0"},
        "tolerance": 0.01,
        "sympy": "2*1 + (-3)*2 + 1*4",
        "solution": "$\\vec{a}\\cdot\\vec{b} = (2)(1) + (-3)(2) + (1)(4) = 2 - 6 + 4 = 0$. The two vectors are orthogonal.",
    },
    {
        "code": "JI-MAT-005",
        "subject": "MAT",
        "chapter": "MAT-PRB",
        "topic": "MAT-PRB-BAY",
        "type": "mcq_single",
        "exam_level": "jee_advanced",
        "difficulty": 3.5,
        "expected_time": 150,
        "prompt": "Two fair six-sided dice are rolled. What is the probability that the sum is $8$, given that at least one die shows a $4$?",
        "options": [
            ("A", "$\\frac{1}{11}$", True),
            ("B", "$\\frac{1}{6}$", False),
            ("C", "$\\frac{2}{11}$", False),
            ("D", "$\\frac{5}{36}$", False),
        ],
        "answer": {"value": "A"},
        "solution": "Outcomes with at least one $4$: $6 + 6 - 1 = 11$ equally likely pairs. Among these, only $(4, 4)$ gives sum $8$. Thus the conditional probability is $\\frac{1}{11}$.",
    },
    {
        "code": "JI-PHY-009",
        "subject": "PHY",
        "chapter": "PHY-AC",
        "topic": "PHY-AC-LCR",
        "type": "numerical",
        "exam_level": "jee_main",
        "difficulty": 2.8,
        "expected_time": 120,
        "prompt": "A series LCR circuit has $L = 0.25\\text{ H}$ and $C = 16\\,\\mu\\text{F}$. Find its resonant angular frequency $\\omega_0$ (in rad/s).",
        "answer": {"value": "500"},
        "tolerance": 0.5,
        "sympy": "1 / sqrt(0.25 * 16e-6)",
        "solution": "$\\omega_0 = \\frac{1}{\\sqrt{LC}} = \\frac{1}{\\sqrt{0.25 \\times 16 \\times 10^{-6}}} = \\frac{1}{2 \\times 10^{-3}} = 500\\text{ rad/s}$.",
    },
    {
        "code": "JI-PHY-010",
        "subject": "PHY",
        "chapter": "PHY-RAD",
        "topic": "PHY-RAD-DEC",
        "type": "numerical",
        "exam_level": "jee_advanced",
        "difficulty": 3.6,
        "expected_time": 150,
        "prompt": "A radioactive sample has decay constant $\\lambda = 0.1\\text{ s}^{-1}$. What is its mean lifetime $\\tau$ (in seconds)?",
        "answer": {"value": "10"},
        "tolerance": 0.05,
        "sympy": "1 / 0.1",
        "solution": "Mean lifetime is $\\tau = \\frac{1}{\\lambda} = \\frac{1}{0.1} = 10\\text{ s}$.",
    },
    {
        "code": "JI-PHY-011",
        "subject": "PHY",
        "chapter": "PHY-EXP",
        "topic": "PHY-EXP-ERR",
        "type": "numerical",
        "exam_level": "jee_advanced",
        "difficulty": 3.2,
        "expected_time": 110,
        "prompt": "In a simple pendulum experiment, $g = \\frac{4\\pi^2 L}{T^2}$. If maximum percentage errors in $L$ and $T$ are $1\\%$ and $2\\%$ respectively, find the maximum percentage error in $g$.",
        "answer": {"value": "5"},
        "tolerance": 0.05,
        "sympy": "1 + 2*2",
        "solution": "$\\frac{\\Delta g}{g} = \\frac{\\Delta L}{L} + 2\\frac{\\Delta T}{T} = 1\\% + 2(2\\%) = 5\\%$.",
    },
    {
        "code": "JI-CHE-006",
        "subject": "CHE",
        "chapter": "CHE-PHY-SOL",
        "topic": "CHE-SOL-COL",
        "type": "numerical",
        "exam_level": "jee_main",
        "difficulty": 2.7,
        "expected_time": 110,
        "prompt": "Assuming complete dissociation in dilute aqueous solution, what is the van 't Hoff factor ($i$) of $\\text{K}_4[\\text{Fe}(\\text{CN})_6]$?",
        "answer": {"value": "5"},
        "tolerance": 0.05,
        "sympy": "4 + 1",
        "solution": "$\\text{K}_4[\\text{Fe}(\\text{CN})_6] \\to 4\\text{K}^+ + [\\text{Fe}(\\text{CN})_6]^{4-}$ gives $5$ ions, so $i = 5$.",
    },
    {
        "code": "JI-CHE-007",
        "subject": "CHE",
        "chapter": "CHE-PHY-SOLID",
        "topic": "CHE-SOLID-FCC",
        "type": "numerical",
        "exam_level": "jee_advanced",
        "difficulty": 3.3,
        "expected_time": 120,
        "prompt": "How many effective atoms ($Z$) are contained per unit cell of a face-centered cubic (FCC) crystal lattice?",
        "answer": {"value": "4"},
        "tolerance": 0.01,
        "sympy": "8*(1/8) + 6*(1/2)",
        "solution": "$Z = 8 \\times \\frac{1}{8} + 6 \\times \\frac{1}{2} = 1 + 3 = 4$.",
    },
    {
        "code": "JI-CHE-008",
        "subject": "CHE",
        "chapter": "CHE-INO-COO",
        "topic": "CHE-COO-CFT",
        "type": "mcq_single",
        "exam_level": "jee_advanced",
        "difficulty": 3.5,
        "expected_time": 140,
        "prompt": "For the low-spin complex ion $[\\text{Fe}(\\text{CN})_6]^{3-}$ ($\\text{CN}^-$ is strong-field), how many unpaired electrons are present on $\\text{Fe}^{3+}$?",
        "options": [("A", "$0$", False), ("B", "$1$", True), ("C", "$3$", False), ("D", "$5$", False)],
        "answer": {"value": "B"},
        "solution": "$\\text{Fe}^{3+}$ has $d^5$. Strong-field $\\text{CN}^-$ gives $t_{2g}^5 e_g^0$ with $1$ unpaired electron.",
    },
    {
        "code": "JI-MAT-006",
        "subject": "MAT",
        "chapter": "MAT-MAT",
        "topic": "MAT-MAT-DET",
        "type": "numerical",
        "exam_level": "jee_main",
        "difficulty": 2.8,
        "expected_time": 120,
        "prompt": "If $A$ is a $3 \\times 3$ matrix with $\\det(A) = 4$, find $\\det(2A)$.",
        "answer": {"value": "32"},
        "tolerance": 0.05,
        "sympy": "2**3 * 4",
        "solution": "For an $n \\times n$ matrix, $\\det(kA) = k^n \\det(A) = 2^3 \\times 4 = 32$.",
    },
    {
        "code": "JI-MAT-007",
        "subject": "MAT",
        "chapter": "MAT-CMP",
        "topic": "MAT-CMP-ROT",
        "type": "numerical",
        "exam_level": "jee_advanced",
        "difficulty": 3.4,
        "expected_time": 130,
        "prompt": "If $\\omega$ is a non-real cube root of unity ($1 + \\omega + \\omega^2 = 0$, $\\omega^3 = 1$), evaluate $(1 + \\omega - \\omega^2)^3$.",
        "answer": {"value": "-8"},
        "tolerance": 0.05,
        "sympy": "(-2)**3",
        "solution": "Since $1 + \\omega = -\\omega^2$, we have $(-\\omega^2 - \\omega^2)^3 = (-2\\omega^2)^3 = -8\\omega^6 = -8$.",
    },
    {
        "code": "JI-MAT-008",
        "subject": "MAT",
        "chapter": "MAT-3DG",
        "topic": "MAT-3DG-LIN",
        "type": "numerical",
        "exam_level": "jee_advanced",
        "difficulty": 3.1,
        "expected_time": 100,
        "prompt": "Find the perpendicular distance from the origin $(0, 0, 0)$ to the plane $2x - 2y + z = 9$.",
        "answer": {"value": "3"},
        "tolerance": 0.05,
        "sympy": "9 / sqrt(2**2 + (-2)**2 + 1**2)",
        "solution": "$d = \\frac{|-9|}{\\sqrt{4 + 4 + 1}} = \\frac{9}{3} = 3$.",
    },
]


def seed_database(db: Session) -> dict[str, int]:
    """Idempotently seed syllabus hierarchy, curated question bank, mock tests, and baseline admin/eval entries."""
    counts = {"subjects": 0, "chapters": 0, "topics": 0, "concepts": 0, "questions": 0, "mock_tests": 0}

    subject_map: dict[str, Subject] = {}
    chapter_map: dict[str, Chapter] = {}
    topic_map: dict[str, Topic] = {}
    concept_map: dict[str, Concept] = {}

    for s_order, s_data in enumerate(SYLLABUS_TREE, start=1):
        subject = db.execute(select(Subject).where(Subject.code == s_data["code"])).scalar_one_or_none()
        if subject is None:
            subject = Subject(
                code=s_data["code"],
                name=s_data["name"],
                description=s_data["description"],
                syllabus_version="JEE-Configurable-v1",
                display_order=s_order,
            )
            db.add(subject)
            db.flush()
            counts["subjects"] += 1
        subject_map[s_data["code"]] = subject

        for c_order, (c_code, c_name, topics) in enumerate(s_data["chapters"], start=1):
            chapter = db.execute(select(Chapter).where(Chapter.code == c_code)).scalar_one_or_none()
            if chapter is None:
                chapter = Chapter(
                    subject_id=subject.id,
                    code=c_code,
                    name=c_name,
                    description=f"{c_name} module under {s_data['name']}.",
                    syllabus_version="JEE-Configurable-v1",
                    display_order=c_order,
                )
                db.add(chapter)
                db.flush()
                counts["chapters"] += 1
            chapter_map[c_code] = chapter

            for t_order, (t_code, t_name, t_desc) in enumerate(topics, start=1):
                topic = db.execute(select(Topic).where(Topic.code == t_code)).scalar_one_or_none()
                if topic is None:
                    topic = Topic(
                        chapter_id=chapter.id,
                        code=t_code,
                        name=t_name,
                        description=t_desc,
                        display_order=t_order,
                    )
                    db.add(topic)
                    db.flush()
                    counts["topics"] += 1
                topic_map[t_code] = topic

                con_code = f"{t_code}-CORE"
                concept = db.execute(select(Concept).where(Concept.code == con_code)).scalar_one_or_none()
                if concept is None:
                    formulas, pitfalls = CONCEPT_DETAILS.get(t_code, ([], []))
                    concept = Concept(
                        topic_id=topic.id,
                        code=con_code,
                        name=t_name,
                        description=t_desc,
                        key_formulas=formulas,
                        common_pitfalls=pitfalls,
                        difficulty_baseline=2.5,
                    )
                    db.add(concept)
                    db.flush()
                    counts["concepts"] += 1
                concept_map[t_code] = concept

    source = db.execute(select(QuestionSource).where(QuestionSource.name == "JEE Intelligence Original Curated Bank")).scalar_one_or_none()
    if source is None:
        source = QuestionSource(
            name="JEE Intelligence Original Curated Bank",
            source_type="original_curated",
            authority_note="Original practice problems authored and verified for platform use. Not official NTA/IIT PYQs.",
            verified_by="deterministic_sympy_review",
        )
        db.add(source)
        db.flush()

    ai_source = db.execute(select(QuestionSource).where(QuestionSource.name == "AI-Generated Review Queue")).scalar_one_or_none()
    if ai_source is None:
        ai_source = QuestionSource(
            name="AI-Generated Review Queue",
            source_type="ai_generated",
            authority_note="AI-generated candidate problems pending expert verification. Never represented as official JEE questions.",
            verified_by=None,
        )
        db.add(ai_source)
        db.flush()

    seeded_q_ids: list[str] = []
    for q in CURATED_QUESTIONS:
        existing_q = db.execute(select(Question).where(Question.question_code == q["code"])).scalar_one_or_none()
        if existing_q is None:
            new_q = Question(
                subject_id=subject_map[q["subject"]].id,
                chapter_id=chapter_map[q["chapter"]].id,
                topic_id=topic_map[q["topic"]].id,
                concept_id=concept_map[q["topic"]].id,
                source_id=source.id,
                question_code=q["code"],
                question_type=q["type"],
                exam_level=q["exam_level"],
                difficulty=q["difficulty"],
                expected_time_seconds=q["expected_time"],
                prompt_markdown=q["prompt"],
                correct_answer_json=q["answer"],
                numerical_tolerance=q.get("tolerance"),
                canonical_solution_markdown=q["solution"],
                sympy_check_expr=q.get("sympy"),
                verification_status="verified",
                is_ai_generated=False,
                metadata_json={"source_label": "Original Curated Practice"},
            )
            db.add(new_q)
            db.flush()
            for idx, (label, content, is_corr) in enumerate(q.get("options", []), start=1):
                db.add(
                    QuestionOption(
                        question_id=new_q.id,
                        label=label,
                        content_markdown=content,
                        is_correct=is_corr,
                        display_order=idx,
                    )
                )
            counts["questions"] += 1
            seeded_q_ids.append(new_q.id)
        else:
            seeded_q_ids.append(existing_q.id)

    # Seed one starter Mock Test built strictly from verified curated questions
    existing_mock = db.execute(select(MockTest).where(MockTest.title == "Foundation Diagnostic Test (PCM)")).scalar_one_or_none()
    if existing_mock is None and len(seeded_q_ids) >= 9:
        diag_ids = seeded_q_ids[:9]
        db.add(
            MockTest(
                title="Foundation Diagnostic Test (PCM)",
                exam_level="jee_main",
                duration_minutes=30,
                total_marks=len(diag_ids) * 4.0,
                question_ids_json=diag_ids,
                is_published=True,
            )
        )
        counts["mock_tests"] += 1

    # Seed one explicit baseline evaluation record explaining honest dataset scope (no fabricated benchmarks)
    existing_eval = db.execute(
        select(ModelEvaluation).where(ModelEvaluation.evaluation_name == "SymPy Verification Suite (Baseline)")
    ).scalar_one_or_none()
    if existing_eval is None:
        db.add(
            ModelEvaluation(
                evaluation_name="SymPy Verification Suite (Baseline)",
                task_type="math_answer",
                dataset_name="internal-curated-math-sanity-v1",
                sample_count=0,
                metrics_json={"status": "not_yet_run", "note": "Run POST /api/v1/evaluations/run to execute live evaluation against the structured dataset."},
                failures_json=[],
                limitations_note="Baseline placeholder before first live evaluation run. No benchmark score is claimed.",
                provider="sympy",
                model_name="sympy-deterministic-v1",
                prompt_version="v1.0.0",
            )
        )

    # Optional admin account bootstrap from environment variables ONLY (never hardcoded credentials)
    settings = get_settings()
    if settings.admin_seed_email and settings.admin_seed_password:
        admin_email = settings.admin_seed_email.strip().lower()
        existing_admin = db.execute(select(User).where(User.email == admin_email)).scalar_one_or_none()
        if existing_admin is None:
            now = utcnow()
            admin = User(
                full_name=settings.admin_seed_name,
                email=admin_email,
                password_hash=hash_password(settings.admin_seed_password),
                role="admin",
                email_verified=True,
                email_verified_at=now,
                account_status="active",
                terms_accepted_at=now,
                privacy_accepted_at=now,
            )
            db.add(admin)
            db.flush()
            db.add(StudentProfile(user_id=admin.id, onboarding_completed=True))

    db.commit()
    return counts
