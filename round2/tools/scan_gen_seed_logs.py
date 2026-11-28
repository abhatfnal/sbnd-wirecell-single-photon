#!/usr/bin/env python3
"""Generator-seed cross-match between the official Gen2 GEN productions (read-only official production areas on Aurora) and our Aurora
training GEN jobs, from the NuRandomService end-of-job seed summaries in the GEN-stage message logs. DEVELOPMENT / PROVENANCE ONLY.

Reads only the last 8 KB of each GEN-stage messages log ("Summary of seeds computed by the NuRandomService": policy, master seed,
per-engine seeds). No artROOT file, no event, no evaluation sample content is opened.

Official layout (filter productions): <prod>/<6d>/<6d>/subrun_<n>/<job 3d>/messages.log = one GEN job (lar -c
prodgenie_corsika_proton_rockbox0p1_sbnd.fcl); the subrun directory's filter-gen-<uuid> job names the filtered output files
(<stage>-...-filter-gen-<uuid>_<stream>.root), so (production, filter uuid) maps an official file to its 100 GEN jobs.
Ours: BNB GEN logs <sbnd>/<gen_log>/messages_gen.log from the membership events table ('random' policy); configL samples
(NC Delta, nu_e CC) use linearMapping seeds already computed in the table (different flux driver: informational only).

Disclosure: the per-job parquet tables identify official production jobs and our training jobs: keep them in the work area or the
restricted transfer package. Use non-identifying LABELs (e.g. EX_A) so that --summary-json (aggregate counts) can be public; the
LABEL -> PATH map belongs only in the restricted package.

  python tools/scan_gen_seed_logs.py --official LABEL=PATH [--official ...] --events membership_events.parquet \
      --sbnd-root /lus/flare/projects/neutrinoGPU/abhat/sbnd --out-dir OUT --summary-json JSON [--workers 192] [--limit-subruns N]
"""
import argparse, concurrent.futures as cf, json, os, re, sys, time

import numpy as np
import pandas as pd

ROUND2 = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROUND2)
from sp_retrain import firewall  # noqa: E402

ALLOWED_OUTPUT = ['/lus/flare/projects/neutrinoGPU/abhat/sbnd']
ENGINES = ('.SBNDuBooNEDataDrivenNoiseService', 'corsika.gen', 'corsika.pois', 'generator', 'largeantcosmic', 'largeantnu')
COL = {'.SBNDuBooNEDataDrivenNoiseService': 'seed_noise', 'corsika.gen': 'seed_corsika_gen', 'corsika.pois': 'seed_corsika_pois',
       'generator': 'seed_generator', 'largeantcosmic': 'seed_largeantcosmic', 'largeantnu': 'seed_largeantnu'}
RE_POL = re.compile(r"Random policy: '([^']+)'")
RE_MASTER = re.compile(r'master seed: (\d+)')
RE_ENG = re.compile(r'^\s+(\d+)\s+\(same\)\s+(\S+)\s*$', re.M)
RE_HELPER = re.compile(r'Init HelperRandom with seed (\d+)')
RE_SEEDING = re.compile(r'Seeding \S+ engine "([^"]+)" with seed (\d+)')
SEEDING_COL = {'corsika:gen': 'seed_corsika_gen', 'corsika:pois': 'seed_corsika_pois', 'largeantcosmic:': 'seed_largeantcosmic',
               'largeantnu:': 'seed_largeantnu'}
RE_FILTER = re.compile(r'^filter-gen-([0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4})\.out')


def parse_tail(path, nbytes=8192):
    try:
        with open(path, 'rb') as f:
            f.seek(0, 2); n = f.tell(); f.seek(max(0, n - nbytes))
            txt = f.read().decode(errors='replace')
    except OSError:
        return None
    i = txt.rfind('Summary of seeds computed by the NuRandomService')
    if i < 0:
        return parse_head(path)
    blk = txt[i:i + 2000]
    out = dict(status='ok')
    m = RE_POL.search(blk); out['policy'] = m.group(1) if m else None
    m = RE_MASTER.search(blk); out['seed_master'] = int(m.group(1)) if m else -1
    for v, lab in RE_ENG.findall(blk):
        if lab in COL:
            out[COL[lab]] = int(v)
    return out


