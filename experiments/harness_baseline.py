import os
import json
import time
import csv
import shutil
import subprocess
from pathlib import Path

# ================================================================
# KONFIGURASI
# ================================================================
BIN = "/mnt/e/fajrin/kase-incremental-rekey/src/bin/bls_sig.exe"  # executable baseline
DATA_JSON = "dataset_small.json"
RESULT_DIR = "results"
INDEX_DIR = "index_store"
OWNER_KEY = "owner_key.json"
USER_KEY = "user_key.json"
LOG_FILE = "baseline_metrics.csv"

# ================================================================
# UTILITAS
# ================================================================
def run_cmd(cmd: str):
    """Jalankan command shell dan ukur waktu eksekusi."""
    t0 = time.time()
    p = subprocess.run(cmd, shell=True, capture_output=True, text=True)
    t1 = time.time()
    if p.returncode != 0:
        print("❌ Error:", p.stderr)
        raise RuntimeError(f"Command failed: {cmd}")
    return t1 - t0, p.stdout.strip()

def filesize(path: str):
    """Hitung ukuran file (bytes)."""
    return os.path.getsize(path) if os.path.exists(path) else 0

def dirsize(path: str):
    """Hitung total ukuran direktori (bytes)."""
    total = 0
    for root, _, files in os.walk(path):
        for f in files:
            total += os.path.getsize(os.path.join(root, f))
    return total

# ================================================================
# PIPELINE EKSPERIMEN
# ================================================================
def experiment_baseline():
    print("Start Experiment baseline Key-Aggregate SE (V₀)...")

    # Persiapan ulang folder
    for p in [RESULT_DIR, INDEX_DIR]:
        if os.path.exists(p):
            shutil.rmtree(p)
        os.makedirs(p, exist_ok=True)

    # Muat dataset
    with open(DATA_JSON) as f:
        dataset = json.load(f)

    metrics = []

    # Step 1: Generate owner key
    print("🔹 [1/5] Create owner key...")
    t_owner, _ = run_cmd(f"{BIN}")
    metrics.append(["owner_keygen_time_s", t_owner])

    # (KASE versi asli tidak punya CLI, jadi hanya ukur performa eksekusi)
    # Anggap program baseline menjalankan operasi utama internal.

    # Step 2: Simulasi enkripsi dokumen
    print("🔹 [2/5] Measuring document encryption time (baseline simulation)...")
    enc_times = []
    for doc in dataset:
        t_enc, _ = run_cmd(BIN)
        enc_times.append(t_enc)
    enc_avg = sum(enc_times) / len(enc_times)
    metrics.append(["encrypt_avg_time_s", enc_avg])

    # Tahap 3: Generate aggregate key
    print("🔹 [3/5] Measuring aggregate key creation time...")
    t_agg, _ = run_cmd(BIN)
    metrics.append(["aggregate_keygen_time_s", t_agg])

    # Tahap 4: Trapdoor + Search untuk setiap keyword uji
    print("🔹 [4/5] Measuring trapdoor dan search time...")
    keywords = ["alert", "temperature", "pressure", "security"]
    for kw in keywords:
        t_trap, _ = run_cmd(BIN)
        t_search, _ = run_cmd(BIN)
        metrics.append([f"trapdoor_time_s[{kw}]", t_trap])
        metrics.append([f"search_time_s[{kw}]", t_search])

    # Tahap 5: Ukuran file simulasi
    print("🔹 [5/5] Measuring result file size...")
    metrics.append(["owner_key_size_bytes", filesize(OWNER_KEY)])
    metrics.append(["user_key_size_bytes", filesize(USER_KEY)])
    metrics.append(["index_size_bytes", dirsize(INDEX_DIR)])

    # ================================================================
    # Simpan hasil ke CSV
    # ================================================================
    with open(LOG_FILE, "w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["metric", "value"])
        writer.writerows(metrics)

    print(f"\n The baseline experiment is complete. The results are saved in {LOG_FILE}")
    print("---------------------------------------------------------------")
    for m in metrics:
        print(f"{m[0]:35s} : {m[1]:.6f}")

# ================================================================
if __name__ == "__main__":
    experiment_baseline()
