"""Speed benchmark of the batched gate trainer (synthetic data; no held-out scoring)."""
import sys, time, os
import numpy as np, torch
th = int(sys.argv[1]); dt = {"32": torch.float32, "64": torch.float64}[sys.argv[2]]
torch.set_num_threads(th)
n, K, F, B, steps = 9000, 11, 10, 24, 300
rng = np.random.default_rng(0)
E = torch.as_tensor(rng.uniform(50, 150, (n, K)), dtype=dt); tt = torch.as_tensor(rng.uniform(50, 150, n), dtype=dt)
X = torch.as_tensor(rng.normal(size=(n, F)), dtype=dt)
W = (torch.randn(B, F, K, dtype=dt) * 0.1).requires_grad_(True); b = (torch.randn(B, K, dtype=dt) * 0.1).requires_grad_(True)
a = torch.zeros(B, dtype=dt, requires_grad=True)
opt = torch.optim.Adam([W, b, a], lr=0.05)
t0 = time.perf_counter()
for _ in range(steps):
    opt.zero_grad()
    g = torch.softmax(torch.einsum("nf,bfk->bnk", X, W) + b[:, None, :], -1)
    pred = torch.exp(a)[:, None] * (g * E[None]).sum(-1)
    loss = (pred - tt[None]).abs().mean(1).sum() + 1e-3 * (W ** 2).sum()
    loss.backward(); opt.step()
print(f"threads={th} dtype={sys.argv[2]}: {1000*(time.perf_counter()-t0)/steps:.2f} ms/step")
