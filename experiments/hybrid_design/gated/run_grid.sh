#!/bin/bash
# 4 worker processes x 2 threads = 8 threads total; each worker runs the all-11 and the L1-selected expert set
D=/tmp/claude-1000/s/439792840054/scratchpad/hybrid/gated
PY="/home/nutc/ds-final-v2/.venv/bin/python -I"
for sp in min log; do
  for sc in 0 1; do
    ( export OMP_NUM_THREADS=2 OPENBLAS_NUM_THREADS=2 MKL_NUM_THREADS=2 TORCH_THREADS=2
      $PY $D/s02_nested.py all $sp $sc > $D/log_all_${sp}_${sc}.txt 2>&1
      $PY $D/s02_nested.py l1 $sp $sc > $D/log_l1_${sp}_${sc}.txt 2>&1 ) &
  done
done
wait
echo ALL_DONE
