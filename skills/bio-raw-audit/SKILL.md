---
name: bio-raw-audit
description: Deep computational biology verification and discovery on raw public genomic, transcriptomic, and proteomic data (ENA/SRA, NCBI RefSeq, Ensembl, PRIDE/PeptideAtlas) with negative controls, RT/paralog artifact gates, CRO wet-lab scoping, and cross-model blind refereeing.
---

# Deep Computational Biology on Public Data (`bio-raw-audit`)

Use this skill when auditing a biological claim (e.g. a published paper, preprint, or catalog hypothesis such as Claude Conjectures) or hunting for new biology in raw public sequence archives.

With public biological data, most false positives are **data and artifact problems**, not modeling problems. Never trust a summary table, an assembled contig alone, or an unverified annotation — go straight to raw reads, raw alignments, and matched negative controls.

## 1. Freeze the Claim & Controls Before Touching Data

Create a bounded lane (`rh lane new <lane>`) with:
- **Exact claim & denominator:** species, taxon ID, accession(s), coordinate/junction definition, and pass/fail threshold frozen up front.
- **Positive control:** a known biological event of the same class (e.g. annotated cis-splice junction, known conserved microprotein, known defense operon) that your pipeline must recover blind in the exact same samples.
- **Matched negative controls:**
  - For splicing / trans-splicing: exon ends of `>= 100` conserved housekeeping genes run through the exact same junction caller, plus scrambled donor–acceptor probes.
  - For coding / microprotein claims: length- and GC-matched non-coding ORFs, both-strand overlap checks against Ensembl/RefSeq coding genes and pseudogenes, and shuffled codon alignments.
- **Prior-art receipt:** search Europe PMC, PubMed, OpenAlex, and Crossref before claiming novelty.

## 2. Raw-Data Verification Hierarchy (Never Stop at Summaries)

1. **Stream raw reads, don't wait on 50 GB downloads:** use HTTP byte-range slices on ENA/SRA FASTQ/FASTQ.GZ prefixes (`curl -r 0-33554431 ...`) to screen millions of reads per library in seconds, logging exact URLs, byte ranges, read counts, and SHA-256 hashes under `results/`.
2. **Require orthogonal sequencing evidence when possible:**
   - For RNA splicing / chimeras: require **both** native ONT direct RNA (no reverse transcriptase → rules out RT template-switching) **and** independent bulk Illumina RNA-seq across `>= 2` distinct read start offsets and `>= 2` biological samples/libraries.
   - Verify canonical splice dinucleotides (`GT-AG` / `GC-AG`) and check whether the joined sequence exists contiguously anywhere in the genome assembly (allowing up to 3 edits) to rule out hidden cis-paralogs or misassemblies.
   - Never claim genomic trans-splicing is 100% proven from RNA alone when matched genomic DNA from the same individual is absent — state that limit explicitly.
3. **For unannotated ORFs / orphan microproteins:**
   - Gate 1 (Annotation): live Ensembl/RefSeq both-strand overlap check (0 coding, 0 pseudogene, 0 readthrough overlap).
   - Gate 2 (Evolutionary constraint): multi-species alignment (e.g. Zoonomia / Cactus 200+ mammals) `dN/dS` and PhyloCSF with stop-codon conservation.
   - Gate 3 (Translation): Ribo-seq periodicity / PeptideAtlas / PRIDE mass-spec evidence. Without Gate 3, label as **conserved ORF candidate**, never a confirmed protein.

## 3. Blue Team vs. Red Team Court (Mandatory Before Public Criticism)

Before calling any paper or catalog claim "wrong", "artifact", or "overstated":
1. **Blue Team (Author's Defense Counsel):** steelman the original claim and try to break your own refutation (check strain differences, annotation versions, tissue specificity, read-depth limits).
2. **Red Team (Traceable Re-Verifier):** save every decisive count, alignment, and accession as a permanent non-prose JSON/TSV receipt under `results/`.
3. **Cross-Model Final Arbiter:** run on a different model family under `clean-room` and enforce `rstack/tools/criticism-trace-gate.py`.

## 4. CRO Economics (Decisive Wet-Lab Scoping)

When public data cannot settle a claim (`UNCHECKABLE_DATA_MISSING` or RNA-only), scope the **cheapest decisive wet-lab test** through a Contract Research Organization (CRO, e.g. Azenta/Genewiz, Novogene, BMKGENE) vs. a full academic lab project:
- Name the single experiment that settles the hypothesis either way (e.g. one matched long-read genome + native direct RNA run on a single specimen, or targeted RT-PCR + Sanger on synthetic controls).
- State explicit stop conditions, positive/negative controls, and a transparent budget range (noting it is an estimate, not a vendor quote).

## 5. Publication & Honesty Bar

- Label status accurately: `candidate` / `unrefereed` / `independently checked (AI referee)` / `expert-reviewed`.
- Run `egress-gate scan` before any push; never commit raw multi-GB FASTQs or internal agent logs (`run.log`).
- For verified discoveries, follow `science-publish` (blind `CLEAN_ROOM` referee `ACCEPT` → clean GitHub repo → Zenodo DOI).
