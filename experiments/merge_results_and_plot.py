import os
import pandas as pd
import matplotlib.pyplot as plt

# ================================================================
# KONFIGURASI
# ================================================================
EXP_ROOT = "/mnt/e/fajrin/kase-incremental-rekey/experiments"

# Input files
FILES = {
    "V0_Baseline": f"{EXP_ROOT}/baseline_metrics.csv",
    "V1_FullRekey": f"{EXP_ROOT}/v1_full_rekey_metrics.csv",
    "V2_IncrementalRekey": f"{EXP_ROOT}/v2_incremental_rekey_metrics.csv",
}

# Output
MERGED_CSV = f"{EXP_ROOT}/merged_results.csv"
PLOT_DIR = f"{EXP_ROOT}/plots"
os.makedirs(PLOT_DIR, exist_ok=True)

# ================================================================
# FUNGSI UTILITAS
# ================================================================

def load_metrics(file_path, scheme_name):
    """Load CSV hasil eksperimen dan ubah jadi dict metric:value"""
    if not os.path.exists(file_path):
        raise FileNotFoundError(f"{file_path} tidak ditemukan.")
    df = pd.read_csv(file_path)
    df["scheme"] = scheme_name
    return df

# ================================================================
# LOAD SEMUA HASIL
# ================================================================
dfs = []
for name, path in FILES.items():
    df = load_metrics(path, name)
    dfs.append(df)

merged_df = pd.concat(dfs, ignore_index=True)

# Simpan gabungan ke CSV
merged_df.to_csv(MERGED_CSV, index=False)
print(f"✅ Semua hasil tergabung di: {MERGED_CSV}")

# ================================================================
# BUAT DATAFRAME PERBANDINGAN UTAMA
# ================================================================

# Metrik yang akan dibandingkan antar skema
key_metrics = [
    "epoch1_encrypt_avg_time_s",
    "full_rekey_time_s",
    "incremental_rekey_time_s",
    "forward_privacy_violation_rate",
    "forward_privacy_violation_rate_v2",
    "backward_privacy_violation_rate",
    "backward_privacy_violation_rate_v2",
    "authorized_recall",
    "authorized_recall_v2"
]

# Cari metrik yang tersedia dalam dataset gabungan
available_metrics = merged_df["metric"].unique().tolist()
key_metrics = [m for m in key_metrics if m in available_metrics]

summary = {}
for scheme in FILES.keys():
    subset = merged_df[merged_df["scheme"] == scheme]
    metrics_dict = {}
    for m in key_metrics:
        if m in subset["metric"].values:
            val = subset.loc[subset["metric"] == m, "value"].values[0]
            metrics_dict[m] = val
    summary[scheme] = metrics_dict

summary_df = pd.DataFrame(summary).fillna("-").T
print("\n📊 RINGKASAN HASIL EKSPERIMEN:")
print(summary_df)

summary_df.to_csv(f"{EXP_ROOT}/summary_comparison.csv")

# ================================================================
# VISUALISASI GRAFIK ①: EFFICIENCY
# Rekey Time Comparison
# ================================================================

# Ambil waktu rekey dari V1 dan V2
eff_data = {
    "Scheme": ["Full Rekey (V1)", "Incremental Rekey (V2)"],
    "Rekey Time (s)": [
        summary.get("V1_FullRekey", {}).get("full_rekey_time_s", 0),
        summary.get("V2_IncrementalRekey", {}).get("incremental_rekey_time_s", 0)
    ]
}
eff_df = pd.DataFrame(eff_data)

plt.figure(figsize=(6, 4))
plt.bar(eff_df["Scheme"], eff_df["Rekey Time (s)"], color=["#0072B2", "#009E73"])
plt.title("Rekey Time Comparison (Efficiency)", fontsize=12)
plt.ylabel("Time (s)")
plt.grid(axis="y", linestyle="--", alpha=0.6)
for idx, val in enumerate(eff_df["Rekey Time (s)"]):
    plt.text(idx, val + 0.02, f"{val:.3f}s", ha='center', fontsize=10)
plt.tight_layout()
eff_plot_path = f"{PLOT_DIR}/rekey_time_comparison.png"
plt.savefig(eff_plot_path, dpi=300)
print(f"📈 Grafik Efisiensi disimpan di: {eff_plot_path}")

# ================================================================
# VISUALISASI GRAFIK ②: PRIVACY VIOLATION
# Forward + Backward Privacy Comparison
# ================================================================

# Ambil nilai privacy violation
priv_data = {
    "Scheme": ["Full Rekey (V1)", "Incremental Rekey (V2)"],
    "Forward Privacy Violation": [
        summary.get("V1_FullRekey", {}).get("forward_privacy_violation_rate", 0),
        summary.get("V2_IncrementalRekey", {}).get("forward_privacy_violation_rate_v2", 0),
    ],
    "Backward Privacy Violation": [
        summary.get("V1_FullRekey", {}).get("backward_privacy_violation_rate", 0),
        summary.get("V2_IncrementalRekey", {}).get("backward_privacy_violation_rate_v2", 0),
    ]
}
priv_df = pd.DataFrame(priv_data)

plt.figure(figsize=(6, 4))
bar_width = 0.35
x = range(len(priv_df["Scheme"]))

plt.bar(x, priv_df["Forward Privacy Violation"], width=bar_width, label="Forward", color="#E69F00")
plt.bar([i + bar_width for i in x], priv_df["Backward Privacy Violation"], width=bar_width, label="Backward", color="#D55E00")
plt.xticks([i + bar_width / 2 for i in x], priv_df["Scheme"])
plt.title("Privacy Violation Rate Comparison (Security)", fontsize=12)
plt.ylabel("Violation Rate")
plt.legend()
plt.grid(axis="y", linestyle="--", alpha=0.6)
plt.tight_layout()
priv_plot_path = f"{PLOT_DIR}/privacy_violation_comparison.png"
plt.savefig(priv_plot_path, dpi=300)
print(f"📊 Grafik Keamanan disimpan di: {priv_plot_path}")

print("\n✅ Semua output berhasil dibuat!")
