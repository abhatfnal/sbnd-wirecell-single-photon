#!/usr/bin/env python
"""Build a RESTRICTED inventory of repository content that should not live in a future public software-only repository (event-level tables, selection outcomes, beam-off file identities, internal production
information) across ALL refs. READ-ONLY on Git: deletes nothing, rewrites nothing, pushes nothing. The inventory (paths, blobs, commits, branches) is written ONLY under --out-dir (outside Git, mode 600);
stdout and the optional --summary carry aggregate counts only (no paths, no identifiers).
    python scripts/repo_disclosure_inventory.py --out-dir $SP_DATA/restricted_membership [--summary agg.json]
"""
import argparse, collections, gzip, io, json, os, re, subprocess
from pathlib import Path
import pandas as pd

EVENT_COLS = {"run", "subrun", "evt", "event", "file_index", "ev", "rse", "run_id", "entry"}
OUTCOME_COLS = {"pass_final", "selected", "passes", "survive", "first_fail", "first_failure", "cum_n20br1", "n20br1", "in_final_selection", "pass"}
TRUTH_COLS = {"pdg", "nu_pdg", "m_pdg", "ccnc", "vtx_x", "vx", "t_np35", "category", "cat", "truth_category", "e_nu", "enu"}
_PF = Path(os.environ.get("SP_DISCLOSURE_PATTERNS", "")) if os.environ.get("SP_DISCLOSURE_PATTERNS") else None   # restricted, outside Git: one regex alternative per line (internal paths, personal/collaborator names)
INTERNAL = re.compile("|".join(l.strip() for l in _PF.read_text().splitlines() if l.strip())) if _PF and _PF.exists() else re.compile(r"(?!x)x")
BEAMOFF = re.compile(r"strmOffBeamLight|beam[-_]off.*(tsv|csv|txt)|EventBuilder\\d_.*run\\d+_")
BINARY_EVENT = {"npz", "npy", "parquet", "pkl", "root", "h5", "hdf5"}


def sh(*a, inp=None):
    return subprocess.run(a, capture_output=True, text=True, input=inp, stdin=subprocess.DEVNULL if inp is None else None).stdout


def header_of(raw: bytes, path: str):
    try:
        if path.endswith(".gz"): raw = gzip.decompress(raw)
        line = raw.split(b"\n", 1)[0].decode("utf-8", "ignore")
    except Exception: return []
    sep = "\t" if "\t" in line else ","; return [c.strip().strip('"').lower() for c in line.split(sep)]


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--out-dir", required=True); ap.add_argument("--summary"); a = ap.parse_args(); out = Path(a.out_dir); out.mkdir(parents=True, exist_ok=True); os.chmod(out, 0o700)
    refs = [r for r in sh("git", "for-each-ref", "--format=%(refname)", "refs/remotes", "refs/heads").split() if not r.endswith("/HEAD")]
    where = collections.defaultdict(set); blob_of = {}
    for r in refs:
        for l in sh("git", "ls-tree", "-r", "--long", r).splitlines():
            meta, path = l.split("\t", 1); mode, typ, obj, size = meta.split(); where[(path, obj)].add(r.replace("refs/remotes/origin/", "origin/").replace("refs/heads/", "local/")); blob_of[(path, obj)] = int(size)
    first = {}; cur = None
    for l in sh("git", "log", "--all", "--diff-filter=A", "--name-only", "--format=@@%H %aI").splitlines():
        if l.startswith("@@"): cur = l[2:].split()
        elif l.strip() and (l, cur[0]) not in first: first.setdefault(l, (cur[0][:10], cur[1][:10]))
    rows = []
    want = sorted({obj for (path, obj) in where if blob_of[(path, obj)] < 20_000_000 and path.rsplit(".", 1)[-1].lower() in ("csv", "tsv", "gz", "txt", "json", "md", "py", "sh", "pbs", "yaml", "yml", "cxx", "c", "h", "js", "ipynb")})
    proc = subprocess.run(["git", "cat-file", "--batch"], input=("\n".join(want) + "\n").encode(), capture_output=True).stdout; content = {}; pos = 0           # one git process for every text blob
    while pos < len(proc):
        nl = proc.index(b"\n", pos); hdr = proc[pos:nl].split(); size = int(hdr[2]); content[hdr[0].decode()] = proc[nl + 1: nl + 1 + size]; pos = nl + 1 + size + 1
    for (path, obj), brs in where.items():
        size = blob_of[(path, obj)]; ext = path.rsplit(".", 1)[-1].lower() if "." in path.rsplit("/", 1)[-1] else ""; cats = []
        raw = content.get(obj, b"")
        if ext in BINARY_EVENT: cats.append("binary_event_or_array_file")
        if raw and ext in ("csv", "tsv", "gz"):
            h = set(header_of(raw, path))
            if h & EVENT_COLS and len(raw) > 4000: cats.append("event_level_table")
            if (h & OUTCOME_COLS) and (h & EVENT_COLS): cats.append("selection_outcome_per_event")
            if (h & TRUTH_COLS) and (h & EVENT_COLS): cats.append("event_level_truth")
        txt = (gzip.decompress(raw) if (raw and path.endswith(".gz")) else raw).decode("utf-8", "ignore") if raw else ""
        if txt and BEAMOFF.search(txt) or BEAMOFF.search(path): cats.append("beam_off_file_identity")
        if txt and INTERNAL.search(txt): cats.append("internal_production_or_collaborator_info")
        if INTERNAL.search(path): cats.append("internal_path_in_filename")
        if cats:
            f = first.get(path, ("", "")); rows.append(dict(path=path, blob=obj[:12], size_bytes=size, categories=";".join(sorted(set(cats))), first_commit=f[0], first_commit_date=f[1], n_refs=len(brs), refs=";".join(sorted(brs))))
    df = pd.DataFrame(rows).sort_values(["categories", "path"]); p = out / "disclosure_inventory_v1.csv"; df.to_csv(p, index=False); os.chmod(p, 0o600)
    agg = dict(refs_scanned=len(refs), blobs_scanned=len(where), flagged_blobs=int(len(df)), flagged_unique_paths=int(df.path.nunique()), by_category={c: int(df.categories.str.contains(c).sum()) for c in ("binary_event_or_array_file", "event_level_table", "selection_outcome_per_event", "event_level_truth", "beam_off_file_identity", "internal_production_or_collaborator_info", "internal_path_in_filename")},
               flagged_on_origin_analysis_branches=int(df.refs.str.contains("origin/analysis/").sum()), flagged_on_origin_round2_branches=int(df.refs.str.contains("origin/round2/").sum()), flagged_on_origin_main=int(df.refs.str.contains("origin/main").sum()), distinct_introducing_commits=int(df.first_commit.nunique()))
    if a.summary: Path(a.summary).write_text(json.dumps(agg, indent=1) + "\n")
    print(json.dumps(agg, indent=1))


if __name__ == "__main__":
    main()
