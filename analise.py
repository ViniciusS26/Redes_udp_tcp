#!/usr/bin/env python3
"""
Análise Estatística — TCP vs R-UDP
Redes de Computadores II (UFPI) — Vinicius da Silva Nunes
"""
import json, os, glob
import pandas as pd
import matplotlib.pyplot as plt
import matplotlib.ticker as mticker
import numpy as np

LOG_DIR = "logs"
OUT_DIR = "graficos"
os.makedirs(OUT_DIR, exist_ok=True)

def load_logs(pattern):
    records = []
    for fpath in glob.glob(pattern):
        with open(fpath) as f:
            for line in f:
                line = line.strip()
                if line:
                    try:
                        records.append(json.loads(line))
                    except json.JSONDecodeError:
                        pass
    return pd.DataFrame(records) if records else pd.DataFrame()

tcp_df  = load_logs(f"{LOG_DIR}/tcp_client.jsonl")
rudp_df = load_logs(f"{LOG_DIR}/rudp_client.jsonl")

for df in [tcp_df, rudp_df]:
    if not df.empty and "scenario" not in df.columns:
        df["scenario"] = "A (0% / 10ms)"

all_df = pd.concat([tcp_df, rudp_df], ignore_index=True)

# Dados sintéticos se não houver logs reais
if all_df.empty:
    print("[AVISO] Sem logs reais — usando dados de demonstração.")
    rng  = np.random.default_rng(42)
    rows = []
    cenarios = {
        "A (0% / 10ms)":   (0.00, 10),
        "B (5% / 50ms)":   (0.05, 50),
        "C (10% / 100ms)": (0.10, 100),
    }
    for sc, (loss, _) in cenarios.items():
        for _ in range(20):
            rows.append({"protocol": "TCP",
                         "scenario": sc,
                         "throughput_kbps": max(rng.normal(8000*(1-loss*3), 500), 100)})
            rows.append({"protocol": "R-UDP",
                         "scenario": sc,
                         "throughput_kbps": max(rng.normal(5000*(1-loss*5), 800), 50)})
    all_df = pd.DataFrame(rows)

scenarios = sorted(all_df["scenario"].unique())
protocols = ["TCP", "R-UDP"]
colors    = {"TCP": "#2563EB", "R-UDP": "#DC2626"}

# ── 1. Barras: throughput médio ± desvio padrão ─────────────────────────────
fig, ax = plt.subplots(figsize=(11, 6))
x, w = np.arange(len(scenarios)), 0.35
for i, proto in enumerate(protocols):
    sub   = all_df[all_df["protocol"] == proto]
    means = [sub[sub["scenario"]==s]["throughput_kbps"].mean() for s in scenarios]
    stds  = [sub[sub["scenario"]==s]["throughput_kbps"].std()  for s in scenarios]
    bars  = ax.bar(x + i*w, means, w, label=proto,
                   color=colors[proto], alpha=0.85,
                   yerr=stds, capsize=5)
    for bar, m, s in zip(bars, means, stds):
        ax.text(bar.get_x()+bar.get_width()/2, bar.get_height()+s+30,
                f"{m:.0f}", ha="center", va="bottom", fontsize=8)
ax.set_xticks(x + w/2)
ax.set_xticklabels(scenarios, fontsize=10)
ax.set_ylabel("Throughput (KB/s)", fontsize=11)
ax.set_xlabel("Cenário de Rede", fontsize=11)
ax.set_title("Throughput Médio ± Desvio Padrão — TCP vs R-UDP", fontsize=13, pad=14)
ax.legend(fontsize=10)
ax.grid(axis="y", linestyle="--", alpha=0.5)
fig.tight_layout()
fig.savefig(f"{OUT_DIR}/throughput_barras.png", dpi=150)
plt.close(fig)
print(f"[OK] {OUT_DIR}/throughput_barras.png")

# ── 2. Boxplot por cenário ───────────────────────────────────────────────────
fig, axes = plt.subplots(1, len(scenarios),
                         figsize=(5*len(scenarios), 6), sharey=True)
if len(scenarios) == 1:
    axes = [axes]
for ax, sc in zip(axes, scenarios):
    data = [all_df[(all_df["scenario"]==sc) &
                   (all_df["protocol"]==p)]["throughput_kbps"].dropna().values
            for p in protocols]
    bp = ax.boxplot(data, labels=protocols, patch_artist=True,
                    medianprops={"linewidth": 2, "color": "black"})
    for patch, proto in zip(bp["boxes"], protocols):
        patch.set_facecolor(colors[proto])
        patch.set_alpha(0.75)
    ax.set_title(sc, fontsize=10)
    ax.set_ylabel("Throughput (KB/s)" if ax is axes[0] else "")
    ax.grid(axis="y", linestyle="--", alpha=0.4)
fig.suptitle("Distribuição de Throughput — TCP vs R-UDP", fontsize=13, y=1.01)
fig.tight_layout()
fig.savefig(f"{OUT_DIR}/throughput_boxplot.png", dpi=150, bbox_inches="tight")
plt.close(fig)
print(f"[OK] {OUT_DIR}/throughput_boxplot.png")

# ── 3. Série temporal por execução ───────────────────────────────────────────
fig, axes = plt.subplots(len(scenarios), 1,
                         figsize=(10, 4*len(scenarios)), sharex=False)
if len(scenarios) == 1:
    axes = [axes]
for ax, sc in zip(axes, scenarios):
    for proto in protocols:
        sub = all_df[(all_df["scenario"]==sc) &
                     (all_df["protocol"]==proto)]["throughput_kbps"].reset_index(drop=True)
        if not sub.empty:
            ax.plot(sub.index+1, sub.values, marker="o", markersize=4,
                    label=proto, color=colors[proto], linewidth=1.5)
    ax.set_title(f"Cenário {sc}", fontsize=10)
    ax.set_ylabel("Throughput (KB/s)")
    ax.set_xlabel("Execução")
    ax.legend(fontsize=9)
    ax.grid(linestyle="--", alpha=0.4)
fig.suptitle("Throughput por Execução — TCP vs R-UDP", fontsize=13, y=1.01)
fig.tight_layout()
fig.savefig(f"{OUT_DIR}/throughput_serie.png", dpi=150, bbox_inches="tight")
plt.close(fig)
print(f"[OK] {OUT_DIR}/throughput_serie.png")

# ── 4. Tabela CSV resumo ─────────────────────────────────────────────────────
stats = all_df.groupby(["protocol","scenario"])["throughput_kbps"].agg(
    min="min", mean="mean", max="max", std="std", n="count"
).round(3).reset_index()
stats.to_csv(f"{OUT_DIR}/stats_resumo.csv", index=False)
print(f"[OK] {OUT_DIR}/stats_resumo.csv")
print("\n── Tabela Resumo ──")
print(stats.to_string(index=False))
