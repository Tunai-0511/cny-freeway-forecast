"""Fitting code: exact L1 convex blend (LP) and the batched softmax-gate trainer (PyTorch).

Gate: g(x) = softmax(W phi(x) + b) over an expert subset S.
  minutes space : tt_pred = s * sum_m g_m(x) * tt_hat_m(x)
  log space     : tt_pred = ff * exp( sum_m g_m(x) * y_hat_m(x) + log s )
  s = exp(a) is an optional learned scalar scale (all base models under-predict); a = 0 when off.
Objective: mean |tt_pred - tt| (minutes) over usable training rows + lambda * ||W||^2  (b and a not penalised).
Adam, full batch, cosine-decayed lr, fixed number of steps (no early stopping); several seeds and several lambdas are
trained in parallel as one batched tensor (their gradients are independent).
"""
import os

for k in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ.setdefault(k, "8")

import numpy as np
import torch
from scipy.optimize import linprog

torch.set_num_threads(int(os.environ.get("TORCH_THREADS", "8")))


def l1_convex_blend(E, y, sum_to_one=True):
    """min_w sum_i |E_i w - y_i|  s.t. w >= 0 (, sum w = 1).  Exact LP (HiGHS).  E: [n, K] minutes."""
    n, K = E.shape
    # variables: w (K), u (n) ; minimise sum u ; u >= E w - y ; u >= y - E w
    c = np.concatenate([np.zeros(K), np.ones(n)])
    I = np.eye(n)
    A_ub = np.block([[E, -I], [-E, -I]])
    b_ub = np.concatenate([y, -y])
    A_eq = np.concatenate([np.ones(K), np.zeros(n)])[None, :] if sum_to_one else None
    b_eq = np.array([1.0]) if sum_to_one else None
    res = linprog(c, A_ub=A_ub, b_ub=b_ub, A_eq=A_eq, b_eq=b_eq, bounds=[(0, None)] * (K + n), method="highs")
    assert res.status == 0, res.message
    w = res.x[:K]
    return w, res.fun / n


def l1_convex_blend_sparse(E, y, sum_to_one=True):
    """Same LP with sparse matrices (needed for ~9k rows)."""
    import scipy.sparse as sp
    n, K = E.shape
    c = np.concatenate([np.zeros(K), np.ones(n)])
    Es = sp.csr_matrix(E)
    I = sp.identity(n, format="csr")
    A_ub = sp.vstack([sp.hstack([Es, -I]), sp.hstack([-Es, -I])]).tocsr()
    b_ub = np.concatenate([y, -y])
    if sum_to_one:
        A_eq = sp.csr_matrix(np.concatenate([np.ones(K), np.zeros(n)])[None, :])
        b_eq = np.array([1.0])
    else:
        A_eq, b_eq = None, None
    res = linprog(c, A_ub=A_ub, b_ub=b_ub, A_eq=A_eq, b_eq=b_eq, bounds=[(0, None)] * (K + n), method="highs")
    assert res.status == 0, res.message
    return res.x[:K], res.fun / n


