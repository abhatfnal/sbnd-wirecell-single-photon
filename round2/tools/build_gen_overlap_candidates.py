#!/usr/bin/env python3
"""EAF hand-off table of POSSIBLE generator-identical events between our Aurora BNB training sample and the official Gen2 May 2026
exclusive (EX) productions, from the GEN-seed cross-match (tools/scan_gen_seed_logs.py). PROVENANCE ONLY; nothing official is
opened beyond the matched GEN jobs' wrapper FCL (read-only, for its source.firstRun / firstSubRun / firstEvent).

A generator-seed match between jobs with the identical GEN configuration means: GEN event k of our job (our wrapper firstEvent = 1,
so k = our event number) has the same GENIE neutrino interaction as GEN event k of the official job, i.e. official ID
(firstRun, firstSubRun, firstEvent + k - 1), for k <= min(our nevts = 10, official nevts). If the official stream filter
(NCDeltaRadiative, ccnue, ...) passed that event it is in the official stream file filter-gen-<filter_uuid>_<stream> and, if that
file is in the SAM sample, in the official EVALUATION sample. Only EAF can check the last two steps (official lists / files).

Rows: one per (match, our event that exists in our BNB sample), with our identity, SP roles, upstream roles, the candidate-level
truth of our event (partner pdg / ccnc / energy / SP category) and the predicted official ID.

Disclosure: the per-event table (--out) and the per-row JSON (--restricted-json) identify training events and official events and
belong ONLY in the restricted transfer package (FNAL/ALCF, never public). --summary-json is aggregate-only (counts), with the
production labels replaced by --public-label OLD=NEW, and is the only output meant for the public repository.

  python tools/build_gen_overlap_candidates.py --crossmatch $U/gen_seeds/crossmatch_generator_seed.parquet \
      --events $U/membership/dv2_split_move/membership_events.parquet --cands $W/wcl1116_dev_tables/dv2_split_move/cands_wcl1116-aurora-bnb_dev.parquet \
      --membership $U/membership/dv2_split_move/membership_candidates_dv2_split_move.parquet --out OUT.parquet \
      --official-nevts LABEL=N [...] [--nonunique-id-label LABEL] [--public-label LABEL=PUBLIC ...] \
      --restricted-json RESTRICTED.json --summary-json PUBLIC.json
"""
import argparse, json, os, re, sys

import numpy as np
import pandas as pd

ROUND2 = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROUND2)
from sp_retrain import firewall  # noqa: E402

ALLOWED_OUTPUT = ['/lus/flare/projects/neutrinoGPU/abhat/sbnd']
OUR_NEVTS = 10
RE_SRC = {k: re.compile(r'^source\.%s:\s*(\d+)' % k, re.M) for k in ('firstRun', 'firstSubRun', 'firstEvent')}
STREAMS = ('ncdeltarad', 'nuecc')


def wrapper_ids(job_dir):
    try:
        txt = open(os.path.join(job_dir, 'prodgenie_corsika_proton_rockbox0p1_sbnd.fcl')).read()
    except OSError:
        return dict(firstRun=-1, firstSubRun=-1, firstEvent=-1)
    return {k: int(r.search(txt).group(1)) if r.search(txt) else -1 for k, r in RE_SRC.items()}


