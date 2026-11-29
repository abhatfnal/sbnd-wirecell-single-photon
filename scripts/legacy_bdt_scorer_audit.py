#!/usr/bin/env python
"""Legacy-baseline REPRODUCIBILITY AUDIT of the in-repo frozen scorer `src/sbnd_single_photon/bdt.py` (float64 tree walk, left if x <= cut, response tanh) against ROOT TMVA, on the authorised Aurora DEVELOPMENT fixture
(`upstream_r4_dev_fixture_v1`, 2,124 SP rows, domain-A features, both vertex trees, MC and restricted beam-off). Diagnostic only: nothing is rescored on an official sample, no published table is touched.

Reference = ROOT 6.28/12 TMVA::Reader (`scripts/legacy_tmva_reference.C`, run from cvmfs), the same library family the production tagger uses. Compared implementations / single-factor variants:
  original         bdt.py: float64 inputs and cuts, left if x <= cut, v = tanh(raw)
  +float32         inputs, cuts and leaf responses in float32 (TMVA stores floats)
  +tie-right       a value equal to the cut goes RIGHT (TMVA DecisionTreeNode::GoesRight: x >= cut)
  +logistic        v = 2/(1+exp(-2 raw)) - 1 (TMVA GradBoost response) instead of tanh
  tmva_equivalent  all three (the bundle / Aurora arithmetic)
Score transformations and decisions follow `legacy_source_faithful` (docs/analysis/LEGACY_SINGLE_PHOTON_SCORER_SOURCE_AUDIT.md): score = float32(log10((1+v)/(1-v))), ncpi0 with kine_pio_flag = 0, pass = float64(score) > frozen threshold
(0.4 / 0.2 / -0.05 / -1.0, strict), non-finite input -> sentinel -999; candidate-level per model and the four-BDT AND; event-level = any candidate of the event (candidate policy `any`) on the fixture rows.
Scratch files with fixture features (restricted beam-off included) live only under --scratch (outside the repository, mode 700) and are deleted afterwards; the report holds counts only.
"""
import argparse, json, os, shutil, subprocess, sys
from pathlib import Path
import numpy as np, pandas as pd

REPO = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(REPO / "src"))
from sbnd_single_photon import bdt as LB, legacy_scorer as LS
ORDER = ("numu", "other", "ncpi0", "nue"); THR = LS.FROZEN_THRESHOLDS; ROOT_RUN = str(REPO / "scripts/legacy_root_env.sh")


def walk(b, X, f32, tie_right, formula, trace=False):
    """Vectorised evaluation of one TMVA XML model with switchable conventions. Returns v (NaN for rows with a non-finite input) and optionally the visited node path per tree (for attribution)."""
    X = np.asarray(X, np.float64); ok = np.isfinite(X).all(1) & (np.isfinite(X.astype(np.float32)).all(1) if f32 else True); rows = np.where(ok)[0]
    Xo = X[rows].astype(np.float32).astype(np.float64) if f32 else X[rows]; raw = np.zeros(len(rows)); paths = []
    for bw, t in zip(b.boost, b.trees):
        cut = t.cut.astype(np.float32).astype(np.float64) if f32 else t.cut; res = t.res.astype(np.float32).astype(np.float64) if f32 else t.res; node = np.zeros(len(rows), np.int64); path = [node.copy()]
        for _ in range(256):
            iv = t.ivar[node]; internal = iv >= 0
            if not internal.any(): break
            x = Xo[np.arange(len(rows)), np.where(internal, iv, 0)]; go_left = (x < cut[node]) if tie_right else (x <= cut[node])
            node = np.where(internal, np.where(go_left, t.left[node], t.right[node]), node); path.append(node.copy())
        raw += bw * res[node]; paths.append(path)
    v = np.full(len(X), np.nan); v[rows] = np.tanh(raw) if formula == "tanh" else 2.0 / (1.0 + np.exp(-2.0 * raw)) - 1.0
    return (v, rows, paths, Xo) if trace else v


def to_score(v):
    with np.errstate(all="ignore"): s = np.log10((1.0 + v) / (1.0 - v)).astype(np.float32).astype(np.float64)
    return np.where(np.isfinite(v), s, -999.0)


