#!/usr/bin/env python3
"""Score DOMASS checkpoints on held-out folds and compare them with the production model.

For each checkpoint: mean cross-entropy, accuracy at 0.5, AUROC, and expected calibration
error (10 bins). With --reference: Pearson r of P(correct), mean |dP|, and agreement of the
step-17 decision (P >= 0.6).

Forward pass in numpy from the checkpoint weights (dense/*, dense_1/*), identical to
inference in dpam/steps/step16_run_domass.py.
"""
import argparse
import os

import numpy as np


def load_weights(ckpt):
    import tensorflow as tf
    r = tf.compat.v1.train.NewCheckpointReader(ckpt)
    names = [n for n in r.get_variable_to_shape_map() if n.startswith('dense') and 'Adam' not in n]
    W = {n: r.get_tensor(n) for n in names}
    layers = []
    i = 0
    while True:
        name = 'dense' if i == 0 else f'dense_{i}'
        if f'{name}/kernel' not in W:
            break
        layers.append((W[f'{name}/kernel'].astype(np.float64), W[f'{name}/bias'].astype(np.float64)))
        i += 1
    return layers


def prob(layers, X):
    h = X.astype(np.float64)
    for k, (W, b) in enumerate(layers):
        h = h @ W + b
        if k < len(layers) - 1:
            h = np.maximum(h, 0)
    h = h - h.max(1, keepdims=True)
    lp = h - np.log(np.exp(h).sum(1, keepdims=True))
    return lp


def auroc(s, y):
    o = np.argsort(s, kind='mergesort')
    rk = np.empty(len(s))
    rk[o] = np.arange(1, len(s) + 1)
    n1 = y.sum()
    n0 = len(y) - n1
    return (rk[y == 1].sum() - n1 * (n1 + 1) / 2) / (n1 * n0)


def ece(p, y, bins=10):
    e = 0.0
    for b in range(bins):
        m = (p >= b / bins) & (p < (b + 1) / bins if b < bins - 1 else p <= 1)
        if m.any():
            e += m.mean() * abs(p[m].mean() - y[m].mean())
    return e


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--folds', required=True)
    ap.add_argument('--fold', required=True, help='held-out fold number(s), comma-separated')
    ap.add_argument('--ckpt', action='append', required=True, help='checkpoint prefix (repeatable)')
    ap.add_argument('--reference', help='checkpoint to compare against (e.g. production domass_epo29)')
    args = ap.parse_args()

    X, y = [], []
    for k in args.fold.split(','):
        d = np.load(os.path.join(args.folds, f'fold_{k}.npz'))
        X.append(d['X'])
        y.append(d['y'])
    X = np.concatenate(X)
    y = np.concatenate(y).astype(int)
    print(f'held-out fold(s) {args.fold}: {len(y)} rows, positive {y.mean():.4f}')

    ref_p = None
    if args.reference:
        ref_lp = prob(load_weights(args.reference), X)
        ref_p = np.exp(ref_lp[:, 1])
    rows = ([('reference', args.reference)] if args.reference else []) + [(c, c) for c in args.ckpt]
    for label, ck in rows:
        lp = prob(load_weights(ck), X)
        p = np.exp(lp[:, 1])
        ce = -lp[np.arange(len(y)), y].mean()
        line = (f'{os.path.relpath(label) if label != "reference" else "PRODUCTION":60s} CE {ce:.4f}  '
                f'acc {((p >= 0.5) == y).mean():.4f}  AUROC {auroc(p, y):.4f}  ECE {ece(p, y):.4f}')
        if ref_p is not None and label != 'reference':
            line += (f'  | vs prod: r {np.corrcoef(p, ref_p)[0, 1]:.4f}  mean|dP| {np.abs(p - ref_p).mean():.4f}  '
                     f'agree@0.6 {((p >= 0.6) == (ref_p >= 0.6)).mean():.4f}')
        print(line)


if __name__ == '__main__':
    main()
