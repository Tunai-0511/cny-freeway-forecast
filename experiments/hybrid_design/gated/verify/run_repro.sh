#!/bin/bash
# Re-train the 4 'cheap' gate caches from scratch (same settings as run_ext.sh), 4 workers x 2 threads = 8 threads.
# Every file open is logged with strace (openat) to check that no test / forecast file is touched.
V=/tmp/claude-1000/s/439792840054/scratchpad/hybrid/gated/verify
PY="/home/nutc/ds-final-v2/.venv/bin/python -I"
mkdir -p $V/repro $V/strace
cd /tmp
for sp in min log; do
  for sc in 0 1; do
    ( export OMP_NUM_THREADS=2 OPENBLAS_NUM_THREADS=2 MKL_NUM_THREADS=2 TORCH_THREADS=2 POLARS_MAX_THREADS=2
      export LAMS=0.0001,0.0003,0.001,0.003,0.01,0.03,0.1,0.3,1,3,10
      strace -f --seccomp-bpf -e trace=openat,open,openat2 -o $V/strace/nested_cheap_${sp}_${sc}.trace \
        $PY $V/r_nested.py cheap $sp $sc > $V/repro/log_cheap_${sp}_${sc}.txt 2>&1 ) &
  done
done
wait
echo ALL_DONE
