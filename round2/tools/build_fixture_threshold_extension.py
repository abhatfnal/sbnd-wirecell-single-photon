#!/usr/bin/env python3
"""Threshold extension v1 of the upstream_r4 development fixture: the ALREADY DOCUMENTED domain-A and domain-D development cut
vectors, their score conventions and the expected per-model / joint pass-fail decisions on the existing fixture SP rows.
DEVELOPMENT ONLY, for technical equivalence testing. Nothing is optimized, re-derived or chosen here.

Cut vectors (thresholds READ from committed records, never recomputed):
  A_LEGACY_HISTORICAL        inherited XMLs on domain A at the historical cuts (sp_retrain/legacy_control.LEGACY_CUT)   P1 "27.1 %"
  A_DEV_FIXED                domain-A development models at point A (upstream_domain_study_<mode>.json point_A_threshold)
                             (= A_DEV_RETRAINED_MATCHED: same boosters, same thresholds)                                  P1/P2 "44.0 %"
  D_DEV_RETRAINED_MATCHED    domain-D development models at the domain-A per-model signal efficiencies (retrained_at_eps) P2 "42.1 %"
  {A,D}_FRONT_{0.780,0.778,0.700}pct  grid maxima on nested validation (upstream_joint_comparison_<mode>.json)               P3 "48.2 / 48.0 / 48.7 %"
Score columns are the fixture's sp_predictions.parquet columns (domain-A vectors: *_legacy_xml_on_A / *_devA_on_A; domain-D:
*_devD_on_D). The domain-A front boosters (RETRAINED_*_A) are checked byte-identical to the fixture's domain-A models.

Cross-check: every fixture row that is a nested-validation or holdout row of the joint study is compared against the study's own
per-row scores (joint_rows_scores_<mode>.parquet): development scores bit-exact and every decision identical.

  python tools/build_fixture_threshold_extension.py --fixture F --joint-dir $U/joint --retrained-dir $U/domain \
      --studies-dir $SP_WORK/wcl1116_full_dev/studies --out OUT [--summary-json validation/upstream_r4/...json]
"""
import argparse, datetime, hashlib, json, os, shutil, subprocess, sys

import numpy as np
import pandas as pd

ROUND2 = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROUND2); sys.path.insert(0, os.path.join(ROUND2, 'tools'))
from sp_retrain import firewall, legacy_control as lc  # noqa: E402
import sp_operating_points as spo  # noqa: E402
from upstream_joint_comparison import model_domain  # noqa: E402

ORDER = spo.ORDER
KEY = ['sample', 'file_id', 'run', 'subrun', 'event', 'cand']
MODES = ('dv2_split_move', 'dv2_snap')
FRONTS = ('0.780', '0.778', '0.700')
ALLOWED_OUTPUT = ['/lus/flare/projects/neutrinoGPU/abhat/sbnd']
NAME = 'upstream_r4_dev_fixture_v1_thresholds_v1'
LABEL = ('HISTORICAL DEVELOPMENT THRESHOLDS FOR TECHNICAL EQUIVALENCE ONLY -- not an operating point, not a freeze, not for '
         'tuning, choosing or evaluating anything; DEV_DO_NOT_DEPLOY models')


def sha256(p):
    h = hashlib.sha256()
    with open(p, 'rb') as f:
        for b in iter(lambda: f.read(1 << 20), b''):
            h.update(b)
    return h.hexdigest()


def git(*args):
    return subprocess.run(['git', '-C', ROUND2] + list(args), capture_output=True, text=True, check=True).stdout.strip()


def rec(path):
    rel = os.path.relpath(path, ROUND2)
    return dict(file='round2/' + rel, sha256=sha256(path), last_commit=git('log', '-1', '--format=%H', '--', rel))


