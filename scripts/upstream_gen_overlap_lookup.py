#!/usr/bin/env python
"""Predicted-ID membership lookup for the Aurora-BNB / official EX GEN seed cross-match (Aurora package `upstream_r4_gen_seed_crossmatch_v1`).  BOOKKEEPING ONLY.

Reads: the package tables (candidate pairs, job-level seed matches, official internal duplicate jobs), our official event-identity tables (run, subrun, event, file index only), the committed manifests (file names / filter
uuids) and Aurora's membership tables (our events' SP / upstream / DL roles). NEVER opens an official CAF, truth array, reconstruction feature, classifier score or selection output.

For every candidate row it checks (i) whether the official FILTER FILE (uuid in the file name) is in the official evaluation list of the stream, (ii) whether the predicted (run, subrun, event) is an event of THAT file, (iii) how
many official events carry the predicted ID in any file (non-uniqueness). A hit is a PREDICTED event-identity match: generator identity of the interaction still needs a truth-content comparison, which is not done here.
The event-level ledger is written OUTSIDE the repository (restricted, mode 600); the committed report holds counts only.

    python scripts/upstream_gen_overlap_lookup.py --package <upstream_r4_gen_seed_crossmatch_v1> --membership <membership/dv2_split_move> --ledger-dir <outside-repo dir> --out tables/upstream_release/gen_overlap_lookup_summary.json
"""
import argparse, importlib.util, json, os, sys
from pathlib import Path
import numpy as np, pandas as pd

REPO = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("ma", REPO / "scripts/upstream_membership_audit.py"); ma = importlib.util.module_from_spec(spec); spec.loader.exec_module(ma)
SPD = ma.SPD; TABLES = SPD / "wcl1116_nov16" / "analysis_tables_new"
STREAMS = {"ncdeltarad": "official_gen2_ncdelta", "nuecc": "nuecc"}; KEY = ["file_id", "run", "subrun", "event"]


def official_streams():
    out = {}
    for st, sample in STREAMS.items():
        names = [u.rstrip("/").split("/")[-1] for u in ma.urls("nov16", sample)]
        e = pd.read_parquet(TABLES / sample / "events.parquet", columns=["file_index", "run", "subrun", "evt"]).rename(columns={"evt": "event"}); e["uuid"] = e.file_index.map(lambda i: ma.gen_id(names[i]))
        out[st] = dict(events=e, files=pd.DataFrame(dict(file_index=range(len(names)), name=names, uuid=[ma.gen_id(n) for n in names])))
    return out


def lookup(rows, streams, id_cols=("official_run", "official_subrun", "official_event"), uuid_col="filter_uuid"):
    """rows: DataFrame with the predicted ID and the filter uuid. Adds, per stream, flags: file_in_list, id_in_file, id_anywhere_n (number of official events with that ID in any file)."""
    r = rows.copy(); rr, rs, re_ = id_cols
    for st, d in streams.items():
        e = d["events"]; files = set(d["files"].uuid.dropna()); r[f"{st}_file_in_list"] = r[uuid_col].isin(files)
        idx = e.set_index(["uuid", "run", "subrun", "event"]).index
        q = pd.MultiIndex.from_arrays([r[uuid_col], r[rr].astype("Int64"), r[rs].astype("Int64"), r[re_].astype("Int64")])
        r[f"{st}_id_in_file"] = [bool(x) if pd.notna(u) else False for x, u in zip(q.isin(idx), r[uuid_col])]
        cnt = e.groupby(["run", "subrun", "event"]).size()
        r[f"{st}_id_anywhere_n"] = [int(cnt.get((int(a), int(b), int(c)), 0)) if pd.notna(a) else 0 for a, b, c in zip(r[rr], r[rs], r[re_])]
    return r


