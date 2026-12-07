#!/usr/bin/env python3
"""Shuffle DOMASS training rows and split them into 4 folds (port of step7_split_dataset.py).

The original shuffled all rows with an unseeded `random.shuffle` and cut 4 contiguous folds.
Rows from one protein can therefore land in different folds, as in the original.
We keep that behaviour, with a fixed seed. Pass --by-protein to split by protein instead,
which gives a stricter held-out estimate.

Output: fold_{1..4}.npz with X (float32, N x 13), y (int8), prot (str), ecod (str).
"""
import argparse
import glob
import os

import numpy as np


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--rows', required=True, help='glob of prepare_features.py chunk TSVs')
    ap.add_argument('--out', required=True)
    ap.add_argument('--seed', type=int, default=20221115)
    ap.add_argument('--by-protein', action='store_true')
    args = ap.parse_args()

    prots, ecods, labels, feats = [], [], [], []
    for path in sorted(glob.glob(args.rows)):
        with open(path) as fp:
            for line in fp:
                w = line.rstrip('\n').split('\t')
                prots.append(w[0])
                ecods.append(w[2])
                labels.append(w[3] == 'True')
                feats.append(w[4:17])
    X = np.asarray(feats, dtype=np.float32)
    y = np.asarray(labels, dtype=np.int8)
    prots = np.asarray(prots)
    ecods = np.asarray(ecods)
    n = len(y)
    print(f'rows {n}  positive {y.mean():.4f}  proteins {len(set(prots))}')

    rng = np.random.default_rng(args.seed)
    if args.by_protein:
        uniq = np.unique(prots)
        rng.shuffle(uniq)
        fold_of = {p: i % 4 for i, p in enumerate(uniq)}
        fold = np.array([fold_of[p] for p in prots])
    else:
        order = rng.permutation(n)
        size = n // 4 + 1
        fold = np.empty(n, dtype=int)
        for k in range(4):
            fold[order[k * size:(k + 1) * size]] = k

    os.makedirs(args.out, exist_ok=True)
    for k in range(4):
        m = fold == k
        idx = np.flatnonzero(m)
        idx = idx[rng.permutation(len(idx))]
        np.savez(os.path.join(args.out, f'fold_{k + 1}.npz'),
                 X=X[idx], y=y[idx], prot=prots[idx], ecod=ecods[idx])
        print(f'fold {k + 1}: {m.sum()} rows, positive {y[m].mean():.4f}')


if __name__ == '__main__':
    main()
