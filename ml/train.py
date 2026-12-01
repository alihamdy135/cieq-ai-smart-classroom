#!/usr/bin/env python3
"""Train and evaluate a small, dependency-free Random Forest for CIEQ-AI.

The bundled data are simulated engineering scenarios, not sensor observations.
The script intentionally uses only Python's standard library so it can run on
the Raspberry Pi OS image without a scientific Python stack. Replace the
scenario generator with a measured, labelled classroom CSV before making any
real-world performance claims.
"""
from __future__ import annotations

import csv
import json
import math
import random
from collections import Counter
from pathlib import Path
from statistics import mean

ROOT = Path(__file__).resolve().parent
DATA_DIR = ROOT / "data"
RESULTS_DIR = ROOT / "results"
PLOTS_DIR = RESULTS_DIR / "plots"
FEATURES = ["temperature_c", "humidity_pct", "illuminance_lux", "noise_dba", "mq135_adc_raw", "occupied"]
CLASSES = ["Good", "Moderate", "Poor"]
PALETTE = ["#D9485B", "#B45309", "#3D5AAE"]
SEED = 42


def clamp(value: float, low: float, high: float) -> float:
    return min(high, max(low, value))


def make_row(label: int, rng: random.Random) -> list[float]:
    """Sample plausible classroom scenarios around three ordinal conditions."""
    if label == 0:
        temp = rng.gauss(22.5, 1.5)
        humidity = rng.gauss(47, 9)
        lux = rng.gauss(500, 140)
        noise = rng.gauss(40, 5)
        gas = rng.gauss(6000, 2100)
    elif label == 1:
        temp = rng.gauss(25, 2.8)
        humidity = rng.gauss(60, 12)
        lux = rng.gauss(285, 145)
        noise = rng.gauss(56, 7)
        gas = rng.gauss(14500, 3800)
    else:
        temp = rng.gauss(29, 3.1)
        humidity = rng.gauss(72, 12)
        lux = rng.gauss(145, 105)
        noise = rng.gauss(75, 7)
        gas = rng.gauss(23500, 3700)
    occupied = 1 if rng.random() < (0.90 if label != 0 else 0.84) else 0
    return [
        round(clamp(temp, 15, 36), 2),
        round(clamp(humidity, 15, 90), 2),
        round(clamp(lux, 5, 1400), 1),
        round(clamp(noise, 25, 95), 1),
        round(clamp(gas, 500, 32000), 0),
        occupied,
    ]


def generate_dataset(n: int = 6000) -> list[dict]:
    rng = random.Random(SEED)
    rows = []
    weights = [0.48, 0.32, 0.20]
    for i in range(n):
        r = rng.random()
        label = 0 if r < weights[0] else 1 if r < weights[0] + weights[1] else 2
        x = make_row(label, rng)
        # Small label noise represents uncertain boundary cases in the demo.
        if rng.random() < 0.06:
            label = rng.choice([c for c in range(3) if c != label])
        rows.append({"sample_id": f"S{i + 1:05d}", "features": x, "label": label})
    return rows


def stratified_split(rows: list[dict]) -> None:
    rng = random.Random(SEED)
    by_class = {c: [] for c in range(3)}
    for row in rows:
        by_class[row["label"]].append(row)
    for bucket in by_class.values():
        rng.shuffle(bucket)
        n = len(bucket)
        a, b = int(n * 0.70), int(n * 0.85)
        for row in bucket[:a]:
            row["split"] = "train"
        for row in bucket[a:b]:
            row["split"] = "validation"
        for row in bucket[b:]:
            row["split"] = "test"


def stratified_sample(rows: list[dict], fraction: float, seed: int) -> list[dict]:
    rng = random.Random(seed)
    sampled = []
    for class_id in range(3):
        bucket = [row for row in rows if row["label"] == class_id]
        rng.shuffle(bucket)
        sampled.extend(bucket[:max(1, int(len(bucket) * fraction))])
    rng.shuffle(sampled)
    return sampled