def attribute(b, X, names):
    """For rows where original and tmva_equivalent walks end in different leaves: the first diverging node per tree -> feature, and whether it is an exact tie (x == cut in float32) or a float32-rounding effect."""
    v0, rows0, p0, X0 = walk(b, X, False, False, "tanh", trace=True); v1, rows1, p1, X1 = walk(b, X, True, True, "logistic", trace=True); common = np.intersect1d(rows0, rows1); out = {}
    i0 = {r: i for i, r in enumerate(rows0)}; i1 = {r: i for i, r in enumerate(rows1)}; xr = np.asarray(X, np.float64)
    for ti, t in enumerate(b.trees):
        a, c = p0[ti], p1[ti]; depth = min(len(a), len(c))
        for r in common:
            ia, ib = i0[r], i1[r]
            for d in range(1, depth):
                if a[d][ia] != c[d][ib]:
                    nd = a[d - 1][ia]; f = int(t.ivar[nd]); x32 = float(np.float32(xr[r, f])); cut32 = float(np.float32(t.cut[nd])); kind = "exact_tie_float32" if x32 == cut32 else "float32_rounding"
                    out[(names[f], kind)] = out.get((names[f], kind), 0) + 1; break
    return out


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--fixture", required=True); ap.add_argument("--scratch", required=True); ap.add_argument("--out", default=str(REPO / "tables/upstream_release/legacy_scorer_audit_report.json")); a = ap.parse_args()
    fx = Path(a.fixture); man = json.loads((fx / "FIXTURE_MANIFEST.json").read_text()); scr = Path(a.scratch); scr.mkdir(parents=True, exist_ok=True); os.chmod(scr, 0o700); models = LB.load_models()
    frames = []
    for c in man["cases"]:
        d = fx / c["dir"]
        if d.is_dir(): f = pd.read_parquet(d / "sp_features_A.parquet"); f["case"] = c["dir"].split("cases/")[-1]; frames.append(f)
    A = pd.concat(frames, ignore_index=True); key = ["case", "file_id", "run", "subrun", "event"]; rep = dict(rows=int(len(A)), cases=len(frames), thresholds=THR, root_version=None, models={}, impl_vs_root={}, decisions={}, attribution={})
    xml_sha = {m: LB.sha256(models[m].xml_path) for m in ORDER}; rep["xml_sha256"] = xml_sha
    ref = {l.split()[1].split("/")[-1]: l.split()[0] for l in (REPO / "provenance/microboone_reference_SHA256SUMS.txt").read_text().splitlines() if len(l.split()) == 2}
    rep["xml_sha256_matches_committed_reference"] = {m: ref.get(f"single_photon_{m}_bdt_final.xml") == h for m, h in xml_sha.items()}
    V = {}; X_by = {}
    for m in ORDER:
        names = models[m].var_names; cols = ["kine_nu_y_corr" if n == "reco_nuvtxY" else n for n in names]; X = A[cols].to_numpy(np.float64)
        for conv in (("zero", "real") if m == "ncpi0" else ("zero",)):
            Xm = LS.ncpi0_input_matrix(X, names, conv) if m == "ncpi0" else X
            csv = scr / f"in_{m}_{conv}.csv"; out = scr / f"out_{m}_{conv}.csv"; pd.DataFrame(Xm, columns=names).to_csv(csv, index=False, float_format="%.17g", na_rep="nan")
            r = subprocess.run([ROOT_RUN, str(REPO / "scripts/legacy_tmva_reference.C") + f'("{models[m].xml_path}","{csv}","{out}")'], capture_output=True, text=True); assert out.exists(), r.stdout[-400:] + r.stderr[-400:]
            V[(m, conv)] = pd.read_csv(out).mva.to_numpy(np.float64); X_by[(m, conv)] = (Xm, names)
    rep["root_version"] = "6.28/12 (cvmfs larsoft root v6_28_12 e26:p3915:prof; TMVA::Reader, float inputs)"
    VARS = {"original": (False, False, "tanh"), "+float32": (True, False, "tanh"), "+tie_right": (False, True, "tanh"), "+logistic": (False, False, "logistic"), "tmva_equivalent": (True, True, "logistic")}
    for m in ORDER:
        conv = "zero"; Xm, names = X_by[(m, conv)]; vr = V[(m, conv)]; nonfinite = int((~np.isfinite(Xm).all(1)).sum()); rep["models"][m] = dict(rows=int(len(vr)), rows_with_nonfinite_input=nonfinite, root_minus999=int((vr == -999).sum()))
        bd = LB.load_models()[m]; v_bdpy = bd.decision(Xm); v_o = walk(bd, Xm, False, False, "tanh"); assert np.array_equal(np.nan_to_num(v_bdpy, nan=-9), np.nan_to_num(v_o, nan=-9)), "original variant != bdt.py"
        rep["impl_vs_root"][m] = {}
        for name, cfg in VARS.items():
            v = walk(bd, Xm, *cfg); fin = np.isfinite(v) & (vr != -999); d = np.abs(v[fin] - vr[fin]); s, sr = to_score(v), to_score(np.where(vr == -999, np.nan, vr))
            rep["impl_vs_root"][m][name] = dict(rows_compared=int(fin.sum()), v_bit_equal=int((v[fin] == vr[fin]).sum()), v_max_abs_diff=float(d.max()) if len(d) else 0.0, v_n_diff_gt_1e12=int((d > 1e-12).sum()), v_n_diff_gt_1e6=int((d > 1e-6).sum()), score_n_float32_differ=int((s[fin] != sr[fin]).sum()), score_max_abs_diff=float(np.abs(s[fin] - sr[fin]).max()) if len(d) else 0.0,
                                                 nonfinite_sentinel_agrees=bool(np.array_equal(~np.isfinite(v), vr == -999)))
        V[(m, "scores")] = {name: to_score(walk(bd, Xm, *cfg)) for name, cfg in VARS.items()}; V[(m, "root_score")] = to_score(np.where(vr == -999, np.nan, vr))
        rep["attribution"][m] = {f"{k[0]} [{k[1]}]": n for k, n in sorted(attribute(bd, Xm, names).items(), key=lambda kv: -kv[1])[:12]}
        if m == "ncpi0":                                                                             # the pio-flag convention itself (not an implementation difference)
            vreal = V[(m, "real")]; s_real = to_score(np.where(vreal == -999, np.nan, vreal)); rep["models"][m]["rows_where_pio_flag_convention_changes_the_root_decision"] = int(((s_real > THR[m]) != (V[(m, "root_score")] > THR[m])).sum())
    # decisions: candidate-level and joint, event-level (any) -- per implementation vs ROOT
    P = {n: {m: (V[(m, "scores")][n] > THR[m]) for m in ORDER} for n in VARS}; R = {m: (V[(m, "root_score")] > THR[m]) for m in ORDER}
    ev = A[["case", "file_id", "run", "subrun", "event"]].astype(str).agg("|".join, axis=1)
    for n in VARS:
        dec = {}
        for m in ORDER: dec[f"candidate_{m}_migrations"] = int((P[n][m] != R[m]).sum())
        jn = np.logical_and.reduce([P[n][m] for m in ORDER]); jr = np.logical_and.reduce([R[m] for m in ORDER]); dec["candidate_joint_migrations"] = int((jn != jr).sum()); dec["candidate_joint_pass_root"] = int(jr.sum()); dec["candidate_joint_pass_impl"] = int(jn.sum())
        e_n = pd.Series(jn).groupby(ev.values).any(); e_r = pd.Series(jr).groupby(ev.values).any(); dec["event_joint_migrations"] = int((e_n != e_r).sum()); dec["events"] = int(len(e_r)); dec["event_joint_pass_root"] = int(e_r.sum())
        rep["decisions"][n] = dec
    rep["rows_with_decision_at_exact_threshold_in_root"] = {m: int((V[(m, "root_score")] == THR[m]).sum()) for m in ORDER}
    Path(a.out).write_text(json.dumps(rep, indent=1, default=str) + "\n"); shutil.rmtree(scr, ignore_errors=True); print(json.dumps({k: rep[k] for k in ("rows", "impl_vs_root", "decisions", "attribution", "xml_sha256_matches_committed_reference")}, indent=1, default=str))


if __name__ == "__main__":
    main()
