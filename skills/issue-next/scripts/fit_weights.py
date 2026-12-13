import argparse
import json
import math
import sys
from pathlib import Path

import rank
import store

KEYS = rank.KEYS
DEFAULT = [rank.DEFAULT_WEIGHTS["due"][k] for k in KEYS]


def features(entry: dict, blocker: int = 0, open_pr: int = 0) -> list[float]:
    return [entry["urgency"], entry["impact"], -entry["uncertainty"], blocker, open_pr]


def groups(stores: list[dict]) -> list[tuple[str, list[tuple[list[float], list[float]]]]]:
    out = []
    for data in stores:
        bf = data.get("backfill", {})
        for p in data.get("picks", []):
            if p["key"] not in bf:
                continue
            picked = features(bf[p["key"]])
            pairs = [(picked, features(bf[c["key"]])) for c in p["candidates"] if c["key"] in bf]
            if pairs:
                out.append((p["pick_time"], pairs))
        for entry in data.get("log", []):
            if "picked" not in entry:
                continue
            vec = {s["number"]: features(s, s.get("blocker", 0), s.get("open_pr", 0)) for s in entry["shown"]}
            picked = vec.get(entry["picked"])
            pairs = [(picked, v) for n, v in vec.items() if n != entry["picked"]]
            if picked and pairs:
                out.append((entry["at"], pairs))
    return sorted(out, key=lambda g: g[0])


def pairs(stores: list[dict]) -> list[tuple[list[float], list[float]]]:
    return [p for _, ps in groups(stores) for p in ps]


def _varying(pairs) -> list[bool]:
    return [any(a[k] != b[k] for a, b in pairs) for k in range(len(KEYS))]


def _sigmoid(z: float) -> float:
    return 1 / (1 + math.exp(-z)) if z >= 0 else math.exp(z) / (1 + math.exp(z))


def fit(pairs, l2: float = 0.1, steps: int = 3000, lr: float = 0.05) -> list[float]:
    varying = _varying(pairs)
    diffs = [[a[k] - b[k] for k in range(len(KEYS))] for a, b in pairs]
    n = max(len(diffs), 1)
    w = [0.0] * len(KEYS)
    for _ in range(steps):
        grad = [0.0] * len(KEYS)
        for d in diffs:
            g = 1 - _sigmoid(sum(wk * dk for wk, dk in zip(w, d)))
            for k in range(len(KEYS)):
                grad[k] += g * d[k]
        for k in range(len(KEYS)):
            if varying[k]:
                w[k] = max(0.0, w[k] + lr * (grad[k] / n - l2 * w[k] / n))
    return [w[k] if varying[k] else DEFAULT[k] for k in range(len(KEYS))]


def normalise(w: list[float], varying: list[bool]) -> list[float]:
    total = w[0] + w[1] + w[2]
    if total <= 0:
        return list(DEFAULT)
    scale = sum(DEFAULT[:3]) / total
    return [w[k] * scale if varying[k] else DEFAULT[k] for k in range(len(KEYS))]


def accuracy(pairs, w: list[float]) -> float:
    if not pairs:
        return 0.0
    hits = 0.0
    for a, b in pairs:
        sa, sb = sum(x * y for x, y in zip(w, a)), sum(x * y for x, y in zip(w, b))
        hits += 1 if sa > sb else 0.5 if sa == sb else 0
    return hits / len(pairs)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="fit_weights.py")
    p.add_argument("--root", type=Path, default=store.DEFAULT_ROOT)
    p.add_argument("--repos", nargs="*")
    p.add_argument("--dry-run", action="store_true")
    args = p.parse_args(argv)

    if args.repos:
        paths = [store.store_path(r, args.root) for r in args.repos]
    else:
        paths = sorted(q for q in Path(args.root).glob("*.json") if q.name != "weights.json")
    try:
        stores = [store.load(q) for q in paths]
    except store.StoreError as e:
        sys.stderr.write(f"fit_weights.py: {e}\n")
        return 1

    gs = groups(stores)
    cut = len(gs) * 3 // 4
    train = [p for _, ps in gs[:cut] for p in ps]
    held = [p for _, ps in gs[cut:] for p in ps]
    print(f"picks: {len(gs)} ({cut} train, {len(gs) - cut} held out); "
          f"pairs: {len(train)} train, {len(held)} held out")
    if not train or not held:
        print("not enough picks to fit — kept defaults")
        return 0

    w = normalise(fit(train), _varying(train))
    fitted_acc, default_acc = accuracy(held, w), accuracy(held, DEFAULT)
    print("fitted:  " + " ".join(f"{k}={v:.2f}" for k, v in zip(KEYS, w)))
    print("default: " + " ".join(f"{k}={v:g}" for k, v in zip(KEYS, DEFAULT)))
    print(f"held-out accuracy: fitted {fitted_acc:.3f}, default {default_acc:.3f}")
    if fitted_acc <= default_acc:
        print("kept defaults: fitted weights are not better on held-out picks")
    elif args.dry_run:
        print("dry run: would write weights.json")
    else:
        out = Path(args.root) / "weights.json"
        out.write_text(json.dumps(dict(zip(KEYS, w)), indent=1) + "\n")
        print(f"wrote {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