def gini(counts: list[int]) -> float:
    total = sum(counts)
    if not total:
        return 0.0
    return 1 - sum((c / total) ** 2 for c in counts)


def leaf(indices: list[int], labels: list[int]) -> dict:
    counts = [0, 0, 0]
    for i in indices:
        counts[labels[i]] += 1
    return {"counts": counts}


def build_tree(x: list[list[float]], y: list[int], indices: list[int], rng: random.Random,
               depth: int, max_depth: int, min_leaf: int, feature_importance: list[float]) -> dict:
    current = leaf(indices, y)
    if depth >= max_depth or len(indices) < 2 * min_leaf or max(current["counts"]) == len(indices):
        return current
    parent_impurity = gini(current["counts"])
    feature_ids = list(range(len(FEATURES)))
    rng.shuffle(feature_ids)
    feature_ids = feature_ids[: max(2, int(math.sqrt(len(FEATURES))))]
    best = None
    for f in feature_ids:
        values = sorted({x[i][f] for i in indices})
        if len(values) < 2:
            continue
        thresholds = []
        for q in (0.10, 0.22, 0.34, 0.46, 0.58, 0.70, 0.82, 0.92):
            pos = min(len(values) - 2, max(0, int((len(values) - 1) * q)))
            thresholds.append((values[pos] + values[pos + 1]) / 2)
        for t in set(thresholds):
            left_counts = [0, 0, 0]
            right_counts = [0, 0, 0]
            left_n = 0
            for i in indices:
                if x[i][f] <= t:
                    left_counts[y[i]] += 1
                    left_n += 1
                else:
                    right_counts[y[i]] += 1
            right_n = len(indices) - left_n
            if left_n < min_leaf or right_n < min_leaf:
                continue
            impurity = (left_n * gini(left_counts) + right_n * gini(right_counts)) / len(indices)
            gain = parent_impurity - impurity
            if best is None or gain > best[0]:
                best = (gain, f, t)
    if best is None or best[0] <= 1e-6:
        return current
    gain, f, threshold = best
    left_ids = [i for i in indices if x[i][f] <= threshold]
    right_ids = [i for i in indices if x[i][f] > threshold]
    feature_importance[f] += gain * len(indices)
    return {
        "feature": f,
        "threshold": threshold,
        "left": build_tree(x, y, left_ids, rng, depth + 1, max_depth, min_leaf, feature_importance),
        "right": build_tree(x, y, right_ids, rng, depth + 1, max_depth, min_leaf, feature_importance),
    }


def fit_forest(rows: list[dict], n_estimators: int = 17, max_depth: int = 8,
               min_leaf: int = 14, seed: int = SEED) -> tuple[list[dict], list[float]]:
    rng = random.Random(seed)
    x = [r["features"] for r in rows]
    y = [r["label"] for r in rows]
    forest, importance = [], [0.0] * len(FEATURES)
    for _ in range(n_estimators):
        sample = [rng.randrange(len(rows)) for _ in range(len(rows))]
        forest.append(build_tree(x, y, sample, rng, 0, max_depth, min_leaf, importance))
    total = sum(importance) or 1
    return forest, [v / total for v in importance]


def predict_tree(tree: dict, x: list[float]) -> list[float]:
    node = tree
    while "feature" in node:
        node = node["left"] if x[node["feature"]] <= node["threshold"] else node["right"]
    counts = node["counts"]
    total = sum(counts) + 3
    return [(c + 1) / total for c in counts]


def predict_proba(forest: list[dict], x: list[float]) -> list[float]:
    all_probs = [predict_tree(tree, x) for tree in forest]
    return [mean(p[c] for p in all_probs) for c in range(3)]


def predict(forest: list[dict], x: list[float]) -> int:
    p = predict_proba(forest, x)
    return max(range(3), key=p.__getitem__)


