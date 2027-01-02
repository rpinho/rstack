# Cosmic wishlist for continuous discovery

**Refereed by:** Claude Opus 5.6 and GPT-6.3 Astra, as recorded in the
January 2027 source seed for the second-edition priorities and cuts below.
That review does not endorse every class in the original probe rotation.

## Second-edition research priorities

Look for new physical behavior in known objects. Match observations across
instruments and decades to find signals a single survey could miss.

1. Find repeat tidal disruption flares separated by a decade or more in CRTS, ZTF, GALEX, NEOWISE and ASAS-SN.
2. Check for vanished massive stars and failed supernovae using NEOWISE, HST, Spitzer, JWST, Pan-STARRS and ZTF.
3. Test whether irregular white dwarf eclipses coincide with infrared brightening from disrupted planets in TESS, ZTF, WISE and Gaia.
4. Match long-period radio transients in CASDA, VLASS and LoTSS to Gaia and ZTF counterparts.
5. Pair Gaia astrometry and radial velocities with TESS self-lensing pulses and LAMOST, DESI and GALEX observations to test dark companion masses.
6. Search OGLE, TESS, ZTF and NEOWISE for accelerating period decay and dust preceding stellar mergers.
7. Compare SPHEREx spectra from IRSA with Gaia and AllWISE to identify unusual infrared sources.
8. Connect DASCH plate records with ASAS-SN, ZTF, TESS and NEOWISE to test repeating giant occultations and ring systems.
9. Check XMM-Newton, Chandra and eROSITA for quasi-periodic X-ray eruptions before optical disruption flares in ZTF.
10. Look for repeated asteroid activity in DECam, ZTF and MPC records. Trace D^6 white dwarfs back to possible remnants with Gaia, DESI and XMM-Newton.

## Cuts from the second-edition priorities

The review set aside single-dip exomoons, sparse-arc Planet Nine searches,
JuMBOs vulnerable to background contamination, very high redshift galaxies,
rapid interstellar-object discovery and orphan transients without timely
spectroscopy. The original probes remain available for follow-up and controls.
Use public Rubin broker data and respect access restrictions on other products.

## Original archive probes

These ten stable IDs define the scheduled rotation. Research priorities above
describe follow-up investigations and have separate numbering.

| # | ID | Target class | Scientific question | Primary public archives |
|---:|---|---|---|---|
| 1 | mass-gap-bh | Dormant stellar-mass and mass-gap black holes (2.2 to 10 solar masses) | Do unseen companions populate the proposed lower mass gap from 2.2 to 5 solar masses? | Gaia DR4/DR3 two-body orbits, 2MASS, WISE, GALEX, eROSITA DR1, DESI and APOGEE radial velocities |
| 2 | exomoons | Exomoons and giant exorings like those proposed for J1407b | Can a moon or ring explain repeatable structure in a transit? | TESS full-frame images, Kepler/K2, ZTF, ASAS-SN |
| 3 | d6-wd | Hypervelocity D^6 white dwarfs above 1,000 km/s | Can spectra and trajectories distinguish supernova survivors from Galactic center ejections? | Gaia DR4/DR3, SDSS, DESI, LAMOST, Pan-STARRS, GALEX |
| 4 | dippers | Boyajian-class anomalous dippers | Which mature main-sequence stars show asymmetric, aperiodic dips deeper than 5% without warm dust excess? | TESS, ZTF, ASAS-SN, WISE/NEOWISE, Gaia DR4 |
| 5 | etnos | Extreme trans-Neptunian objects and Sednoids | What do orbits with semimajor axis above 250 AU and perihelion above 50 AU imply about distant planets? | Rubin DP1 and alerts, DECam, Subaru HSC, ZTF, NEOWISE, MPC |
| 6 | rogue-planets | Free-floating rogue planets and planetary-mass binaries (JuMBOs) | How do planet-mass pairs form or survive ejection? | Euclid Q1/DR1, JWST NIRCam and MIRI, Roman precursor imaging |
| 7 | lisa-dwd | Ultra-compact double white dwarfs for LISA | Which binaries with periods below 15 minutes could serve as gravitational-wave verification sources? | ZTF, TESS 20 and 120 second data, Gaia DR4, Pan-STARRS |
| 8 | little-red-dots | Galaxies and Little Red Dots at z > 12 | When did compact galaxies and massive black holes first form? | JWST JADES, CEERS, UNCOVER and COSMOS-Web via MAST, Euclid |
| 9 | interstellar | Interstellar objects (4I+) and active main-belt comets | Which apparently hyperbolic orbits with eccentricity above 1 survive orbit refinement? | MPC, ZTF, ATLAS, Pan-STARRS, Rubin alerts |
| 10 | fast-transients | Orphan and non-repeating fast optical and radio transients | Which short events missed by standard pipelines merit follow-up for kilonovae, tidal disruptions or unusual supernovae? | ZTF, Rubin alerts, TNS, CHIME/FRB, ASKAP, eROSITA |

