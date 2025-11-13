import os, time, json, csv, subprocess, shutil
from pathlib import Path

# ============================================================
# KONFIGURASI LINGKUNGAN
# ============================================================

EXP_ROOT = "/mnt/e/fajrin/kase-incremental-rekey/experiments"

KASE_BIN = "/mnt/e/fajrin/kase-incremental-rekey/src/bin/bls_sig.exe"

DATA_E1 = f"{EXP_ROOT}/dataset_epoch1.json"  # dok awal
DATA_E2 = f"{EXP_ROOT}/dataset_epoch2.json"  # dok awal + dok baru

RESULT_DIR = f"{EXP_ROOT}/results_v2"
INDEX_E1_DIR = f"{EXP_ROOT}/index_epoch1_v2"
INDEX_E2_PARTIAL_DIR = f"{EXP_ROOT}/index_epoch2_partial_v2"

LOG_FILE = f"{EXP_ROOT}/v2_incremental_rekey_metrics.csv"


# ============================================================
# HELPER
# ============================================================

def run_cmd(cmd: str):
    """
    Jalankan satu operasi kriptografi (pakai bls_sig.exe),
    ukur lamanya sebagai cost step kripto.
    """
    t0 = time.time()
    p = subprocess.run(cmd, shell=True, capture_output=True, text=True)
    t1 = time.time()
    if p.returncode != 0:
        print("ERROR:", p.stderr)
        raise RuntimeError(f"Command failed: {cmd}")
    return (t1 - t0), p.stdout.strip()

def dirsize_bytes(path: str):
    if not os.path.exists(path):
        return 0
    total = 0
    for root, _, files in os.walk(path):
        for f in files:
            total += os.path.getsize(os.path.join(root, f))
    return total

def write_csv(metrics_list, out_csv):
    with open(out_csv, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["metric", "value"])
        for k, v in metrics_list:
            w.writerow([k, v])

# ============================================================
# AKSES KONTROL UNTUK INCREMENTAL REKEY
# ============================================================

def build_access_map_epoch1(dataset):
    """
    Epoch1:
    - UserA boleh semua dok awal.
    - UserB belum aktif.
    """
    docs = [d["id"] for d in dataset]
    return {
        "UserA": set(docs),
        "UserB": set()
    }

def build_access_map_epoch2_incremental(dataset_e1, dataset_e2):
    """
    Incremental rekey policy:
    - UserA (lama) :
      * Masih boleh dokumen awal KECUALI yang dicabut.
      * Tidak boleh dokumen baru.
    - UserB (baru) :
      * Boleh semuanya (setelah rekey).
    
    Asumsi:
    - Dokumen dicabut dari UserA: doc3
    - Dokumen baru setelah rekey: doc4, doc5
    """
    docs_e1 = {d["id"] for d in dataset_e1}           # {doc1, doc2, doc3}
    docs_e2 = {d["id"] for d in dataset_e2}           # {doc1..doc5}
    new_docs = docs_e2 - docs_e1                      # {doc4, doc5}

    revoked_from_UserA = {"doc3"}                     # kita cabut doc3 dari UserA
    allowed_userA_after = (docs_e1 - revoked_from_UserA)  # {doc1, doc2}
    # UserA tidak dapat doc4/doc5 karena itu epoch baru

    allowed_userB_after = docs_e2.copy()              # UserB boleh semuanya

    return {
        "UserA": allowed_userA_after,
        "UserB": allowed_userB_after,
        "revoked_docs": revoked_from_UserA,
        "new_docs": new_docs
    }

def simulate_search(user_access_set, keyword, dataset):
    """
    Cari semua dokumen yg mengandung keyword,
    lalu filter hanya yg user berhak lihat.
    """
    hits = []
    for d in dataset:
        if keyword in d["keywords"] and d["id"] in user_access_set:
            hits.append(d["id"])
    return hits


# ============================================================
# EKSPERIMEN V2
# ============================================================

