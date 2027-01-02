# Remote Scientific Instruments: Instant Self-Serve API Shortlist

Source catalog: [`AshishBora/awesome-remote-instruments`](https://github.com/AshishBora/awesome-remote-instruments) (179 instruments across 11 disciplines; 63 self-serve candidates scanned; 63/63 primary URLs verified live `HTTP 200` on check).

## Access-Tier Classification Used Here

- **Tier A (Instant Anonymous HTTP/API):** Zero account, zero API key, zero committee review. Immediate `curl` / Python / S3 / FDSNWS / REST / `kiwiclient` access to live physical hardware streams or direct instrument outputs.
- **Tier B (Free Instant Self-Serve Account + API Key):** Zero committee review, zero institutional affiliation gate. Create a free online account, obtain a token/API key or web/bot submission slot, and run jobs directly on real hardware.
- **Skipped (Tier C / Committee or Institutional Gate):** All proposal-committee facilities (synchrotrons, neutron sources, cryo-EM centers, national user facilities, institutional-only testbeds) are excluded.

---

## Top 10 Instant-Access Physical Instruments for `rpinho/rstack`

| Rank | Instrument | Field | Access Tier | Verified URL / API (`HTTP 200`) | Exact Autonomous Mac Mini Experiment |
| :---: | :--- | :--- | :---: | :--- | :--- |
| **1** | **IBM Quantum Platform (Open Plan)** | Quantum Chips (QPUs) | **Tier B** | Portal: https://quantum.cloud.ibm.com/ <br> API Docs: https://quantum.cloud.ibm.com/docs/en/api/qiskit-ibm-runtime | **Live QPU Track for `RICARDO-BENCH`:** Have frontier models generate transpiled circuits and error-mitigation passes, execute them on 100+ qubit IBM Heron QPUs (10 min free QPU runtime per 28 days), and score physical vs. simulated fidelity. |
| **2** | **IQM Resonance (Starter Tier)** | Quantum Chips (QPUs) | **Tier B** | Portal: https://resonance.iqm.tech/login | **Cross-Vendor Hardware Noise Audit:** Run identical variational and randomized-benchmarking circuits across 20-qubit IQM Garnet / 54-qubit Emerald (30 free monthly credits via Qiskit/Qrisp/REST) and IBM Heron to measure real cross-architecture gate drift. |
| **3** | **GOLEM Tokamak (CTU Prague)** | Plasma Physics / Fusion | **Tier A** (Data API) / **Tier B** (Live Shots) | Home: http://golem.fjfi.cvut.cz/ <br> Shots API: http://golem.fjfi.cvut.cz/shots/0/ <br> Wiki: http://golem.fjfi.cvut.cz/wiki/ | **Autonomous Plasma Breakdown & Confinement Sweep:** Pull full historical discharge waveforms via HTTP, fit ML disruption/breakdown boundaries, and submit scripted parameter sweeps (`U_B`, `U_CD`, `p_H2`) to fire real tokamak plasma discharges. |
| **4** | **Burke-Gaffney Observatory (BGO)** | Optical Astronomy | **Tier B** | Portal: https://observatory.smu.ca/ | **Robotic Follow-Up Photometry (`rpinho/space`):** Queue automated observations on a 0.61 m PlaneWave CDK24 telescope for Cosmic Wishlist targets (exoplanet transit timing, variable stars, fast-moving near-Earth asteroids) and process returned raw FITS frames. |
| **5** | **SatNOGS Global Network** | Space / RF Ground Stations | **Tier A** (Read API) / **Tier B** (Schedule) | API Root: https://network.satnogs.org/api/ <br> Stations: https://network.satnogs.org/api/stations/?format=json | **Multi-Station LEO Doppler & Scintillation Tomography:** Schedule synchronized VHF/UHF satellite passes across latitude bands and analyze waterfall/audio/telemetry exports to quantify ionospheric scintillation during geomagnetic storms. |
| **6** | **KiwiSDR & WebSDR Global Networks** | Radio / Ionospheric SDRs | **Tier A** | Public Directory: http://kiwisdr.com/public/ | **Real-Time Solar-Flare SID & TDoA Detector:** Stream GPS-disciplined 10 kHz to 30 MHz HF receivers via Python `kiwiclient` to detect Sudden Ionospheric Disturbances and correlate carrier Doppler shifts against live e-CALLISTO and NSO GONG solar bursts. |
| **7** | **The Robotarium (Georgia Tech)** | Robotics / Swarms | **Tier B** | Portal: https://www.robotarium.gatech.edu/ | **Sim-to-Real Swarm Control Benchmark:** Submit Python multi-agent controllers to physical swarm robots with overhead motion capture and Control Barrier Function safety; benchmark real trajectory divergence from returned pose logs and video. |
| **8** | **NSF OOI & Ocean Networks Canada (ONC)** | Seafloor / Ocean Observatories | **Tier A** (OOI) / **Tier B** (ONC) | OOI Raw: https://rawdata.oceanobservatories.org/files/ <br> ONC API Docs: https://wiki.oceannetworks.ca/display/O2A/Oceans+3.0+API | **24/7 Abyssal Bioacoustics & Submarine-Volcano Monitor (`rpinho/earth`):** Run continuous spectral anomaly detection on Axial Seamount cabled hydrophones and seafloor seismometers to flag harmonic tremor and marine mammal vocalizations. |
| **9** | **FIT IoT-LAB** | Wireless, RF & Embedded IoT | **Tier B** | Docs: https://www.iot-lab.info/docs/ <br> Portal: https://www.iot-lab.info/ | **Physical Hardware Energy-per-Inference Benchmark:** Flash quantized TinyML / embedded firmware onto 1,500+ physical ARM Cortex-M, LoRa, and BLE nodes and record true milliwatt-hour power curves and RF packet-loss under controlled topologies. |
| **10** | **LIGO / Virgo / KAGRA (GWOSC) + EarthScope / Raspberry Shake** | Multi-Messenger & Seismology | **Tier A** | GWOSC API: https://gwosc.org/api/v2/event-versions <br> EarthScope: https://service.iris.edu/fdsnws/dataselect/1/ <br> RShake: https://data.raspberryshake.org/fdsnws/station/1/application.wadl | **Autonomous Glitch-Veto & Bolide Infrasound Pipeline:** Cross-correlate open gravitational-wave strain releases and global broadband/microbarograph arrays to audit non-Gaussian detector glitches and triangulate atmospheric bolides. |

---

## Full Self-Serve Inventory Across All 11 Disciplines (63 Verified `HTTP 200`)

All 63 entries below passed live `HTTP 200` verification (`--max-time 15`).

### 1. Radio & Optical Astronomy (11 Self-Serve)
| Instrument | Tier | Interface | Verified URL |
| :--- | :---: | :--- | :--- |
| Burke-Gaffney Observatory | **B** | Web / Bot Queue (FITS) | https://observatory.smu.ca/ |
| MicroObservatory (CfA / NASA) | **B** | Web UI (FITS queue) | https://mo-www.cfa.harvard.edu/MicroObservatory/ |
| SALSA (Onsala Space Observatory) | **B** | Web UI (2.3 m 21 cm live booking) | https://salsa.oso.chalmers.se/ |
| PICTOR | **B** | Web UI (1.5 m 21 cm drift-scan) | https://pictortelescope.com/ |
| e-CALLISTO Solar Radio Network | **A** | HTTP/SFTP FITS (`soleil.i4ds.ch`) | https://soleil.i4ds.ch/solarradio/callistoQuicklooks/ |
| NSO GONG Solar Network | **A** | HTTP/FTP FITS & SunPy API | https://gong2.nso.edu/oQR/zqs/ |
| Global Meteor Network (GMN) | **A** | Open HTTP trajectory/JSON feeds | https://globalmeteornetwork.org/data/ |
| LIGO / Virgo / KAGRA (GWOSC & GraceDB) | **A** | REST/Python API & GCN Kafka | https://gwosc.org/api/v2/event-versions |
| IceCube Neutrino Observatory Alerts | **A** | 24/7 GCN Kafka/JSON alerts | https://roc.icecube.wisc.edu/ |
| KM3NeT Open Data Center | **A** | Virtual Observatory & Open API | https://opendata.km3net.de/ |
| NASA Radio JOVE Live Spectrograph | **A** | Live spectrograph stream & client | https://radiojove.gsfc.nasa.gov/ |

### 2. Quantum Computing & Real QPUs (7 Self-Serve)
| Instrument | Tier | Interface | Verified URL |
| :--- | :---: | :--- | :--- |
| IBM Quantum Platform (Open Plan) | **B** | Qiskit Runtime Python & REST API | https://quantum.cloud.ibm.com/ |
| IQM Resonance (Starter Tier) | **B** | Qiskit, Qrisp, REST API | https://resonance.iqm.tech/login |
| Quantum Inspire (TU Delft / QuTech) | **B** | cQASM, Qiskit, PennyLane | https://www.quantum-inspire.com/ |
| Quafu Quantum Cloud (BAQIS) | **B** | Python (`pyquafu`) & Web UI | https://quafu.baqis.ac.cn/ |
| Quandela Cloud (Photonic QPU) | **B** | Python (`Perceval`) & Web Hub | https://cloud.quandela.com/ |
| Origin Quantum Cloud | **B** | Python (`QPanda`) & Web UI | https://qcloud.originqc.com.cn/zh |
| SpinQ Cloud (NMR & Superconducting) | **B** | Python (`SpinQit`) & Web Workbench | https://cloud.spinq.cn/ |

### 3. Plasma Physics, Fusion, Nuclear & Particle (3 Self-Serve)
| Instrument | Tier | Interface | Verified URL |
| :--- | :---: | :--- | :--- |
| GOLEM Tokamak (CTU Prague) | **A / B** | HTTP/Script control & open shot API | http://golem.fjfi.cvut.cz/shots/0/ |
| PPPL Remote Glow Discharge (RGDX) | **B** | Live Web UI controls + webcam | https://www.pppl.gov/ |
| Pierre Auger Observatory Open Data | **A** | Open JSON/CSV/Python archives | https://opendata.auger.org/ |

### 4. Synchrotrons, Neutron Sources & Materials / Chemistry (0 Instant Self-Serve)
- **0 Tier A / instant Tier B entries in catalog.** All 29 entries (APS, ESRF, SPring-8, Diamond, ISIS, ORNL SNS, NSF BioPACIFIC MIP, EU-OPENSCREEN, etc.) require mail-in samples, academic applications, or peer-reviewed user-facility proposals (Tier C).

### 5. Biology, Microscopy & Wetware Neuroscience (0 Instant Self-Serve)
- **0 Tier A / instant Tier B entries in catalog.** All 12 entries (FinalSpark Neuroplatform, WetAI/Braingeneers, Bugscope, NIH Cryo-EM, DOE JGI, NSF BioFoundries, etc.) require academic grant applications, course enrollment, or peer-reviewed proposals.

### 6. Neuromorphic Computing (2 Self-Serve)
| Instrument | Tier | Interface | Verified URL |
| :--- | :---: | :--- | :--- |
| EBRAINS BrainScaleS-2 | **B** | Python (PyNN / PyTorch) & Jupyter | https://ebrains.eu/ |
| EBRAINS SpiNNaker | **B** | Python (PyNN / sPyNNaker) | https://ebrains.eu/ |

### 7. Space, Orbital Testbeds & Ionospheric Science (7 Self-Serve)
| Instrument | Tier | Interface | Verified URL |
| :--- | :---: | :--- | :--- |
| SatNOGS Global Network | **A / B** | REST API & ground-station scheduling | https://network.satnogs.org/api/ |
| KiwiSDR & WebSDR Global Networks | **A** | Browser & Python `kiwiclient` | http://kiwisdr.com/public/ |
| SuperDARN Auroral Radar Network | **A** | Real-time plots & Python `pyDARN` | https://vt.superdarn.org/ |
| GIRO / DIDBase Ionosondes | **A** | SAO-XML & TCP/IP client | https://giro.uml.edu/ |
| NMDB Neutron Monitor Database | **A** | NEST HTTP/curl/Python query API | https://www.nmdb.eu/nest/ |
| TinyGS Open LoRa Satellite Network | **A** | Web dashboard & REST/JSON | https://tinygs.com/ |
| HamSCI PSWS / Grape HF Doppler | **A** | Open PSWS portal & Python/CSV | https://pswsnetwork.eng.ua.edu/ |

### 8. Robotics & Cyber-Physical Systems (1 Self-Serve)
| Instrument | Tier | Interface | Verified URL |
| :--- | :---: | :--- | :--- |
| The Robotarium (Georgia Tech) | **B** | Python / MATLAB submission via Web UI | https://www.robotarium.gatech.edu/ |

### 9. Wireless, RF, IoT & Bare-Metal Systems (2 Self-Serve)
| Instrument | Tier | Interface | Verified URL |
| :--- | :---: | :--- | :--- |
| FIT IoT-LAB | **B** | CLI, REST API & Jupyter | https://www.iot-lab.info/docs/ |
| RIPE Atlas Global Hardware Probes | **A / B** | REST API & live streaming API | https://atlas.ripe.net/api/v2/probes/?page_size=1 |

### 10. Earth Science, Ocean, Seismology & Atmospheric Observatories (29 Self-Serve)
| Instrument | Tier | Interface | Verified URL |
| :--- | :---: | :--- | :--- |
| NSF Ocean Observatories Initiative (OOI) | **A** | Raw HTTP Server, M2M REST API, IRIS | https://rawdata.oceanobservatories.org/files/ |
| Ocean Networks Canada (ONC) | **B** | Oceans 3.0 REST API & Python `onc` | https://wiki.oceannetworks.ca/display/O2A/Oceans+3.0+API |
| Raspberry Shake & Boom | **A** | FDSNWS REST API (`ObsPy`) | https://data.raspberryshake.org/fdsnws/station/1/application.wadl |
| EarthScope / GSN (IRIS) | **A** | SeedLink & FDSNWS REST API | https://service.iris.edu/fdsnws/dataselect/1/ |
| NOAA / NWS NEXRAD Level-II Radar | **A** | Anonymous AWS S3 Open Data | https://unidata-nexrad-level2.s3.amazonaws.com/?list-type=2&max-keys=5 |
| International Argo Float Array | **A** | ERDDAP REST API & Python `argopy` | https://erddap.ifremer.fr/erddap/info/ArgoFloats/index.json |
| INTERMAGNET Geomagnetic Network | **A** | HAPI 3.1 REST API (BGS) | https://imag-data.bgs.ac.uk/GIN_V1/hapi/capabilities |
| NASA AERONET Robotic Photometers | **A** | Keyless HTTP/CSV Web Service | https://aeronet.gsfc.nasa.gov/print_web_data_help_v3_new.html |
| NOAA NDBC & DART Tsunami Buoys | **A** | HTTP text/RSS/THREDDS NetCDF | https://www.ndbc.noaa.gov/data/latest_obs/latest_obs.txt |
| Sensor.Community & OpenAQ | **A / B** | Keyless Sensor.Community JSON; OpenAQ v3 (free key) | https://data.sensor.community/static/v2/data.dust.min.json |
| SondeHub Global Radiosonde Network | **A** | Live REST/WS & AWS Open Data | https://github.com/projecthorus/sondehub-infra/wiki/API-(Beta) |
| NSF NEON Ecological Observatory | **A** | Open REST API & `neonUtilities` | https://www.neonscience.org/ |
| Orcasound Live Hydrophone Network | **A** | Anonymous AWS S3 FLAC/HLS (`orcadata`) | https://live.orcasound.net/ |
| MBARI MARS Cabled Hydrophone | **A** | AWS Open Data Registry WAV | https://www.mbari.org/project/soundscape-listening-room/ |
| ALOHA Cabled Observatory (ACO) | **A** | PacIOOS Voyager & SOEST archive | http://aco-ssds.soest.hawaii.edu/ |
| NOAA NCEI Passive Acoustic (NODD) | **A** | Public GCP/AWS Open Data buckets | https://www.ncei.noaa.gov/products/passive-acoustic-data |
| UNESCO IOC Sea Level (SLSMF) | **A / B** | REST API v2 & Python `searvey` | https://www.ioc-sealevelmonitoring.org/ |
| DOE ARM Atmospheric Facility | **A** | ARM Data Discovery API (`ACT`) | https://www.arm.gov/ |
| Blitzortung Lightning Network | **A** | Real-time VLF web maps | https://www.blitzortung.org/ |
| PhenoCam Network | **A** | Open API & `phenocamapi` | https://phenocam.nau.edu/webcam/ |
| Motus Wildlife Tracking | **A / B** | Open data portal & API tools | https://motus.org/ |
| AmeriFlux Network | **A** | Open CC-BY-4.0 portal & API | https://ameriflux.lbl.gov/ |
| ICOS ERIC Carbon Portal | **A** | Python `icoscp` API | https://www.icos-cp.eu/ |
| Arbimon / RFCx Ecoacoustics | **B** | Free web & API ecoacoustic platform | https://arbimon.org/ |
| IGS Real-Time GNSS Service | **A** | Open NTRIP casters & HTTPS archives | https://igs.org/ |
| NASA MPLNET Micro-Pulse Lidars | **A** | Open Version 3 NetCDF & quicklook API | https://mplnet.gsfc.nasa.gov/ |
| ACTRIS / EARLINET Aerosol Lidars | **A** | Credential-free ARES Data Centre API | https://data.actris.eu/ |
| Pandonia Global Network (PGN) | **A** | Open data portal & REST API | https://www.pandonia-global-network.org/ |
| TCCON & NDACC Spectrometers | **A** | Open NetCDF/HDF archives | https://tccondata.org/ |

### 11. Engineering, Energy & Hardware-in-the-Loop (1 Self-Serve)
| Instrument | Tier | Interface | Verified URL |
| :--- | :---: | :--- | :--- |
| e-lab @ Técnico & World Pendulum Alliance | **B** | Browser control + live video + raw export | https://elab.vps.tecnico.ulisboa.pt:8000/ |
