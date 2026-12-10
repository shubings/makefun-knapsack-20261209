"""0/1 Knapsack Blitz: fastest exact solver.

Reads the batch of cases from the only .in file in /input and writes one
answer per case to /output/<id>.out.  Every case meets at least one of
four bounds (n*W <= 2e6, n*V <= 2e6, n <= 30, or every usable item
fits), so the solver picks, per case, the cheapest exact method:

* all usable items fit -> their total value
* Pareto frontier      -> nondominated (weight, value) pairs; usually
                          far smaller than either DP table
* DP over capacities   -> small W
* DP over values       -> small total value (least weight per value)
* meet in the middle   -> small n with huge W and values

The frontier runs first under an element budget derived from the DP /
meet-in-the-middle estimates; if it grows past the budget the case
falls back to the cheapest of those methods, so the worst case stays
bounded by the case's own bound.  Both DPs first shrink the item list
with dominance-safe reductions (per-weight top values / per-value
lightest weights, then binary splitting of identical items), which
never changes the optimum.

For local runs KNAPSACK_INPUT_DIR / KNAPSACK_OUTPUT_DIR override the
/input and /output directories.
"""

import os
from bisect import bisect_right
from itertools import accumulate

INF_EST = 1 << 62


def build_cap_bundles(items, W):
    """Reduce items for the capacity DP; returns (weight, value) bundles."""
    groups = {}
    for w, v in items:
        groups.setdefault(w, []).append(v)
    bundles = []
    for w, vs in groups.items():
        k = W // w  # at most k items of this weight can ever be taken
        if len(vs) > k:
            vs.sort(reverse=True)
            del vs[k:]
        vs.sort()
        i = 0
        m = len(vs)
        while i < m:
            j = i + 1
            v = vs[i]
            while j < m and vs[j] == v:
                j += 1
            c = j - i  # identical items: binary-split the count
            b = 1
            while c:
                take = b if b <= c else c
                bundles.append((w * take, v * take))
                c -= take
                b <<= 1
            i = j
    bundles.sort()  # light bundles first: the live window grows slowly
    return bundles


def build_val_bundles(items, W):
    """Reduce items for the value DP; returns (weight, value) bundles."""
    groups = {}
    for w, v in items:
        groups.setdefault(v, []).append(w)
    bundles = []
    for v, ws in groups.items():
        ws.sort()
        s = 0
        keep = []
        for w in ws:  # keep the lightest prefix that could ever fit
            s += w
            if s > W:
                break
            keep.append(w)
        i = 0
        m = len(keep)
        while i < m:
            j = i + 1
            w = keep[i]
            while j < m and keep[j] == w:
                j += 1
            c = j - i
            b = 1
            while c:
                take = b if b <= c else c
                bundles.append((w * take, v * take))
                c -= take
                b <<= 1
            i = j
    bundles.sort(key=lambda t: t[1])  # small values first
    return bundles


def solve_cap(bundles, W):
    """DP over capacities: dp[c] = best value with weight at most c."""
    dp = [0] * (W + 1)
    lim = 0
    for w, v in bundles:
        lim += w
        if lim > W:
            lim = W
        dp[w : lim + 1] = [
            a if a >= (t := b + v) else t for a, b in zip(dp[w : lim + 1], dp)
        ]
        if lim < W:
            dp[lim + 1 :] = [dp[lim]] * (W - lim)
    return dp[W]


def solve_val(bundles, W, V):
    """DP over values: dp[x] = least weight achieving value exactly x."""
    INF = 1 << 62
    dp = [INF] * (V + 1)
    dp[0] = 0
    lim = 0
    for w, v in bundles:
        lim += v
        if lim > V:
            lim = V
        dp[v : lim + 1] = [
            a if a <= (t := b + w) else t for a, b in zip(dp[v : lim + 1], dp)
        ]
    # suf[x] = least weight achieving value >= x (non-decreasing in x)
    suf = list(accumulate(reversed(dp), min))
    suf.reverse()
    return bisect_right(suf, W) - 1


