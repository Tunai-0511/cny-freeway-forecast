#!/bin/bash
# Training-side leak test for holiday indices given as args (e.g. 2 3 = 2024元旦, 2024春節).
# 4 workers x 2 threads = 8 threads; each worker runs one (space, scale) tag for every requested holiday in turn.
V=/tmp/claude-1000/s/439792840054/scratchpad/hybrid/gated/verify
PY="/home/nutc/ds-final-v2/.venv/bin/python -I -B"
cd /tmp
for sp in min log; do
  for sc in 0 1; do
    ( export OMP_NUM_THREADS=2 OPENBLAS_NUM_THREADS=2 MKL_NUM_THREADS=2 TORCH_THREADS=2 POLARS_MAX_THREADS=2
      export LAMS=0.0001,0.0003,0.001,0.003,0.01,0.03,0.1,0.3,1,3,10
      for hi in "$@"; do
        mkdir -p $V/perturb_$hi
        $PY $V/v04_perturb_train.py cheap $sp $sc $hi > $V/perturb_$hi/log_cheap_${sp}_${sc}.txt 2>&1
      done ) &
  done
done
wait
echo ALL_DONE