def train_gate(E, ff, tt, X, lambdas, seeds, space="min", scale=False, steps=600, lr=0.05, init_scale=0.1,
               return_params=False):
    """Train len(lambdas) * len(seeds) gates in parallel.

    E  : [n, K] expert predictions (minutes if space=='min', log y_hat if space=='log') on TRAINING rows
    ff, tt : [n]
    X  : [n, F] standardized gate features (F may be 0 -> bias-only gate = static blend)
    Returns params dict with W [B, F, K], b [B, K], a [B]; B ordered as (lambda, seed).
    """
    n, K = E.shape
    F = X.shape[1]
    B = len(lambdas) * len(seeds)
    Et = torch.as_tensor(E, dtype=torch.float64)
    fft = torch.as_tensor(ff, dtype=torch.float64)
    ttt = torch.as_tensor(tt, dtype=torch.float64)
    Xt = torch.as_tensor(X, dtype=torch.float64)
    lam = torch.as_tensor(np.repeat(np.asarray(lambdas, dtype=np.float64), len(seeds)))
    W0, b0 = [], []
    for _ in lambdas:
        for s in seeds:
            g = torch.Generator().manual_seed(int(s))
            W0.append(torch.randn(F, K, generator=g, dtype=torch.float64) * init_scale)
            b0.append(torch.randn(K, generator=g, dtype=torch.float64) * init_scale)
    W = torch.stack(W0).requires_grad_(True) if F else torch.zeros(B, 0, K, dtype=torch.float64)
    b = torch.stack(b0).requires_grad_(True)
    a = torch.zeros(B, dtype=torch.float64, requires_grad=scale)
    params = [b] + ([W] if F else []) + ([a] if scale else [])
    opt = torch.optim.Adam(params, lr=lr)
    sched = torch.optim.lr_scheduler.CosineAnnealingLR(opt, T_max=steps, eta_min=lr * 0.01)
    for _ in range(steps):
        opt.zero_grad()
        pred = forward(Et, fft, Xt, W, b, a, space)
        loss_b = (pred - ttt[None, :]).abs().mean(dim=1)
        if F:
            loss_b = loss_b + lam * (W ** 2).sum(dim=(1, 2))
        loss_b.sum().backward()
        opt.step()
        sched.step()
    with torch.no_grad():
        pred = forward(Et, fft, Xt, W, b, a, space)
        fit_mae = (pred - ttt[None, :]).abs().mean(dim=1).numpy()
    return {"W": W.detach().numpy(), "b": b.detach().numpy(), "a": a.detach().numpy(), "fit_mae": fit_mae,
            "lambdas": list(lambdas), "seeds": list(seeds), "space": space}


def forward(Et, fft, Xt, W, b, a, space):
    """Returns predictions [B, n] (computed internally in an [n, B, K] layout: one matmul for all B gates)."""
    n, K = Et.shape
    B = b.shape[0]
    if W.shape[1]:
        logits = torch.addmm(b.reshape(1, B * K), Xt, W.permute(1, 0, 2).reshape(-1, B * K)).view(n, B, K)
    else:
        logits = b[None, :, :].expand(n, -1, -1)
    g = torch.softmax(logits, dim=-1)
    mix = (g * Et[:, None, :]).sum(-1)                                  # [n, B]
    if space == "min":
        return (torch.exp(a)[None, :] * mix).T
    return (fft[:, None] * torch.exp(mix + a[None, :])).T


def gates_np(params, X):
    """Gate weights [B, n, K] for features X [n, F]."""
    W, b = params["W"], params["b"]
    if W.shape[1]:
        logits = np.einsum("nf,bfk->bnk", X, W) + b[:, None, :]
    else:
        logits = np.broadcast_to(b[:, None, :], (b.shape[0], X.shape[0], b.shape[1]))
    logits = logits - logits.max(-1, keepdims=True)
    e = np.exp(logits)
    return e / e.sum(-1, keepdims=True)


def predict_np(params, E, ff, X):
    """Per-(lambda, seed) predictions in minutes [B, n]."""
    g = gates_np(params, X)
    mix = (g * E[None]).sum(-1)
    a = params["a"][:, None]
    if params["space"] == "min":
        return np.exp(a) * mix
    return ff[None, :] * np.exp(mix + a)


def seed_average(params, E, ff, X):
    """Average over seeds: minutes space averages tt_pred, log space averages y_pred then exp. -> [n_lambda, n]."""
    nl, ns = len(params["lambdas"]), len(params["seeds"])
    g = gates_np(params, X)
    mix = (g * E[None]).sum(-1)                      # [B, n]
    a = params["a"][:, None]
    if params["space"] == "min":
        p = (np.exp(a) * mix).reshape(nl, ns, -1).mean(1)
    else:
        p = ff[None, :] * np.exp((mix + a).reshape(nl, ns, -1).mean(1))
    return p
