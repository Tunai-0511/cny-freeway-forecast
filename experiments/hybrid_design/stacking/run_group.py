"""python -I run_group.py <group> [variant-name-substring ...]   -> res/<variant>.pkl + printed nested scores."""
import sys

sys.path.insert(0, "/tmp/claude-1000/s/439792840054/scratchpad/hybrid/stacking")
import time  # noqa: E402

import stackcommon as sc  # noqa: E402
import stackfw as fw  # noqa: E402
import variants  # noqa: E402

grp = sys.argv[1]
only = sys.argv[2:]
D = sc.get_data()
t0 = time.perf_counter()
for V in variants.GROUPS[grp]():
    if only and not any(o in V.name for o in only):
        continue
    fw.run_variant(D, V)
    sys.stdout.flush()
print(f"\ngroup {grp} done in {time.perf_counter() - t0:.0f}s")
