# EAF follow-up 2: shipped νe final XML, threshold fixture extension, official Gen2 generation provenance

**For:** Avinay and the EAF Claude session.
**Status:** DEVELOPMENT / PROVENANCE ONLY, 2026-11-28.
**Not done:**
- no official physics evaluation, no blinded data;
- no model or threshold freeze, no threshold optimization, no new production;
- no artROOT or event content of any official sample was opened;
- the shipped XML is not in Git.

**Disclosure.** This public report gives aggregate counts only. Training event identities, predicted official event identities,
collaborator production paths and the full SAM definition names are in the **restricted** package
`upstream_r4_gen_seed_crossmatch_v2` (`RESTRICTED_ANNEX.md`; FNAL/ALCF only). Production areas appear here only as labels.

Context: EAF adopted `wc_upstream_chain` 1.0.0 and passed the cross-site fixture (70,840 released upstream values and 16,992 SP
predictions bit-exact, both vertex modes). Its follow-up asked for three things, answered in §1–§3. Transfer commands are in §4.

## 0. Summary

1. **Shipped νe final model.**
   - **File:** `XGB_nue_seed2_0923.xml`, 199,034,452 bytes, sha256
     `6199d20294f4c20d78e995848a71561d656a45f6ee0c3c701317bda419f6edd2`.
   - It is an **untracked, site-added** file in the WCLocal2026Nov16 wire-cell-data 99c6497f worktree. That is why it is missing
     from EAF's Git clone.
   - **Checks.** It matches the shipped inventory and the production provenance. It reproduces the stored `nue_score` on all
     593,723 candidates in each tree. The staged copy passes `check-fixture` on all 8 cases.
   - **Staged** read-only under `transfer/shipped_nue_final_wcl1116/`, in its WIRECELL_PATH-relative layout.
2. **Threshold extension `upstream_r4_dev_fixture_v1_thresholds_v1`.**
   - 18 already documented development cut vectors (9 per mode) and the expected per-model and joint decisions on the 2,124 fixture
     SP rows.
   - Every threshold is read from committed records; nothing was optimized.
   - The standalone checker gives `ok` on 95,580 decisions, and a negative control fails as it should.
   - There are 20 exact score/threshold ties (all SP ncpi0), so `>` vs `>=` matters.
3. **Official Gen2 generation provenance (§3).** The official MC was generated on Aurora (Thomas Wester's production areas,
   read-only).
   - For the May 2026 exclusive productions behind the official NC Δ and νe CC samples, the GEN configuration, the
     filter-to-GEN job mapping and the per-job GEN seed logs are recoverable.
   - For CV, the configuration is recoverable but the GEN-stage seeds were not retained.
   - **Seeds:** NuRandomService `'random'` with no master seed, so they are set by each job's launch time.
   - **Our configL NC Δ / νe CC training samples** use a distinct generation configuration (gsimple configL flux) and a
     deterministic seed policy. The evidence and its scope are in §3.5.
   - **Our Aurora BNB training sample uses the same resolved GEN configuration as the official samples.**
     - Of our 226,316 BNB GEN jobs, 1,043 share the GENIE `generator` seed with one of 2.66 M official GEN jobs (626 share the master
       seed).
     - 0.46 % of our BNB events belong to those matched-seed jobs. **This is not a measured overlap with the official evaluation
       samples.**
   - **Provisional candidate-level truth:** 2 NC Δ and 8 νe CC candidates could reach an official evaluation sample, one NC Δ of them
     an SP fit row. These are **not rigorous upper bounds** until EAF completes the predicted-ID membership lookup.
   - **Open:**
     - the duplicate-event counts inside the official samples are expectations, not measurements;
     - **official CV generator independence is undetermined.**

## 1. The shipped νe final model `XGB_nue_seed2_0923.xml`

### 1.1 Identification (production provenance)