def confusion_matrix(rows: list[dict], preds: list[int]) -> list[list[int]]:
    matrix = [[0] * 3 for _ in range(3)]
    for row, pred in zip(rows, preds):
        matrix[row["label"]][pred] += 1
    return matrix


def roc_for_class(y_true: list[int], scores: list[float], class_id: int) -> tuple[list[float], list[float], float]:
    points = []
    for j in range(101):
        threshold = j / 100
        tp = fp = tn = fn = 0
        for y, s in zip(y_true, scores):
            positive = y == class_id
            predicted = s >= threshold
            if positive and predicted: tp += 1
            elif positive: fn += 1
            elif predicted: fp += 1
            else: tn += 1
        tpr = tp / max(tp + fn, 1)
        fpr = fp / max(fp + tn, 1)
        points.append((fpr, tpr))
    points.sort()
    auc = sum((points[i + 1][0] - points[i][0]) * (points[i][1] + points[i + 1][1]) / 2 for i in range(100))
    return [p[0] for p in points], [p[1] for p in points], auc


def metrics(rows: list[dict], probs: list[list[float]]) -> dict:
    y = [r["label"] for r in rows]
    pred = [max(range(3), key=p.__getitem__) for p in probs]
    cm = confusion_matrix(rows, pred)
    n = len(y)
    acc = sum(cm[k][k] for k in range(3)) / max(n, 1)
    precision, recall, specificity, f1, rocs = [], [], [], [], []
    for k in range(3):
        tp = cm[k][k]
        fp = sum(cm[i][k] for i in range(3) if i != k)
        fn = sum(cm[k][j] for j in range(3) if j != k)
        tn = n - tp - fp - fn
        p = tp / max(tp + fp, 1)
        r = tp / max(tp + fn, 1)
        s = tn / max(tn + fp, 1)
        precision.append(p); recall.append(r); specificity.append(s)
        f1.append(2 * p * r / max(p + r, 1e-12))
        rocs.append(roc_for_class(y, [v[k] for v in probs], k))
    predicted_count = [sum(cm[i][k] for i in range(3)) for k in range(3)]
    true_count = [sum(cm[k]) for k in range(3)]
    numerator = n * sum(cm[k][k] for k in range(3)) - sum(predicted_count[k] * true_count[k] for k in range(3))
    denominator = math.sqrt(max((n*n - sum(v*v for v in predicted_count)) * (n*n - sum(v*v for v in true_count)), 1e-12))
    values = {
        "accuracy": acc,
        "macro_precision": mean(precision),
        "macro_recall": mean(recall),
        "macro_f1": mean(f1),
        "macro_specificity": mean(specificity),
        "matthews_correlation": numerator / denominator,
        "macro_roc_auc": mean(r[2] for r in rocs),
        "confusion_matrix": cm,
        "class_names": CLASSES,
        "roc": {CLASSES[k]: {"fpr": rocs[k][0], "tpr": rocs[k][1], "auc": rocs[k][2]} for k in range(3)},
    }
    return values


def svg_text(x: float, y: float, value: str, size: int = 14, color: str = "#243043", anchor: str = "middle") -> str:
    value = str(value).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    return f'<text x="{x:.1f}" y="{y:.1f}" fill="{color}" font-size="{size}" text-anchor="{anchor}" font-family="Inter,Arial,sans-serif">{value}</text>'


def svg_start(title: str, width: int = 1000, height: int = 520) -> list[str]:
    return [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" role="img" aria-label="{title}">',
            f'<rect width="{width}" height="{height}" rx="22" fill="#FFFFFF"/>',
            svg_text(34, 44, title, 20, "#172033", "start")]


