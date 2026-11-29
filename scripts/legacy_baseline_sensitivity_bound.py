#!/usr/bin/env python
"""Bound, from the EXISTING legacy-baseline candidate tables only (stored c_score_* and stage flags; no raw SP feature and no CAF is read), on how many candidates of the documented historical selection could change decision if the
stored scores were replaced by TMVA-exact scores.  The tables hold none of the 217 raw SP inputs (verified below), so the comparison itself cannot be repeated from them; this script only counts the candidates that are
PIVOTAL (pass every other stage cut) and lie within a score distance delta of the cut of one model:
  delta = 1e-6   rounding-level differences (float32 vs float64 tree walk, tanh vs logistic: <= 5e-7 in the fixture)
  delta = 0.13   the largest shift seen on an exact-tie row (0.125 in the fixture)
Nothing here modifies a published table. Output: tables/upstream_release/legacy_baseline_pivotal_candidates.csv, legacy_audit_required_inputs.csv (the exact branches needed for a real re-run).
"""
import sys
from pathlib import Path
import numpy as np, pandas as pd
import pyarrow.parquet as pq
REPO = Path(__file__).resolve().parents[1]; D = Path("/exp/sbnd/data/users/abhat/single_photon_ncdelta/wcl1116_nov16"); T = {"numu": 0.4, "other": 0.2, "ncpi0": -0.05, "nue": -1.0}; OUT = REPO / "tables/upstream_release"


def main():
    need = []
    for m, f in (("numu", "remaining_stage_audit/input_source_table_numu.csv"), ("nue", "remaining_stage_audit/input_source_table_nue.csv"), ("ncpi0", "remaining_stage_audit/input_source_table_ncpi0.csv"), ("other", "other_bdt_audit/input_source_table.csv")):
        t = pd.read_csv(REPO / "tables" / f)[["bdt_variable", "caf_branch"]].assign(model=m); need.append(t)
    need = pd.concat(need, ignore_index=True); need.to_csv(OUT / "legacy_audit_required_inputs.csv", index=False)
    uniq = set(need.bdt_variable); rows = []; rows_loose = []; has_feat = {}
    sys.path.insert(0, str(REPO / "scripts")); import ncdelta_purity_common as PC
    cfg = PC.load_cfg()
    for prod in PC.PRODUCTIONS:
        for s in ("official_gen2_ncdelta", "bnb_cv"):
            c = PC.load_signal(prod, cfg)[1] if s == "official_gen2_ncdelta" else PC.load_cv(prod, cfg)[1]; has_feat[f"{prod}/{s}"] = len(set(c.columns) & uniq)        # the DOCUMENTED (source-faithful, log-odds, ncpi0 flag-zero) selection tables
            base = c.cum_n_20mev_showers_gt0.to_numpy(bool) & (c.c_shw_sp_n_20br1_showers.to_numpy() == 1) & c.bdt_evaluable.to_numpy(bool)
            sc = {m: c[f"c_score_{m}"].to_numpy(float) for m in T}; ok = {m: np.isfinite(sc[m]) & (sc[m] > T[m]) for m in T}; final = base & np.logical_and.reduce([ok[m] for m in T])
            assert int(final.sum()) == int(c.pass_final.sum()), (prod, s, int(final.sum()), int(c.pass_final.sum()))                                  # my reconstruction of the selection == the published flag
            LOOSE = {"numu": 0.1, "other": -0.4, "ncpi0": -0.4, "nue": -3.0}                                  # sideband / control-region cuts (src/sbnd_single_photon/regions.py)
            for m in T:
                ev_ = base & np.isfinite(sc[m])
                for delta in (1e-6, 0.13): rows_loose.append(dict(production=prod, sample=s, model=m, delta=delta, threshold=LOOSE[m], evaluable=int(ev_.sum()), within_delta_of_sideband_cut=int((ev_ & (np.abs(sc[m] - LOOSE[m]) < delta)).sum())))
            for m in T:
                others = np.logical_and.reduce([ok[k] for k in T if k != m]) & base
                for delta in (1e-6, 1e-3, 0.13):
                    near = others & np.isfinite(sc[m]) & (np.abs(sc[m] - T[m]) < delta)
                    rows.append(dict(production=prod, sample=s, model=m, delta=delta, candidates_evaluable=int(base.sum()), selected_final=int(final.sum()), pivotal_within_delta=int(near.sum()), pivotal_within_delta_currently_selected=int((near & final).sum()), exactly_at_threshold=int((others & (sc[m] == T[m])).sum())))
    r = pd.DataFrame(rows); r.to_csv(OUT / "legacy_baseline_pivotal_candidates.csv", index=False); pd.DataFrame(rows_loose).to_csv(OUT / "legacy_baseline_sideband_cut_proximity.csv", index=False)
    # expected number of decision migrations if exact-tie rows occur at the fixture rate (4 tie rows in 8,496 model-rows; Wilson 95 % interval) and EVERY tie-affected pivotal candidate flipped (upper bound)
    k, n = 4, 8496; z = 1.96; ph = k / n; den = 1 + z * z / n; lo = (ph + z * z / (2 * n) - z * np.sqrt(ph * (1 - ph) / n + z * z / (4 * n * n))) / den; hi = (ph + z * z / (2 * n) + z * np.sqrt(ph * (1 - ph) / n + z * z / (4 * n * n))) / den
    g = r[r.delta == 0.13].groupby(["production", "sample"]).agg(pivotal_within_0p13_all_models=("pivotal_within_delta", "sum"), selected_final_candidates=("selected_final", "first")).reset_index()
    g["tie_rate_per_model_row"] = ph; g["tie_rate_wilson95_lo"] = lo; g["tie_rate_wilson95_hi"] = hi
    for nm, rt in (("expected_flips_upper_bound", ph), ("expected_flips_upper_bound_at_wilson_hi", hi)): g[nm] = g.pivotal_within_0p13_all_models * rt
    g["pivotal_within_1e-6_all_models"] = [int(r[(r.delta == 1e-6) & (r.production == p) & (r["sample"] == s_)].pivotal_within_delta.sum()) for p, s_ in zip(g.production, g["sample"])]
    g.to_csv(OUT / "legacy_baseline_expected_migration_bound.csv", index=False); print(g.round(4).to_string())
    print("raw SP inputs needed:", len(uniq), "| max overlap with any existing baseline table:", max(has_feat.values()))
    print(r[r.delta.isin([1e-6, 0.13])].pivot_table(index=["production", "sample"], columns=["model", "delta"], values="pivotal_within_delta", aggfunc="sum").to_string())
    print(r.groupby(["production", "sample"]).selected_final.first().to_string())


if __name__ == "__main__":
    main()