def stream_file(subrun_dir, fu, s):
    if not isinstance(fu, str):
        return None
    p = subrun_dir.rstrip('/').split('/')
    return os.path.exists(os.path.join('/'.join(p[:-3]), s, 'reco1', p[-3], p[-2], 'reco1-detsim-g4-filter-gen-%s_%s.root' % (fu, s)))


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    for k in ('--crossmatch', '--events', '--cands', '--membership', '--out', '--summary-json', '--restricted-json'):
        ap.add_argument(k, required=True)
    ap.add_argument('--official-nevts', action='append', required=True, help='LABEL=N generated events per official GEN job')
    ap.add_argument('--nonunique-id-label', action='append', default=[], help='official production whose GEN jobs share run/subrun/event IDs')
    ap.add_argument('--public-label', action='append', default=[], help='LABEL=PUBLIC label used in the public summary')
    a = ap.parse_args()
    for p in (a.out, a.restricted_json, a.summary_json):
        firewall.check_output_path(p, ALLOWED_OUTPUT)
    nevts = {k: int(v) for k, v in (x.split('=', 1) for x in a.official_nevts)}
    pub = dict(x.split('=', 1) for x in a.public_label)
    X = pd.read_parquet(a.crossmatch)
    ids = pd.DataFrame([wrapper_ids(os.path.join(r.subrun_dir, r.job)) for r in X.itertuples()])
    X = pd.concat([X.reset_index(drop=True), ids], axis=1)
    for s in STREAMS:
        X['official_has_%s_reco1' % s] = [stream_file(r.subrun_dir, r.filter_uuid, s) for r in X.itertuples()]
    E = pd.read_parquet(a.events, columns=['file_id', 'run', 'subrun', 'event', 'sample', 'gen_log', 'sp_split', 'sp_nested_role', 'xn_split_v11'])
    E = E[E['sample'] == 'wcl1116-aurora-bnb'].copy()
    for c in ('run', 'subrun', 'event'):
        E[c] = E[c].astype(np.int64)
    keep = ['gen_log', 'seed_generator', 'seed_master_ours', 'seed_master_official', 'status_official', 'production', 'subrun_dir', 'job',
            'filter_uuid', 'firstRun', 'firstSubRun', 'firstEvent'] + ['official_has_%s_reco1' % s for s in STREAMS]
    T = E.merge(X[keep], on='gen_log', how='inner')
    T['gen_event_k'] = T['event']                                  # our wrapper: source.firstEvent = 1
    if set(T.production) - set(nevts):
        raise SystemExit('no --official-nevts for %s' % sorted(set(T.production) - set(nevts)))
    T['within_common_stream'] = T.gen_event_k <= np.minimum(OUR_NEVTS, T.production.map(nevts))
    T['official_run'] = T.firstRun
    T['official_subrun'] = T.firstSubRun
    T['official_event'] = np.where(T.firstEvent > 0, T.firstEvent + T.gen_event_k - 1, -1)
    T['official_id_unique'] = ~T.production.isin(a.nonunique_id_label)   # e.g. a pilot that ran every job as run 1 / subrun 0
    T['full_gen_identical'] = T.seed_master_ours == T.seed_master_official   # master match: every engine (incl. CORSIKA, G4) identical
    C = pd.read_parquet(a.cands, columns=['file_id', 'run', 'subrun', 'event', 'cand', 'm_pdg', 'm_ccnc', 'm_E', 'm_vx', 'm_vy', 'm_vz',
                                          'm_sp_category', 'm_sp_signal', 'is_placeholder'])
    for c in ('run', 'subrun', 'event'):
        C[c] = C[c].astype(np.int64)
    M = pd.read_parquet(a.membership)
    mcols = [c for c in ('file_id', 'run', 'subrun', 'event', 'cand', 'sp_preselected', 'in_numu', 'in_other', 'in_ncpi0', 'in_nue',
                                 'up_numu_role', 'up_nue_role') if c in M.columns]
    M = M[M['sample'] == 'wcl1116-aurora-bnb'][mcols] if 'sample' in M.columns else M[mcols]
    for c in ('run', 'subrun', 'event', 'cand'):
        M[c] = M[c].astype(np.int64)
    C = C.merge(M, on=['file_id', 'run', 'subrun', 'event', 'cand'], how='left')
    TC = T.merge(C, on=['file_id', 'run', 'subrun', 'event'], how='left')
    TC['truth_ncdelta_1g'] = TC.m_sp_category == 'NCDelta_1g'
    TC['truth_cc_nue'] = (TC.m_pdg.abs() == 12) & (TC.m_ccnc == 0)
    TC.to_parquet(a.out, index=False)
    ev = TC.drop_duplicates(['file_id', 'run', 'subrun', 'event'])
    pos = TC[TC.truth_ncdelta_1g | TC.truth_cc_nue]
    summ = dict(
        label='POSSIBLE GENERATOR-IDENTICAL EVENTS, Aurora BNB training vs official May 2026 EX GEN (seed cross-match) -- EAF to check '
              'membership in the official evaluation lists; nothing official was opened here',
        matched_gen_jobs=int(X.gen_log.nunique()), our_events_in_matched_jobs=int(len(ev)),
        our_events_within_common_stream=int(ev.within_common_stream.sum()),
        our_events_full_gen_identical=int(ev.full_gen_identical.sum()),
        our_events_with_sp_candidates=int(TC.dropna(subset=['cand']).drop_duplicates(['file_id', 'run', 'subrun', 'event']).shape[0]),
        by_official_production={pub.get(k, k): v for k, v in ev.production.value_counts().to_dict().items()},
        official_subruns_with_stream_reco1={s: int(X.drop_duplicates('subrun_dir')['official_has_%s_reco1' % s].fillna(False).sum()) for s in STREAMS},
        official_subruns_matched=int(X.subrun_dir.nunique()),
        truth_positive_candidates=dict(
            ncdelta_1g=int(pos.truth_ncdelta_1g.sum()), cc_nue=int(pos.truth_cc_nue.sum()),
            rows=[{k: (v.item() if hasattr(v, 'item') else v) for k, v in r.items()} for r in pos[[
                'run', 'subrun', 'event', 'cand', 'm_pdg', 'm_ccnc', 'm_E', 'm_sp_category', 'sp_preselected', 'in_numu', 'in_other', 'in_ncpi0',
                'in_nue', 'sp_nested_role', 'xn_split_v11', 'up_numu_role',
                'up_nue_role', 'production', 'filter_uuid', 'official_run', 'official_subrun', 'official_event', 'official_id_unique',
                'full_gen_identical', 'official_has_ncdeltarad_reco1', 'official_has_nuecc_reco1']].to_dict('records')]),
        caveat=('truth here is the SP candidate partner of OUR event; the official filters act on every MC neutrino of the event and use '
                'their own definitions (NCDeltaRadiative module, sbnd_ccnue_filter), so EAF should check every predicted official ID of '
                'the matched jobs, not only the truth-positive rows'))
    dflt = lambda o: o.item() if hasattr(o, 'item') else str(o)  # noqa: E731
    json.dump(dict(summ, restricted='RESTRICTED: identifies training and official events -- FNAL/ALCF only, never public'),
              open(a.restricted_json, 'w'), indent=1, default=dflt)
    tp = pos.assign(stream_file=np.where(pos.truth_ncdelta_1g, pos.official_has_ncdeltarad_reco1, pos.official_has_nuecc_reco1))
    public = {k: v for k, v in summ.items() if k != 'truth_positive_candidates'}
    public['label'] = summ['label'] + ' -- PUBLIC AGGREGATE (event-level rows only in the restricted package)'
    public['truth_positive_candidates'] = dict(
        ncdelta_1g=int(pos.truth_ncdelta_1g.sum()), cc_nue=int(pos.truth_cc_nue.sum()),
        ncdelta_1g_in_subruns_with_stream_file=int((tp.truth_ncdelta_1g & (tp.stream_file == True)).sum()),  # noqa: E712
        cc_nue_in_subruns_with_stream_file=int((tp.truth_cc_nue & (tp.stream_file == True)).sum()),  # noqa: E712
        ncdelta_1g_sp_fit_rows_with_stream_file=int((tp.truth_ncdelta_1g & (tp.stream_file == True) & (tp.sp_nested_role == 'fit')).sum()),  # noqa: E712
        provisional=('candidate-level truth only; NOT an upper bound on the overlap with the official evaluation samples until EAF '
                     'completes the full predicted-ID membership lookup'))
    json.dump(public, open(a.summary_json, 'w'), indent=1, default=dflt)
    print(json.dumps(public, indent=1, default=str))


if __name__ == '__main__':
    main()
