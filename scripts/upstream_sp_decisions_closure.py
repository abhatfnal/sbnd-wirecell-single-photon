#!/usr/bin/env python
"""SP cut-decision closure on the development fixture extension `upstream_r4_dev_fixture_v1_thresholds_v1` (HISTORICAL development thresholds, technical equivalence only; nothing chosen, optimised or frozen).

The decisions are checked on predictions GENERATED ON EAF, not on the transferred reference predictions:
  * upstream scores from the vendored toolkit-equivalent scorer (release weights) on the fixture inputs;
  * domain-D SP features rebuilt from the domain-A features with `wuc.sp.replace_upstream_inputs`;
  * development boosters (DEV_DO_NOT_DEPLOY; reproduction only) on domain A and domain D: float32 margins, -inf when any input of that model is non-finite;
  * the inherited MicroBooNE XML models on domain A with the SOURCE-FAITHFUL conventions: ncpi0 `kine_pio_flag = 0`, `reco_nuvtxY` = `kine_nu_y_corr`, TMVA float32 inputs / cuts / leaf responses,
    response 2/(1+exp(-2 raw))-1, score log10((1+v)/(1-v)), -999 when any input is non-finite.
Aurora's standalone checker (shipped in the extension) then applies `float64(score) > float64(threshold)` (strictly greater, float64 thresholds from the hex values) to the EAF predictions.

    source env/setup_eaf.sh && python scripts/upstream_sp_decisions_closure.py --fixture <fixture> --ext <extension> --releases <clone>/releases --shipped <wcd> --pred-root <outside-repo dir>
Predictions (restricted beam-off part included) are written ONLY under --pred-root (outside the repository, mode 700). The report holds counts only.
"""
import argparse, json, os, subprocess, sys
from pathlib import Path
import numpy as np, pandas as pd

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "third_party" / "wc_upstream_chain_bundle")); sys.path.insert(0, str(REPO / "src"))
import wc_upstream_chain as wuc
from wc_upstream_chain import spec as S
from sbnd_single_photon import bdt as LB, legacy_scorer as LS

ORDER = ("numu", "other", "ncpi0", "nue")


def tmva_response(b, X):
    """TMVA Grad evaluation of one inherited SP XML: float32 inputs, float32 cuts and leaf responses, double sum, v = 2/(1+exp(-2 raw)) - 1; a value EQUAL to the cut goes right (TMVA: x >= cut) -- the in-repo frozen scorer bdt.py goes left on ties (x <= cut). Non-finite rows -> NaN."""
    X = np.asarray(X, np.float64); ok = np.isfinite(X).all(1) & np.isfinite(X.astype(np.float32)).all(1); rows = np.where(ok)[0]; Xo = X[rows].astype(np.float32).astype(np.float64); raw = np.zeros(len(rows))
    for bw, t in zip(b.boost, b.trees):
        cut = t.cut.astype(np.float32).astype(np.float64); res = t.res.astype(np.float32).astype(np.float64); node = np.zeros(len(rows), np.int64)
        for _ in range(256):                       # TMVA DecisionTreeNode::GoesRight: x >= cut goes right (cType 1), so ties go RIGHT
            iv = t.ivar[node]; internal = iv >= 0
            if not internal.any(): break
            go_left = Xo[np.arange(len(rows)), np.where(internal, iv, 0)] < cut[node]; node = np.where(internal, np.where(go_left, t.left[node], t.right[node]), node)
        raw += bw * res[node]
    out = np.full(len(X), np.nan); out[rows] = 2.0 / (1.0 + np.exp(-2.0 * raw)) - 1.0; return out


