"""All stacking variants, grouped so that groups can run as separate processes."""
import stackfw as fw

W = ["1", "tt"]                       # sample weight: none, or actual minutes of the training row (≈ minute-MAE)
RIDGE_A = [0, 0.1, 1, 10, 100, 1000, 10000]
RIDGE_M4_A = [0.1, 1, 10, 100, 1000, 10000, 100000]
LASSO_A = [1e-7, 1e-6, 1e-5, 3e-5, 1e-4, 3e-4, 1e-3, 3e-3]
ENET_A = [1e-6, 1e-5, 1e-4, 1e-3, 1e-2]
L1R = [0.1, 0.5, 0.9]
QR_A = [0, 1e-4, 1e-3, 1e-2]
QR_M4_A = [1e-5, 1e-4, 1e-3, 1e-2]
LAD_A = [0, 1e-4, 1e-3]


def g(alphas, extra=None):
    out = []
    for a in alphas:
        for w in W:
            if extra:
                for k, vals in extra.items():
                    for v in vals:
                        out.append({"alpha": a, k: v, "w": w})
            else:
                out.append({"alpha": a, "w": w})
    return out


def group_a():
    """(a) linear stacking on y_hat in log space, intercept, alpha by inner LOHO."""
    return [
        fw.M4Shift("A0_M4_plus_shift"),
        fw.SKLinear("A1_ridge", "ridge", g(RIDGE_A)),
        fw.SKLinear("A2_ridge_nonneg", "ridge", g(RIDGE_A), positive=True),
        fw.SKLinear("A3_lasso", "lasso", g(LASSO_A)),
        fw.SKLinear("A4_lasso_nonneg", "lasso", g(LASSO_A), positive=True),
        fw.SKLinear("A5_enet", "enet", g(ENET_A, {"l1_ratio": L1R})),
        fw.SKLinear("A6_enet_nonneg", "enet", g(ENET_A, {"l1_ratio": L1R}), positive=True),
        # same models, parametrised as M4_lgbm + weighted differences (weights sum to 1, shrinkage -> M4 alone)
        fw.SKLinear("A7_ridge_towardM4", "ridge", g(RIDGE_M4_A), toward="M4_lgbm"),
        fw.SKLinear("A8_lasso_towardM4", "lasso", g(LASSO_A), toward="M4_lgbm"),
        fw.SKLinear("A9_lasso_towardM4_nonneg", "lasso", g(LASSO_A), toward="M4_lgbm", positive=True),
        fw.SKLinear("A10_enet_towardM4", "enet", g(ENET_A, {"l1_ratio": L1R}), toward="M4_lgbm"),
        # classic constrained stacking (Breiman 1996): w >= 0, sum w = 1
        fw.LPLinear("A11_convex_l2", "l2", [{"w": w} for w in W], nonneg=True, sum1=True, intercept=True),
        fw.LPLinear("A12_convex_l2_noint", "l2", [{"w": w} for w in W], nonneg=True, sum1=True, intercept=False),
    ]


LASSO_B = [1e-6, 1e-5, 3e-5, 1e-4, 3e-4, 1e-3, 3e-3]   # interaction lassos: no 1e-7 (≈ OLS, covered by ridge alpha=0)
LB = {"tol": 1e-4, "max_iter": 20000}                    # sklearn default tol; the 1e-6 tol made 47-83-column fits crawl


def group_b():
    """(b) same with interactions: base predictions x {direction, hour block, predicted congestion tercile}."""
    out = []
    for ctx in (["dir"], ["hour"], ["cong"], ["dir", "hour", "cong"]):
        tag = "+".join(ctx)
        out += [
            fw.SKLinear(f"B_ridge_x_{tag}", "ridge", g(RIDGE_A), ctxs=ctx, param="dev"),
            fw.SKLinear(f"B_lasso_x_{tag}", "lasso", g(LASSO_B), ctxs=ctx, param="dev", **LB),
            fw.SKLinear(f"B_lasso_nonneg_pergroup_{tag}", "lasso", g(LASSO_B), ctxs=ctx, param="pergroup", positive=True, **LB),
            fw.SKLinear(f"B_ridge_towardM4_x_{tag}", "ridge", g(RIDGE_M4_A), ctxs=ctx, param="dev", toward="M4_lgbm"),
            fw.SKLinear(f"B_lasso_towardM4_x_{tag}", "lasso", g(LASSO_B), ctxs=ctx, param="dev", toward="M4_lgbm", **LB),
        ]
    return out


def group_c():
    """(c) median (quantile 0.5) versions."""
    return [
        fw.SKLinear("C1_qr", "qr", g(QR_A)),
        fw.LPLinear("C2_lad_nonneg", "l1", g(LAD_A), nonneg=True, sum1=False, intercept=True),
        fw.LPLinear("C3_lad_convex", "l1", [{"w": w} for w in W], nonneg=True, sum1=True, intercept=True),
        fw.LPLinear("C4_lad_convex_noint", "l1", [{"w": w} for w in W], nonneg=True, sum1=True, intercept=False),
        fw.MinuteLAD("C5_lad_minutes_nonneg"),
        fw.SKLinear("C6_qr_towardM4", "qr", g(QR_M4_A), toward="M4_lgbm"),
    ]


def group_bc():
    """(b)x(c): one median convex mix per situation."""
    return [fw.LPLinear(f"BC_lad_convex_per_{c}", "l1", [{"w": w} for w in W], nonneg=True, sum1=True, intercept=True,
                        groupctx=c) for c in ("dir", "hour", "cong")]


def group_d():
    """(d) LightGBM on the residual y - y_hat(M4_lgbm)."""
    return [
        fw.LGBMResid("D1_lgbm_resid_l1", objectives=("l1",), ctx=(True, False)),
        fw.LGBMResid("D2_lgbm_resid_l2", objectives=("l2",), ctx=(True, False)),
    ]


def group_s():
    """shrink the convex mix toward M4_lgbm alone; amount lam chosen by inner LOHO."""
    return [fw.ConvexShrinkToM4("S1_lad_convex_shrunk_to_M4", "l1"),
            fw.ConvexShrinkToM4("S2_l2_convex_shrunk_to_M4", "l2")]


def group_s_cheap():
    """cost ablation: same as S1/S2 but without the two expensive members (M5_lstm 387 s, M6_moe 49 s)."""
    return [fw.ConvexShrinkToM4("S3_lad_convex_shrunk_to_M4_cheap", "l1", members=fw.CHEAP),
            fw.ConvexShrinkToM4("S4_l2_convex_shrunk_to_M4_cheap", "l2", members=fw.CHEAP)]


GROUPS = {"a": group_a, "b": group_b, "c": group_c, "bc": group_bc, "d": group_d, "s": group_s, "s_cheap": group_s_cheap}
