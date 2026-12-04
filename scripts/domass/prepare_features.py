#!/usr/bin/env python3
"""Regenerate DOMASS training rows with v1 step-15 feature conventions.

Port of the original training-set builder (hgd:.../domain_assignment/step6_prepare_training.py,
Jan 2023), with the missing-evidence conventions restored to those of v1 step 15
(reference/v1_scripts/step15_prepare_domass.py), which is what the production model
`domass_epo29` (Nov 2022) was trained on and what DPAM v1/v2 feed it at inference:

  no DALI hit   : Dztile = Dqtile = 10, Drank = max_drank (>= 100, unscaled)
  no HH hit     : Hrank = max_hrank (>= 100, unscaled)
  no consensus  : Cdiff = -1 (and Cdiff is not capped)
  Ccov          : |H ∩ D query residues| / domain length
  ranks         : per-hit HHrank / Drank not capped at 100
  Cdiff         : DALI template residues mapped through ECOD_maps (as v1 does)

Labels are unchanged from the original: a (domain, ECOD template) row is True when the
template's T-group equals the T-group of the curated ECOD domain the DPAM domain matched
(step1/, >= 60% reciprocal overlap).

Inputs (copied from hgd, Oct 2022): step1/, step5/, hhsearch_hits/, dssp_results/,
ecod.latest.domains, step6_list.  ECOD_maps/ comes from the develop285 reference.

Output: one TSV per chunk: prot, domain, ecodnum, label, 13 features.
"""
import argparse
import os
import sys

import numpy as np


def get_resids(domain_range):
    resids = []
    for seg in domain_range.split(','):
        if '-' in seg:
            start, end = seg.split('-')
            resids.extend(range(int(start), int(end) + 1))
        else:
            resids.append(int(seg))
    return resids


def check_overlap(a, b):
    """a, b: sets of residues (same rule as the original: >= 50% of either)."""
    overlap = len(a & b)
    return overlap >= len(a) * 0.5 or overlap >= len(b) * 0.5


def load_ecod(path):
    ecod2tgroup, ecod2hgroup = {}, {}
    with open(path) as fp:
        for line in fp:
            if line[0] == '#':
                continue
            words = line.split()
            f = words[3].split('.')
            ecod2tgroup[words[0]] = '.'.join(f[:3])
            ecod2hgroup[words[0]] = '.'.join(f[:2])
    return ecod2tgroup, ecod2hgroup


_map_cache = {}


def ecod_map(maps_dir, ecodnum, stats):
    if ecodnum not in _map_cache:
        path = os.path.join(maps_dir, ecodnum + '.map')
        if os.path.exists(path):
            m = {}
            with open(path) as fp:
                for line in fp:
                    w = line.split()
                    m[int(w[0])] = int(w[1])
            _map_cache[ecodnum] = m
        else:
            _map_cache[ecodnum] = None
            stats['missing_map'] += 1
    return _map_cache[ecodnum]


def fmt(x, nd):
    return str(round(x, nd))


