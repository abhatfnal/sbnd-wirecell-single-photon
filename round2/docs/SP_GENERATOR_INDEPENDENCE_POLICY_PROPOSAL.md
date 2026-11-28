# Proposal: generator-duplicate-aware partitioning for SP training, and deterministic non-overlapping seeds for Aurora production

**For:** Avinay and collaborators planning future SP training or Aurora production.
**Status:** PROPOSAL, 2026-11-28. Not adopted.
**Nothing has been changed:**
- no partition, model, threshold or production;
- no tool implementing these rules has been written.

Adoption waits for:
- EAF's predicted-ID membership results;
- the collaboration's reconstruction decisions;
- Avinay's approval.

**Basis:** `SP_BDT_UPSTREAM_R4_EAF_FOLLOWUP2.md` §3 and `SP_BDT_UPSTREAM_R4_FOLLOWUP.md` §3.3. These findings motivate it:
- **Inside our Aurora BNB** (`'random'` seeds): 134 generator-identical event groups. 60 straddle the SP holdout, 69 straddle some
  SP role and 27 straddle Xuyang's dev/train slice.
- **Our BNB vs the official May 2026 EX productions:** 1,043 of our 226,316 GEN jobs share the generator seed with an official job.
  Whether any such event reaches an official evaluation sample is undetermined until EAF's lookup.
- **Inside the official EX productions:** 6,118 shared generator seeds.
- **Our configL samples:** none of the above (distinct flux configuration, `linearMapping` seeds).
- **NuRandom constraint:** every policy keeps seeds in [1, 900,000,000], the HepJamesRandom limit (`RandomSeedPolicyBase::Max`,
  `RandomPolicy` `MagicMaxSeed`). Clock-seeded jobs fill the same range, so non-overlap with them cannot be arranged by range alone.

## A. Generator-duplicate-aware partitioning (future SP training)

### A.1 Definitions

| term | definition |
|---|---|
| GEN job | one execution of the GEN stage, with its generated event sequence 1 … n |
| GEN configuration fingerprint `F` | sha256 of the resolved GEN FCL (`fhicl-dump`), normalized (drop metadata, `source.first*`, `TFileService` / output names; canonicalize input paths of byte-identical inputs), plus the software image id and the sha256 of the flux-file and CORSIKA-DB listings |
| generator key `G` | (`F`, GENIE `generator` engine seed). Two GEN jobs with equal `G` share the GENIE stream: their events at the same position k ≤ min(n₁, n₂) are **potentially generator-identical** |
| full key `G⁺` | (`F`, master seed) or the tuple of all GEN-stage engine seeds. Equal `G⁺` also fixes CORSIKA and the first G4 |
| truth fingerprint `T` | sha256 of the sorted MC-neutrino list of an event: pdg, CC/NC, GENIE mode, E rounded to 1e-4 GeV, vertex rounded to 0.01 cm. It is the backstop when seeds are unknown and the confirmation of a seed-based match |
| partition unit | the unit a role is assigned to: today (sample, run, subrun) for MC and run parity for beam-off. Each GEN job must lie inside one partition unit; if it does not, its units are merged first |

### A.2 Rule

1. **Build the graph.** Partition units are the nodes, joined by an edge when any of the following holds:
   - (a) they contain GEN jobs with equal `G` (conservatively, whole units are joined, not only the shared positions k);
   - (b) any of their events share `T`;
   - (c) they share a parent file through filter or merge ancestry.
2. **Generator components** are the connected components of that graph.
3. **Same role everywhere.** Every generator component sits entirely in one role (fit / early-stop / nested validation / holdout)
   for **every** SP model. It must also respect the upstream roles that matter for independence: Xuyang's split, and Snehadri's
   DL-vertex folds where known.
4. **Deterministic assignment.** role = f(sha256(salt ‖ canonical component key)), where the canonical key is the smallest unit key
   in the component. The salt and the fraction map are recorded in the manifest. Components of a single unit, the vast majority,
   behave exactly like today's unit-level split.
5. **Transition.** For comparisons with existing development results, report straddle counts under the old scheme. Never silently
   reassign existing rows.

### A.3 Training vs official evaluation

A component is **evaluation-linked** if EAF's lookup finds any of its events, or any `G`/`T` match, in an official evaluation
sample. Three options:

| option | effect | when |
|---|---|---|
| E1: exclude the official events from evaluation | no retraining; evaluation loses a handful of events | **default** for models already trained (development or frozen) |
| E2: exclude the component's units from fit / early-stop | requires retraining | future trainings, from the start |
| E3: both | strictest | final Round-2 models, if the collaboration requires it |

The choice belongs to Avinay and the collaboration. EAF reports counts by sample and by role either way.

### A.4 Unknown seeds

- **Which jobs:** official CV (GEN seeds not retained), killed jobs without a readable seed, and external samples.
- **Treatment:** use `T` instead of `G`. For official samples this means an EAF-side truth comparison, which needs authorization
  to read official truth.
- **Until then:** treat the link as **undetermined** and report it as such, never as independent.

### A.5 Gates before a future training

| gate | requirement |
|---|---|
| P-G1 | every training row maps to a partition unit with a recorded `F` and `G`, or `T` where seeds are unknown |
| P-G2 | zero generator components straddle roles, for every SP model; upstream-role straddles reported |
| P-G3 | cross-match against all known official seed tables done (aggregate counts public, rows restricted) |
| P-G4 | the component size distribution and the evaluation-linked components are reported (counts) |
| P-G5 | the partition manifest records salt, fractions, the component table sha256 and the inputs' fingerprints |

