# PROPOSAL (not executed): restricted MC truth-fingerprint audit of generator independence

Status: **proposal only. Nothing in this document has been run, and no official truth content has been read.** Execution needs (i) Avinay's separate authorisation, (ii) the production owner's reply on retained generation logs, (iii) the collaboration's data-access policy for MC truth. Prepared 2026-11-29 after the predicted-ID bookkeeping lookup (`UPSTREAM_EAF_GENERATOR_INDEPENDENCE_LOOKUP.md`, `UPSTREAM_EAF_LEGACY_SCORER_AUDIT_AND_INDEPENDENCE_REVISION.md`).

## 1. What question it answers
Which official MC events are generator-identical (same GENIE interaction) to events of the Aurora BNB training sample, and which official events duplicate each other? The bookkeeping lookup predicts candidates from shared generator seeds and a predicted event ID; it cannot confirm identity and its event-level ID mapping is unvalidated. The audit confirms or refutes those predictions using **generator-level truth only**, and must return nothing but restricted membership flags and aggregate counts.

## 2. Scope (the four questions)
- **A. The 3 predicted νe CC matches** (official `EX_nuecc` event vs our Aurora BNB event): confirm or refute generator identity.
- **B. The predicted internal duplicates in both exclusive samples:** the 20 NC-Delta and 117 νe CC predicted pairs of events (two official events that should be the same interaction).
- **C. Validation of the event-ID mapping on a small predefined set:** positives = the B pairs and A events (predicted identical); negatives = a fixed-seed sample of N_neg events from the same official filter files, not predicted to coincide with anything (expected non-identical). Predefine N_neg (proposal: 200 per stream), the seed, and the acceptance rule (all positives identical and all negatives distinct, otherwise the ID prediction is declared invalid and A/B/C become inconclusive).
- **D. Official BNB CV vs Aurora BNB training truth**, only if the CV generation-stage seed logs cannot be recovered: a hash-only set intersection of the generator fingerprints of all official CV events against those of the Aurora BNB training events.

## 3. Fingerprint definition (generator truth only)
For one event, over all MC truth neutrino interactions of the event in stored order: neutrino PDG, CC/NC flag, interaction mode, true energy (float32 bit pattern), interaction vertex (three float32 bit patterns), number of primary final-state particles and their sorted PDG list. The fingerprint is a salted SHA-256 of this tuple. Excluded: any detector-level, reconstructed, scoring or selection quantity, and any distribution. Two events are "generator-identical" if the full-event fingerprints are equal; a weaker per-interaction fingerprint is also written (for events whose interaction lists differ in rock/dirt content).

## 4. Procedure and data flow (hash-only exchange)
1. A person entitled to read official MC truth (not an analysis run on public tooling) runs the fixed script on the official sample side, producing only a table of `(event key -> salted fingerprint)` held in approved restricted storage; the Aurora side produces the same for the predefined Aurora events (or all Aurora BNB events for D). The salt is generated once and shared out-of-band for the intersection step.
2. The intersection step reads only the two fingerprint tables and writes: for A/B/C, one boolean per predefined pair; for D, per official CV event a restricted membership flag (match / no match) and aggregate counts (matches, duplicate groups, by role of the Aurora event: SP fit / validation / holdout, upstream fit / early stop, DL-vertex units).
3. Outputs permitted off the restricted store: aggregate counts and the pair booleans for A/B/C. Per-event flags for D stay in restricted storage.
4. **Not permitted in any output:** classifier scores, reconstructed quantities or distributions, selection results, blinded data, truth distributions.

## 5. Definition of done and reporting
- A/B/C: a table `pair class x {identical, not identical}`, the C acceptance verdict, and the final counts that replace the "predicted" qualifiers (νe CC matches confirmed 0-3; duplicate pairs confirmed per stream).
- D: number of official CV events generator-identical to an Aurora BNB training event, split by Aurora role; if zero, the CV verdict can be upgraded from UNDETERMINED only with the stated residuals (fingerprint is exact only for events fully contained in the compared fields).
- Statistical and exposure handling after confirmation follows the group-aware resampling proposal; no event removal and no exposure change is implied by this audit.

## 6. Stop conditions
Stop and ask if: the entitled reader declines or the policy forbids reading MC truth; the production owner supplies the retained CV seed logs (then D is replaced by a seed ledger lookup); C fails its acceptance rule; any step would require a reconstructed quantity or a score.