## Continuous operation

Start with 1, 3, 4, 2, then 5 through 10. Each scheduled invocation makes one
read-only TAP request. Run these commands from the repository root.

```sh
python3 tools/cosmic_wishlist_factory.py --list-targets
python3 tools/cosmic_wishlist_factory.py --next-target
python3 tools/cosmic_wishlist_factory.py --run-probe dippers
python3 tools/cosmic_wishlist_factory.py --tick
python3 tools/cosmic_wishlist_factory.py --status
```

The list, status and next-target commands are read-only. Schedule `--tick` every
15 minutes for continuous coverage. On macOS, install the per-user job once from
a committed checkout. It runs at login and every 900 seconds while logged in.

```sh
job="$HOME/Library/LaunchAgents/org.rstack.cosmic-wishlist.plist"
mkdir -p "$(dirname "$job")"
python3 tools/cosmic_wishlist_factory.py --launchd-plist > "$job"
launchctl bootstrap "gui/$(id -u)" "$job"
```

To stop the job, run `launchctl bootout "gui/$(id -u)" "$job"` and move the
plist to Trash. Regenerate it if the checkout or Python executable moves.

State lives in `~/.local/state/rstack/cosmic_wishlist_state.json`. Use
`--state-dir DIR` to isolate both scan state and the publish queue. The runner
rotates archives within each class, including attempts that fail. A failed
request preserves the previous successful page and cursor. A short page ends
a pass. Archive epochs describe the release or latest time in the sampled page.
Orbit epochs describe the fitted elements. The UTC check time is separate.

Probes cover a subset of the archives above. A surviving row is a lead for
follow-up. MAST results identify observations to analyze. MPC results are
known-orbit controls. Neither establishes a discovery. Page counts are local
to the last successful query per archive and can overlap across passes.
The default uses no tokens. With `--use-decision-api`, the optional Tier 1
screen receives only aggregate probe statistics. A skipped screen leaves the
deterministic selection unchanged.

## Hard Quality Gate and handoff

Before review, freeze the candidate ID, claim ID and exact evidence cell.
Check SIMBAD, VizieR, NED, TNS, VSX, ExoFOP, MPC and the literature via
arXiv/ADS for prior reports of the same physical claim. Inspect pixels, centroids
and astrometry for blends and artifacts. Name and test the most plausible
impostor, such as dust, an eclipsing binary or an active galaxy. Freeze the
recovery threshold before running a search and stop that search if it fails.
Require independent observations, synthetic injection
and recovery, at least 100,000 null trials and Poisson bounds. Keep the
primary data and checksums with the study. Two independent labs must review
the same evidence blind. Any dissent holds the candidate for further work.
Review verifies the archival claim. Label the result a verified candidate until
independent physical evidence, such as spectroscopy, supports confirmation.

Pass the standard launch packet (including `id`, `post1_text`, `github_url` and
`zenodo_doi`) to the runner with these additional fields. Use the stable
`target_id` from the table, a nonempty `claim_id`, the exact evidence excerpt
as `cell_anchor`, and `verified` set to JSON true. In the `verification` object,
set `novelty`, `pixel_vetting`, `independent_observations`, `injection_recovery`
and `poisson_bounds` to true only after they pass. Record the integer
`null_trials` count. Include a `referees` array with one object per review.

Each referee supplies `lab`, `blind` (true), `verdict` (ACCEPT), `doc_id` (the
packet ID), `claim_id`, `cell_anchor` and `verbatim_proof` quoting that cell.
Keep unrelated observations in `incidental_findings`. The runner checks
attestations and consensus. The reviewers are responsible for checking the
underlying measurements.

```sh
python3 tools/cosmic_wishlist_factory.py --enqueue-verified packet.json
```

Only a READY acknowledgment from `tools/publish_queue.py enqueue` completes
handoff. Resolve any rejection at its source and resubmit. The runner never
posts, mints a DOI or keeps a separate queue of verified packets.
