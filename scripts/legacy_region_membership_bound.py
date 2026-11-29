#!/usr/bin/env python
"""Per-region bound, from the EXISTING legacy-baseline candidate tables only (stored scores; no raw feature or CAF read), on how many candidates could change membership of each control region / the final selection
if ONE model's stored score moved by +-delta (delta = 1e-6: rounding-level; 0.13: the largest exact-tie shift seen in the Aurora development fixture). Uses the production region definitions (`regions.region_mask`) and the
published selection (`purity.stage_masks`) unchanged. Output (aggregate counts only): tables/upstream_release/legacy_region_membership_bound.csv
Expected flips = sum over models of could_flip(model, 0.13) x p_tie, with p_tie = 4 / 8,496 per model-row (fixture; Wilson 95 % upper 0.12 %), assuming EVERY tie-affected pivotal candidate flips (upper bound).
"""
import sys
from pathlib import Path
import numpy as np, pandas as pd
REPO = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(REPO / "scripts")); sys.path.insert(0, str(REPO / "src"))
import ncdelta_purity_common as PC
from sbnd_single_photon import regions as RG
MODELS = ("numu", "other", "ncpi0", "nue"); REGIONS = ("preselection", "SB_numu", "SB_other", "SB_ncpi0", "SB_nue", "final_frozen"); P_TIE = 4 / 8496; P_HI = 0.00122


def main():
    cfg = PC.load_cfg(); rows = []
    for prod in PC.PRODUCTIONS:
        for s in ("official_gen2_ncdelta", "bnb_cv"):
            c = PC.load_signal(prod, cfg)[1] if s == "official_gen2_ncdelta" else PC.load_cv(prod, cfg)[1]
            for r in REGIONS:
                m0 = RG.region_mask(c, r); n = int(m0.sum())
                for delta in (1e-6, 0.13):
                    per = {}
                    for m in MODELS:
                        flip = np.zeros(len(c), bool)
                        for sgn in (+1, -1):
                            c2 = c.copy(); c2[f"c_score_{m}"] = c[f"c_score_{m}"].to_numpy(float) + sgn * delta                  # shift only finite scores below
                            fin = np.isfinite(c[f"c_score_{m}"].to_numpy(float)); c2.loc[~fin, f"c_score_{m}"] = c.loc[~fin, f"c_score_{m}"]
                            flip |= RG.region_mask(c2, r) != m0
                        per[m] = int(flip.sum())
                    rows.append(dict(production=prod, sample=s, region=r, delta=delta, members=n, could_flip_numu=per["numu"], could_flip_other=per["other"], could_flip_ncpi0=per["ncpi0"], could_flip_nue=per["nue"], could_flip_sum=sum(per.values()),
                                     expected_flips_upper_bound=sum(per.values()) * P_TIE if delta > 0.01 else 0.0, expected_flips_upper_bound_wilson_hi=sum(per.values()) * P_HI if delta > 0.01 else 0.0))
    d = pd.DataFrame(rows); d.to_csv(REPO / "tables/upstream_release/legacy_region_membership_bound.csv", index=False)
    print(d[d.delta == 1e-6].groupby("region").could_flip_sum.sum().to_string()); print(d[d.delta > 0.01][["production", "sample", "region", "members", "could_flip_sum", "expected_flips_upper_bound", "expected_flips_upper_bound_wilson_hi"]].round(3).to_string(index=False))


if __name__ == "__main__":
    main()