def solve_mitm(items, W):
    """Meet in the middle: enumerate both halves, prune, bisect."""
    h = len(items) // 2

    def enum(part):
        ws = [0]
        vs = [0]
        for w, v in part:
            ws = ws + [x + w for x in ws]
            vs = vs + [y + v for y in vs]
        return ws, vs

    w1, v1 = enum(items[:h])
    w2, v2 = enum(items[h:])
    pairs = sorted((w, v) for w, v in zip(w2, v2) if w <= W)
    pw = []
    pv = []
    best = -1
    for w, v in pairs:
        if v > best:
            pw.append(w)
            pv.append(v)
            best = v
    ans = 0
    for w, v in zip(w1, v1):
        if w > W:
            continue
        cand = v + pv[bisect_right(pw, W - w) - 1]
        if cand > ans:
            ans = cand
    return ans


def solve_frontier(items, W, total_v, budget):
    """Pareto frontier of nondominated (weight, value) pairs.

    Returns the optimum, or None if the merged-element count passes
    budget (the caller then falls back to a DP / meet in the middle).
    """
    ws = [0]
    vs = [0]
    spent = 0
    for w, v in items:
        k = bisect_right(ws, W - w)
        spent += len(ws) + k
        if spent > budget:
            return None
        sw = [x + w for x in ws[:k]]
        sv = [y + v for y in vs[:k]]
        nw = []
        nv = []
        i = 0
        j = 0
        n1 = len(ws)
        best = -1
        while i < n1 or j < k:
            if j >= k or (i < n1 and ws[i] < sw[j]):
                cw = ws[i]
                cv = vs[i]
                i += 1
            elif i >= n1 or sw[j] < ws[i]:
                cw = sw[j]
                cv = sv[j]
                j += 1
            else:  # equal weights: keep the better value once
                cw = ws[i]
                cv = vs[i] if vs[i] >= sv[j] else sv[j]
                i += 1
                j += 1
            if cv > best:
                nw.append(cw)
                nv.append(cv)
                best = cv
        ws = nw
        vs = nv
        if vs[-1] == total_v:
            break
    return vs[-1]


def solve_case(items, W):
    """items: list of (weight, value) with weight >= 1. Returns optimum."""
    usable = [(w, v) for w, v in items if w <= W and v > 0]
    if not usable:
        return 0
    total_w = 0
    total_v = 0
    for w, v in usable:
        total_w += w
        total_v += v
    if total_w <= W:
        return total_v
    n = len(usable)
    cap_bundles = build_cap_bundles(usable, W) if W <= 3_000_000 else None
    val_bundles = build_val_bundles(usable, W) if total_v <= 3_000_000 else None
    cap_est = len(cap_bundles) * (W + 1) if cap_bundles is not None else INF_EST
    val_est = (
        len(val_bundles) * (total_v + 1) if val_bundles is not None else INF_EST
    )
    mitm_est = (1 << ((n + 1) // 2)) * 5 if n <= 44 else INF_EST
    budget = max(4000, min(cap_est, val_est, mitm_est) // 4)
    ans = solve_frontier(usable, W, total_v, budget)
    if ans is not None:
        return ans
    if mitm_est <= cap_est and mitm_est <= val_est:
        return solve_mitm(usable, W)
    if cap_est <= val_est:
        return solve_cap(cap_bundles, W)
    return solve_val(val_bundles, W, total_v)


def main():
    in_dir = os.environ.get("KNAPSACK_INPUT_DIR", "/input")
    out_dir = os.environ.get("KNAPSACK_OUTPUT_DIR", "/output")
    names = [f for f in os.listdir(in_dir) if f.endswith(".in")]
    if not names:
        names = os.listdir(in_dir)
    name = names[0]
    stem = name[:-3] if name.endswith(".in") else name
    with open(os.path.join(in_dir, name), "rb") as fh:
        nums = list(map(int, fh.read().split()))
    answers = []
    pos = 0
    t = nums[pos]
    pos += 1
    for _ in range(t):
        n = nums[pos]
        W = nums[pos + 1]
        pos += 2
        items = []
        append = items.append
        for _ in range(n):
            append((nums[pos], nums[pos + 1]))
            pos += 2
        answers.append(solve_case(items, W))
    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(out_dir, stem + ".out"), "w") as fh:
        fh.write("\n".join(map(str, answers)))
        fh.write("\n")


if __name__ == "__main__":
    main()