def legacy_scores(models, m, A):
    names = models[m].var_names; cols = ["kine_nu_y_corr" if n == "reco_nuvtxY" else n for n in names]; X = A[cols].to_numpy(np.float64)
    if m == "ncpi0": X = LS.ncpi0_input_matrix(X, names, "zero")                   # source-faithful: kine_pio_flag = 0 (bdt_convert.cxx:3958)
    v = tmva_response(models[m], X)
    with np.errstate(all="ignore"): s = np.log10((1.0 + v) / (1.0 - v))
    return np.where(np.isfinite(v), s, -999.0), np.isfinite(v)


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--fixture", required=True); ap.add_argument("--ext", required=True); ap.add_argument("--releases", required=True); ap.add_argument("--shipped", required=True)
    ap.add_argument("--pred-root", required=True); ap.add_argument("--out", default=str(REPO / "tables/upstream_release/sp_decision_closure_report.json")); a = ap.parse_args()
    import xgboost as xgb
    fx, ext, root = Path(a.fixture), Path(a.ext), Path(a.pred_root); root.mkdir(parents=True, exist_ok=True); os.chmod(root, 0o700)
    man = json.loads((fx / "FIXTURE_MANIFEST.json").read_text()); fl = json.loads((fx / "mc/models/sp_feature_lists.json").read_text()); models = LB.load_models()
    rel_dirs = [os.path.join(a.releases, "nue_round4_ruleA_v2/wirecell/main"), os.path.join(a.releases, "numu_round3af/wirecell"), a.shipped]; release = wuc.UpstreamChain(rel_dirs); rep = dict(cases=[], ties_seen={})
    for case in man["cases"]:
        d = fx / case["dir"]
        if not d.is_dir(): continue
        key = case["key"]; mode = d.name; C = pd.read_parquet(d / "cands.parquet"); O = {m: pd.read_parquet(d / f"objs_{m}.parquet") for m in S.L1_ALL if (d / f"objs_{m}.parquet").exists()}
        A = pd.read_parquet(d / "sp_features_A.parquet"); sc = release.score(C, O, kind=case["kind"], key=key)
        ki = A.set_index(key).index; D = wuc.sp.replace_upstream_inputs(A, sc[sc.set_index(key).index.isin(ki).tolist()], key, "D"); P = A[key].copy()
        for m in ORDER:
            names = fl[m]; lg, fin_l = legacy_scores(models, m, A); P[f"{m}_legacy_xml_on_A"] = lg
            for dev, feats, col, fcol in (("A", A, f"{m}_devA_on_A", f"{m}_finite_inputs_A"), ("D", D, f"{m}_devD_on_D", f"{m}_finite_inputs_D")):
                b = xgb.Booster(); b.load_model(str(fx / "mc/models" / f"DEV_DO_NOT_DEPLOY_{m}_{mode}_dev{dev}.json")); X = feats[names].to_numpy(np.float32); fin = np.isfinite(X).all(1)
                P[col] = np.where(fin, b.predict(xgb.DMatrix(np.where(np.isfinite(X), X, 0).astype(np.float32), feature_names=names), output_margin=True), -np.inf); P[fcol] = fin
        pdir = root / case["dir"]; pdir.mkdir(parents=True, exist_ok=True); P.to_parquet(pdir / "sp_predictions.parquet", index=False); rep["cases"].append(dict(case=case["dir"].split("cases/")[-1], rows=int(len(P)), part=case["part"]))
    for p in [root] + [x for x in root.rglob("*") if x.is_dir()]: os.chmod(p, 0o700)
    def run(extra, tag):
        r = subprocess.run([sys.executable, str(ext / "check_sp_decisions_fixture.py"), str(ext), str(fx)] + extra, capture_output=True, text=True); j = json.loads(r.stdout) if r.stdout.strip().startswith("{") else dict(ok=False, stderr=r.stderr[-300:])
        return j
    eaf = run(["--predictions-root", str(root)], "eaf"); ref = run([], "ref")
    rep["checker_on_EAF_predictions"] = dict(ok=eaf["ok"], decisions=sum(c.get("decisions_compared", 0) for c in eaf["cases"]), rows=sum(c.get("rows", 0) for c in eaf["cases"]), mismatching={c["case"]: c["mismatching"] for c in eaf["cases"] if c.get("mismatching")})
    rep["checker_on_transferred_reference_predictions"] = dict(ok=ref["ok"], decisions=sum(c.get("decisions_compared", 0) for c in ref["cases"]))
    # exact-comparison sensitivity: ties and the >= negative control, computed here on the EAF predictions
    cv = json.loads((ext / "cut_vectors_v1.json").read_text()); ties = 0; ge_flips = 0; f32_flips = 0; nonfinite_rows = 0; joint_pass = {}
    for c in cv["cases"]:
        pp = root / c["dir"] / "sp_predictions.parquet"
        if not pp.exists(): continue
        P = pd.read_parquet(pp); E = pd.read_parquet(ext / c["dir"] / "expected_decisions.parquet")
        for name, v in cv["vectors"].items():
            if v["mode"] != c["mode"]: continue
            for m in ORDER:
                s = P[v["score_columns"][m]].to_numpy(np.float64); t = float.fromhex(v["thresholds_hex"][m]); ties += int((s == t).sum()); ge_flips += int(((s >= t) != (s > t)).sum()); f32_flips += int(((s > np.float64(np.float32(t))) != (s > t)).sum())
            joint_pass[name] = joint_pass.get(name, 0) + int(E[f"{v['name']}__pass_joint"].sum())
        nonfinite_rows += int((~np.isfinite(P[[f"{m}_devA_on_A" for m in ORDER]].to_numpy(np.float64)).all(1)).sum())
    rep["sensitivity"] = dict(score_equals_threshold_decisions=ties, decisions_changed_by_ge_instead_of_gt=ge_flips, decisions_changed_by_float32_rounded_thresholds=f32_flips, rows_with_a_nonfinite_dev_score=nonfinite_rows)
    # EAF-generated predictions vs the transferred reference predictions (scores themselves; the decisions are checked by the checker above)
    cmpd = {}
    for c in man["cases"]:
        pp = root / c["dir"] / "sp_predictions.parquet"
        if not pp.exists(): continue
        P = pd.read_parquet(pp); R = pd.read_parquet(fx / c["dir"] / "sp_predictions.parquet"); J = P.merge(R, on=c["key"], suffixes=("", "_ref"), validate="one_to_one")
        for m in ORDER:
            for t in ("legacy_xml_on_A", "devA_on_A", "devD_on_D"):
                x, y = J[f"{m}_{t}"].to_numpy(np.float64), J[f"{m}_{t}_ref"].to_numpy(np.float64); same = (x == y); d = np.where(same, 0.0, np.abs(x - y)); r = cmpd.setdefault(t, dict(values=0, bit_equal=0, n_abs_diff_gt_1e12=0, max_abs_diff=0.0))
                r["values"] += len(x); r["bit_equal"] += int(same.sum()); r["n_abs_diff_gt_1e12"] += int((d > 1e-12).sum()); r["max_abs_diff"] = max(r["max_abs_diff"], float(np.nanmax(d)))
    rep["score_agreement_with_reference"] = cmpd
    Path(a.out).write_text(json.dumps(rep, indent=1, default=str) + "\n"); print(json.dumps({k: v for k, v in rep.items() if k != "cases"}, indent=1, default=str)); sys.exit(0 if rep["checker_on_EAF_predictions"]["ok"] else 1)


if __name__ == "__main__":
    main()
