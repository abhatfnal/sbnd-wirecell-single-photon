#!/usr/bin/env python3
"""Standalone check of the SP cut decisions of the upstream_r4 development fixture (threshold extension v1).

Needs numpy and pandas only (no Aurora framework). It reads the cut vectors (cut_vectors_v1.json) and the expected decisions of
the extension, takes SP predictions from the fixture (default) or from your own implementation, applies every cut vector and
compares each per-model and joint pass/fail decision exactly.

  python check_sp_decisions_fixture.py EXT_DIR FIXTURE_DIR [--predictions-root DIR] [--part all|mc|beamoff_restricted]

--predictions-root: a directory tree with <part>/cases/<sample>/<mode>/sp_predictions.parquet in the fixture's column layout
(sample, file_id, run, subrun, event, cand, <model>_legacy_xml_on_A, <model>_devA_on_A, <model>_devD_on_D). Default: FIXTURE_DIR.

Conventions (also in cut_vectors_v1.json 'conventions'):
  * pass_<model> = float64(score) > float64(threshold); strictly greater; never round the threshold to float32.
  * joint pass = AND over (numu, other, ncpi0, nue).
  * a threshold of null means "no cut on this model" (-inf); rows whose score is -inf / -999 (a non-finite input) still fail.

These are HISTORICAL DEVELOPMENT thresholds for technical equivalence only: not an operating point, not for evaluation.
Exit code 0 and "ok": true only when every decision matches.
"""
import argparse, json, os, sys

import numpy as np
import pandas as pd

KEY = ['sample', 'file_id', 'run', 'subrun', 'event', 'cand']
ORDER = ('numu', 'other', 'ncpi0', 'nue')


def decide(pred, vec):
    out = {}
    joint = np.ones(len(pred), bool)
    for m in ORDER:
        t = vec['thresholds'][m]
        s = pred[vec['score_columns'][m]].to_numpy(np.float64)
        p = s > (-np.inf if t is None else float.fromhex(vec['thresholds_hex'][m]))
        out['pass_%s' % m] = p
        joint &= p
    out['pass_joint'] = joint
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('ext'); ap.add_argument('fixture')
    ap.add_argument('--predictions-root'); ap.add_argument('--part', default='all', choices=['all', 'mc', 'beamoff_restricted'])
    a = ap.parse_args()
    cv = json.load(open(os.path.join(a.ext, 'cut_vectors_v1.json')))
    for name, vec in cv['vectors'].items():
        for m in ORDER:
            t = vec['thresholds'][m]
            if t is not None and float.fromhex(vec['thresholds_hex'][m]) != t:
                raise SystemExit('%s %s: decimal and hex thresholds differ' % (name, m))
    root = a.predictions_root or a.fixture
    report, ok = [], True
    for case in cv['cases']:
        if a.part != 'all' and case['part'] != a.part:
            continue
        exp_path = os.path.join(a.ext, case['dir'], 'expected_decisions.parquet')
        pred_path = os.path.join(root, case['dir'], 'sp_predictions.parquet')
        if not os.path.exists(exp_path) or not os.path.exists(pred_path):
            report.append(dict(case=case['dir'], skipped='part not present')); continue
        E = pd.read_parquet(exp_path)
        P = pd.read_parquet(pred_path)
        for c in ('run', 'subrun', 'event', 'cand'):
            E[c] = E[c].astype(np.int64); P[c] = P[c].astype(np.int64)
        J = E[KEY].merge(P, on=KEY, how='left', validate='one_to_one', indicator=True)
        missing = int((J['_merge'] != 'both').sum())
        if missing:
            report.append(dict(case=case['dir'], ok=False, rows=len(E), rows_without_prediction=missing)); ok = False; continue
        mism = {}
        for name, vec in cv['vectors'].items():
            if case['mode'] != vec['mode']:
                continue
            got = decide(J, vec)
            for col, v in got.items():
                e = E['%s__%s' % (vec['name'], col)].to_numpy(bool)
                n = int((v != e).sum())
                if n:
                    mism['%s__%s' % (vec['name'], col)] = n
        c_ok = not mism
        ok &= c_ok
        report.append(dict(case=case['dir'], ok=c_ok, rows=len(E), decisions_compared=int(len(E) * 5 * sum(v['mode'] == case['mode'] for v in cv['vectors'].values())),
                           mismatching=mism))
    out = dict(extension=cv['name'], fixture=cv['fixture'], cases=report, ok=bool(ok and any(r.get('ok') for r in report)))
    print(json.dumps(out, indent=1))
    sys.exit(0 if out['ok'] else 1)


if __name__ == '__main__':
    main()
