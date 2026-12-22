#!/bin/bash
# Re-run the agent's scripts (copies with only the output path changed) under strace to record every opened file.
V=/tmp/claude-1000/s/439792840054/scratchpad/hybrid/regime/verify/rerun
PY="/home/nutc/ds-final-v2/.venv/bin/python -I"
cd $V
export OMP_NUM_THREADS=8 OPENBLAS_NUM_THREADS=8 MKL_NUM_THREADS=8 POLARS_MAX_THREADS=8
run() { local tag=$1; shift; strace -f -qq -e trace=open,openat,openat2 -e signal=none -o $V/strace_$tag.txt $PY "$@" > $V/$tag.log 2>&1; echo "$tag exit $?"; }
run s0_check  $V/s0_check.py
run s1_nested $V/s1_nested.py
run s2_robust $V/s2_robust.py
run s3_final  $V/s3_final.py noM5/best cong3 noM5/best cong4 all11/global cong4 all11/global cong3
run s3_final_cheap $V/s3_final.py noM5M6/best cong3
run s4_checks $V/s4_checks.py
run s5_verify $V/s5_verify.py
echo ALL DONE
