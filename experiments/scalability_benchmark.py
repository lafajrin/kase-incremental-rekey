import time
import random
import string
import pandas as pd
import matplotlib.pyplot as plt
import os

# =======================================================
# KONFIGURASI
# =======================================================
EXP_ROOT = "/mnt/e/fajrin/kase-incremental-rekey/experiments"
OUT_CSV = f"{EXP_ROOT}/scalability_results.csv"
PLOT_PATH = f"{EXP_ROOT}/plots/scalability_plot.png"
os.makedirs(f"{EXP_ROOT}/plots", exist_ok=True)

# jumlah dokumen yang diuji
DOC_SIZES = [10, 50, 100, 200, 500, 1000]

# ukuran subset ΔD (dokumen yang berubah di V2)
DELTA_D = 5

# waktu simulasi enkripsi satu dokumen (dari hasil eksperimenmu ±0.038 s)
SIMULATED_ENCRYPT_TIME = 0.038

# =======================================================
# UTILITAS PEMBUAT DOKUMEN DUMMY
# =======================================================
def generate_dummy_docs(n):
    docs = []
    for _ in range(n):
        content = ''.join(random.choices(string.ascii_letters + string.digits, k=256))
        docs.append(content)
    return docs

# =======================================================
# SIMULASI FULL REKEY V1
# =======================================================
def simulate_full_rekey(num_docs):
    start = time.time()
    # asumsikan semua dokumen dienkripsi ulang
    for _ in range(num_docs):
        time.sleep(SIMULATED_ENCRYPT_TIME)
    return time.time() - start

# =======================================================
# SIMULASI INCREMENTAL REKEY V2
# =======================================================
def simulate_incremental_rekey(num_docs):
    start = time.time()
    # hanya ΔD dokumen yang dienkripsi ulang
    for _ in range(min(DELTA_D, num_docs)):
        time.sleep(SIMULATED_ENCRYPT_TIME)
    return time.time() - start

# =======================================================
# MAIN BENCHMARK
# =======================================================
results = []

print("Start benchmark skalabilitas...\n")

for n in DOC_SIZES:
    print(f"▶ Testing {n} document...")
    # generate dummy docs
    docs = generate_dummy_docs(n)
    
    # Full rekey
    full_time = simulate_full_rekey(n)
    
    # Incremental rekey
    inc_time = simulate_incremental_rekey(n)
    
    results.append({
        "num_documents": n,
        "full_rekey_time_s": full_time,
        "incremental_rekey_time_s": inc_time
    })

# simpan hasil
df = pd.DataFrame(results)
df.to_csv(OUT_CSV, index=False)

print(f"\n Benchmark Done. Result save in: {OUT_CSV}")
print(df)

# =======================================================
# GRAFIK SCALABILITY
# =======================================================
plt.figure(figsize=(7, 5))
plt.plot(df["num_documents"], df["full_rekey_time_s"], marker='o', label="Full Rekey (V1)")
plt.plot(df["num_documents"], df["incremental_rekey_time_s"], marker='s', label="Incremental Rekey (V2)")
plt.title("Skalabilitas Rekey: V1 vs V2")
plt.xlabel("Jumlah Dokumen")
plt.ylabel("Waktu Rekey (detik)")
plt.grid(True, linestyle="--", alpha=0.6)
plt.legend()
plt.tight_layout()
plt.savefig(PLOT_PATH, dpi=300)

print(f"Grafik skalabilitas disimpan di: {PLOT_PATH}")
print("\nDone.")
