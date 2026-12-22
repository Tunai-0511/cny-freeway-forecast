#!/bin/bash
# pass 2 (after run_grid.sh): extend lambda upward for all/l1, then the 'cheap' expert set with the full lambda grid.
# 4 workers x 2 threads = 8 threads total.
D=/tmp/claude-1000/s/439792840054/scratchpad/hybrid/gated
PY="/home/nutc/ds-final-v2/.venv/bin/python -I"
tail --pid=$1 -f /dev/null          # wait for pass 1 to finish (blocking wait on its PID)
for sp in min log; do
  for sc in 0 1; do
    ( export OMP_NUM_THREADS=2 OPENBLAS_NUM_THREADS=2 MKL_NUM_THREADS=2 TORCH_THREADS=2
      EXT=1 LAMS=0.3,1,3,10 $PY $D/s02_nested.py all $sp $sc > $D/log_x_all_${sp}_${sc}.txt 2>&1
      EXT=1 LAMS=0.3,1,3,10 $PY $D/s02_nested.py l1 $sp $sc > $D/log_x_l1_${sp}_${sc}.txt 2>&1
      LAMS=0.0001,0.0003,0.001,0.003,0.01,0.03,0.1,0.3,1,3,10 $PY $D/s02_nested.py cheap $sp $sc > $D/log_cheap_${sp}_${sc}.txt 2>&1 ) &
  done
done
wait
echo ALL_DONE