def chart_axes(parts: list[str], x0: int, y0: int, w: int, h: int, y_max: float = 1.0, ticks: int = 5) -> None:
    for i in range(ticks + 1):
        yy = y0 + h - i * h / ticks
        parts.append(f'<line x1="{x0}" y1="{yy:.1f}" x2="{x0+w}" y2="{yy:.1f}" stroke="#DCE3EA" stroke-width="1"/>')
        parts.append(svg_text(x0 - 12, yy + 4, f"{y_max * i / ticks:.1f}", 11, "#667085", "end"))
    parts.append(f'<line x1="{x0}" y1="{y0}" x2="{x0}" y2="{y0+h}" stroke="#667085"/>')
    parts.append(f'<line x1="{x0}" y1="{y0+h}" x2="{x0+w}" y2="{y0+h}" stroke="#667085"/>')


def line_svg(path: Path, title: str, x_values: list[float], series: dict[str, list[float]], y_max: float = 1.0,
             x_labels: list[str] | None = None, colors: list[str] | None = None) -> None:
    width, height = (1200, 560) if len(series) > 4 else (1000, 520)
    x0, y0, w, h = 78, 84, width - 120, 340
    parts = svg_start(title, width, height)
    chart_axes(parts, x0, y0, w, h, y_max)
    n = max(1, len(x_values) - 1)
    for j, (name, vals) in enumerate(series.items()):
        color = (colors or PALETTE)[j % len(colors or PALETTE)]
        points = []
        for i, value in enumerate(vals):
            px = x0 + (i / n) * w
            py = y0 + h - clamp(value, 0, y_max) / y_max * h
            points.append(f"{px:.1f},{py:.1f}")
        parts.append(f'<polyline points="{" ".join(points)}" fill="none" stroke="{color}" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"/>')
        for i, value in enumerate(vals):
            px = x0 + (i / n) * w
            py = y0 + h - clamp(value, 0, y_max) / y_max * h
            parts.append(f'<circle cx="{px:.1f}" cy="{py:.1f}" r="4" fill="{color}"/>')
    for i, xv in enumerate(x_values):
        px = x0 + (i / n) * w
        label = x_labels[i] if x_labels else str(xv)
        parts.append(svg_text(px, y0 + h + 23, label, 11, "#667085"))
    legend_cols = 4 if len(series) > 4 else max(1, len(series))
    legend_step = (width - 100) / legend_cols
    for j, name in enumerate(series):
        x = 70 + (j % legend_cols) * legend_step
        y = 478 + (j // legend_cols) * 19
        color = (colors or PALETTE)[j % len(colors or PALETTE)]
        parts.append(f'<line x1="{x}" y1="{y-5}" x2="{x+24}" y2="{y-5}" stroke="{color}" stroke-width="3"/>')
        parts.append(svg_text(x + 33, y, name, 11, "#243043", "start"))
    parts.append("</svg>")
    path.write_text("\n".join(parts), encoding="utf-8")



def roc_svg(path: Path, curves: dict[str, dict]) -> None:
    width, height = 1000, 560
    x0, y0, w, h = 100, 84, 800, 330
    parts = svg_start("One-vs-rest ROC curves — held-out test split", width, height)
    chart_axes(parts, x0, y0, w, h, 1.0, 5)
    for i in range(6):
        value = i / 5
        xx = x0 + value * w
        parts.append(f'<line x1="{xx:.1f}" y1="{y0}" x2="{xx:.1f}" y2="{y0+h}" stroke="#E5EAF0" stroke-width="1"/>')
        parts.append(svg_text(xx, y0+h+22, f"{value:.1f}", 11, "#667085"))
    parts.append(f'<line x1="{x0}" y1="{y0+h}" x2="{x0+w}" y2="{y0}" stroke="#98A2B3" stroke-dasharray="7 6" stroke-width="2"/>')
    colors = {"Good": "#D9485B", "Moderate": "#B45309", "Poor": "#3D5AAE"}
    for i, (name, curve) in enumerate(curves.items()):
        points = []
        for fpr, tpr in zip(curve["fpr"], curve["tpr"]):
            px = x0 + float(fpr) * w
            py = y0 + h - float(tpr) * h
            points.append(f"{px:.1f},{py:.1f}")
        parts.append(f'<polyline points="{" ".join(points)}" fill="none" stroke="{colors[name]}" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"/>')
        lx, ly = 112 + i * 260, 500
        parts.append(f'<line x1="{lx}" y1="{ly-5}" x2="{lx+26}" y2="{ly-5}" stroke="{colors[name]}" stroke-width="3"/>')
        label = "{} (AUC {:.4f})".format(name, curve["auc"])
        parts.append(svg_text(lx+35, ly, label, 12, "#243043", "start"))
    parts.append(svg_text(x0+w/2, y0+h+50, "False positive rate", 13, "#243043"))
    parts.append(f'<text x="28" y="{y0+h/2}" fill="#243043" font-size="13" text-anchor="middle" font-family="Inter,Arial,sans-serif" transform="rotate(-90 28 {y0+h/2})">True positive rate</text>')
    parts.append("</svg>")
    path.write_text("\n".join(parts), encoding="utf-8")


def matrix_svg(path: Path, matrix: list[list[int]]) -> None:
    parts = svg_start("Test set confusion matrix", 720, 560)
    parts.append(svg_text(365, 94, "Predicted class", 14, "#243043"))
    parts.append(svg_text(70, 296, "Actual class", 14, "#243043"))
    max_v = max(max(row) for row in matrix) or 1
    colors = ["#F1F5F9", "#FDE2E1", "#F6A9A5", "#E97875"]
    for i, name in enumerate(CLASSES):
        parts.append(svg_text(225 + i*135, 139, name, 13))
        parts.append(svg_text(168, 212 + i*108, name, 13, "#243043", "end"))
        for j in range(3):
            v = matrix[i][j]
            idx = min(3, int(4 * v / max_v))
            x, y = 190 + j*135, 158 + i*108
            parts.append(f'<rect x="{x}" y="{y}" width="122" height="92" rx="12" fill="{colors[idx]}" stroke="#DCE3EA"/>')
            parts.append(svg_text(x+61, y+56, v, 18, "#172033"))
    parts.append("</svg>")
    path.write_text("\n".join(parts), encoding="utf-8")


def bar_svg(path: Path, title: str, labels: list[str], values: list[float], suffix: str = "") -> None:
    width, height = 900, 500
    parts = svg_start(title, width, height)
    max_v = max(values) or 1
    x0, y0, chart_w, gap, bar_h = 230, 100, 560, 54, 44
    for i, (label, value) in enumerate(zip(labels, values)):
        y = y0 + i * gap
        parts.append(svg_text(x0 - 16, y+29, label, 14, "#243043", "end"))
        parts.append(f'<rect x="{x0}" y="{y}" width="{chart_w * value/max_v:.1f}" height="{bar_h}" rx="10" fill="{PALETTE[i%3]}"/>')
        parts.append(svg_text(x0+chart_w*value/max_v+36, y+29, f"{value:.2f}{suffix}", 12, "#243043", "start"))
    parts.append("</svg>")
    path.write_text("\n".join(parts), encoding="utf-8")


def correlation_svg(path: Path, rows: list[dict]) -> None:
    size, cell = 820, 92
    start_x, start_y = 250, 118
    parts = svg_start("Sensor feature correlation matrix", size, 760)
    names = ["Temp °C", "Humidity %", "Light lux", "Noise dBA", "MQ-135 ADC", "Occupied"]
    cols = [[r["features"][i] for r in rows] for i in range(len(FEATURES))]
    means = [mean(c) for c in cols]
    stds = [math.sqrt(mean((v - m) ** 2 for v in c)) or 1 for c, m in zip(cols, means)]
    for i, name in enumerate(names):
        parts.append(svg_text(start_x - 12, start_y + i*cell + 48, name, 11, "#243043", "end"))
        parts.append(svg_text(start_x + i*cell + cell/2, start_y - 11, name, 10, "#243043"))
    for i in range(len(FEATURES)):
        for j in range(len(FEATURES)):
            cov = mean((a-means[i])*(b-means[j]) for a,b in zip(cols[i], cols[j]))
            corr = cov / (stds[i] * stds[j])
            x, y = start_x + j*cell, start_y + i*cell
            if corr >= 0:
                color = f"#{int(36+219*corr):02x}{int(42+77*corr):02x}{int(52+70*corr):02x}"
            else:
                strength = abs(corr)
                color = f"#{int(36+55*strength):02x}{int(42+86*strength):02x}{int(52+190*strength):02x}"
            parts.append(f'<rect x="{x}" y="{y}" width="84" height="84" rx="10" fill="{color}" stroke="#DCE3EA"/>')
            parts.append(svg_text(x+42, y+49, f"{corr:.2f}", 13, "#ffffff"))
    parts.append("</svg>")
    path.write_text("\n".join(parts), encoding="utf-8")


def save_dataset(rows: list[dict]) -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    path = DATA_DIR / "cieq_synthetic_scenarios.csv"
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["sample_id", *FEATURES, "quality_label", "split", "label_source"])
        for row in rows:
            writer.writerow([row["sample_id"], *row["features"], CLASSES[row["label"]], row["split"], "simulated_scenario"])


