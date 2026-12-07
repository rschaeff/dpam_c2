#!/usr/bin/env python3
"""Train DOMASS exactly as the original step8b_train_domass.py did, in TF2 (compat.v1 graph).

Architecture 13 -> 64 (ReLU) -> 2 (softmax); Keras categorical cross-entropy on the softmax
output; L2 2e-4 on non-bias weights; Adam lr 1e-5; batch 100; per-epoch reshuffle; incomplete
final batches dropped (as in the original). Variables are named dense/* and dense_1/* so the
checkpoint loads in dpam/steps/step16_run_domass.py unchanged.

Writes {outdir}/domass_epo{E} checkpoints for every epoch and {outdir}/train.log in the
original log format.
"""
import argparse
import os
import time

import numpy as np


def load(folds_dir, parts):
    X, y = [], []
    for k in parts:
        d = np.load(os.path.join(folds_dir, f'fold_{k}.npz'))
        X.append(d['X'])
        y.append(d['y'])
    return np.concatenate(X), np.concatenate(y)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--folds', required=True)
    ap.add_argument('--train', default='1,2,3', help='comma-separated training folds')
    ap.add_argument('--test', default='4', help='held-out fold (or "none")')
    ap.add_argument('--epochs', type=int, default=30)
    ap.add_argument('--hidden', type=int, default=64)
    ap.add_argument('--seed', type=int, default=0)
    ap.add_argument('--outdir', required=True)
    args = ap.parse_args()

    import tensorflow as tf
    tf.compat.v1.disable_eager_execution()
    tf.compat.v1.logging.set_verbosity(tf.compat.v1.logging.ERROR)
    tf.compat.v1.set_random_seed(args.seed)
    rng = np.random.default_rng(args.seed)

    Xtr, ytr = load(args.folds, args.train.split(','))
    if args.test != 'none':
        Xte, yte = load(args.folds, args.test.split(','))
    else:
        Xte, yte = Xtr[:0], ytr[:0]
    os.makedirs(args.outdir, exist_ok=True)
    log = open(os.path.join(args.outdir, 'train.log'), 'w')
    log.write(f'train folds {args.train} ({len(ytr)} rows), test {args.test} ({len(yte)} rows), '
              f'hidden {args.hidden}, seed {args.seed}\n')
    log.flush()

    B = 100
    dense = tf.compat.v1.layers.dense
    with tf.Graph().as_default():
        tf.compat.v1.set_random_seed(args.seed)
        with tf.name_scope('input'):
            x_ph = tf.compat.v1.placeholder(tf.float32, shape=(B, 13))
            y_ph = tf.compat.v1.placeholder(tf.uint8, shape=(B,))
        reals = tf.one_hot(y_ph, 2, dtype=tf.float32)
        hidden = dense(x_ph, args.hidden, activation=tf.nn.relu)        # dense/
        preds = dense(hidden, 2, activation=tf.nn.softmax)             # dense_1/
        loss = tf.reduce_mean(tf.keras.losses.categorical_crossentropy(reals, preds))
        l2 = tf.add_n([tf.nn.l2_loss(v) for v in tf.compat.v1.trainable_variables()
                       if 'bias' not in v.name]) * 0.0002
        train_op = tf.compat.v1.train.AdamOptimizer(learning_rate=0.00001).minimize(loss + l2)
        saver = tf.compat.v1.train.Saver(max_to_keep=None)

        with tf.compat.v1.Session() as sess:
            sess.run(tf.compat.v1.global_variables_initializer())
            for epoch in range(args.epochs):
                t0 = time.time()
                order = rng.permutation(len(ytr))
                tr = []
                for i in range(len(order) // B):
                    idx = order[i * B:(i + 1) * B]
                    _, l = sess.run([train_op, loss], {x_ph: Xtr[idx], y_ph: ytr[idx]})
                    tr.append(l)
                te = []
                for i in range(len(yte) // B):
                    te.append(sess.run(loss, {x_ph: Xte[i * B:(i + 1) * B], y_ph: yte[i * B:(i + 1) * B]}))
                saver.save(sess, os.path.join(args.outdir, f'domass_epo{epoch}'), write_meta_graph=True)
                te_s = str(round(float(np.mean(te)), 4)) if te else 'na'
                log.write(f'epoch {epoch}  |  train loss: {round(float(np.mean(tr)), 4)}  |  '
                          f'test loss: {te_s}  |  {time.time() - t0:.0f}s\n')
                log.flush()
    log.close()


if __name__ == '__main__':
    main()
