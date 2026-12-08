from __future__ import annotations

import csv
import json
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np

ROOT = Path(__file__).parents[1]
RESULTS = ROOT / "data/results"
OUTPUT = ROOT / "docs"
BG = "#0b111b"
PANEL = "#121b29"
TEXT = "#edf4fa"
MUTED = "#9aaabd"
BLUE = "#38a5e7"
CYAN = "#65d4e8"
ORANGE = "#f0a34a"
GREEN = "#35c68a"


def configure() -> None:
    plt.rcParams.update(
        {
            "font.family": "DejaVu Sans",
            "text.color": TEXT,
            "axes.labelcolor": MUTED,
            "axes.edgecolor": "#33465e",
            "xtick.color": MUTED,
            "ytick.color": MUTED,
            "axes.titleweight": "bold",
            "figure.facecolor": BG,
            "axes.facecolor": PANEL,
        }
    )


def save_validation(summary: dict[str, object]) -> None:
    with (RESULTS / "validation_dataset.csv").open(encoding="utf-8") as file:
        rows = list(csv.DictReader(file))

    split = int(len(rows) * 0.6)
    validation = rows[split:]
    efficiency = float(summary["validation"]["estimated_collection_efficiency"])
    steps = np.array([int(row["step"]) for row in validation])
    observed = np.array([float(row["measured_after_l"]) for row in validation])
    predicted = np.array(
        [
            min(
                5000.0,
                max(
                    0.0,
                    float(row["level_before_l"])
                    + float(row["rainfall_mm"]) * 120.0 * efficiency
                    - float(row["irrigation_l"]),
                ),
            )
            for row in validation
        ]
    )
    errors = np.abs(predicted - observed)

    figure, (main, error) = plt.subplots(
        2,
        1,
        figsize=(12.8, 7.2),
        dpi=150,
        gridspec_kw={"height_ratios": [3, 1]},
        sharex=True,
    )
    figure.subplots_adjust(left=0.08, right=0.96, top=0.88, bottom=0.11, hspace=0.16)
    figure.suptitle("Validación independiente de MOD-001", fontsize=22, x=0.08, ha="left")
    figure.text(0.08, 0.91, "288 puntos no utilizados durante la calibración", color=MUTED, fontsize=11)

    main.plot(steps, observed, color=CYAN, linewidth=2.2, label="Nivel observado")
    main.plot(steps, predicted, color=ORANGE, linewidth=1.6, linestyle="--", label="Nivel predicho")
    main.set_ylabel("Nivel del depósito (L)")
    main.grid(color="#26364a", alpha=0.7, linewidth=0.8)
    main.legend(frameon=False, loc="upper right", ncol=2, labelcolor=TEXT)

    error.fill_between(steps, errors, color=BLUE, alpha=0.25)
    error.plot(steps, errors, color=BLUE, linewidth=1.2)
    error.axhline(float(summary["validation"]["validation_mae_l"]), color=GREEN, linestyle="--", linewidth=1.5)
    error.set_ylabel("Error (L)")
    error.set_xlabel("Paso de validación")
    error.grid(color="#26364a", alpha=0.7, linewidth=0.8)

    metrics = summary["validation"]
    main.text(
        0.02,
        0.08,
        f"MAE  {metrics['validation_mae_l']:.3f} L\nRMSE  {metrics['validation_rmse_l']:.3f} L\nη estimada  {metrics['estimated_collection_efficiency']:.4f}",
        transform=main.transAxes,
        fontsize=12,
        linespacing=1.5,
        bbox={"boxstyle": "round,pad=0.6", "facecolor": BG, "edgecolor": "#33465e", "alpha": 0.92},
    )
    figure.savefig(OUTPUT / "validacion.png", facecolor=BG)
    plt.close(figure)


def save_results(summary: dict[str, object]) -> None:
    comparison = summary["strategy_comparison"]
    baseline = comparison["baseline"]
    twin = comparison["twin"]
    categories = ["Agua de red", "Desbordamiento"]
    reference_values = [baseline["mains_water_l"], baseline["overflow_l"]]
    twin_values = [twin["mains_water_l"], twin["overflow_l"]]
    positions = np.arange(len(categories))
    width = 0.3

    figure, axis = plt.subplots(figsize=(12.8, 7.2), dpi=150)
    figure.subplots_adjust(left=0.09, right=0.96, top=0.84, bottom=0.16)
    figure.suptitle("Comparación de estrategias durante 90 días", fontsize=22, x=0.09, ha="left")
    figure.text(0.09, 0.87, "Misma lluvia, demanda, nivel inicial y depósito", color=MUTED, fontsize=11)

    reference_bars = axis.bar(positions - width / 2, reference_values, width, color="#52647a", label="Riego de referencia")
    twin_bars = axis.bar(positions + width / 2, twin_values, width, color=CYAN, label="Gemelo digital")
    axis.set_xticks(positions, categories, fontsize=13)
    axis.set_ylabel("Volumen acumulado (L)")
    axis.set_ylim(0, max(reference_values) * 1.28)
    axis.grid(axis="y", color="#26364a", alpha=0.7, linewidth=0.8)
    axis.set_axisbelow(True)
    axis.legend(frameon=False, loc="upper right", labelcolor=TEXT)
    axis.spines[["top", "right"]].set_visible(False)

    for bars in (reference_bars, twin_bars):
        for bar in bars:
            axis.text(
                bar.get_x() + bar.get_width() / 2,
                bar.get_height() + 70,
                f"{bar.get_height():.0f} L",
                ha="center",
                color=TEXT,
                fontsize=12,
                fontweight="bold",
            )

    axis.text(0, max(reference_values) * 1.14, f"−{comparison['mains_reduction_percent']:.2f} %", ha="center", color=GREEN, fontsize=18, fontweight="bold")
    axis.text(1, max(reference_values) * 1.14, f"−{comparison['overflow_reduction_percent']:.2f} %", ha="center", color=GREEN, fontsize=18, fontweight="bold")
    axis.text(
        0.98,
        0.06,
        f"Desbordamiento relativo del gemelo: {twin['overflow_percent']:.2f} %",
        transform=axis.transAxes,
        ha="right",
        color=ORANGE,
        fontsize=13,
        fontweight="bold",
    )
    figure.savefig(OUTPUT / "resultados.png", facecolor=BG)
    plt.close(figure)


def main() -> None:
    configure()
    summary = json.loads((RESULTS / "summary.json").read_text(encoding="utf-8"))
    save_validation(summary)
    save_results(summary)
    print(OUTPUT / "validacion.png")
    print(OUTPUT / "resultados.png")


if __name__ == "__main__":
    main()
