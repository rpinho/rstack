---
name: math-proof-factory
description: Modular open-math and Lean 4 formal-verification factory on the Universal Factory Chassis (`tools/factory_core.py`). Make sure to use this skill whenever the user wants to improve a Terence Tao `optimizationproblems` constant, certify an Erdős/Ramsey/Johnson bound, verify or audit a Lean 4 proof for `sorry`/custom axioms, or run dual zero-shared-code verifiers, `python3 -O` assert-free checks, and `check_pages.py` before opening an upstream PR. Don't use for empirical astronomy/Earth archive sweeps (`astronomy-earth-factory`) or clinical trial statistics (`literature-audit-factory`).
---

# `math-proof-factory`: Certified Constants, Erdős & Lean 4 Proof Factory

Built on the 6-stage Universal Factory Chassis (`tools/factory_core.py`). Produces machine-verified mathematical records and formal Lean 4 proofs with independent double verification and zero trust leaks.

---

## 1. Intake
- **Tao Table of Constants:** `teorth/optimizationproblems` open constant bounds and optimization records.
- **Erdős Problems:** open combinatorial, Ramsey, Johnson, and number-theoretic problems (`rpinho/math`).
- **Lean 4 Formalization & Claim Audits:** formal verification submissions and replay audits (`rpinho/lean`, `lean-claim-audit`).

## 2. Domain Line (Zero-Trust Verification)
Mathematical records lose credibility permanently if a verifier bug or unproved axiom slips through. Every candidate record or proof passes all applicable deterministic checks:
1. **Dual Zero-Shared-Code Verifiers:** Write two completely independent verifier scripts with zero shared local helper imports so a bug in a shared utility cannot silently validate both runs.
2. **Optimized Python Check (`python3 -O` & `ast.Assert == 0`):** Python strips bare `assert` statements under `-O`, turning an assert-based verifier into a silent no-op. Use explicit `if not cond: raise ValueError(...)` checks and verify `ast.Assert == 0` via AST inspection.
3. **Strict Improvement over Prior Art:** Confirm the new bound strictly beats the current upstream record (or resolves an open problem after checking prior art).
4. **Upstream Schema Lint (`check_pages.py`):** Confirm exit `0` with `0` warnings before opening any `teorth/optimizationproblems` PR.
5. **Lean 4 Kernel Purity:** Confirm `lake build` succeeds with `0` `sorry`, `0` `admit`, `0` custom `axiom` declarations, `0` `native_decide`/`unsafe` shortcuts, and `#print axioms <thm>` showing only standard Lean axioms (`propext`, `Classical.choice`, `Quot.sound`).

## 3. Ground-Truth Calibration (`gold_set.json` + `scripts/eval_factory.py`)
Calibrated against our real verified track record (`28+` merged Tao `optimizationproblems` PRs, `55` submitted PRs, `21` verified Lean 4 submissions, Erdős Wave 12 certified bounds, `crypto-notes` Lean 4 replay) versus real invalid/rejected failure modes. `eval_factory.py` runs real Python `ast.parse()` inspection (catching `ast.Assert` nodes and shared local module imports between Verifier A and Verifier B), real numeric bound comparisons, real comment-stripped Lean 4 source scanning (ignoring `-- sorry` in comments while catching real `sorry`/`admit`/`axiom`), `check_pages.py` output linting, and multi-lab referee verification.

```bash
python3 skills/math-proof-factory/scripts/eval_factory.py
```

## 4. Universal QA Gate
- Cross-lab blind referee (`>= 2` independent labs `ACCEPT`) checking mathematical soundness and edge cases.
- `egress-gate scan <submission_dir>` -> `PASS`.

## 5. Compliance & Right-of-Reply
- Pause low-impact small Erdős witnesses unless a major open problem falls (per `state/community_registries.md`).
- Keep README claims aligned with actual kernel-checked theorems by running `lean-claim-audit` on formalizations.

## 6. Shipping Dock / Release Queue
- Route records into `rpinho/math` or `rpinho/lean`, mint a Zenodo DOI (`CC-BY-4.0`), open an upstream PR to `teorth/optimizationproblems` once all dual-verifier + `check_pages.py` + `egress-gate` checks pass, and register via `python3 tools/backlog_ranker.py --register <study.json> --check-preempt`.