### A.6 Current state (diagnostic only; nothing changed)

Under the existing unit-level split:
- the 134 BNB duplicate groups give 134 two-unit components, of which 60 straddle the SP holdout;
- the 1,043 BNB↔official seed matches are evaluation-link **candidates** pending EAF.

The configL samples have no shared-seed components.

## B. Deterministic, non-overlapping seed allocation (future Aurora production)

### B.1 Rules

1. **No clock seeding.** Never run a production with the `'random'` policy or an unset `masterSeed`.
2. **linearMapping only.** Use NuRandomService `linearMapping`, with `maxUniqueEngines` = 10 per stage; the GEN stage has 6
   engines. Seed = 10·`nJob` + 1 + engine index, with `nJob` = B(production, stage) + job index. This is how the configL
   productions already work.
3. **Seed registry.** A versioned ledger in this repository (proposed: `config/seed_registry.yaml`) gives every (production, stage)
   a **disjoint** `nJob` block [B, B + N) inside [0, 89,999,999].
   - Blocks are never reused.
   - The registry records the highest job index actually used, every skipped `nJob`, the run-number range and `firstEvent`
     convention, and `F`.
4. **Retries reuse the job index.** A retry keeps the same `nJob`, hence the same seeds, so its output replaces the failed one. An
   `nJob` is never launched into two different output units.
5. **Exclusion check before launch.** Compute the planned GENIE `generator` seed of every job; this check is mandatory, because the
   generator seed is what fixes generator identity. Checking the CORSIKA and G4 seeds as well is recommended. The set must not
   intersect:
   - (a) the known seeds of every same-configuration production: the 2.66 M official EX GEN jobs (restricted table), and any further
     official logs found;
   - (b) every earlier production of ours (the clock-seeded BNB logs; configL computed seeds);
   - (c) the other registry blocks.

   Any colliding `nJob` is skipped and recorded. With about 2.9 M known seeds, about 0.32 % of jobs are skipped on the generator
   seed alone, and roughly 1–2 % if every GEN-stage seed is checked.
6. **Residual risk from unknown seeds.** Same-configuration productions with unknown seeds (official CV) cannot be excluded.
   - The expected number of job coincidences is N_new × N_unknown / 9×10⁸, e.g. about 4 for 100k new jobs against about 40k CV
     jobs.
   - Handle it with partition rule A.4: truth fingerprints on EAF.
   - Alternatively, prefer configurations distinct from the official ones where the physics allows, as configL does.
7. **Other stages.** G4, detsim and reco1 seeds do not affect generator identity but get their own blocks, so detector-response
   streams do not overlap either.
8. **Verification after production.**
   - Scan every job log (`tools/scan_gen_seed_logs.py`). Logged seeds must equal the formula, with zero duplicates inside the
     production and zero hits against the exclusion set.
   - Publish counts only.

**Why not `perEvent`?** It hashes (run, subrun, event, module) into the same [1, 9×10⁸] range. That is deterministic, but it
collides with clock-seeded jobs, and among our own events, at the uniform rate. `linearMapping` with registered blocks gives zero
internal collisions by construction.

### B.2 Existing allocations (to seed the registry)

| production | policy | GEN `nJob` block used | later stages (`nJob` = group) |
|---|---|---|---|
| configL νe CC 300k (2026-10-27) | linearMapping | offset 0: jobs 9 … 3,489,620 | G4 4,000,000 +, detsim 5,000,000 +, reco1 6,000,000 + (62,050 groups) |
| configL NC Δ (2026-10-29) | linearMapping | offset 75,000,000: jobs 75,000,415 … 78,003,752 | G4 87,000,000 +, detsim 88,000,000 +, reco1 89,000,000 + (29,779 groups) |
| Aurora BNB shards and capacity batches (2026-10) | `'random'` (clock) | none: 226,316 logged seed sets go into the exclusion set | — |

**Free space for future blocks:** for example [10,000,000, 74,999,999] and [78,100,000, 86,999,999]. Proposed allocation: blocks
of 1,000,000 job slots, assigned sequentially from 10,000,000.

### B.3 Registry template (proposed, not created)

```yaml
schema: seed_registry/1
engine_slots_per_job: 10        # NuRandomService linearMapping maxUniqueEngines
nJob_space: [0, 89999999]       # seeds <= 900,000,000 (HepJamesRandom limit)
exclusion_sets:                 # restricted tables; sha256 recorded, content not public
  - {name: official_EX_GEN_2026_05, sha256: <...>, seeds: 2660443}
  - {name: aurora_bnb_random_2026_10, sha256: <...>, seeds: 226316}
productions:
  - id: <production id>
    gen_config_fingerprint: <F>
    runs: [<first>, <last>]
    stages:
      GEN:    {block: [<B>, <B+N>), used_max: <j>, skipped_nJob: [...]}
      G4:     {block: [...], used_max: ...}
      DETSIM: {block: [...], used_max: ...}
      RECO1:  {block: [...], used_max: ...}
    approved_by: <name, date>
```

### B.4 What adoption would need

- Avinay's approval.
- The registry file.
- A pre-launch checker covering rules 3 and 5.
- A workflow setting check: the production settings already support `seed_policy`, `seed_job_offsets` and `seed_max_engines`.
- The post-production scan of rule 8.

None of these is started.
