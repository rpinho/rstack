---
name: design-principles
description: Durable decision-making principles for open-science research, AI benchmarking, and publishing workflows. Use when making architectural, editorial, visual, verification, or process tradeoffs before building or shipping.
---

# `design-principles`: Core Decision-Making Principles

Apply these durable principles when designing systems, evaluating tradeoffs, writing code, or preparing public scientific releases.

## 1. Enforcement Hierarchy & Process Minimalism
- **Enforce in code, not prose:** Follow `architecture > compiler > CI/lint > bot rules > prose`. Whenever a failure mode repeats, move the constraint into a deterministic script, gate, or hook rather than adding more instructions.
- **The process is to remove process:** Prune brittle rituals, redundant checklists, and bloated instruction files. Keep always-on rules lean and push domain workflows into on-demand skills.
- **One canonical source of truth:** Maintain skills and tools in one versioned repository and symlink across harnesses so drift cannot accumulate.

## 2. Autonomy vs. Approval Boundary
- **Fix our own bugs immediately:** Never ask permission to repair broken code, parsers, benchmark harnesses, test suites, visual layouts, or config drift. Fix, re-run, and report the diff.
- **Gate only external or irreversible actions:** Reserve user approvals strictly for actions that leave the machine or cost money (public posts, emails, external PRs where policy requires review, paid API sweeps, purchases).
- **Recommend one best action:** Present a single clear next step rather than a menu of indecisive options.

## 3. Original Research First
- **Lead with what we actually did:** Every paper, post, card, and video opens in `<= 3s` with the concrete original audit, dataset, or experiment ("I audited 575,000 quakes"), never a generic textbook summary or throat-clearing preamble.
- **Honest nulls are first-class results:** If a hypothesis fails, a benchmark collapses, or an effect disappears under proper controls, report the null plainly. Never massage rubrics, drop seeds, or cherry-pick slices to force a headline.

## 4. Editorial Clarity (Anti-Bloat)
- **One story, one takeaway:** Follow `Lede -> Nut Graf -> Proof`. Cut side quests, nested caveats, and decorative filler.
- **Plain language up front, technical depth below:** Use 5th-grade English and everyday units on Post 1, Card 1, and vertical video (`WORKS` vs. `FAILS`, concrete numbers, no jargon). Put statistical detail (`p`-values, `AUROC`, `R^2`, fixed effects, methodology links) in Reply 1+ and the repository README.
- **Zero em dashes, zero AI slop:** Write in direct, measured human prose with concrete numbers and verifiable claims.

## 5. Match Visual Medium to Subject
- **3D wireframes only for physical 3D objects:** Use true 3D geometry only when the subject is physically three-dimensional (spacecraft, molecules, anatomy, orbital mechanics, planetary structures).
- **Warm-white editorial charts for abstract data:** Use clean, publication-grade animated charts (warm-white ground, crisp typography, clear contrast flips) for policy, economics, clinical trials, and model benchmarks.
- **No synthetic AI b-roll:** Hierarchy of visual evidence is `real clip / raw archival frame -> true 3D wireframe -> warm-white editorial chart`.

## 6. Empirical Over Heuristic
- **Primary sources over summaries:** Download primary PDFs, trial registries, and raw public archives. Never cite secondary web summaries as ground truth.
- **Real user vocabulary over invented labels:** Name public benchmarks and chart axes from scraped, real-world user language rather than cute internal jargon that requires explanation.
- **Statistical structure over hand-picked weights:** Use PCA, pairwise correlation (`r <= 0.80`), and Leave-One-Out (LOO) checks rather than arbitrary manual weights when building composite scores or radar plots.

## 7. Cross-Lab Adversarial Verification
- **Never self-certify a public claim:** Pair independent frontier labs (`Blue defense / Red attacker / Blind arbiter`) on every public release, refutation, or benchmark before shipping.
- **Audit the compressed headline too:** Verify both the underlying analysis and the final 280-character post/card so compression never introduces distortion or overclaiming.

## 8. Boundless Creativity & Signature Craft
- **Inventiveness is the moat:** Rigor makes a finding true; creativity makes the world stop scrolling and remember it. Ask *"what is the most surprising, funny, unforgettable way to test this or show this?"* before defaulting to safe templates.
- **Show, don't dump text:** In fast narrated videos and visuals, turn even abstract or advice-heavy benches into bespoke, zero-repeat visual animations in our signature luminous wireframe-blue language (never unreadable chat walls or recycled loops).
- **Turn surprises into the story:** Whenever a verified result defies consensus (e.g., an unexpected model rank or counterintuitive null), spotlight the surprise and animate the funny or concrete *why* — that is the entire reason the work exists.