def vectors(mode, args):
    dj = os.path.join(ROUND2, 'validation', 'upstream_r4', 'upstream_domain_study_%s.json' % mode)
    cj = os.path.join(ROUND2, 'validation', 'upstream_r4', 'upstream_joint_comparison_%s.json' % mode)
    D, C = json.load(open(dj)), json.load(open(cj))
    if not all(v['exact'] for v in C['reproduction_of_domain_study'].values()):
        raise SystemExit('comparison JSON does not record an exact reproduction of the domain study')
    lc_src = os.path.join(ROUND2, 'sp_retrain', 'legacy_control.py')
    # domain-A front boosters must be the fixture's domain-A models (byte-identical)
    for m in ORDER:
        a = sha256(os.path.join(args.studies_dir, mode, m, 'FIT_BASELINE_%s_%s.json' % (m, mode)))
        r = sha256(os.path.join(args.retrained_dir, mode, 'RETRAINED_%s_%s_A.json' % (m, mode)))
        if a != r:
            raise SystemExit('RETRAINED_%s_%s_A differs from FIT_BASELINE: domain-A fronts are not covered by the fixture' % (m, mode))

    def ref(point):
        p = C['points'][point]
        o = {}
        for part in ('nval', 'holdout'):
            o[part] = {k: dict(k=p[part][k]['k'], n=p[part][k]['n'], rate=p[part][k]['rate']) for k in ('ncdr_signal', 'bnb_background')}
        return o

    col = dict(L='%s_legacy_xml_on_A', A='%s_devA_on_A', D='%s_devD_on_D')
    V = {}

    def add(name, thr, kind, source, comparison, point):
        V['%s__%s' % (mode, name)] = dict(
            mode=mode, name=name, thresholds={m: (None if thr[m] is None else float(thr[m])) for m in ORDER},
            thresholds_hex={m: (None if thr[m] is None else float(thr[m]).hex()) for m in ORDER},
            score_columns={m: col[kind] % m for m in ORDER}, threshold_source=source, comparison=comparison,
            documented_reference=ref(point))

    add('A_LEGACY_HISTORICAL', {m: lc.LEGACY_CUT[spo.CLF[m]] for m in ORDER}, 'L',
        dict(record=rec(lc_src), field='LEGACY_CUT'), 'P1 (inherited XMLs, historical cuts)', 'A_LEGACY_HISTORICAL')
    add('A_DEV_FIXED', {m: D['models'][m]['point_A_threshold'] for m in ORDER}, 'A',
        dict(record=rec(dj), field="models[m]['point_A_threshold']"), 'P1 / P2 point A (identical to A_DEV_RETRAINED_MATCHED)', 'A_DEV_FIXED')
    add('D_DEV_RETRAINED_MATCHED', {m: D['models'][m]['domains'][model_domain(m, 'D')]['nval']['retrained_at_eps']['threshold'] for m in ORDER}, 'D',
        dict(record=rec(dj), field="models[m]['domains'][B for numu/other, C for ncpi0, A for nue]['nval']['retrained_at_eps']['threshold']"),
        'P2 (each SP model retrained in its domain at the domain-A per-model signal efficiency; SP nue = the domain-A model)',
        'D_DEV_RETRAINED_MATCHED')
    for d, kind in (('A', 'A'), ('D', 'D')):
        for f in FRONTS:
            pt = '%s_FRONT_%spct' % (d, f)
            add(pt, C['points'][pt]['thresholds'], kind, dict(record=rec(cj), field="points['%s']['thresholds']" % pt),
                'P3 grid maximum on NESTED VALIDATION at BNB acceptance <= %s %% (an optimization diagnostic of the development study)' % f, pt)
    return V