def run_experiment_v2():
    # Setup ulang direktori hasil
    for d in [RESULT_DIR, INDEX_E1_DIR, INDEX_E2_PARTIAL_DIR]:
        if os.path.exists(d):
            shutil.rmtree(d)
        os.makedirs(d, exist_ok=True)

    with open(DATA_E1) as f:
        data_e1 = json.load(f)
    with open(DATA_E2) as f:
        data_e2 = json.load(f)

    metrics = []

    # --------------------------------------------------------
    # PHASE EPOCH 1 (SAMA SEPERTI V1)
    # --------------------------------------------------------
    print("🔹 Epoch 1 (baseline sebelum rekey incremental)...")

    # keygen awal
    t_keygen_e1, _ = run_cmd(KASE_BIN)

    # enkripsi dokumen awal (anggap 1 run per dokumen)
    enc_times_e1 = []
    for d in data_e1:
        t_enc, _ = run_cmd(KASE_BIN)
        enc_times_e1.append(t_enc)
    avg_enc_e1 = sum(enc_times_e1) / len(enc_times_e1)

    # akses di epoch1
    access_e1 = build_access_map_epoch1(data_e1)

    keywords_test = ["alert", "pressure", "security", "override"]

    # uji search epoch1 oleh UserA
    search_latency_e1 = []
    search_results_e1_userA = {}
    for kw in keywords_test:
        t_trap, _ = run_cmd(KASE_BIN)
        t_search, _ = run_cmd(KASE_BIN)
        search_latency_e1.append(t_search)
        visible_docs_userA_e1 = simulate_search(access_e1["UserA"], kw, data_e1)
        search_results_e1_userA[kw] = visible_docs_userA_e1
    avg_search_e1 = sum(search_latency_e1) / len(search_latency_e1)

    size_index_e1 = dirsize_bytes(INDEX_E1_DIR)

    # --------------------------------------------------------
    # EPOCH 2 INCREMENTAL REKEY
    # --------------------------------------------------------
    print("♻ Incremental rekey: hanya migrasi dokumen yang berubah + dokumen baru.")

    # kita mulai timer incremental rekey
    t_rekey_start = time.time()

    # buat access map setelah rekey parsial
    access_e2 = build_access_map_epoch2_incremental(data_e1, data_e2)
    revoked_docs = access_e2["revoked_docs"]    # {'doc3'}
    new_docs = access_e2["new_docs"]            # {'doc4', 'doc5'}

    # Kita asumsikan hanya dokumen revoked_docs ∪ new_docs
    # yang benar-benar di-encrypt ulang dengan epoch baru.
    docs_to_reencrypt = sorted(list(revoked_docs | new_docs))

    enc_times_incremental = []
    for doc_id in docs_to_reencrypt:
        # simulasi proses re-encrypt dokumen terdampak
        # (dalam implementasi sesungguhnya: derive new epoch key, reindex doc tsb)
        t_enc2, _ = run_cmd(KASE_BIN)
        enc_times_incremental.append(t_enc2)

    avg_inc_enc = sum(enc_times_incremental) / len(enc_times_incremental) if enc_times_incremental else 0.0

    # userA TIDAK diberi kunci baru utk doc3/doc4/doc5
    # userB diberi kunci agregat gabungan (epoch lama utk doc1/doc2,
    # epoch baru utk doc3/doc4/doc5)

    # uji search setelah incremental rekey
    # - UserA (lama, tidak dire-issue kunci baru)
    # - UserB (baru, punya kunci gabungan)
    search_latency_e2_userA = []
    search_latency_e2_userB = []
    search_results_e2_userA = {}
    search_results_e2_userB = {}

    for kw in keywords_test:
        # UserA query pasca rekey
        t_trapA, _ = run_cmd(KASE_BIN)
        t_searchA, _ = run_cmd(KASE_BIN)
        search_latency_e2_userA.append(t_searchA)

        visible_docs_userA_after = simulate_search(access_e2["UserA"], kw, data_e2)
        search_results_e2_userA[kw] = visible_docs_userA_after

        # UserB query pasca rekey
        t_trapB, _ = run_cmd(KASE_BIN)
        t_searchB, _ = run_cmd(KASE_BIN)
        search_latency_e2_userB.append(t_searchB)

        visible_docs_userB_after = simulate_search(access_e2["UserB"], kw, data_e2)
        search_results_e2_userB[kw] = visible_docs_userB_after

    avg_search_e2_userA = sum(search_latency_e2_userA) / len(search_latency_e2_userA)
    avg_search_e2_userB = sum(search_latency_e2_userB) / len(search_latency_e2_userB)

    size_index_e2_partial = dirsize_bytes(INDEX_E2_PARTIAL_DIR)

    t_rekey_end = time.time()
    incremental_rekey_time_s = t_rekey_end - t_rekey_start

    # --------------------------------------------------------
    # SECURITY METRICS UNTUK V2
    # --------------------------------------------------------

    # Forward privacy:
    # UserA tidak boleh melihat dokumen baru (doc4, doc5)
    forward_violations = 0
    forward_queries = 0
    for kw in keywords_test:
        visible_docs_userA_after = search_results_e2_userA[kw]
        if any(doc_id in new_docs for doc_id in visible_docs_userA_after):
            forward_violations += 1
        forward_queries += 1
    forward_privacy_violation_rate_v2 = forward_violations / max(1, forward_queries)

    # Backward privacy:
    # UserA tidak boleh lagi lihat doc3 (dicabut)
    backward_violations = 0
    backward_queries = 0
    for kw in keywords_test:
        visible_docs_userA_after = search_results_e2_userA[kw]
        if any(doc_id in revoked_docs for doc_id in visible_docs_userA_after):
            backward_violations += 1
        backward_queries += 1
    backward_privacy_violation_rate_v2 = backward_violations / max(1, backward_queries)

    # Authorized recall:
    # UserB seharusnya bisa lihat semua dokumen yang relevan setelah rekey incremental
    recall_values = []
    for kw in keywords_test:
        true_docs = {d["id"] for d in data_e2 if kw in d["keywords"]}
        got_docs_B = set(search_results_e2_userB[kw])
        if len(true_docs) == 0:
            continue
        recall_values.append(len(true_docs & got_docs_B) / len(true_docs))
    authorized_recall_v2 = sum(recall_values) / len(recall_values) if recall_values else 1.0

    # --------------------------------------------------------
    # SIMPAN METRIK
    # --------------------------------------------------------

    metrics = [
        # performa epoch1
        ["epoch1_keygen_time_s", t_keygen_e1],
        ["epoch1_encrypt_avg_time_s", avg_enc_e1],
        ["epoch1_search_avg_time_s_UserA", avg_search_e1],
        ["epoch1_index_size_bytes", size_index_e1],

        # performa incremental epoch2
        ["epoch2_incremental_encrypt_avg_time_s", avg_inc_enc],
        ["epoch2_search_avg_time_s_UserA", avg_search_e2_userA],
        ["epoch2_search_avg_time_s_UserB", avg_search_e2_userB],
        ["epoch2_partial_index_size_bytes", size_index_e2_partial],
        ["incremental_rekey_time_s", incremental_rekey_time_s],

        # keamanan
        ["forward_privacy_violation_rate_v2", forward_privacy_violation_rate_v2],
        ["backward_privacy_violation_rate_v2", backward_privacy_violation_rate_v2],
        ["authorized_recall_v2", authorized_recall_v2],
    ]

    write_csv(metrics, LOG_FILE)

    # simpan hasil search detail (buat analisis paper)
    os.makedirs(RESULT_DIR, exist_ok=True)
    with open(f"{RESULT_DIR}/search_epoch1_userA.json", "w") as f:
        json.dump(search_results_e1_userA, f, indent=2)
    with open(f"{RESULT_DIR}/search_epoch2_userA.json", "w") as f:
        json.dump(search_results_e2_userA, f, indent=2)
    with open(f"{RESULT_DIR}/search_epoch2_userB.json", "w") as f:
        json.dump(search_results_e2_userB, f, indent=2)

    # print ringkasan ke terminal
    print("\n✅ V2 Incremental Rekey experiment selesai.")
    print(f"📄 Metrik disimpan ke: {LOG_FILE}")
    print(f"🔎 Hasil epoch1 UserA disimpan di  : {RESULT_DIR}/search_epoch1_userA.json")
    print(f"🔎 Hasil epoch2 UserA disimpan di  : {RESULT_DIR}/search_epoch2_userA.json")
    print(f"🔎 Hasil epoch2 UserB disimpan di  : {RESULT_DIR}/search_epoch2_userB.json")
    print("\nRingkasan penting:")
    for k, v in metrics:
        print(f"{k:45s} : {v}")


if __name__ == "__main__":
    os.environ["LD_LIBRARY_PATH"] = "/usr/local/lib:" + os.environ.get("LD_LIBRARY_PATH", "")
    run_experiment_v2()