| evidence | value |
|---|---|
| toolkit config (WCT 0.38.0 `cfg/pgrapher/experiment/sbnd/clus.jsonnet:2979-2983`) | `nue_xgboost_xml = bdt_weights_dir + '/XGB_nue_seed2_0923.xml'`, `bdt_weights_dir = 'uboone/weights'`, resolved along WIRECELL_PATH |
| Aurora run setup (Haiwang's production workflow, branch `wclocal-nov16` `d05cf47f`) | puts the wire-cell-data 99c6497f worktree in place of the default wire-cell-data in WIRECELL_PATH |
| file in that worktree | `uboone/weights/XGB_nue_seed2_0923.xml`, **untracked** (`git status`: `??`), mtime 2026-09-17 (absolute path in the restricted annex B) |
| no shadowing | none of the five earlier WIRECELL_PATH entries holds `uboone/weights/XGB_nue_seed2_0923.xml` (entries listed in the restricted annex B) |
| failure guard | `step2.sh` fails a unit with rc 91 when a weight file is not found (the νe scorer otherwise only warns) |
| FermiGrid side | the workflow's FermiGrid tarball script copies `wire-cell-data/uboone/weights/XGB_nue_seed2_0923.xml` into the job tarball |
| CAF record | every CAF stores `wc.Trun.nue_xgboost_xml = "uboone/weights/XGB_nue_seed2_0923.xml"` (relative name, no hash) and `wc.Trun.wct_version = "0.38.0"` |

### 1.2 Verification

| check | result |
|---|---|
| sha256 vs shipped inventory (`upstream_chain_bundle/wc_upstream_chain/data/shipped_inventory.json` `nue_final`) | `6199d202…edd2`, 199,034,452 bytes: **match** |
| sha256 vs production provenance (`manifests/wcl1116_aurora_v0/production_provenance.json`: `bdt_weights.sha256`, `wire_cell_data.untracked`) | **match** |
| earlier aurora-r2 wire-cell-data copy | same sha256 |
| FNAL parity | md5 `2bdb5cec111bf6cb6dd828cd59fe7ea0` = the md5 Haiwang's workflow documentation records as FNAL-identical |
| format | TMVA `MethodSetup` BDT, `BoostType=Grad`, `NTrees=600`, `NVar=258` |
| stored-score closure (`validation/upstream_r4/offline_rescoring_summary.json`) | reproduces the stored `nue_score` bit for bit on **593,723 / 593,723** candidates in each tree: NC Δ, BNB, νe CC and the FermiGrid beam-off training half, so the FermiGrid copy is identical too |
| staged copy (`check-fixture --part all`, shipped dir = the worktree's tracked files + the staged copy) | `ok: true`, 8 cases, 3,542 candidates (release values and shipped/stored closure) |

### 1.3 Staged copy and WIRECELL_PATH arrangement

The copy is read-only (0444, directories 0555):
`/lus/flare/projects/neutrinoGPU/abhat/sbnd/sp-bdt-round2-work-20261117/upstream_r4_20261128/transfer/shipped_nue_final_wcl1116/`

```
shipped_nue_final_wcl1116/
  uboone/weights/XGB_nue_seed2_0923.xml   sha256 6199d20294f4c20d78e995848a71561d656a45f6ee0c3c701317bda419f6edd2
  PROVENANCE.json                         sha256 96d5d66bfc1ffc958ca753edc418b62d7413fa269a6c67298ea9f9a1c8a6eca6
  SHA256SUMS
```

**Lookup rule.** WCT and `wc_upstream_chain.resolve` both take the first WIRECELL_PATH directory that holds
`uboone/weights/<name>`.

**What the shipped XML is used for.**
- The **released chain** order is `[nue_round4_ruleA_v2/wirecell/main, numu_round3af/wirecell, <wire-cell-data>]`. The release
  folder carries its own `XGB_nue_seed2_0923.xml` (sha256 `9912f6f2…`), so **the released chain never reaches the shipped
  file**.
- The shipped file is needed only for the domain-A (shipped-weights) closure, `UpstreamChain([<wire-cell-data>])`, and the
  `check-fixture` shipped part.

**On EAF (recommended).** Keep the one immutable copy in persistent storage and link it into the wire-cell-data 99c6497f clone,
exactly where the production worktree had it. `--shipped` then takes that clone:

```bash
WCD=<EAF wire-cell-data clone at 99c6497fad6ba55ecbf53f4c205c5720dba10140>
ln -s /exp/sbnd/data/users/abhat/single_photon_ncdelta/aurora_fixtures/shipped_nue_final_wcl1116/uboone/weights/XGB_nue_seed2_0923.xml \
      $WCD/uboone/weights/XGB_nue_seed2_0923.xml
sha256sum -L $WCD/uboone/weights/XGB_nue_seed2_0923.xml     # 6199d20294f4c20d78e995848a71561d656a45f6ee0c3c701317bda419f6edd2
python -m wc_upstream_chain check-fixture <upstream_r4_dev_fixture_v1> --releases <clone>/releases --shipped $WCD --part all
```

- **Never `git add` the link or the file.** It shows as untracked in the clone, as it did in the production worktree.
- **Alternative:** keep a separate overlay directory placed after the release folders and before the clone. The CLI `--shipped`
  takes one directory, so that route needs the Python API: `UpstreamChain([overlay, WCD])`.

## 2. Threshold extension `upstream_r4_dev_fixture_v1_thresholds_v1`

**What it is.** A compact add-on to fixture v1, which stays unchanged, as does the bundle (1.0.0).
- **Purpose:** historical development thresholds for technical equivalence only. No threshold was optimized or re-derived.
- **Directory:** `$SP_WORK/upstream_r4_20261128/fixtures/upstream_r4_dev_fixture_v1_thresholds_v1/`; see `README_THRESHOLD_EXTENSION.md`.
- **Builder:** `tools/build_fixture_threshold_extension.py`.
- **Checker:** `tools/check_sp_decisions_fixture.py`. It is standalone (numpy and pandas) and is shipped inside the extension.
- **Summary:** `validation/upstream_r4/fixture_v1_threshold_extension_summary.json`.

| vector (per mode) | scores (fixture column) | threshold source (committed) | documented nval, split-move |
|---|---|---|---|
| `A_LEGACY_HISTORICAL` | `*_legacy_xml_on_A` | `sp_retrain/legacy_control.py` `LEGACY_CUT`: 0.4 / 0.2 / −0.05 / −1.0 | 405/1494 = 27.1 %, BNB 48/6424 |
| `A_DEV_FIXED` (= `A_DEV_RETRAINED_MATCHED`) | `*_devA_on_A` | `upstream_domain_study_<mode>.json` `point_A_threshold` | 657/1494 = 44.0 %, BNB 50/6424 |
| `D_DEV_RETRAINED_MATCHED` | `*_devD_on_D` | same JSON, `retrained_at_eps` (numu/other B, ncpi0 C, nue A) | 629/1494 = 42.1 %, BNB 45/6424 |
| `A_FRONT_{0.780,0.778,0.700}pct` | `*_devA_on_A` | `upstream_joint_comparison_<mode>.json` `points[…].thresholds` | 48.2 / 48.0 / 45.4 % |
| `D_FRONT_{0.780,0.778,0.700}pct` | `*_devD_on_D` | same | 48.7 / 48.7 / 47.4 % |

**Conventions.**
- `pass = float64(score) > float64(threshold)`, strictly greater; the joint decision is the AND over numu, other, ncpi0, nue.
- Thresholds are given exactly (decimal and `float.hex`). Never round them to float32.
- Non-finite inputs give −999 (XML) or −inf (boosters), which fails that model's cut.
- SP nue in domain D is the domain-A model: `nue_devD_on_D == nue_devA_on_A` on every row.
- The `RETRAINED_*_A` boosters behind the domain-A fronts are byte-identical to the fixture's domain-A models.

**Verification.**

| check | result |
|---|---|
| fixture rows that are nested-validation / holdout rows of the joint study | 1,160 (both modes). Development scores equal the study's per-row scores bit for bit, and every decision is identical. The remaining 964 are `fit` rows, which the study did not score |
| standalone checker on fixture v1 predictions | `ok`, 95,580 decisions (2,124 rows × 9 vectors × 5) |
| negative control (one ncpi0 threshold − 1e-9, i.e. `>=` at a tie) | fails on exactly the tie rows |
| ties (`score == threshold`) | 20 decisions, all SP ncpi0. They fail under `>` |
| float32-rounded thresholds | would flip 0 decisions on these rows (not guaranteed elsewhere) |
| rows with a non-finite input | 3 (split-move: NC Δ, BNB, beam-off) |

**Parts:**
- `…_thresholds_v1_mc.tar`: README, cut vectors, checker, SHA256SUMS, and the NC Δ / BNB / νe CC decisions.
- `…_thresholds_v1_beamoff_restricted.tar`: the beam-off training-half decisions. Restricted like fixture v1's beam-off part:
  FNAL/ALCF only, never public, never evaluation.

## 3. Official Gen2 generation provenance (read-only; NC Δ May 2026 first)

**Sources (read-only; no official artROOT file or event opened):**
- Haiwang's production catalogue;
- the official production areas on Aurora (Thomas Wester's): wrapper FCLs, filter FCLs, job scripts, GEN-stage `messages.log`
  seed summaries, SAM-metadata JSON;
- nurandom v1_11_05 source (`RandomPolicy.h`);
- `fhicl-dump` of the resolved GEN configurations (native preflight tree v10_14_02_05).

The paths and full SAM definition names are in the restricted annex A. Labels used here:
- **EX_A, EX_B**: the two May 2026 exclusive productions;
- **PILOT**: the 2026-05-05 pilot;
- **CV production**: the February 2026 CV production.

### 3.1 Which productions the official evaluation samples come from

| official sample (fg1 input) | production | GEN | stages |
|---|---|---|---|
| **NC Δ** (SAM `…EX_ncdeltarad_v10_14_02_05_reco1`; fg1 `ncdr`, 15,776 pairs + 729 reco1 without CAF) | EX_A (GEN 2026-05-10/11) and EX_B (GEN 2026-05-12/14); reco1 v10_14_02_05 | generic BNB + CORSIKA, 125 events per GEN job, 100 GEN jobs per filter subrun; 12,243 + 12,267 filter subruns | GEN → `run_sbnd_gen2_rare_signal_filter.fcl` (streams ccpi0, ncpi0, eta, nuecc, kaon, ccdeltarad, ncdeltarad) → g4 → detsim → reco1 → CAF |
| **νe CC** (SAM `…EX_nuecc_v10_14_02_05_reco1`; fg1 `nuecc`) | the `nuecc` stream of EX_A / EX_B | same GEN jobs | same |
| (not an evaluation sample) | PILOT (2026-05-05; reco1 v10_14_02_04) | 100 events per GEN job; 2,100 filter subruns | same, 4 streams |
| **CV** (SAM `…CV_v10_14_02_03_reco1`; fg1 `cv`) | CV production (2026-02, v10_14_02_03) | 50 events per GEN job | gen+g4 in one job → detsim → reco1 |

EX_A and EX_B hold 20,902 NC Δ reco1 files at v10_14_02_05, against 16,505 declared in SAM. Which files were declared is a SAM
question; the commands are in the restricted annex A.

### 3.2 GEN configuration

| item | official EX (EX_A/EX_B) | official CV | our Aurora BNB (training) | our configL NC Δ / νe CC (training) |
|---|---|---|---|---|
| wrapper | `prodgenie_corsika_proton_rockbox0p1_sbnd.fcl` → `prodgenie_corsika_proton_rockbox_sbnd.fcl` | same | same | same wrapper, **flux overridden** |
| flux | dk2nu G4BNB v1.1.1 fhc/a (`NuBeam_production_BooNE_50m_I174000A_*.dk2nu.root`) | same (inherited default) | same | **gsimple** `BooNEtoGSimple/configL-v1/oct2023/neutrinoMode` (`gsimple_april07_baseline_*`) |
| events per GEN job | 125 | 50 | 10 | 125 |
| seeds | NuRandomService `'random'`, no `masterSeed` | same | same | **`linearMapping`**: seed = 10·(offset + job) + k (NC Δ GEN offset 75 M, νe 0) |
| resolved config (`fhicl-dump`, normalized) | identical to ours | identical to ours | — | — |

- **Normalization.** The comparison drops metadata, `source.first*` and the CORSIKA DB path. With those removed, the generator
  block (GENIE, flux, `POTPerSpill` 5e12, spill time, fiducial cut), the module paths and the NuRandomService block are identical.
- **Caveat.** The resolved comparison used the v10_14_02_05 FCL tree. Our BNB and the CV ran sbndcode v10_14_02_03, the EX GEN
  v10_14_02_05, all on the same larsoft v10_14_02 base image.
- **Not verified:** that the GENIE and flux code and all inputs behave identically at run time across those builds. The identity
  is established at the configuration level.

### 3.3 Seed allocation (the official namespace)

- **Mechanism.** In nurandom v1_11_05 `RandomPolicy<>::configure`, an unset `masterSeed` gives
  master = 1 + (`system_clock` ns since epoch) mod 900,000,000. Every engine seed is then the next draw of
  `std::default_random_engine(master)`, mapped to [1, 900,000,000] in engine-registration order. The seed is set by **when the job
  configured its services**, not by the job index or the run number.
- **Logging.** Every official EX GEN job that reached EndJob logs the summary: policy, master seed, and the
  `.SBNDuBooNEDataDrivenNoiseService`, `corsika.gen`, `corsika.pois`, `generator`, `largeantcosmic` and `largeantnu` seeds.
  - Jobs killed before EndJob still print the engine seeds at construction: `Init HelperRandom with seed N` is the GENIE
    `generator` engine.
  - **CV:** its GEN ran inside the combined g4-gen job, and later stages overwrote the message log. The CV GEN-stage seeds are **not
    in the retained logs**.
- **Job mapping.**
  - Each filter job's script lists its 100 GEN inputs in order.
  - The filtered files are named after the first GEN job's uuid (`…filter-gen-<uuid>_<stream>`), and that name survives into the
    SAM reco1 / CAF names.
  - The EX GEN jobs set distinct `source.firstRun` / `firstSubRun` / `firstEvent`; the pilot ran every job as run 1, subrun 0.
- **Event IDs.** Official and Aurora run ranges are disjoint, which agrees with EAF finding no common (run, subrun, event). Under
  `'random'` the IDs do not enter the seeds, so **ID disjointness says nothing about generator content**.

### 3.4 Seed cross-match (PBS 9139976 and a login-node re-parse)

**Tool:** `tools/scan_gen_seed_logs.py`. **Summary:** `validation/upstream_r4/official_gen_seed_crossmatch.json`.

| | official EX GEN (EX_A, EX_B, PILOT) | our Aurora BNB GEN |
|---|---:|---:|
| GEN jobs | 2,661,000 (1,224,300 + 1,226,700 + 210,000) | 226,316 (10 generated events each) |
| seeds from the end-of-job summary | 2,500,106 | 226,316 |
| seeds from construction lines (job killed before EndJob, mostly EX_A) | 160,337 | 0 |
| no readable seed | 557 (0.02 %) | 0 |
| policy | `'random'` throughout | `'random'` throughout |

**Matches on the GENIE `generator` engine seed.**
- 1,046 job pairs: 1,043 of our GEN jobs and 1,026 official filter subruns (EX_B 504, EX_A 459, PILOT 83).
- 626 of the pairs also share the master seed, so the whole GEN job (CORSIKA and the first G4 included) is configured identically.
- Uniform clock seeds predict 669 master-seed coincidences at these sizes, so the counts are what clock seeding at this scale
  produces.
- **Our events in matched jobs:** 2,851 of our 626,441 BNB events, i.e. **0.46 %, the fraction of our BNB events that belong to
  matched-seed jobs.** 1,374 of these events have SP candidates.
- **Official side:** of the 1,026 matched filter subruns, 896 produced an NC Δ reco1 file and 822 a νe CC reco1 file (existence by
  name).

**What a shared seed means.**
- A shared generator seed establishes **potential** generator identity only. The condition is the identical GEN configuration
  (§3.2) and the same position k in the generated sequence; ours has `firstEvent` = 1 and 10 events, so k = our event number.
- Under that condition, our event k has the same GENIE neutrino interaction as event k of the official job.
- With a generator-only match, CORSIKA and G4 differ. In every case the later g4/detsim jobs have their own seeds, so the detector
  response differs.

**Provisional candidate-level truth.** SP candidate partners in matched jobs, with the official stream file present by name:
- **2 true NC Δ 1γ.** One is an SP fit row (also in Xuyang's νμ and νe fits; generator-only match). The other is used in no
  training.
- **8 true CC νe** (in SP nue: 2 fit, 5 holdout rows; 1 in no dataset).
- One more NC Δ and three more CC νe sit in subruns without the stream file.

These counts come from our candidate-partner truth, while the official filters act on every MC neutrino with their own definitions.
**They are not rigorous upper bounds** on the overlap with the official evaluation samples until EAF completes the predicted-ID
membership lookup over all 2,851 rows. The event-level rows are in the restricted annex C.

**Inside the official samples.**
- 6,118 generator seeds are shared by 12,246 official GEN jobs (5,181 groups with at least two EX jobs).
- Assuming each such pair shares its first 125 events, the stream-filter rates give **expected** duplicates of about 30 NC Δ events
  (in roughly 14k) and about 200 νe CC events (in roughly 100k).
- **These are expectations, not measured surviving duplicate-event counts.** Only EAF can measure them, from the
  `official_internal_duplicate_jobs` table in the restricted package.

### 3.5 What the evidence supports

**configL NC Δ and νe CC training samples: a distinct generation configuration and a deterministic seed policy.**

| evidence | scope |
|---|---|
| production configuration (`runinfo/config.toml` of both productions) | one configuration per production: `flux_path` = gsimple `configL-v1`, `seed_policy = "linearMapping"`, explicit offsets |
| GEN-job logs | **sampled**: 2 per sample, from different groups. Each shows `FluxType: "simple_flux"`, a gsimple configL file opened, `linearMapping`, and the generator seed equal to 10·(offset + job) + k |
| computed vs logged seed (membership manifest) | **sampled**: 3 + 3 GEN subruns, exact |
| official side | dk2nu flux, `'random'` policy, in every logged official EX GEN job; CV resolved configuration dk2nu |
| seed values | 823 configL generator-seed values coincide numerically with official ones |

- **Conclusion.** A common event stream needs the same flux driver and input files as well as the same seed. These samples differ in
  both, so the evidence supports generator independence from the official samples **for the sampled jobs and the declared
  production configuration**.
- **Limits.**
  - Not every configL GEN log was read (29,779 + 62,050 group tarballs); a full scan with the same scanner is possible if needed.
  - Kinematic coincidences between independently generated events are not excluded by construction; they are negligible.

**Aurora BNB training vs official EX (NC Δ, νe CC).** Generator identity is possible and has been located at job level (§3.4). Its
reach into the evaluation samples is **undetermined until EAF's lookup**.

**Aurora BNB training vs official CV.**
- **Generator independence is undetermined.** The configuration is identical, and the CV GEN-stage seeds were not retained.
- An estimate from uniform clock seeds, about 10 job coincidences (each at most our 10 events), is an expectation only.

**Policy finding.** Clock-seeded `'random'` production at the million-job scale guarantees seed coincidences, both inside a
production and between productions. The proposed policies are in `docs/SP_GENERATOR_INDEPENDENCE_POLICY_PROPOSAL.md`.

### 3.6 What remains open

1. **EAF predicted-ID membership lookup** (restricted package v2). For every row with a unique predicted ID, look it up in the
   official `EX_ncdeltarad` / `EX_nuecc` lists, confirm hits by neutrino truth, and do the same for the internal duplicate groups.
   Report counts back.
2. **CV.** Only an EAF-side truth comparison can settle it: neutrino lists of official CV events against our BNB training truth.
   That needs your authorization for EAF to read official CV truth. Alternatively Thomas may hold GEN-stage logs elsewhere; I did
   not ask him, because contacting him is your decision.
3. **SAM bookkeeping:** which of the on-disk stream files are declared (commands in the restricted annex A).
4. **Coverage gap:** 557 official GEN jobs (0.02 %) without a readable seed.

## 4. Transfer (Avinay runs it from an SBND GPVM; each `scp` asks for the ALCF passcode)

```bash
DEST=/exp/sbnd/data/users/abhat/single_photon_ncdelta/aurora_fixtures
cd $DEST
SRC=abhat@aurora.alcf.anl.gov:/lus/flare/projects/neutrinoGPU/abhat/sbnd/sp-bdt-round2-work-20261117/upstream_r4_20261128/transfer
scp -r "$SRC/shipped_nue_final_wcl1116" "$SRC/SHA256SUMS.transfer2" \
       "$SRC/upstream_r4_dev_fixture_v1_thresholds_v1_mc.tar" "$SRC/upstream_r4_dev_fixture_v1_thresholds_v1_beamoff_restricted.tar" .
sha256sum -c SHA256SUMS.transfer2
tar -xf upstream_r4_dev_fixture_v1_thresholds_v1_mc.tar
tar -xf upstream_r4_dev_fixture_v1_thresholds_v1_beamoff_restricted.tar   # only where the beam-off part may go
(cd upstream_r4_dev_fixture_v1_thresholds_v1 && sha256sum -c --ignore-missing --quiet SHA256SUMS && echo THRESHOLD_EXT_OK)
chmod -R go-rwx upstream_r4_dev_fixture_v1_thresholds_v1/beamoff_restricted 2>/dev/null || true
# §3 restricted hand-off v2 (identifies training and official events; FNAL/ALCF only, never public; supersedes v1)
scp "$SRC/SHA256SUMS.transfer4" "$SRC/upstream_r4_gen_seed_crossmatch_v2.tar" .
sha256sum -c SHA256SUMS.transfer4 && tar -xf upstream_r4_gen_seed_crossmatch_v2.tar
(cd upstream_r4_gen_seed_crossmatch_v2 && sha256sum -c --quiet SHA256SUMS && echo GEN_XMATCH_OK)
chmod -R go-rwx upstream_r4_gen_seed_crossmatch_v2
```

`SHA256SUMS.transfer2` holds the expected checksums:

| file | sha256 |
|---|---|
| `shipped_nue_final_wcl1116/uboone/weights/XGB_nue_seed2_0923.xml` | `6199d20294f4c20d78e995848a71561d656a45f6ee0c3c701317bda419f6edd2` |
| `shipped_nue_final_wcl1116/PROVENANCE.json` | `96d5d66bfc1ffc958ca753edc418b62d7413fa269a6c67298ea9f9a1c8a6eca6` |
| `upstream_r4_dev_fixture_v1_thresholds_v1_mc.tar` | `fd7580d9d3eb0501edf7bb90b9ee906757c84f1668ae65db524adf42d17c5791` |
| `upstream_r4_dev_fixture_v1_thresholds_v1_beamoff_restricted.tar` | `530a31c0b51f029aa545b75b4a013fee2679abb9bf273eb44bb3fa8d00395651` |
| `upstream_r4_gen_seed_crossmatch_v2.tar` (in `SHA256SUMS.transfer4`; v1 / `SHA256SUMS.transfer3` are superseded, do not transfer) | `bfc0171eac82ef6f3d9fba9c58e7b577e09c97b746ec963a7032da8c9767f6a3` |

- `scp -r` keeps the read-only directory modes, so the copied tree is immutable on arrival.
- **Do not commit the XML, the link or any fixture content to Git.** Then follow §1.3 for the WIRECELL_PATH link and run the
  checker in §2.

## 5. Files

- **Docs:**
  - this file;
  - `README_THRESHOLD_EXTENSION.md` in the extension;
  - `EAF_HANDOFF_UPSTREAM_CHAIN_BUNDLE.md` §4a (pointer);
  - `SP_GENERATOR_INDEPENDENCE_POLICY_PROPOSAL.md` (proposed partitioning and seed policies);
  - restricted: `RESTRICTED_ANNEX.md` in the v2 package.
- **Tools:**
  - `tools/build_fixture_threshold_extension.py`
  - `tools/check_sp_decisions_fixture.py`
  - `tools/scan_gen_seed_logs.py`
  - `tools/build_gen_overlap_candidates.py`
- **Validation:**
  - `validation/upstream_r4/fixture_v1_threshold_extension_summary.json`
  - `validation/upstream_r4/official_gen_seed_crossmatch.json`
  - `validation/upstream_r4/gen_overlap_candidates_summary.json`
- **Work area (not in Git):**
  - `transfer/shipped_nue_final_wcl1116/`
  - `transfer/SHA256SUMS.transfer2`
  - `fixtures/upstream_r4_dev_fixture_v1_thresholds_v1/`
  - `gen_seeds/`: the full official seed table (2.66 M rows), ours, the cross-match, internal duplicates, and the restricted
    per-event table
  - `fixtures/upstream_r4_gen_seed_crossmatch_v2/` + `transfer/upstream_r4_gen_seed_crossmatch_v2.tar` (restricted; v1 superseded)