def decide(pred, vec):
    out, joint = {}, np.ones(len(pred), bool)
    for m in ORDER:
        t = vec['thresholds'][m]
        p = pred[vec['score_columns'][m]].to_numpy(np.float64) > (-np.inf if t is None else t)
        out['pass_%s' % m] = p
        joint &= p
    out['pass_joint'] = joint
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    for k in ('--fixture', '--joint-dir', '--retrained-dir', '--studies-dir', '--out'):
        ap.add_argument(k, required=True)
    ap.add_argument('--summary-json')
    a = ap.parse_args()
    firewall.check_output_path(a.out, ALLOWED_OUTPUT)
    if os.path.exists(a.out):
        raise SystemExit('output exists (the extension is immutable once written): %s' % a.out)
    man = json.load(open(os.path.join(a.fixture, 'FIXTURE_MANIFEST.json')))
    V = {}
    for mode in MODES:
        V.update(vectors(mode, a))
    J = {mode: pd.read_parquet(os.path.join(a.joint_dir, mode, 'joint_rows_scores_%s.parquet' % mode)) for mode in MODES}
    for mode in MODES:
        for c in ('run', 'subrun', 'event', 'cand'):
            J[mode][c] = J[mode][c].astype(np.int64)
    cases, xcheck, tags_total = [], {}, {}
    for case in man['cases']:
        if not case.get('sp_rows'):
            continue
        cdir = os.path.join(a.fixture, case['dir'])
        R = pd.read_parquet(os.path.join(cdir, 'sp_rows.parquet'))
        P = pd.read_parquet(os.path.join(cdir, 'sp_predictions.parquet'))
        for X in (R, P):
            for c in ('run', 'subrun', 'event', 'cand'):
                X[c] = X[c].astype(np.int64)
        M = R[KEY + ['role']].merge(P, on=KEY, how='inner', validate='one_to_one')
        if len(M) != len(R) or len(M) != len(P):
            raise SystemExit('%s: sp_rows / sp_predictions do not join one to one' % case['dir'])
        # conventions of the stored predictions
        for m in ORDER:
            for dom, cols in (('A', ('%s_legacy_xml_on_A' % m, '%s_devA_on_A' % m)), ('D', ('%s_devD_on_D' % m,))):
                fin = M['%s_finite_inputs_%s' % (m, dom)].to_numpy(bool)
                for c in cols:
                    s = M[c].to_numpy(np.float64)
                    bad = -999.0 if 'legacy' in c else -np.inf
                    if not (np.isfinite(s[fin]).all() and (s[~fin] == bad).all()):
                        raise SystemExit('%s %s: stored non-finite convention violated' % (case['dir'], c))
        nue_same = bool((M['nue_devA_on_A'].to_numpy() == M['nue_devD_on_D'].to_numpy()).all())
        E = M[KEY + ['role']].copy()
        tags = {}
        mode = case['mode']
        for name, vec in V.items():
            if vec['mode'] != mode:
                continue
            got = decide(M, vec)
            for c, v in got.items():
                E['%s__%s' % (vec['name'], c)] = v
            # edge tags: decisions that a float32-rounded threshold would flip; exact ties; non-finite rows
            fl = np.zeros(len(M), bool); tie = np.zeros(len(M), bool)
            for m in ORDER:
                t = vec['thresholds'][m]
                if t is None:
                    continue
                s = M[vec['score_columns'][m]].to_numpy(np.float64)
                fl |= (s > t) != (s > float(np.float32(t)))
                tie |= s == t
            tags['%s__f32_threshold_flip' % vec['name']] = int(fl.sum())
            tags['%s__score_equals_threshold' % vec['name']] = int(tie.sum())
            tags['%s__joint_pass' % vec['name']] = int(got['pass_joint'].sum())
        nfA = ~np.logical_and.reduce([M['%s_finite_inputs_A' % m].to_numpy(bool) for m in ORDER])
        nfD = ~np.logical_and.reduce([M['%s_finite_inputs_D' % m].to_numpy(bool) for m in ORDER])
        tags['rows_with_nonfinite_input_A'] = int(nfA.sum()); tags['rows_with_nonfinite_input_D'] = int(nfD.sum())
        tags['nue_devD_equals_devA_all_rows'] = nue_same
        # cross-check with the joint study's per-row scores (nested validation + holdout rows only)
        Q = M.merge(J[mode], on=KEY, how='inner', validate='one_to_one', suffixes=('', '_j'))
        xc = dict(rows_in_study=len(Q), rows_not_in_study_by_role=M.loc[~M.set_index(KEY).index.isin(Q.set_index(KEY).index), 'role'].value_counts().to_dict())
        if len(Q):
            if not (Q['role'] == Q['role_j']).all():
                raise SystemExit('%s: role differs from the joint study' % case['dir'])
            for m in ORDER:
                for mine, theirs in (('%s_devA_on_A' % m, 'F_%s_A' % m), ('%s_devA_on_A' % m, 'R_%s_A' % m), ('%s_devD_on_D' % m, 'R_%s_D' % m)):
                    n = int((Q[mine].to_numpy(np.float32) != Q[theirs].to_numpy(np.float32)).sum())
                    if n:
                        raise SystemExit('%s: %s != study %s on %d rows' % (case['dir'], mine, theirs, n))
                n = int((Q['%s_legacy_xml_on_A' % m].to_numpy(np.float64).astype(np.float32) != Q['L_%s_A' % m].to_numpy(np.float32)).sum())
                if n:
                    raise SystemExit('%s: legacy %s != study (float32) on %d rows' % (case['dir'], m, n))
            S = pd.DataFrame({('%s_legacy_xml_on_A' % m): Q['L_%s_A' % m].to_numpy(np.float64) for m in ORDER})
            for m in ORDER:
                S['%s_devA_on_A' % m] = Q['R_%s_A' % m].to_numpy(np.float64); S['%s_devD_on_D' % m] = Q['R_%s_D' % m].to_numpy(np.float64)
            Eq = E.merge(Q[KEY], on=KEY, how='inner')
            Mq = M.merge(Q[KEY], on=KEY, how='inner')
            diff = {}
            for name, vec in V.items():
                if vec['mode'] != mode:
                    continue
                got = decide(S, vec); mine = decide(Mq, vec)
                for c in got:
                    n = int((got[c] != mine[c]).sum())
                    if n:
                        diff['%s__%s' % (vec['name'], c)] = n
            xc['decisions_differing_from_study_scores'] = diff
            if any(not k.startswith('A_LEGACY') for k in diff):
                raise SystemExit('%s: development decisions differ from the study: %s' % (case['dir'], diff))
        xcheck[case['dir']] = xc
        od = os.path.join(a.out, case['dir']); os.makedirs(od, exist_ok=True)
        E.to_parquet(os.path.join(od, 'expected_decisions.parquet'), index=False)
        cases.append(dict(dir=case['dir'], part=case['part'], sample=case['sample'], mode=mode, rows=len(E),
                          roles=E.role.value_counts().to_dict(), tags=tags))
        for k, v in tags.items():
            if isinstance(v, int) and not isinstance(v, bool):
                tags_total[k] = tags_total.get(k, 0) + v
    conventions = dict(
        decision='pass_<model> = float64(score) > float64(threshold), strictly greater; joint pass = AND over numu, other, ncpi0, nue (production order)',
        threshold_precision='thresholds are float64 (midpoints between ranked float32 scores, set historically on nested-validation signal rows); '
                            'use the exact value (thresholds_hex); rounding a threshold to float32 flips the decisions counted in tags *__f32_threshold_flip',
        no_cut='a null threshold means no cut on that model (-inf); not used by any vector here',
        scores=dict(legacy='<model>_legacy_xml_on_A: inherited single_photon_<model> TMVA XML on domain-A features (float64); -999 when any input of '
                           'that model is non-finite (float64 or float32)',
                    dev='<model>_devA_on_A / <model>_devD_on_D: xgboost output_margin (float32) of the DEV_DO_NOT_DEPLOY boosters in the fixture '
                        '(inputs NaN/+-inf -> 0, then float32); -inf when any input of that model is non-finite',
                    nonfinite='rows with a non-finite input fail every cut of that model (-999 and -inf are below every threshold here)'),
        domain_D='domain-D vectors use *_devD_on_D for all four models; SP nue is the domain-A model (no upstream inputs), so nue_devD_on_D == '
                 'nue_devA_on_A on every fixture row',
        rows='every SP-preselected fixture row regardless of role (fit / early-stop / nested validation / holdout); the role column is carried '
             'for reference only; decisions on these few rows are NOT efficiencies')
    cv = dict(name=NAME, label=LABEL, created_utc=datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'),
              authorization='Avinay Bhat, 2026-11-28: compact fixture extension with the existing documented domain-A / domain-D development cut '
                            'vectors; no new thresholds, no operating point; technical equivalence only',
              fixture=man['name'], fixture_manifest_sha256=sha256(os.path.join(a.fixture, 'FIXTURE_MANIFEST.json')),
              repository=dict(branch=git('rev-parse', '--abbrev-ref', 'HEAD'), head=git('rev-parse', 'HEAD')),
              order=list(ORDER), conventions=conventions, vectors=V, cases=cases)
    json.dump(cv, open(os.path.join(a.out, 'cut_vectors_v1.json'), 'w'), indent=1)
    shutil.copy2(os.path.join(ROUND2, 'tools', 'check_sp_decisions_fixture.py'), os.path.join(a.out, 'check_sp_decisions_fixture.py'))
    summary = dict(name=NAME, label=LABEL, fixture=man['name'], repository=cv['repository'], vectors={k: dict(thresholds=v['thresholds'],
                   score_columns=v['score_columns'], comparison=v['comparison'], documented_reference=v['documented_reference']) for k, v in V.items()},
                   cases=[dict(dir=c['dir'], rows=c['rows'], roles=c['roles']) for c in cases], tags_total=tags_total,
                   cross_check_with_joint_study=xcheck, cut_vectors_sha256=sha256(os.path.join(a.out, 'cut_vectors_v1.json')))
    if a.summary_json:
        json.dump(summary, open(a.summary_json, 'w'), indent=1)
    print(json.dumps(dict(cases=len(cases), rows=sum(c['rows'] for c in cases), vectors=len(V), tags_total=tags_total), indent=1))


if __name__ == '__main__':
    main()
