#!/bin/bash
#SBATCH --job-name=domass_train
#SBATCH --partition=All
#SBATCH --cpus-per-task=4
#SBATCH --mem=16G
#SBATCH --time=24:00:00
#SBATCH --array=1-4
#SBATCH --output=/home/rschaeff/dev/dpam_c2_data/domass_retrain/logs/train_%A_%a.out
# 4-fold DOMASS retrain (step8b recipe): task k holds out fold k, trains on the other three.
export PATH="/sw/apps/Anaconda3-2023.09-0/bin:$PATH"
export MKL_THREADING_LAYER=GNU
export OMP_NUM_THREADS=$SLURM_CPUS_PER_TASK TF_NUM_INTRAOP_THREADS=$SLURM_CPUS_PER_TASK TF_NUM_INTEROP_THREADS=1
REPO=/home/rschaeff/dev/dpam_c2
R=/home/rschaeff/dev/dpam_c2_data/domass_retrain
K=$SLURM_ARRAY_TASK_ID
TRAIN=$(echo 1 2 3 4 | tr ' ' '\n' | grep -v "^$K$" | paste -sd,)
python3 $REPO/scripts/domass/train.py --folds $R/folds --train $TRAIN --test $K \
  --epochs 30 --seed $K --outdir $R/models/fold$K