def internal_duplicates(dup, streams):
    """Expand every official GEN job of a shared generator seed group into its predicted event IDs and count where >= 2 members of a group are present in the same evaluation stream."""
    res = {}
    dup = dup.copy(); dup["nevts"] = dup["nevts"].astype(int)
    for st, d in streams.items():
        e = d["events"]; ev = set(zip(e.uuid, e.run, e.subrun, e.event)); present = []
        for r in dup.itertuples():
            if not isinstance(r.filter_uuid, str): continue
            for k in range(1, r.nevts + 1):
                if (r.filter_uuid, int(r.firstRun), int(r.firstSubRun), int(r.firstEvent) + k - 1) in ev: present.append((r.seed_generator, k, r.filter_uuid, int(r.firstRun), int(r.firstSubRun), int(r.firstEvent) + k - 1, r.seed_master))
        P = pd.DataFrame(present, columns=["seed_generator", "k", "uuid", "run", "subrun", "event", "seed_master"])
        if P.empty: res[st] = dict(events_present=0, clusters=0, events_in_clusters=0, excess_events=0); continue
        c = P.groupby(["seed_generator", "k"]).agg(n=("uuid", "size"), n_files=("uuid", "nunique"), n_master=("seed_master", "nunique")).reset_index(); c2 = c[c.n >= 2]
        res[st] = dict(events_present=int(len(P)), clusters=int(len(c2)), events_in_clusters=int(c2.n.sum()), excess_events=int((c2.n - 1).sum()), clusters_same_master_seed=int((c2.n_master == 1).sum()), max_cluster_size=int(c2.n.max()) if len(c2) else 0)
    return res


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--package", required=True); ap.add_argument("--membership", required=True); ap.add_argument("--ledger-dir", required=True); ap.add_argument("--out", required=True); a = ap.parse_args()
    pk, mem = Path(a.package), Path(a.membership); led = Path(a.ledger_dir); led.mkdir(parents=True, exist_ok=True); os.chmod(led, 0o700)
    G = pd.read_parquet(next(x for x in (pk / "gen_overlap_candidates_v2.parquet", pk / "gen_overlap_candidates_v1.parquet") if x.exists())); J = pd.read_parquet(pk / "crossmatch_generator_seed.parquet"); D = pd.read_parquet(pk / "official_internal_duplicate_jobs.parquet"); streams = official_streams()
    # our events (one row per event; candidates collapsed with any-of for the SP roles)
    cand = pd.read_parquet(mem / "membership_candidates_dv2_split_move.parquet", columns=["sample", "file_id", "run", "subrun", "event", "cand", "sp_preselected", "sp_split", "sp_nested_role", "in_numu", "in_other", "in_ncpi0", "in_nue", "up_numu_role", "up_nue_role", "dlvtx_training_status"])
    R = lookup(G, streams)
    rep = dict(label="PREDICTED event-identity lookup, bookkeeping only; a predicted match is NOT a confirmed generator-identical event (needs truth-content comparison)")
    # 1. seed collisions between generation jobs
    rep["seed_collisions_between_generation_jobs"] = dict(job_pairs=int(len(J)), our_gen_jobs=int(J.gen_log.nunique()), official_filter_subruns=int(J.filter_uuid.nunique()), same_master_seed=int((J.seed_master_ours == J.seed_master_official).sum()),
                                                          our_events_in_matched_jobs=int(G[KEY].drop_duplicates().shape[0]), by_official_production=G.drop_duplicates(KEY).production.value_counts().to_dict(),
                                                          official_status_construction_only=int((J.status_official == "construction_only").sum()))
    ev = R.copy(); ev["any_uuid"] = ev.filter_uuid.notna()
    # 2. predicted-ID matches in the official filtered samples (file identity AND ID)
    m2 = {}
    for st in streams:
        hit = R[R[f"{st}_id_in_file"]]; fil = R[R[f"{st}_file_in_list"]]
        m2[st] = dict(rows_with_filter_uuid=int(R.filter_uuid.notna().sum()), rows_whose_filter_file_is_in_the_evaluation_list=int(len(fil)), distinct_filter_files_in_list=int(fil.filter_uuid.nunique()),
                      predicted_id_events_present_in_that_file=int(len(hit)), distinct_official_events=int(hit[["filter_uuid", "official_run", "official_subrun", "official_event"]].drop_duplicates().shape[0]),
                      full_gen_identical=int(hit.full_gen_identical.sum()), generator_only=int((~hit.full_gen_identical.astype(bool)).sum()),
                      rows_id_present_in_some_file_but_not_the_named_one=int(((R[f"{st}_id_anywhere_n"] > 0) & ~R[f"{st}_id_in_file"]).sum()), pilot_rows_nonunique_id=int((~R.official_id_unique.astype(bool)).sum()), pilot_rows_with_file_in_list=int((~R.official_id_unique.astype(bool) & R[f"{st}_file_in_list"]).sum()))
    rep["predicted_id_matches_in_official_samples"] = m2
    # 3-5. roles of the matched events of OUR side
    anyhit = R[[f"{st}_id_in_file" for st in streams]].any(axis=1); H = R[anyhit].copy()
    Hk = H.merge(cand, on=KEY + ["cand"], how="left", suffixes=("", "_m"))
    def roles(df):
        return dict(rows=int(len(df)), events=int(df[KEY].drop_duplicates().shape[0]), sp_preselected=int(df.sp_preselected_m.fillna(False).astype(bool).sum()) if "sp_preselected_m" in df else int(df.sp_preselected.fillna(False).astype(bool).sum()),
                    sp_fit=int((df.sp_nested_role.eq("fit")).sum()), sp_nested_validation=int((df.sp_nested_role.eq("nval")).sum()), sp_nested_test=int((df.sp_nested_role.eq("test")).sum()), sp_outer_holdout=int(df.sp_split.fillna("").astype(str).str.contains("hold|test").sum()),
                    in_any_sp_dataset=int(df[["in_numu_m", "in_other_m", "in_ncpi0_m", "in_nue_m"]].fillna(False).astype(bool).any(axis=1).sum()) if "in_numu_m" in df else int(df[["in_numu", "in_other", "in_ncpi0", "in_nue"]].fillna(False).astype(bool).any(axis=1).sum()),
                    upstream_numu_fit=int(df.up_numu_role_m.eq("fit").sum()) if "up_numu_role_m" in df else int(df.up_numu_role.eq("fit").sum()), upstream_numu_early_stop=int(df.up_numu_role_m.eq("early_stop").sum()) if "up_numu_role_m" in df else int(df.up_numu_role.eq("early_stop").sum()),
                    upstream_nue_fit=int(df.up_nue_role_m.eq("fit").sum()) if "up_nue_role_m" in df else int(df.up_nue_role.eq("fit").sum()), upstream_nue_early_stop=int(df.up_nue_role_m.eq("early_stop").sum()) if "up_nue_role_m" in df else int(df.up_nue_role.eq("early_stop").sum()),
                    dl_vertex_units_shared=int(df.dlvtx_training_status.fillna("").astype(str).str.contains("shared").sum()))
    rep["roles_of_our_events_with_a_predicted_match"] = roles(Hk) if len(Hk) else dict(rows=0)
    rep["roles_of_our_events_with_a_predicted_match"]["note"] = "columns sp_*, upstream_*, dl_* are those of OUR Aurora BNB event; a match with a role means that event (generated with the same GENIE interaction) was used in that role, NOT that the official event itself was"
    # 6. duplicates internal to each official sample
    rep["official_internal_duplicates_predicted"] = internal_duplicates(D, streams)
    rep["official_internal_duplicate_jobs"] = dict(jobs=int(len(D)), seed_groups=int(D.seed_generator.nunique()))
    # 7. what cannot be confirmed from bookkeeping
    rep["not_confirmable_from_bookkeeping"] = dict(rows_without_filter_uuid=int(R.filter_uuid.isna().sum()), rows_with_predicted_match_needing_truth_confirmation=int(len(H)),
                                                   cv_overlap="UNDETERMINED: official CV GEN-stage seeds were not retained; only a truth-content comparison or other provenance could settle it")
    # sanity of the ID prediction itself: does the predicted (run, subrun) exist in the named official file, and is the predicted event number within the file's range?
    san = {}
    for st, d in streams.items():
        e = d["events"]; rs = e.groupby("uuid").agg(runs=("run", lambda x: set(x)), subruns=("subrun", lambda x: set(x)), evmax=("event", "max")); f = R[R[f"{st}_file_in_list"]].join(rs, on="filter_uuid")
        ok = [(int(r.official_run) in r.runs) and (int(r.official_subrun) in r.subruns) for r in f.itertuples()]
        san[st] = dict(rows_with_file_in_list=int(len(f)), predicted_run_and_subrun_exist_in_that_file=int(sum(ok)), predicted_event_number_within_file_event_range=int((f.official_event <= f.evmax).sum()))
    rep["sanity_of_predicted_ids"] = san
    # candidate truth-positive rows (Aurora): do they have a predicted match?
    T = R[(R.truth_ncdelta_1g.astype(bool)) | (R.truth_cc_nue.astype(bool))]
    rep["aurora_truth_positive_candidates"] = dict(rows=int(len(T)), ncdelta_1g=int(T.truth_ncdelta_1g.astype(bool).sum()), cc_nue=int(T.truth_cc_nue.astype(bool).sum()), with_predicted_id_in_official_file=int(T[[f"{s}_id_in_file" for s in streams]].any(axis=1).sum()))
    # ledger (event level, restricted, OUTSIDE the repository)
    L = R[[c for c in R.columns if c in KEY + ["cand", "production", "filter_uuid", "official_run", "official_subrun", "official_event", "official_id_unique", "full_gen_identical", "truth_ncdelta_1g", "truth_cc_nue", "sp_split", "sp_nested_role", "up_numu_role", "up_nue_role"] or c.endswith(("_file_in_list", "_id_in_file", "_id_anywhere_n"))]]
    lp = led / "independence_exclusion_ledger_candidates_v1.parquet"; L.to_parquet(lp, index=False); os.chmod(lp, 0o600)
    nc, ne = m2["ncdeltarad"], m2["nuecc"]; cv = "UNDETERMINED_INDEPENDENCE"
    V = [
        ("official_gen2_ncdelta (EX_ncdeltarad)", "Aurora configL NC Delta (SP / upstream training)", "ESTABLISHED_DISJOINT_BY_CONFIGURATION", "declared production configuration: gsimple configL flux and deterministic linearMapping seeds vs dk2nu flux and clock-random seeds; evidence = recovered configurations and SAMPLED generation logs, NOT a complete log census; not re-verified on EAF; 823 seed VALUES coincide numerically but with different flux driver and inputs no event stream can be common"),
        ("official_gen2_ncdelta (EX_ncdeltarad)", "Aurora BNB (SP fit/val/holdout; Xuyang pools; DL units)", "NO_PREDICTED_MATCH" if nc["predicted_id_events_present_in_that_file"] == 0 else "PREDICTED_ID_MATCH_NEEDS_TRUTH", f"{int(nc['rows_with_filter_uuid'])} candidate rows with a filter file; {int(nc['rows_whose_filter_file_is_in_the_evaluation_list'])} in {int(nc['distinct_filter_files_in_list'])} files present in the NC Delta list; predicted IDs present: {int(nc['predicted_id_events_present_in_that_file'])}. A shared seed establishes only POTENTIAL generator identity (conditional on identical configuration and the same position in the sequence). Residuals: the event-level ID prediction is not independently validated (run/subrun only); 557 official GEN jobs have no readable seed; 240 candidate rows have no mapped filter file"),
        ("nuecc (EX_nuecc)", "Aurora configL nu_e CC (SP / upstream training)", "ESTABLISHED_DISJOINT_BY_CONFIGURATION", "same basis as NC Delta (flux driver and seed policy differ)"),
        ("nuecc (EX_nuecc)", "Aurora BNB (SP fit/val/holdout; Xuyang pools; DL units)", "PREDICTED_ID_MATCH_NEEDS_TRUTH" if ne["predicted_id_events_present_in_that_file"] else "NO_PREDICTED_MATCH", f"{int(ne['predicted_id_events_present_in_that_file'])} official events have a predicted ID present in the named filter file (all from fully GEN-identical jobs); this is a predicted identity from seeds and an unvalidated ID mapping; confirmation needs a truth-content comparison"),
        ("bnb_cv (CV)", "Aurora BNB", cv, "same GEN configuration; CV GEN-stage seeds were not retained; only a truth-content comparison or other provenance can settle it (Aurora's O(10) events in 495k is an estimate, not a measurement)"),
        ("bnb_cv (CV)", "Aurora configL NC Delta / nu_e CC", "ESTABLISHED_DISJOINT_BY_CONFIGURATION", "different flux driver and seed policy"),
        ("beam_off even-run", "upstream / SP beam-off training half (odd runs)", "ESTABLISHED_DISJOINT", "data files, no file in common; all 572 odd-run files excluded"),
        ("beam_off odd-run", "upstream / SP beam-off training half", "CONFIRMED_IDENTICAL_FILE", "558 staged files identical; 14 more odd-run files excluded by policy"),
    ]
    pd.DataFrame(V, columns=["official_sample", "compared_with", "verdict", "basis"]).to_csv(REPO / "tables/upstream_release/official_independence_verdicts_v2.csv", index=False)
    Path(a.out).write_text(json.dumps(rep, indent=1, default=str) + "\n"); print(json.dumps(rep, indent=1, default=str))


if __name__ == "__main__":
    main()