def process(prot, d, maps_dir, ecod2tgroup, ecod2hgroup, stats, out):
    res2sse = {}
    with open(f'{d}/dssp_results/{prot}.sse') as fp:
        for line in fp:
            w = line.split()
            res2sse[int(w[0])] = (w[2], w[3])

    domains = []
    with open(f'{d}/step1/{prot}.domains') as fp:
        for line in fp:
            w = line.split()
            tgroup, resids = w[0], get_resids(w[1])
            sse2count, sse2type, sses = {}, {}, []
            for res in resids:
                sse, sse_type = res2sse[res]
                if sse in sse2count:
                    sse2count[sse] += 1
                else:
                    sses.append(sse)
                    sse2count[sse] = 1
                    sse2type[sse] = sse_type
            helix = sum(1 for s in sses if sse2type[s] == 'H' and sse2count[s] >= 6)
            strand = sum(1 for s in sses if sse2type[s] == 'E' and sse2count[s] >= 3)
            domains.append([np.mean(resids), set(resids), helix, strand, tgroup, w[1]])
    domains.sort(key=lambda x: x[0])

    # HHsearch hits (v1: no per-hit cap on hrank; track max_hrank)
    HHhits, qres2hgroups, max_hrank = [], {}, 0
    with open(f'{d}/hhsearch_hits/{prot}.result') as fp:
        for countl, line in enumerate(fp):
            if not countl:
                continue
            w = line.split()
            ecodid = w[0]
            hgroup = ecod2hgroup[ecodid]
            hhprob = float(w[2]) / 100
            coverage = float(w[9])
            qresids, tresids = get_resids(w[11]), get_resids(w[12])
            for q in qresids:
                qres2hgroups.setdefault(q, set()).add(hgroup)
            hrank = np.mean([len(qres2hgroups[q]) for q in qresids])
            max_hrank = max(max_hrank, hrank)
            if len(qresids) != len(tresids):
                stats['hh_len_mismatch'] += 1
            else:
                HHhits.append([ecodid, hhprob, coverage, hrank / 10, qresids, tresids, set(qresids)])
    if max_hrank <= 100:
        max_hrank = 100

    # DALI hits (v1: map template residues via ECOD_maps; no per-hit cap; track max_drank)
    DALIhits, max_drank = [], 0
    with open(f'{d}/step5/{prot}.result') as fp:
        for countl, line in enumerate(fp):
            if not countl:
                continue
            w = line.split()
            ecodid = w[1]
            zscore = float(w[4]) / 10
            qscore, ztile, qtile = float(w[5]), float(w[6]), float(w[7])
            drank = float(w[8])
            max_drank = max(max_drank, drank)
            qresids = get_resids(w[9])
            raw_t = get_resids(w[10])
            m = ecod_map(maps_dir, ecodid, stats)
            if m is None:
                tresids = raw_t
            else:
                try:
                    tresids = [m[r] for r in raw_t]
                except KeyError:
                    stats['map_key_error'] += 1
                    tresids = raw_t
            if len(qresids) != len(tresids):
                stats['dali_len_mismatch'] += 1
            else:
                DALIhits.append([ecodid, zscore, qscore, ztile, qtile, drank / 10, qresids, tresids, set(qresids)])
    if max_drank <= 100:
        max_drank = 100

    for countd, dom in enumerate(domains):
        dname = 'D' + str(countd + 1)
        dres, dlen, dhel, dstr, dtg = dom[1], len(dom[1]), dom[2], dom[3], dom[4]

        Hbest = {}
        for e, p, c, r, q, t, qs_ in HHhits:
            if check_overlap(dres, qs_) and (e not in Hbest or p > Hbest[e][0]):
                Hbest[e] = [p, c, r, q, t]
        Dbest = {}
        for e, z, qs, zt, qt, r, q, t, qs_ in DALIhits:
            if check_overlap(dres, qs_) and (e not in Dbest or z > Dbest[e][0]):
                Dbest[e] = [z, qs, zt, qt, r, q, t]

        for e in set(Hbest) | set(Dbest):
            label = ecod2tgroup[e] == dtg
            if e in Hbest:
                Hprob, Hcov, Hrank, Hq, Ht = Hbest[e]
            else:
                Hprob, Hcov, Hrank = 0, 0, max_hrank
            if e in Dbest:
                Dz, Dq, Dzt, Dqt, Drank, Dqr, Dtr = Dbest[e]
            else:
                Dz, Dq, Dzt, Dqt, Drank = 0, 0, 10, 10, max_drank
            if e in Hbest and e in Dbest:
                Hmap = dict(zip(Hq, Ht))
                Dmap = dict(zip(Dqr, Dtr))
                C = set(Hq).intersection(set(Dqr))
                Ccov = len(C) / dlen
                diffs = [abs(Hmap[r] - Dmap[r]) for r in C]
                Cdiff = float(np.mean(diffs)) if diffs else -1
                stats['rows_both'] += 1
            else:
                Ccov, Cdiff = 0, -1
                stats['rows_hh_only' if e in Hbest else 'rows_dali_only'] += 1
            out.write('\t'.join([
                prot, dname, e, str(label), str(dlen), str(dhel), str(dstr),
                fmt(Hprob, 3), fmt(Hcov, 3), fmt(Hrank, 2), fmt(Dz, 3), fmt(Dq, 3),
                fmt(Dzt, 3), fmt(Dqt, 3), fmt(Drank, 2), fmt(Cdiff, 2), fmt(Ccov, 3)]) + '\n')


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--inputs', required=True, help='dir with step1/ step5/ hhsearch_hits/ dssp_results/')
    ap.add_argument('--maps', required=True, help='ECOD_maps/ directory (develop285 reference)')
    ap.add_argument('--out', required=True, help='output TSV')
    ap.add_argument('--chunk', type=int, default=0)
    ap.add_argument('--nchunks', type=int, default=1)
    args = ap.parse_args()

    ecod2tgroup, ecod2hgroup = load_ecod(os.path.join(args.inputs, 'ecod.latest.domains'))
    with open(os.path.join(args.inputs, 'step6_list')) as fp:
        prots = [l.split()[0] for l in fp if l.strip()]
    prots = prots[args.chunk::args.nchunks]

    from collections import Counter
    stats = Counter()
    tmp = args.out + '.tmp'
    with open(tmp, 'w') as out:
        for prot in prots:
            process(prot, args.inputs, args.maps, ecod2tgroup, ecod2hgroup, stats, out)
            stats['proteins'] += 1
    os.replace(tmp, args.out)
    print(dict(stats), file=sys.stderr)


if __name__ == '__main__':
    main()
