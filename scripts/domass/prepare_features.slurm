#!/bin/bash
#SBATCH --job-name=domass_feat
#SBATCH --partition=96GB
#SBATCH --cpus-per-task=1
#SBATCH --mem=4G
#SBATCH --time=2:00:00
#SBATCH --array=0-199
#SBATCH --output=/home/rschaeff/dev/dpam_c2_data/domass_retrain/logs/feat_%A_%a.out
# Regenerate DOMASS training rows (v1 step-15 conventions) from the Oct-2022 benchmark inputs.
export PATH="/sw/apps/Anaconda3-2023.09-0/bin:$PATH"
REPO=/home/rschaeff/dev/dpam_c2
R=/home/rschaeff/dev/dpam_c2_data/domass_retrain
python3 $REPO/scripts/domass/prepare_features.py \
  --inputs /home/rschaeff/dev/dpam_c2_data/hgd_recovered/domass_oct2022_inputs \
  --maps /home/rschaeff_1/data/dpam_reference/ecod_data/ECOD_maps \
  --out $R/features/chunk_$(printf %03d $SLURM_ARRAY_TASK_ID).tsv \
  --chunk $SLURM_ARRAY_TASK_ID --nchunks 200
