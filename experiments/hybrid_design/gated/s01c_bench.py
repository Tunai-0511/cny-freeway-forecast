"""Speed benchmark, matmul layout [n, B, K] (synthetic data)."""
import sys, time
import numpy as np, torch
th = int(sys.argv[1]); dt = torch.float64
torch.set_num_threads(th)
n, K, F, B, steps = 9000, 11, 10, 24, 300
rng = np.random.default_rng(0)
E = torch.as_tensor(rng.uniform(50, 150, (n, K)), dtype=dt); tt = torch.as_tensor(rng.uniform(50, 150, n), dtype=dt)
X = torch.as_tensor(rng.normal(size=(n, F)), dtype=dt)
W = (torch.randn(F, B * K, dtype=dt) * 0.1).requires_grad_(True); b = (torch.randn(B * K, dtype=dt) * 0.1).requires_grad_(True)
a = torch.zeros(B, dtype=dt, requires_grad=True)
opt = torch.optim.Adam([W, b, a], lr=0.05)
t0 = time.perf_counter()
for _ in range(steps):
    opt.zero_grad()
    logits = torch.addmm(b, X, W).view(n, B, K)
    g = torch.softmax(logits, -1)
    pred = torch.exp(a)[None, :] * (g * E[:, None, :]).sum(-1)      # [n, B]
    loss = (pred - tt[:, None]).abs().mean(0).sum() + 1e-3 * (W ** 2).sum()
    loss.backward(); opt.step()
print(f"matmul layout threads={th}: {1000*(time.perf_counter()-t0)/steps:.2f} ms/step")