def main() -> None:
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    PLOTS_DIR.mkdir(parents=True, exist_ok=True)
    rows = generate_dataset()
    stratified_split(rows)
    save_dataset(rows)
    train = [r for r in rows if r["split"] == "train"]
    validation = [r for r in rows if r["split"] == "validation"]
    test = [r for r in rows if r["split"] == "test"]

    fractions = [0.20, 0.40, 0.60, 0.80, 1.00]
    learning = {"train_accuracy": [], "validation_accuracy": []}
    metric_curves = {k: [] for k in ["accuracy", "macro_precision", "macro_recall", "macro_f1", "macro_specificity", "matthews_correlation", "macro_roc_auc"]}
    for j, fraction in enumerate(fractions):
        sample = stratified_sample(train, fraction, SEED + j)
        forest, _ = fit_forest(sample, n_estimators=9, max_depth=9, min_leaf=8, seed=SEED + j)
        train_m = metrics(sample, [predict_proba(forest, r["features"]) for r in sample])
        val_probs = [predict_proba(forest, r["features"]) for r in validation]
        val_m = metrics(validation, val_probs)
        learning["train_accuracy"].append(train_m["accuracy"])
        learning["validation_accuracy"].append(val_m["accuracy"])
        for key in metric_curves:
            metric_curves[key].append(val_m[key])

    # Select tree complexity on validation only; keep the test split untouched.
    candidates = [(21, 8, 14), (31, 10, 8), (41, 12, 6)]
    selected = None
    for n_trees, depth, leaf_size in candidates:
        candidate_forest, _ = fit_forest(train, n_estimators=n_trees, max_depth=depth,
                                         min_leaf=leaf_size, seed=SEED)
        candidate_probs = [predict_proba(candidate_forest, r["features"]) for r in validation]
        candidate_metrics = metrics(validation, candidate_probs)
        if selected is None or candidate_metrics["macro_f1"] > selected[0]:
            selected = (candidate_metrics["macro_f1"], n_trees, depth, leaf_size)
    _, n_trees, max_depth, min_leaf = selected
    forest, importances = fit_forest(train, n_estimators=n_trees, max_depth=max_depth,
                                     min_leaf=min_leaf, seed=SEED)
    val_probs = [predict_proba(forest, r["features"]) for r in validation]
    test_probs = [predict_proba(forest, r["features"]) for r in test]
    val_metrics = metrics(validation, val_probs)
    test_metrics = metrics(test, test_probs)
    model = {"name": "CIEQ-AI Random Forest", "version": "0.1.0-demo", "algorithm": "Random Forest of CART classification trees",
             "features": FEATURES, "classes": CLASSES, "seed": SEED, "trees": forest, "feature_importance": dict(zip(FEATURES, importances)),
             "training_source": "simulated_scenario_data_not_real_sensor_observations",
             "selected_hyperparameters": {"n_estimators": n_trees, "max_depth": max_depth, "min_samples_leaf": min_leaf}}
    (RESULTS_DIR / "cieq_random_forest.json").write_text(json.dumps(model, separators=(",", ":")), encoding="utf-8")
    output = {
        "model": model["name"], "version": model["version"], "algorithm": model["algorithm"],
        "dataset": {"name": "CIEQ-AI simulated classroom scenarios", "rows": len(rows), "features": FEATURES,
                    "classes": {name: sum(r["label"] == i for r in rows) for i, name in enumerate(CLASSES)},
                    "split_counts": {s: sum(r["split"] == s for r in rows) for s in ("train", "validation", "test")},
                    "source_type": "synthetic_simulation", "label_source": "scenario-generated; not human comfort labels"},
        "metrics": {"validation": val_metrics, "test": test_metrics},
        "metric_definitions": {
            "accuracy": "(TP + TN) / (TP + TN + FP + FN), multiclass trace / N",
            "macro_precision": "mean_c TP_c / (TP_c + FP_c)",
            "macro_recall": "mean_c TP_c / (TP_c + FN_c)",
            "macro_f1": "mean_c 2 * precision_c * recall_c / (precision_c + recall_c)",
            "macro_specificity": "mean_c TN_c / (TN_c + FP_c)",
            "matthews_correlation": "(C*S - sum_k(P_k*T_k)) / sqrt((S^2-sum_k P_k^2)(S^2-sum_k T_k^2))",
            "macro_roc_auc": "mean of one-vs-rest ROC area under the curve",
        },
        "learning_curve": {"train_fraction": fractions, **learning},
        "metric_curves": metric_curves,
        "feature_importance": dict(zip(FEATURES, importances)),
        "confusion_matrix": test_metrics["confusion_matrix"],
        "class_names": CLASSES,
        "warning": "Simulation-only metrics. They do not establish performance on real classroom readings or student comfort outcomes.",
    }
    (RESULTS_DIR / "metrics.json").write_text(json.dumps(output, indent=2), encoding="utf-8")
    with (RESULTS_DIR / "metrics.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f); writer.writerow(["split", "metric", "value"])
        for split in ("validation", "test"):
            for key, value in output["metrics"][split].items():
                if isinstance(value, (int, float)):
                    writer.writerow([split, key, round(value, 6)])

    xlabels = [f"{round(v*100)}%" for v in fractions]
    line_svg(PLOTS_DIR / "learning_curve.svg", "Learning curve: train vs validation accuracy", fractions,
             {"Train": learning["train_accuracy"], "Validation": learning["validation_accuracy"]}, x_labels=xlabels)
    line_svg(PLOTS_DIR / "metric_curves.svg", "Validation metrics by training-set size", fractions,
             {"Accuracy": metric_curves["accuracy"], "Precision": metric_curves["macro_precision"],
              "Recall": metric_curves["macro_recall"], "Macro F1": metric_curves["macro_f1"],
              "Specificity": metric_curves["macro_specificity"], "MCC": metric_curves["matthews_correlation"],
              "ROC AUC": metric_curves["macro_roc_auc"]}, x_labels=xlabels,
             colors=["#D9485B", "#3D5AAE", "#B45309", "#177E73", "#8750A1", "#167A9C", "#A8475B"])
    roc_svg(PLOTS_DIR / "roc_curve.svg", test_metrics["roc"])
    matrix_svg(PLOTS_DIR / "confusion_matrix.svg", test_metrics["confusion_matrix"])
    bar_svg(PLOTS_DIR / "feature_importance.svg", "Random Forest feature importance", FEATURES, importances)
    bar_svg(PLOTS_DIR / "dataset_class_distribution.svg", "Simulated dataset: class counts", CLASSES,
            [sum(r["label"] == i for r in rows) for i in range(3)], " rows")
    correlation_svg(PLOTS_DIR / "feature_correlation.svg", rows)

    with (RESULTS_DIR / "class_summary.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f); writer.writerow(["class", "rows", *[f"mean_{v}" for v in FEATURES]])
        for k, name in enumerate(CLASSES):
            subset = [r for r in rows if r["label"] == k]
            writer.writerow([name, len(subset), *[round(mean(r["features"][j] for r in subset), 3) for j in range(len(FEATURES))]])

    with (RESULTS_DIR / "descriptive_statistics.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f); writer.writerow(["feature", "count", "mean", "std", "min", "median", "max"])
        for i, name in enumerate(FEATURES):
            values = sorted(r["features"][i] for r in rows)
            med = (values[(len(values)-1)//2] + values[len(values)//2]) / 2
            avg = mean(values)
            sd = math.sqrt(mean((v-avg)**2 for v in values))
            writer.writerow([name, len(values), round(avg,3), round(sd,3), values[0], round(med,3), values[-1]])

    summary = ["# CIEQ-AI model training results", "", "**Data status:** synthetic scenarios generated for application and pipeline development. These are not observed classroom readings and the class labels are not student survey outcomes.", "",
               f"- Rows: {len(rows)}", f"- Split: {len(train)} train / {len(validation)} validation / {len(test)} test (stratified 70/15/15)",
               f"- Algorithm: {model['algorithm']} ({n_trees} trees, depth {max_depth}, leaf size {min_leaf}; seed {SEED})", "- Hyperparameters selected using the validation split; test split was held out.", "- Features: temperature, relative humidity, illuminance, noise, MQ-135 ADC raw reading, PIR occupancy", "",
               "## Held-out test results", "", "| Metric | Score |", "|---|---:|"]
    for key in metric_curves:
        summary.append(f"| {key.replace('_',' ').title()} | {test_metrics[key]:.3f} |")
    summary += ["", "## Limits", "", "The model learns from simulated scenario classes. Its held-out accuracy is a software-pipeline check only; it is not evidence of real-world accuracy or health/comfort classification quality. Retrain with synchronized sensor readings and labelled classroom feedback, then evaluate on a classroom/session-held-out test set before presenting a validated score.", "", "## Real classroom benchmark candidate", "", "Carton, Q., Kolarik, J., & Breesch, H. (2025). *Data on occupant satisfaction with the indoor environmental quality in classrooms*. KU Leuven Research Data Repository, doi:10.48804/CZQNUU. CC BY 4.0. This published data includes classroom measurements and occupant satisfaction assessments. The raw file could not be downloaded in this environment, so it was not used in the results above.", ""]
    (RESULTS_DIR / "training_results.md").write_text("\n".join(summary), encoding="utf-8")
    # Keep the Pi bundle, Vercel API and Flutter local analytics in sync with
    # the most recent training run.
    model_text = json.dumps(model, separators=(",", ":"))
    metrics_text = json.dumps(output, indent=2)
    sync_targets = {
        ROOT.parent / "pi-agent" / "model.json": model_text,
        ROOT.parent / "backend" / "data" / "model.json": model_text,
        ROOT.parent / "backend" / "data" / "model_metrics.json": metrics_text,
        ROOT.parent / "app" / "mobile" / "assets" / "model_metrics.json": metrics_text,
    }
    for target, content in sync_targets.items():
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
    print(json.dumps({"dataset": output["dataset"], "test_metrics": {k: round(v, 4) for k, v in test_metrics.items() if isinstance(v, (int, float))}, "artifacts": str(RESULTS_DIR)}, indent=2))


if __name__ == "__main__":
    main()
