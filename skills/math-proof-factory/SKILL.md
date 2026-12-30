---
name: math-proof-factory
description: Modular open-math and Lean 4 formal-verification factory on the Universal Factory Chassis (tools/factory_core.py). Targets Terence Tao's optimizationproblems Table of Constants, Erdos problems, and Lean 4 proofs with dual zero-shared-code verifiers, python3 -O assert-free checks, check_pages.py 0 warnings, and zero sorry/axiom leaks.
---

# `math-proof-factory`: Certified Constants, Erdos & Lean 4 Proof Factory

Built on the 6-stage Universal Factory Chassis (`tools/factory_core.py`). Produces machine-verified mathematical records and formal Lean 4 proofs with zero trust leaks and independent double verification.

---

## 1. Intake
- **Tao Table of Constants:** `teorth/optimizationproblems` open constant bounds and optimization records.
- **Erdos Problems:** open combinatorial, Ramsey, Johnson, and number-theoretic problems (`rpinho/math`).
- **Lean 4 Formalization & Claim Audits:** formal verification submissions and replay audits (`rpinho/lean`, `lean-claim-audit`).

## 2. Domain Line (Zero-Trust Verification)
Every candidate record or proof MUST pass all applicable deterministic gates:
1. **Dual Zero-Shared-Code Verifiers:** Write two completely independent verifier scripts (zero shared helper imports or code) that both certify the bound or witness from raw inputs.
2. **Optimized Python Check (`python3 -O` & `ast.Assert == 0`):** Verify that neither verifier relies on Python `assert` statements (which are stripped under `-O`). Use explicit `if not cond: raise ValueError(...)` checks.
3. **Strict Improvement over Prior Art:** Confirm the new bound strictly improves the current upstream record (or resolves an open problem with verified prior-art check).
4. **Upstream Schema Lint (`check_pages.py`):** Must exit `0` with `0` warnings before opening any `teorth/optimizationproblems` PR.
5. **Lean 4 Kernel Purity:** `lake build` succeeds with `0` `sorry`, `0` `admit`, `0` custom `axiom` declarations, and `#print axioms <thm>` showing only standard Lean axioms (`propext`, `Classical.choice`, `Quot.sound`).

## 3. Ground-Truth Calibration (`gold_set.json` + `scripts/eval_factory.py`)
Calibrated against our real verified track record (`28+` merged Tao `optimizationproblems` PRs, `55` total submitted PRs, `21` verified Lean 4 submissions, Erdős Wave 12 certified bounds, `crypto-notes` Lean 4 replay) versus real invalid/rejected failure modes (single-verifier `assert` script broken under `python3 -O`, Lean 4 file with `sorry`/custom axiom, non-improving tie, `check_pages.py` warning failure, circular shared-code verifier, unverified LLM-claimed proof).

```bash
python3 skills/math-proof-factory/scripts/eval_factory.py
```

## 4. Universal QA Gate
- Cross-lab blind referee (`>= 2` independent labs `ACCEPT`) checking mathematical soundness and edge cases.
- `egress-gate scan <submission_dir>` -> `PASS`.

## 5. Compliance & Right-of-Reply
- Pause low-impact small Erdos witnesses unless a major open problem falls (per `state/community_registries.md`).
- Never overclaim partial formalizations; run `lean-claim-audit` on README statements vs. actual kernel-checked theorem statements.

## 6. Shipping Dock / Release Queue
- Route records into `rpinho/math` or `rpinho/lean`, mint Zenodo DOI (`CC-BY-4.0`), open upstream PR to `teorth/optimizationproblems` ONLY after all dual-verifier + `check_pages.py` + `egress-gate` checks pass, and register via `python3 tools/backlog_ranker.py --register <study.json> --check-preempt`.
