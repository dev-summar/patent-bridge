"""Mock IPO (Indian Patent Office) API client.

Returns realistic patent data for 20 sample patents and generates synthetic
records for unknown patent numbers.
"""

import random
import string
from datetime import date, timedelta
from typing import Any, Dict, List, Optional

# 20 sample Indian patents with diverse IPC codes
SAMPLE_PATENTS: Dict[str, Dict[str, Any]] = {
    "IN202241012345": {
        "patent_no": "IN202241012345",
        "title": "Novel Drug Delivery System Using Lipid Nanoparticles for Targeted Cancer Therapy",
        "abstract": (
            "A lipid nanoparticle-based drug delivery system for targeted delivery of "
            "chemotherapeutic agents to tumor cells. The system uses surface-modified "
            "nanoparticles conjugated with tumor-specific antibodies to achieve selective "
            "uptake and sustained release of anticancer drugs, reducing systemic toxicity."
        ),
        "claims": [
            "A lipid nanoparticle composition comprising a chemotherapeutic core, "
            "a phospholipid bilayer, and a targeting ligand conjugated to the outer surface.",
            "The composition of claim 1, wherein the targeting ligand is a monoclonal antibody "
            "specific to HER2 receptor.",
            "A method of treating solid tumors comprising administering the nanoparticle "
            "composition of claim 1 intravenously.",
            "The method of claim 3, wherein the dosage ranges from 5-50 mg/kg body weight.",
        ],
        "description": (
            "Background: Conventional chemotherapy suffers from systemic toxicity due to "
            "non-specific drug distribution. The present invention provides targeted delivery "
            "that concentrates therapeutic payload at tumor sites while sparing healthy tissue."
        ),
        "inventors": ["Dr. Priya Sharma", "Dr. Rajesh Kumar", "Prof. Anita Desai"],
        "ipc_codes": ["A61K", "A61P35/00", "B82B3/00"],
        "applicant_name": "Indian Institute of Technology Mumbai",
        "filing_date": date(2022, 3, 15),
        "grant_date": date(2024, 1, 10),
    },
    "IN202141056789": {
        "patent_no": "IN202141056789",
        "title": "CRISPR-Cas9 Based Gene Editing Platform for Sickle Cell Disease Treatment",
        "abstract": (
            "A gene editing platform utilizing CRISPR-Cas9 technology for correction of "
            "the HBB gene mutation responsible for sickle cell disease. The platform includes "
            "optimized guide RNA sequences, delivery vectors for haematopoietic stem cells, "
            "and a quality control assay for editing efficiency measurement."
        ),
        "claims": [
            "A CRISPR-Cas9 system for correcting HBB gene mutations comprising a guide RNA "
            "targeting the point mutation at codon 6 of the beta-globin gene.",
            "A lentiviral vector system for delivering the CRISPR components of claim 1 "
            "into CD34+ haematopoietic stem cells.",
            "A method of treating sickle cell disease comprising ex vivo editing of patient "
            "haematopoietic stem cells using the system of claim 1.",
        ],
        "description": (
            "Sickle cell disease affects millions worldwide, predominantly in India and Africa. "
            "The present invention provides a curative approach through precise gene correction."
        ),
        "inventors": ["Dr. Suresh Menon", "Dr. Kavitha Nair"],
        "ipc_codes": ["C12N15/90", "C12N9/22", "A61K48/00"],
        "applicant_name": "Centre for Cellular and Molecular Biology",
        "filing_date": date(2021, 7, 22),
        "grant_date": date(2023, 8, 5),
    },
    "IN202041078901": {
        "patent_no": "IN202041078901",
        "title": "AI-Powered Crop Disease Detection System Using Multispectral Imaging",
        "abstract": (
            "An automated crop disease detection system combining multispectral drone imagery "
            "with deep learning algorithms for early identification of fungal, bacterial, and "
            "viral diseases in paddy fields. The system achieves 94% accuracy in disease "
            "classification and generates geo-tagged prescription maps for targeted treatment."
        ),
        "claims": [
            "An automated crop disease detection system comprising a multispectral imaging "
            "drone, a convolutional neural network classifier, and a geo-referenced output module.",
            "The system of claim 1, wherein the CNN is trained on a dataset of at least "
            "500,000 annotated crop images across 50 disease categories.",
            "A method of precision agriculture comprising capturing multispectral imagery, "
            "classifying disease using the CNN of claim 1, and generating treatment maps.",
        ],
        "description": (
            "Crop diseases cause up to 30% yield losses in India annually. The present invention "
            "enables early detection and targeted intervention, reducing pesticide usage by 60%."
        ),
        "inventors": ["Dr. Arun Patel", "Dr. Meena Krishnan", "Mr. Vikram Singh"],
        "ipc_codes": ["A01B79/00", "G06N3/08", "G01N33/00"],
        "applicant_name": "Indian Agricultural Research Institute",
        "filing_date": date(2020, 11, 8),
        "grant_date": date(2022, 12, 20),
    },
    "IN202341023456": {
        "patent_no": "IN202341023456",
        "title": "Perovskite-Silicon Tandem Solar Cell with Enhanced Efficiency and Stability",
        "abstract": (
            "A tandem solar cell architecture combining a methylammonium lead iodide perovskite "
            "top cell with a silicon heterojunction bottom cell, achieving a certified power "
            "conversion efficiency of 32.1%. The device includes a novel interfacial passivation "
            "layer that extends operational lifetime to over 25 years under outdoor conditions."
        ),
        "claims": [
            "A tandem solar cell comprising a perovskite top subcell and a silicon heterojunction "
            "bottom subcell connected by a recombination junction.",
            "The tandem cell of claim 1, wherein the interfacial passivation layer comprises "
            "a self-assembled monolayer of 4-tert-butylpyridine derivatives.",
            "A method of manufacturing the tandem solar cell of claim 1 using solution-processed "
            "deposition at temperatures below 150°C.",
        ],
        "description": (
            "India's solar energy target requires higher efficiency panels. This invention "
            "breaks the efficiency limits of conventional silicon solar cells."
        ),
        "inventors": ["Dr. Rohit Sharma", "Dr. Sunita Verma", "Prof. Deepak Gupta"],
        "ipc_codes": ["H01L31/04", "F03G7/00", "H01L31/18"],
        "applicant_name": "National Centre for Photovoltaic Research",
        "filing_date": date(2023, 1, 30),
        "grant_date": None,
    },
    "IN201941034567": {
        "patent_no": "IN201941034567",
        "title": "Blockchain-Based Land Registry System with Biometric Authentication",
        "abstract": (
            "A distributed ledger system for maintaining tamper-proof land ownership records "
            "using blockchain technology integrated with Aadhaar biometric authentication. "
            "The system enables automated title transfer, encumbrance verification, and "
            "mutation tracking, eliminating fraudulent property registrations."
        ),
        "claims": [
            "A blockchain-based land registry system comprising a permissioned distributed "
            "ledger, biometric authentication module, and smart contract execution engine.",
            "The system of claim 1, wherein the smart contracts automatically execute "
            "title transfers upon receipt of required digital signatures and payment confirmation.",
            "A method of land registration comprising verifying identity via Aadhaar biometrics, "
            "recording the transaction on the blockchain of claim 1, and issuing a digital title.",
        ],
        "description": (
            "Land fraud costs India billions annually. This invention creates an immutable "
            "record of property ownership that cannot be falsified or manipulated."
        ),
        "inventors": ["Mr. Arjun Kapoor", "Ms. Preethi Rajan"],
        "ipc_codes": ["G06F21/32", "G06Q50/16", "H04L9/32"],
        "applicant_name": "National Informatics Centre",
        "filing_date": date(2019, 5, 14),
        "grant_date": date(2021, 9, 18),
    },
    "IN202241045678": {
        "patent_no": "IN202241045678",
        "title": "Biodegradable Biopesticide Formulation Derived from Neem and Bacillus thuringiensis",
        "abstract": (
            "A synergistic biopesticide formulation combining neem-derived azadirachtin with "
            "Bacillus thuringiensis (Bt) toxin proteins in a biodegradable polymer matrix. "
            "The formulation provides broad-spectrum pest control against lepidopteran and "
            "hemipteran insects while being safe for beneficial insects and mammals."
        ),
        "claims": [
            "A biopesticide formulation comprising 0.5-2% w/w azadirachtin, 10^8-10^10 CFU/g "
            "B. thuringiensis, and a hydroxypropyl methylcellulose polymer matrix.",
            "The formulation of claim 1, wherein the polymer matrix provides controlled release "
            "over 14-21 days under field conditions.",
            "A method of pest management comprising applying the formulation of claim 1 at "
            "2-5 litres per hectare during early crop growth stages.",
        ],
        "description": (
            "Chemical pesticide overuse has led to resistance and ecological damage. "
            "This biopesticide offers effective, sustainable crop protection."
        ),
        "inventors": ["Dr. Lakshmi Rao", "Dr. Mohan Das", "Dr. Gita Pillai"],
        "ipc_codes": ["A01N25/00", "A01N63/02", "A01P7/04"],
        "applicant_name": "National Bureau of Agriculturally Important Insects",
        "filing_date": date(2022, 6, 10),
        "grant_date": date(2024, 2, 28),
    },
    "IN202041089012": {
        "patent_no": "IN202041089012",
        "title": "5G Millimetre-Wave Antenna Array with Beam Steering for Dense Urban Deployment",
        "abstract": (
            "A massive MIMO antenna array operating in the 26 GHz mmWave band with integrated "
            "phase shifters for electronic beam steering. The array achieves 28 dBi gain with "
            "±45° steering range and includes a novel beamforming algorithm that maintains "
            "connection quality in high-mobility urban environments."
        ),
        "claims": [
            "A mmWave antenna array comprising 64 antenna elements arranged in an 8×8 grid "
            "with individual phase shifters and a digital beamforming processor.",
            "The antenna array of claim 1, wherein the beamforming algorithm uses compressed "
            "sensing to achieve channel estimation with 90% reduction in pilot overhead.",
            "A base station incorporating the antenna array of claim 1 for 5G NR deployment "
            "in dense urban scenarios.",
        ],
        "description": (
            "India's 5G rollout requires cost-effective mmWave solutions. This antenna technology "
            "enables high-capacity connectivity in crowded urban areas."
        ),
        "inventors": ["Dr. Vivek Mishra", "Dr. Pooja Tiwari", "Prof. Ramesh Yadav"],
        "ipc_codes": ["H04B7/06", "H01Q21/00", "H04L5/00"],
        "applicant_name": "Indian Institute of Technology Delhi",
        "filing_date": date(2020, 8, 25),
        "grant_date": date(2023, 3, 12),
    },
    "IN202141067890": {
        "patent_no": "IN202141067890",
        "title": "Solid-State Lithium Battery with Garnet-Type Oxide Electrolyte",
        "abstract": (
            "A solid-state lithium battery employing a garnet-type Li7La3Zr2O12 (LLZO) ceramic "
            "electrolyte with a lithium metal anode. The battery achieves energy density of "
            "450 Wh/kg, eliminates flammability risks associated with liquid electrolytes, "
            "and demonstrates stable cycling over 2000 charge-discharge cycles."
        ),
        "claims": [
            "A solid-state battery comprising a lithium metal anode, a garnet-type LLZO "
            "electrolyte with ionic conductivity >1 mS/cm at room temperature, and a "
            "NMC811 cathode.",
            "The battery of claim 1, wherein the LLZO electrolyte is doped with 0.25 mol% "
            "aluminium to stabilise the cubic phase.",
            "A method of manufacturing the solid-state battery of claim 1 using tape-casting "
            "and co-sintering at 1100°C.",
        ],
        "description": (
            "Electric vehicle range anxiety and safety concerns drive demand for better batteries. "
            "This solid-state technology offers step-change improvements in both metrics."
        ),
        "inventors": ["Dr. Namrata Joshi", "Dr. Sanjay Mehta"],
        "ipc_codes": ["H01M10/0562", "H01M4/38", "H02J7/00"],
        "applicant_name": "Central Electrochemical Research Institute",
        "filing_date": date(2021, 4, 17),
        "grant_date": date(2023, 10, 8),
    },
    "IN202341034567": {
        "patent_no": "IN202341034567",
        "title": "Point-of-Care Diagnostic Device for Simultaneous Detection of Malaria and Dengue",
        "abstract": (
            "A microfluidic lateral flow immunoassay device for simultaneous detection of "
            "P. falciparum malaria antigens and dengue NS1 protein from a single blood drop. "
            "The device provides results in 15 minutes, requires no electricity, and achieves "
            "sensitivity of 98% and specificity of 96% compared to PCR gold standard."
        ),
        "claims": [
            "A diagnostic device comprising a sample pad, two nitrocellulose membranes with "
            "anti-HRP2 and anti-NS1 antibody test lines, and a shared conjugate pad with "
            "gold nanoparticle-labelled detection antibodies.",
            "The device of claim 1, wherein the conjugate pad contains lyophilised antibodies "
            "stable for 24 months at ambient temperature.",
            "A method of diagnosing co-infection comprising applying 10 µL whole blood to "
            "the sample pad of the device of claim 1.",
        ],
        "description": (
            "Malaria-dengue co-infection is common in India's tropical regions. Misdiagnosis "
            "leads to inappropriate treatment. This device enables rapid, accurate diagnosis."
        ),
        "inventors": ["Dr. Ananya Bose", "Dr. Ritu Singh", "Dr. Harish Kumar"],
        "ipc_codes": ["A61B5/145", "G01N33/569", "B81B1/00"],
        "applicant_name": "All India Institute of Medical Sciences",
        "filing_date": date(2023, 2, 20),
        "grant_date": None,
    },
    "IN202041012345": {
        "patent_no": "IN202041012345",
        "title": "Natural Language Processing System for Regional Language Legal Document Analysis",
        "abstract": (
            "A multilingual NLP system for automated analysis of legal documents in 12 Indian "
            "regional languages. The system uses transformer-based language models fine-tuned "
            "on a corpus of 10 million legal documents and supports contract summarization, "
            "clause extraction, risk identification, and compliance checking."
        ),
        "claims": [
            "A legal document analysis system comprising multilingual transformer models for "
            "12 Indian languages, a document parsing pipeline, and a structured output module.",
            "The system of claim 1, wherein the transformer models are fine-tuned using "
            "domain-adaptive pre-training on legal corpora.",
            "A method of contract analysis comprising parsing a legal document, identifying "
            "clauses using the models of claim 1, and flagging high-risk provisions.",
        ],
        "description": (
            "Indian courts have a backlog of 40 million cases, partly due to document overload. "
            "This AI system dramatically accelerates legal document processing."
        ),
        "inventors": ["Dr. Pradeep Nair", "Ms. Shweta Gupta", "Dr. Kartik Banerjee"],
        "ipc_codes": ["G06N3/04", "G06F40/56", "G06F40/30"],
        "applicant_name": "Technology Development Board India",
        "filing_date": date(2020, 3, 12),
        "grant_date": date(2022, 7, 25),
    },
    "IN201841056789": {
        "patent_no": "IN201841056789",
        "title": "Graphene-Enhanced Composite Material for Lightweight Structural Applications",
        "abstract": (
            "A graphene-reinforced polymer composite material with tensile strength of 800 MPa "
            "and weight reduction of 40% compared to steel. The composite uses chemical vapour "
            "deposition-grown graphene dispersed in an epoxy matrix with optimised interface "
            "chemistry for load transfer, suitable for aerospace and automotive applications."
        ),
        "claims": [
            "A composite material comprising 0.5-3 wt% graphene platelets uniformly dispersed "
            "in an epoxy resin matrix with silane coupling agent interface modification.",
            "The composite of claim 1, wherein the graphene is functionalised with amino groups "
            "for covalent bonding to the epoxy matrix.",
            "A structural component manufactured from the composite of claim 1 having specific "
            "tensile strength exceeding 500 MPa·cm3/g.",
        ],
        "description": (
            "Lightweighting is critical for electric vehicles and aircraft efficiency. "
            "This graphene composite delivers steel-level strength at polymer weight."
        ),
        "inventors": ["Dr. Ashok Reddy", "Dr. Padmini Iyer"],
        "ipc_codes": ["B82Y30/00", "C08K3/04", "B29C70/00"],
        "applicant_name": "National Chemical Laboratory Pune",
        "filing_date": date(2018, 9, 3),
        "grant_date": date(2020, 11, 15),
    },
    "IN202241067890": {
        "patent_no": "IN202241067890",
        "title": "IoT-Enabled Smart Grid Energy Management System with Demand Response",
        "abstract": (
            "An IoT-based smart grid management platform integrating real-time demand monitoring, "
            "distributed energy resource orchestration, and automated demand response programs. "
            "The system uses edge computing nodes and machine learning forecasting to balance "
            "supply-demand and reduce peak load by 25%."
        ),
        "claims": [
            "A smart grid management system comprising IoT sensor nodes, an edge computing "
            "layer for local processing, and a cloud-based orchestration platform.",
            "The system of claim 1, wherein the machine learning model predicts demand 24 hours "
            "ahead with mean absolute error below 3%.",
            "A demand response method comprising sending load curtailment signals to industrial "
            "consumers based on real-time grid stress indicators from the system of claim 1.",
        ],
        "description": (
            "India's power grid faces significant peak demand challenges. This smart grid "
            "system enables efficient load management and renewable integration."
        ),
        "inventors": ["Dr. Venkat Rao", "Dr. Sundar Krishnamurthy", "Ms. Divya Sharma"],
        "ipc_codes": ["H02J13/00", "G06F1/3203", "H04L67/12"],
        "applicant_name": "Power Grid Corporation of India",
        "filing_date": date(2022, 8, 16),
        "grant_date": date(2024, 3, 22),
    },
    "IN202041023456": {
        "patent_no": "IN202041023456",
        "title": "Microencapsulated Probiotic Formulation with Enhanced Gastrointestinal Survival",
        "abstract": (
            "A microencapsulation technology for probiotic bacteria using a double-walled "
            "alginate-chitosan shell that protects against gastric acid and bile salts. "
            "The formulation achieves 10^9 viable cells per gram after simulated gastrointestinal "
            "transit, compared to 10^5 for unencapsulated controls."
        ),
        "claims": [
            "A microencapsulated probiotic formulation comprising L. rhamnosus GG and B. longum "
            "in a double-walled alginate inner core and chitosan outer shell.",
            "The formulation of claim 1, wherein the microcapsules have a mean diameter of "
            "200-400 µm and survive at pH 2.0 for 2 hours with >80% cell viability.",
            "A method of manufacturing the formulation of claim 1 using electrospray atomisation "
            "and ionic gelation.",
        ],
        "description": (
            "Probiotic products lose viability during processing and digestion. "
            "This microencapsulation technology ensures therapeutic dose delivery to the colon."
        ),
        "inventors": ["Dr. Radha Krishnan", "Dr. Meghna Pillai"],
        "ipc_codes": ["A61K35/747", "A61K9/50", "A23L33/135"],
        "applicant_name": "CSIR-Central Food Technological Research Institute",
        "filing_date": date(2020, 6, 28),
        "grant_date": date(2022, 10, 14),
    },
    "IN202141089012": {
        "patent_no": "IN202141089012",
        "title": "Autonomous Navigation System for Agricultural Robots Using Computer Vision",
        "abstract": (
            "An autonomous navigation system for field robots operating in unstructured "
            "agricultural environments. The system uses stereo vision, LiDAR fusion, and "
            "a crop-row following algorithm that enables precise inter-row navigation in "
            "paddy, wheat, and sugarcane crops without GPS infrastructure."
        ),
        "claims": [
            "An autonomous navigation system comprising a stereo camera pair, a solid-state "
            "LiDAR unit, an NVIDIA Jetson edge processor, and a crop-row detection algorithm.",
            "The system of claim 1, wherein the crop-row detection algorithm achieves "
            "±2 cm lateral positioning accuracy in crops with canopy closure below 80%.",
            "An agricultural robot incorporating the navigation system of claim 1 for "
            "autonomous pesticide application.",
        ],
        "description": (
            "Labour shortage in Indian agriculture demands automation. "
            "This navigation system enables robust robot operation without costly GPS infrastructure."
        ),
        "inventors": ["Dr. Sunil Verma", "Dr. Kaveri Jayaram", "Dr. Balasubramanian R"],
        "ipc_codes": ["A01B69/04", "G05D1/02", "G06T7/70"],
        "applicant_name": "Indian Institute of Technology Madras",
        "filing_date": date(2021, 11, 5),
        "grant_date": date(2024, 1, 30),
    },
    "IN201941089012": {
        "patent_no": "IN201941089012",
        "title": "Semiconductor Process for GaN-on-Silicon Power Transistors",
        "abstract": (
            "A manufacturing process for gallium nitride (GaN) high-electron-mobility transistors "
            "(HEMTs) grown on 8-inch silicon substrates. The process uses a novel buffer layer "
            "stack that reduces dislocation density to 10^8 cm−2, enabling devices with "
            "breakdown voltage of 1200 V and on-resistance of 5 mΩ·cm2."
        ),
        "claims": [
            "A method of fabricating GaN-on-Si HEMTs comprising depositing an AlN nucleation "
            "layer, a graded AlGaN buffer, and an AlGaN/GaN heterostructure on an 8-inch "
            "Si(111) substrate.",
            "The method of claim 1, wherein the buffer layer stack reduces wafer bow to "
            "below 50 µm at 650°C process temperature.",
            "A power transistor manufactured by the method of claim 1 exhibiting a specific "
            "on-resistance below 5 mΩ·cm2.",
        ],
        "description": (
            "Wide-bandgap semiconductors are essential for efficient power electronics. "
            "This GaN-on-Si process enables low-cost, high-performance power devices."
        ),
        "inventors": ["Dr. Krishnaswamy A", "Dr. Sujatha Ramesh"],
        "ipc_codes": ["H01L21/338", "H01L29/778", "H01L21/02"],
        "applicant_name": "Society for Applied Microwave Electronics Engineering",
        "filing_date": date(2019, 12, 18),
        "grant_date": date(2022, 4, 6),
    },
    "IN202341056789": {
        "patent_no": "IN202341056789",
        "title": "mRNA Vaccine Platform with Thermostable Lipid Nanoparticle Formulation",
        "abstract": (
            "An mRNA vaccine delivery platform using thermostable lipid nanoparticles that "
            "maintain potency at 25°C for 12 months without lyophilisation. The platform "
            "employs ionisable lipids with optimised pKa for endosomal escape and includes "
            "a modular mRNA design framework enabling rapid vaccine development against "
            "emerging pathogens."
        ),
        "claims": [
            "A thermostable lipid nanoparticle formulation for mRNA delivery comprising "
            "an ionisable lipid with pKa 6.2-6.8, DSPC, cholesterol, and PEG-lipid.",
            "The formulation of claim 1, wherein the ionisable lipid is a branched-tail "
            "dilinoleyl compound synthesised by one-step esterification.",
            "An mRNA vaccine comprising the formulation of claim 1 encapsulating mRNA "
            "encoding a viral spike protein with optimised codon usage.",
        ],
        "description": (
            "Cold chain requirements limit vaccine reach in rural India. "
            "This thermostable mRNA platform enables universal vaccine access."
        ),
        "inventors": [
            "Dr. Aparna Nair",
            "Dr. Sheila Thomas",
            "Dr. Prasanna Kumar",
            "Prof. Deepika Shetty",
        ],
        "ipc_codes": ["A61K31/7088", "A61K9/51", "A61P31/14"],
        "applicant_name": "Serum Institute of India Research Foundation",
        "filing_date": date(2023, 4, 12),
        "grant_date": None,
    },
    "IN202041045678": {
        "patent_no": "IN202041045678",
        "title": "Electrolyser Technology for Green Hydrogen Production with Anion Exchange Membrane",
        "abstract": (
            "An anion exchange membrane (AEM) water electrolyser for green hydrogen production "
            "using earth-abundant nickel-iron catalysts. The electrolyser achieves current "
            "density of 1 A/cm2 at 1.8 V cell voltage and demonstrates 10,000-hour durability "
            "in alkaline conditions, providing a low-cost alternative to PEM electrolysers."
        ),
        "claims": [
            "An AEM electrolyser comprising a quaternary ammonium-functionalised polyphenylene "
            "membrane, a NiFe layered double hydroxide anode, and a Ni-Mo cathode.",
            "The electrolyser of claim 1, wherein the membrane exhibits ionic conductivity "
            "above 50 mS/cm in 1 M KOH at 60°C.",
            "A system for green hydrogen production comprising the electrolyser of claim 1 "
            "integrated with a solar PV array.",
        ],
        "description": (
            "Green hydrogen is key to India's net-zero ambitions. "
            "This AEM electrolyser eliminates costly platinum group metal catalysts."
        ),
        "inventors": ["Dr. Balakrishnan M", "Dr. Shanthi Kumar", "Dr. Vijay Singh"],
        "ipc_codes": ["F03G7/04", "C25B1/04", "C25B9/23"],
        "applicant_name": "CSIR-Central Electrochemical Research Institute",
        "filing_date": date(2020, 2, 14),
        "grant_date": date(2022, 9, 1),
    },
    "IN202141012345": {
        "patent_no": "IN202141012345",
        "title": "Computer Vision System for Quality Inspection in Automotive Manufacturing",
        "abstract": (
            "A machine vision system for 100% automated surface defect detection in automotive "
            "body panels using structured light scanning and deep neural network classification. "
            "The system detects dents, scratches, and paint defects with 0.1 mm resolution at "
            "production line speeds of 30 vehicles per hour."
        ),
        "claims": [
            "A quality inspection system comprising a structured light projector, a high-speed "
            "camera array, and a ResNet-based defect classification network.",
            "The system of claim 1, wherein the classification network is trained on a synthetic "
            "dataset augmented with real defect samples using domain adaptation.",
            "A method of inline quality control comprising scanning each body panel with the "
            "structured light system of claim 1 and rejecting panels with defect confidence >0.8.",
        ],
        "description": (
            "Manual quality inspection in automotive plants is slow and inconsistent. "
            "This computer vision system enables 100% inspection at production speed."
        ),
        "inventors": ["Dr. Ramakrishna P", "Dr. Tara Devi", "Mr. Anand Rathi"],
        "ipc_codes": ["B60R99/00", "G06T7/00", "G01N21/84"],
        "applicant_name": "Tata Motors Innovation Centre",
        "filing_date": date(2021, 9, 22),
        "grant_date": date(2023, 12, 5),
    },
    "IN201841089012": {
        "patent_no": "IN201841089012",
        "title": "Enzymatic Synthesis Process for Active Pharmaceutical Ingredients",
        "abstract": (
            "An enzymatic synthesis route for manufacturing chiral active pharmaceutical "
            "ingredients using immobilised lipase and ketoreductase enzymes. The process "
            "achieves enantioselectivity >99.5% ee, eliminates toxic metal catalysts, "
            "reduces waste by 80%, and enables continuous flow manufacturing."
        ),
        "claims": [
            "An enzymatic synthesis process for chiral APIs comprising immobilised CALB lipase "
            "on silica support for kinetic resolution of racemic precursors.",
            "The process of claim 1, further comprising a ketoreductase step for asymmetric "
            "ketone reduction achieving >99% ee.",
            "A continuous flow reactor system implementing the process of claim 1 with "
            "residence time under 30 minutes.",
        ],
        "description": (
            "Traditional chemical synthesis of chiral drugs generates hazardous waste. "
            "This enzymatic process is greener, cheaper, and delivers higher purity."
        ),
        "inventors": ["Dr. Nalini Rajagopalan", "Dr. Girish Bhatt"],
        "ipc_codes": ["C07B57/00", "C12P41/00", "B01J31/02"],
        "applicant_name": "Dr. Reddy's Laboratories",
        "filing_date": date(2018, 7, 30),
        "grant_date": date(2020, 8, 22),
    },
    "IN202241034567": {
        "patent_no": "IN202241034567",
        "title": "Wearable Continuous Glucose Monitor with Enzymatic Electrochemical Sensor",
        "abstract": (
            "A non-invasive wearable device for continuous blood glucose monitoring using "
            "reverse iontophoresis to extract interstitial fluid through skin, analysed by "
            "a miniaturised glucose oxidase electrochemical sensor. The device communicates "
            "readings every 5 minutes via Bluetooth to a smartphone app, with accuracy "
            "within ±15% of capillary glucose reference values."
        ),
        "claims": [
            "A wearable glucose monitor comprising reverse iontophoresis electrodes, "
            "a glucose oxidase biosensor, and a Bluetooth 5.0 communication module.",
            "The device of claim 1, wherein the glucose oxidase is cross-linked with BSA "
            "on a screen-printed carbon electrode with Prussian blue mediator.",
            "A method of continuous glucose monitoring comprising extracting ISF every "
            "5 minutes using the iontophoresis module of claim 1.",
        ],
        "description": (
            "India has 77 million diabetics requiring frequent glucose monitoring. "
            "This non-invasive wearable eliminates the need for finger-prick tests."
        ),
        "inventors": [
            "Dr. Sridhar Narayanan",
            "Dr. Uma Mahesh",
            "Dr. Premkumar Govindarajan",
        ],
        "ipc_codes": ["A61B5/1486", "G01N27/327", "A61N1/32"],
        "applicant_name": "Indian Institute of Science Bangalore",
        "filing_date": date(2022, 10, 7),
        "grant_date": None,
    },
}