def parse_head(path, nbytes=32768):
    """Job killed before EndJob (no summary): the construction-time lines at the top of the log still give the engine seeds
    ('Init HelperRandom with seed N' = the GENIE 'generator' engine; 'Seeding <Engine> engine "<label>" with seed N'). The master
    seed and the noise-service seed are not printed there."""
    try:
        with open(path, 'rb') as f:
            txt = f.read(nbytes).decode(errors='replace')
    except OSError:
        return None
    out = dict(status='construction_only', policy=None, seed_master=-1)
    m = RE_HELPER.search(txt)
    if m:
        out['seed_generator'] = int(m.group(1))
    for lab, v in RE_SEEDING.findall(txt):
        if lab in SEEDING_COL:
            out[SEEDING_COL[lab]] = int(v)
    if 'seed_generator' not in out:
        out['status'] = 'no_seeds'
    return out


def rescan_row(r):
    o = parse_tail(os.path.join(r['subrun_dir'], r['job'], 'messages.log')) or dict(status='no_log')
    o.update(production=r['production'], subrun_dir=r['subrun_dir'], job=r['job'], filter_uuid=r['filter_uuid'])
    return o


def scan_subrun(args):
    label, sdir = args
    rows = []
    try:
        names = os.listdir(sdir)
    except OSError:
        return rows
    fu = None
    for n in names:
        m = RE_FILTER.match(n)
        if m:
            fu = m.group(1); break
    for n in sorted(names):
        if len(n) == 3 and n.isdigit():
            r = parse_tail(os.path.join(sdir, n, 'messages.log'))
            if r is None:
                r = dict(status='no_log')
            r.update(production=label, subrun_dir=sdir, job=n, filter_uuid=fu)
            rows.append(r)
    return rows


def official_subruns(label, root, limit=None):
    out = []
    for a in sorted(os.listdir(root)):
        if not (len(a) == 6 and a.isdigit()):
            continue
        for b in sorted(os.listdir(os.path.join(root, a))):
            p = os.path.join(root, a, b)
            if not os.path.isdir(p):
                continue
            for s in sorted(os.listdir(p)):
                if s.startswith('subrun_'):
                    out.append((label, os.path.join(p, s)))
                    if limit and len(out) >= limit:
                        return out
    return out


