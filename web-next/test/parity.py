import json, sys
from pathlib import Path
import numpy as np
R = Path(__file__).resolve().parents[2]; sys.path.insert(0, str(R / "anytrip"))
import engine as E, datetime as dt
net = json.loads((R / "web-next/data/net.js").read_text().split("export default ")[1].rstrip().rstrip(";"))
S, L = E.build_speed(); S = np.asarray(S); rng = np.random.default_rng(3); out = []
for k in rng.choice(list(net["packs"]), 10, replace=False):
    for road, a, b in (("N1", 25.7, 321.0), ("N3", 330.2, 20.9), ("N5", 46.9, 0.0)):
        x = E.drive(S, E.pieces(L, road, a, b), [(dt.date.fromisoformat(d) - E.FIRST).days for d in net["packs"][k]], np.arange(24) * 60 + 30)
        out.append({"pack": k, "road": road, "a": a, "b": b, "tt": [[None if v != v else round(float(v), 4) for v in r] for r in x]})
print(json.dumps(out))