_SYNTHETIC_TITLES = [
    "Advanced Polymer Composite for High-Temperature Applications",
    "Machine Learning Framework for Real-Time Fraud Detection",
    "Novel Antibody Conjugate for Targeted Immunotherapy",
    "Photocatalytic Water Purification System Using Modified TiO2",
    "Biodegradable Packaging Material from Agricultural Waste",
    "Quantum Dot LED Technology for High-Colour-Gamut Displays",
    "Autonomous Underwater Vehicle for Offshore Pipeline Inspection",
    "Protein Engineering Platform for Industrial Enzyme Optimisation",
]

_SYNTHETIC_IPC_POOLS = [
    ["C07D", "A61K31/00", "A61P"],
    ["G06N20/00", "G06F17/00"],
    ["C12N5/00", "A61K39/00"],
    ["B01J21/06", "C02F1/32"],
    ["B65D65/46", "C08L97/02"],
    ["H01L33/56", "G09G3/32"],
    ["B63C11/52", "G01S15/00"],
    ["C12M1/00", "C12P21/00"],
]


def _random_date(start_year: int = 2015, end_year: int = 2023) -> date:
    start = date(start_year, 1, 1)
    end = date(end_year, 12, 31)
    delta = (end - start).days
    return start + timedelta(days=random.randint(0, delta))