def scan_ours(args):
    sbnd, rel = args
    r = parse_tail(os.path.join(sbnd, rel, 'messages_gen.log'))
    if r is None:
        r = dict(status='no_log')
    r['gen_log'] = rel
    return r


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('--official', action='append', required=True, help='LABEL=PATH')
    for k in ('--events', '--sbnd-root', '--out-dir', '--summary-json'):
        ap.add_argument(k, required=True)
    ap.add_argument('--workers', type=int, default=192); ap.add_argument('--limit-subruns', type=int)
    ap.add_argument('--rescan-official', help='official_gen_seeds.parquet of an earlier run: re-parse only its rows without a seed summary')
    a = ap.parse_args()
    t0 = time.time()
    firewall.check_output_path(a.out_dir, ALLOWED_OUTPUT); os.makedirs(a.out_dir, exist_ok=True)
    # ---------------- official GEN jobs
    if a.rescan_official:
        O0 = pd.read_parquet(a.rescan_official)
        redo = O0[O0.status != 'ok']
        print('re-parsing %d official GEN logs without a seed summary' % len(redo), flush=True)
        with cf.ThreadPoolExecutor(a.workers) as ex:
            new = pd.DataFrame(list(ex.map(rescan_row, redo.to_dict('records'), chunksize=64)))
        O = pd.concat([O0[O0.status == 'ok'], new], ignore_index=True)
    else:
        tasks = []
        for spec in a.official:
            label, root = spec.split('=', 1)
            tasks += official_subruns(label, root, a.limit_subruns)
        print('official subrun dirs', len(tasks), flush=True)
        rows = []
        with cf.ThreadPoolExecutor(a.workers) as ex:
            for i, r in enumerate(ex.map(scan_subrun, tasks, chunksize=16)):
                rows += r
                if i % 2000 == 0:
                    print('  subruns %d / %d, GEN jobs %d, %.0f s' % (i, len(tasks), len(rows), time.time() - t0), flush=True)
        O = pd.DataFrame(rows)
    for c in list(COL.values()) + ['seed_master']:
        O[c] = O[c].fillna(-1).astype(np.int64) if c in O else -1
    O.to_parquet(os.path.join(a.out_dir, 'official_gen_seeds.parquet'), index=False)
    # ---------------- our training GEN jobs
    E = pd.read_parquet(a.events, columns=['sample', 'run', 'subrun', 'event', 'gen_production', 'gen_instance', 'gen_log', 'seed_gen_generator', 'seed_gen_master'])
    B = E[E['sample'] == 'wcl1116-aurora-bnb']
    logs = sorted(B.gen_log.dropna().unique())
    if a.limit_subruns:
        logs = logs[:a.limit_subruns]
    with cf.ThreadPoolExecutor(a.workers) as ex:
        R = pd.DataFrame(list(ex.map(scan_ours, [(a.sbnd_root, l) for l in logs], chunksize=64)))
    for c in list(COL.values()) + ['seed_master']:
        R[c] = R[c].fillna(-1).astype(np.int64) if c in R else -1
    ev = B.groupby('gen_log').agg(events=('event', 'size'), run=('run', 'first'), subrun=('subrun', 'first')).reset_index()
    R = R.merge(ev, on='gen_log', how='left')
    R.to_parquet(os.path.join(a.out_dir, 'ours_bnb_gen_seeds.parquet'), index=False)
    # ---------------- cross-match
    Ook = O[O.status.isin(['ok', 'construction_only']) & (O.seed_generator > 0)]
    Rok = R[(R.status == 'ok') & (R.seed_generator > 0)]
    mg = Rok.merge(Ook, on='seed_generator', suffixes=('_ours', '_official'))
    mm = Rok.merge(Ook[Ook.seed_master > 0], on='seed_master', suffixes=('_ours', '_official'))
    mg.to_parquet(os.path.join(a.out_dir, 'crossmatch_generator_seed.parquet'), index=False)
    cfg = E[E['sample'].isin(['wcl1116-aurora-ncdr', 'wcl1116-aurora-nuecc'])].drop_duplicates('gen_log')
    cval = cfg.merge(Ook[['seed_generator', 'production']], left_on='seed_gen_generator', right_on='seed_generator')
    dup_off = Ook.groupby('seed_generator').size()
    n_off, n_ours = len(Ook), len(Rok)
    summ = dict(
        label='OFFICIAL vs AURORA-TRAINING GEN SEED CROSS-MATCH (read-only logs; no artROOT or event content read) -- PROVENANCE ONLY',
        mechanism=("NuRandomService 'random' policy (nurandom v1_11_05 RandomPolicy.h): master = 1 + (system_clock ns since epoch) mod "
                   "900000000 unless masterSeed is configured; engine seeds = successive draws of std::default_random_engine(master) mapped "
                   "to [1, 900000000] in engine-registration order"),
        official=dict(productions={l: dict(gen_jobs=int((O.production == l).sum()), ok=int(((O.production == l) & (O.status == 'ok')).sum()),
                                           subruns=int(O.loc[O.production == l, 'subrun_dir'].nunique()),
                                           construction_only=int(((O.production == l) & (O.status == 'construction_only')).sum()),
                                           policies=O.loc[O.production == l, 'policy'].value_counts(dropna=False).to_dict())
                                   for l in O.production.unique()},
                      status=O.status.value_counts().to_dict(),
                      generator_seed_values_repeated_within_official=int((dup_off > 1).sum()),
                      gen_jobs_sharing_a_generator_seed_within_official=int(dup_off[dup_off > 1].sum())),
        ours_bnb=dict(gen_logs=len(R), status=R.status.value_counts().to_dict(), policies=R.policy.value_counts(dropna=False).to_dict()),
        crossmatch=dict(
            generator_seed_matches=len(mg), our_gen_jobs_matched=int(mg.gen_log.nunique()) if len(mg) else 0,
            our_events_in_matched_gen_jobs=int(mg.drop_duplicates('gen_log').events.sum()) if len(mg) else 0,
            official_subruns_matched=int(mg.subrun_dir.nunique()) if len(mg) else 0,
            master_seed_matches=len(mm), master_and_generator_both_match=int((mg.seed_master_ours == mg.seed_master_official).sum()) if len(mg) else 0,
            by_official_production=mg.production.value_counts().to_dict() if len(mg) else {},
            expected_if_uniform=n_off * n_ours / 9.0e8,
            note=('a generator-seed match between jobs with the same GEN configuration (same wrapper, flux files, engine set) gives the same '
                  'GENIE stream: the first min(n_ours, n_official) generated events are identical; whether such an event is in an official '
                  'EVALUATION file depends on the official stream filter and must be checked by EAF from the official file lists '
                  '(filter uuid in the file name) -- not done here')),
        configl_value_coincidences=dict(n=len(cval), note='configL (gsimple configL-v1 flux, linearMapping) vs official dk2nu GEN: a coincident '
                                        'seed VALUE does not give a common event stream (different flux driver and input files)'),
        wall_s=round(time.time() - t0, 1))
    json.dump(summ, open(a.summary_json, 'w'), indent=1, default=lambda o: o.item() if hasattr(o, 'item') else str(o))
    print(json.dumps(summ['crossmatch'], indent=1, default=str))


if __name__ == '__main__':
    main()