def _random_inventor_names(count: int = 2) -> List[str]:
    first_names = [
        "Arun", "Priya", "Suresh", "Meena", "Rajesh",
        "Kavitha", "Vikram", "Anita", "Deepak", "Sunita",
    ]
    last_names = [
        "Sharma", "Kumar", "Patel", "Singh", "Rao",
        "Krishnan", "Verma", "Nair", "Mishra", "Reddy",
    ]
    return [
        f"Dr. {random.choice(first_names)} {random.choice(last_names)}"
        for _ in range(count)
    ]


def get_patent(patent_no: str) -> Dict[str, Any]:
    """
    Fetch patent data from mock IPO.

    Returns known data for the 20 sample patents; generates a synthetic
    record for any other patent number.
    """
    if patent_no in SAMPLE_PATENTS:
        return SAMPLE_PATENTS[patent_no]

    # Generate synthetic patent
    idx = sum(ord(c) for c in patent_no) % len(_SYNTHETIC_TITLES)
    title = _SYNTHETIC_TITLES[idx]
    ipc_pool = _SYNTHETIC_IPC_POOLS[idx]
    ipc_codes = random.sample(ipc_pool, min(2, len(ipc_pool)))
    filing_date = _random_date(2015, 2022)
    grant_date = filing_date + timedelta(days=random.randint(365, 730))

    return {
        "patent_no": patent_no,
        "title": title,
        "abstract": (
            f"This invention relates to {title.lower()}. "
            "The technology addresses key challenges in the field through a novel approach "
            "combining advanced materials and process engineering. Laboratory testing has "
            "demonstrated significant performance improvements over existing solutions."
        ),
        "claims": [
            f"A {title.lower().split('for')[0].strip()} comprising the novel elements "
            "as described herein.",
            "The device/method of claim 1, wherein specific parameters are optimised "
            "for commercial deployment.",
            "A manufacturing process for producing the invention of claim 1.",
        ],
        "description": (
            f"The present invention relates to {title.lower()}. "
            "Existing solutions suffer from limitations in performance and cost. "
            "The claimed invention overcomes these limitations through innovative design."
        ),
        "inventors": _random_inventor_names(random.randint(2, 4)),
        "ipc_codes": ipc_codes,
        "applicant_name": f"Indian Institute of Technology {random.choice(['Delhi', 'Mumbai', 'Madras', 'Kanpur'])}",
        "filing_date": filing_date,
        "grant_date": grant_date if grant_date <= date.today() else None,
        "status": "granted" if grant_date <= date.today() else "pending",
    }


def list_sample_patent_nos() -> List[str]:
    """Return all known sample patent numbers."""
    return list(SAMPLE_PATENTS.keys())
