import os, time, json, csv, subprocess, shutil
from pathlib import Path

# ============================================================
# KONFIGURASI LINGKUNGAN
# ============================================================

# Path ke executable KASE baseline yang sudah kamu build
KASE_BIN = "/mnt/e/fajrin/kase-incremental-rekey/src/bin/bls_sig.exe"

# Folder eksperimen
EXP_ROOT = "/mnt/e/fajrin/kase-incremental-rekey/experiments"
RESULT_DIR = f"{EXP_ROOT}/results"
INDEX_E1_DIR = f"{EXP_ROOT}/index_epoch1"
INDEX_E2_DIR = f"{EXP_ROOT}/index_epoch2"

# Dataset
DATA_E1 = f"{EXP_ROOT}/dataset_epoch1.json"  # dok awal
DATA_E2 = f"{EXP_ROOT}/dataset_epoch2.json"  # dok setelah rekey (tambahan doc4/doc5)

# Output log CSV
LOG_FILE = f"{EXP_ROOT}/v1_full_rekey_metrics.csv"


# ============================================================
# HELPER FUNGI I/O
# ============================================================

def run_cmd(cmd: str):
    t0 = time.time()
    p = subprocess.run(cmd, shell=True, capture_output=True, text=True)
    t1 = time.time()
    if p.returncode != 0:
        print("ERROR:", p.stderr)
        raise RuntimeError(f"Command failed: {cmd}")
    return (t1 - t0), p.stdout.strip()


def dirsize_bytes(path: str):
    """Hitung total ukuran direktori (bytes)."""
    if not os.path.exists(path):
        return 0
    total = 0
    for root, _, files in os.walk(path):
        for f in files:
            total += os.path.getsize(os.path.join(root, f))
    return total


def write_csv(metrics_list, out_csv):
    """Simpan metrik ke CSV."""
    with open(out_csv, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["metric", "value"])
        for k, v in metrics_list:
            w.writerow([k, v])


# ============================================================
# MODEL SEDERHANA UNTUK AKSES USER DAN FORWARD/BACKWARD PRIVACY
# ============================================================

def build_access_map_epoch1(dataset):
    """
    UserA di Epoch1 punya akses penuh terhadap dokumen awal.
    Return: { "UserA": {allowed_docs}, "UserB": {allowed_docs} }
    Di epoch1, UserB belum aktif.
    """
    docs = [d["id"] for d in dataset]
    return {
        "UserA": set(docs),
        "UserB": set()  # belum aktif
    }


def build_access_map_epoch2(dataset):
    """
    Setelah full rekey:
    - UserA dicabut → tidak dapat kunci baru
    - UserB aktif → dapat akses ke semua dokumen epoch2
    """
    docs = [d["id"] for d in dataset]
    return {
        "UserA": set(),        # dicabut
        "UserB": set(docs)     # user baru berhak penuh
    }


def simulate_search(user_access_set, keyword, dataset):
    """
    'Search' di sini disimulasikan secara logika:
    - Dokumen dianggap match jika keyword ada di list keywords dokumen.
    - User hanya boleh melihat dokumen yang dia punya akses.
    Hasil fungsi = daftar docID yang 'akan terlihat' oleh user.
    """
    hits = []
    for d in dataset:
        if keyword in d["keywords"] and d["id"] in user_access_set:
            hits.append(d["id"])
    return hits


# ============================================================
# EKSPERIMEN V1: FULL REKEY
# ============================================================

def run_experiment_v1():
    # Bersihkan direktori hasil lama
    for d in [RESULT_DIR, INDEX_E1_DIR, INDEX_E2_DIR]:
        if os.path.exists(d):
            shutil.rmtree(d)
        os.makedirs(d, exist_ok=True)

    # Muat dataset epoch1 & epoch2
    with open(DATA_E1) as f:
        data_e1 = json.load(f)
    with open(DATA_E2) as f:
        data_e2 = json.load(f)

    metrics = []

    # --------------------------------------------------------
    # PHASE EPOCH 1 (E1)
    # --------------------------------------------------------
    print("🔹 Epoch 1: setup awal (keygen, encrypt dok awal, userA aktif)")
    # kita treat satu run KASE_BIN sebagai 'keygen'
    t_keygen_e1, _ = run_cmd(KASE_BIN)

    # kita treat satu run per dokumen epoch1 sebagai 'encrypt+index'
    enc_times_e1 = []
    for d in data_e1:
        t_enc, _ = run_cmd(KASE_BIN)
        enc_times_e1.append(t_enc)
    avg_enc_e1 = sum(enc_times_e1) / len(enc_times_e1)

    # userA aktif di epoch1
    access_e1 = build_access_map_epoch1(data_e1)

    # uji pencarian awal di epoch1 oleh userA
    keywords_test = ["alert", "pressure", "security", "override"]
    search_latency_e1 = []
    search_results_e1 = {}
    for kw in keywords_test:
        # trapdoor generation simulasi (1 run)
        t_trap, _ = run_cmd(KASE_BIN)
        # search simulasi (1 run)
        t_search, _ = run_cmd(KASE_BIN)
        search_latency_e1.append(t_search)

        visible_docs = simulate_search(access_e1["UserA"], kw, data_e1)
        search_results_e1[kw] = visible_docs

    avg_search_e1 = sum(search_latency_e1) / len(search_latency_e1)

    # anggap index_epoch1 adalah hasil build indeks E1
    # (di implementasi final, kita akan taruh artefak indeks di folder INDEX_E1_DIR)
    size_index_e1 = dirsize_bytes(INDEX_E1_DIR)

    # --------------------------------------------------------
    # TRANSISI KE EPOCH 2 (FULL REKEY)
    # --------------------------------------------------------
    print("🔁 Full rekey: regenerate all keys, re-encrypt semua dokumen, revoke UserA, aktifkan UserB")
    t_rekey_start = time.time()

    # keygen baru
    t_keygen_e2, _ = run_cmd(KASE_BIN)

    # encrypt ulang SEMUA dokumen epoch2 (termasuk dok baru doc4/doc5)
    enc_times_e2 = []
    for d in data_e2:
        t_enc2, _ = run_cmd(KASE_BIN)
        enc_times_e2.append(t_enc2)
    avg_enc_e2 = sum(enc_times_e2) / len(enc_times_e2)

    # buat access map epoch2: UserA dicabut, UserB aktif penuh
    access_e2 = build_access_map_epoch2(data_e2)

    # uji pencarian epoch2 oleh UserB (yang SAH)
    search_latency_e2 = []
    search_results_e2_userB = {}
    for kw in keywords_test:
        t_trap2, _ = run_cmd(KASE_BIN)
        t_search2, _ = run_cmd(KASE_BIN)
        search_latency_e2.append(t_search2)

        visible_docs_userB = simulate_search(access_e2["UserB"], kw, data_e2)
        search_results_e2_userB[kw] = visible_docs_userB

    avg_search_e2 = sum(search_latency_e2) / len(search_latency_e2)

    # anggap index_epoch2 adalah hasil indeks baru pasca rekey
    size_index_e2 = dirsize_bytes(INDEX_E2_DIR)

    t_rekey_end = time.time()
    full_rekey_time = t_rekey_end - t_rekey_start  # total biaya rekey penuh


    # --------------------------------------------------------
    # EVALUASI KEAMANAN (FORWARD/BACKWARD PRIVACY)
    # --------------------------------------------------------

    # Forward privacy:
    # Apakah UserA (yang cuma punya kunci E1) bisa melihat dokumen baru (doc4/doc5)?
    # Dokumen baru = apa yang hanya ada di epoch2 (doc4, doc5)
    new_docs = {d["id"] for d in data_e2} - {d["id"] for d in data_e1}

    forward_violations = 0
    forward_queries = 0
    for kw in keywords_test:
        # apa yang UserA tahu dari epoch1? -> akses_e1["UserA"] + data_e1
        # kita simulasikan UserA mencoba melihat keyword yang ada di epoch2
        visible_from_A_after = simulate_search(access_e1["UserA"], kw, data_e2)
        # cek apakah UserA melihat dokumen baru ini
        if any(doc_id in new_docs for doc_id in visible_from_A_after):
            forward_violations += 1
        forward_queries += 1
    forward_privacy_violation_rate = forward_violations / max(1, forward_queries)

    # Backward privacy:
    # Setelah rekey, UserA seharusnya dicabut total (tidak lagi memiliki akses).
    # Artinya, bahkan dokumen lama pun (doc1, doc2, doc3) tidak boleh lagi bisa diambil oleh AK_E1.
    old_docs = {d["id"] for d in data_e1}

    backward_violations = 0
    backward_queries = 0
    for kw in keywords_test:
        visible_from_A_after = simulate_search(access_e1["UserA"], kw, data_e2)
        # kalau UserA masih bisa lihat dokumen lama setelah rekey → violation
        if any(doc_id in old_docs for doc_id in visible_from_A_after):
            backward_violations += 1
        backward_queries += 1
    backward_privacy_violation_rate = backward_violations / max(1, backward_queries)

    # Authorized recall:
    # Seberapa lengkap UserB (yang SAH di epoch2) bisa melihat dokumen yang memang relevan?
    # Recall dihitung per-keyword.
    recall_values = []
    for kw in keywords_test:
        # ground truth dokumen yang mengandung keyword kw di epoch2
        true_docs = {d["id"] for d in data_e2 if kw in d["keywords"]}
        got_docs = set(simulate_search(access_e2["UserB"], kw, data_e2))
        if len(true_docs) == 0:
            continue
        recall_values.append(len(true_docs & got_docs) / len(true_docs))
    authorized_recall = sum(recall_values) / len(recall_values) if recall_values else 1.0


    # --------------------------------------------------------
    # CATAT SEMUA METRIK
    # --------------------------------------------------------

    metrics = [
        # performa epoch1
        ["epoch1_keygen_time_s", t_keygen_e1],
        ["epoch1_encrypt_avg_time_s", avg_enc_e1],
        ["epoch1_search_avg_time_s", avg_search_e1],
        ["epoch1_index_size_bytes", size_index_e1],

        # performa epoch2 (setelah rekey penuh)
        ["epoch2_keygen_time_s", t_keygen_e2],
        ["epoch2_encrypt_avg_time_s", avg_enc_e2],
        ["epoch2_search_avg_time_s", avg_search_e2],
        ["epoch2_index_size_bytes", size_index_e2],

        # biaya rekey total
        ["full_rekey_time_s", full_rekey_time],

        # properti keamanan
        ["forward_privacy_violation_rate", forward_privacy_violation_rate],
        ["backward_privacy_violation_rate", backward_privacy_violation_rate],
        ["authorized_recall", authorized_recall],
    ]

    # simpan metrik ini dalam CSV
    write_csv(metrics, LOG_FILE)

    # simpan juga hasil visible docs untuk audit/debug
    with open(f"{RESULT_DIR}/search_epoch1_userA.json", "w") as f:
        json.dump(search_results_e1, f, indent=2)

    with open(f"{RESULT_DIR}/search_epoch2_userB.json", "w") as f:
        json.dump(search_results_e2_userB, f, indent=2)

    print("\n✅ V1 Full Rekey experiment selesai.")
    print(f"📄 Metrik disimpan ke: {LOG_FILE}")
    print(f"🔎 Hasil pencarian UserA (E1): {RESULT_DIR}/search_epoch1_userA.json")
    print(f"🔎 Hasil pencarian UserB (E2): {RESULT_DIR}/search_epoch2_userB.json")

    print("\nRingkasan penting:")
    for k, v in metrics:
        print(f"{k:40s} : {v}")


if __name__ == "__main__":
    # Pastikan dynamic linker tahu lokasi libmcl.so
    os.environ["LD_LIBRARY_PATH"] = "/usr/local/lib:" + os.environ.get("LD_LIBRARY_PATH", "")
    run_experiment_v1()
import os, time, json, csv, subprocess, shutil
from pathlib import Path

# ============================================================
# KONFIGURASI LINGKUNGAN
# ============================================================

# Path ke executable KASE baseline yang sudah kamu build
KASE_BIN = "/mnt/e/fajrin/kase-incremental-rekey/src/bin/bls_sig.exe"

# Folder eksperimen
EXP_ROOT = "/mnt/e/fajrin/kase-incremental-rekey/experiments"
RESULT_DIR = f"{EXP_ROOT}/results"
INDEX_E1_DIR = f"{EXP_ROOT}/index_epoch1"
INDEX_E2_DIR = f"{EXP_ROOT}/index_epoch2"

# Dataset
DATA_E1 = f"{EXP_ROOT}/dataset_epoch1.json"  # dok awal
DATA_E2 = f"{EXP_ROOT}/dataset_epoch2.json"  # dok setelah rekey (tambahan doc4/doc5)

# Output log CSV
LOG_FILE = f"{EXP_ROOT}/v1_full_rekey_metrics.csv"


# ============================================================
# HELPER FUNGI I/O
# ============================================================

def run_cmd(cmd: str):
    """
    Jalankan command shell dan ukur lama eksekusi (latency).
    Karena bls_sig.exe belum punya subcommand spesifik,
    kita treat eksekusi binary ini sebagai 'operasi kripto dasar'
    seperti keygen/encrypt/search.
    """
    t0 = time.time()
    p = subprocess.run(cmd, shell=True, capture_output=True, text=True)
    t1 = time.time()
    if p.returncode != 0:
        print("ERROR:", p.stderr)
        raise RuntimeError(f"Command failed: {cmd}")
    return (t1 - t0), p.stdout.strip()


def dirsize_bytes(path: str):
    """Hitung total ukuran direktori (bytes)."""
    if not os.path.exists(path):
        return 0
    total = 0
    for root, _, files in os.walk(path):
        for f in files:
            total += os.path.getsize(os.path.join(root, f))
    return total


def write_csv(metrics_list, out_csv):
    """Simpan metrik ke CSV."""
    with open(out_csv, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["metric", "value"])
        for k, v in metrics_list:
            w.writerow([k, v])


# ============================================================
# MODEL SEDERHANA UNTUK AKSES USER DAN FORWARD/BACKWARD PRIVACY
# ============================================================

def build_access_map_epoch1(dataset):
    """
    UserA di Epoch1 punya akses penuh terhadap dokumen awal.
    Return: { "UserA": {allowed_docs}, "UserB": {allowed_docs} }
    Di epoch1, UserB belum aktif.
    """
    docs = [d["id"] for d in dataset]
    return {
        "UserA": set(docs),
        "UserB": set()  # belum aktif
    }


def build_access_map_epoch2(dataset):
    """
    Setelah full rekey:
    - UserA dicabut → tidak dapat kunci baru
    - UserB aktif → dapat akses ke semua dokumen epoch2
    """
    docs = [d["id"] for d in dataset]
    return {
        "UserA": set(),        # dicabut
        "UserB": set(docs)     # user baru berhak penuh
    }


def simulate_search(user_access_set, keyword, dataset):
    """
    'Search' di sini kita simulasikan secara logika:
    - Dokumen dianggap match jika keyword ada di list keywords dokumen.
    - User hanya boleh melihat dokumen yang dia punya akses.
    Hasil fungsi = daftar docID yang 'akan terlihat' oleh user.
    """
    hits = []
    for d in dataset:
        if keyword in d["keywords"] and d["id"] in user_access_set:
            hits.append(d["id"])
    return hits


# ============================================================
# EKSPERIMEN V1: FULL REKEY
# ============================================================

def run_experiment_v1():
    # Bersihkan direktori hasil lama
    for d in [RESULT_DIR, INDEX_E1_DIR, INDEX_E2_DIR]:
        if os.path.exists(d):
            shutil.rmtree(d)
        os.makedirs(d, exist_ok=True)

    # Muat dataset epoch1 & epoch2
    with open(DATA_E1) as f:
        data_e1 = json.load(f)
    with open(DATA_E2) as f:
        data_e2 = json.load(f)

    metrics = []

    # --------------------------------------------------------
    # PHASE EPOCH 1 (E1)
    # --------------------------------------------------------
    print("🔹 Epoch 1: setup awal (keygen, encrypt dok awal, userA aktif)")
    # kita treat satu run KASE_BIN sebagai 'keygen'
    t_keygen_e1, _ = run_cmd(KASE_BIN)

    # kita treat satu run per dokumen epoch1 sebagai 'encrypt+index'
    enc_times_e1 = []
    for d in data_e1:
        t_enc, _ = run_cmd(KASE_BIN)
        enc_times_e1.append(t_enc)
    avg_enc_e1 = sum(enc_times_e1) / len(enc_times_e1)

    # userA aktif di epoch1
    access_e1 = build_access_map_epoch1(data_e1)

    # uji pencarian awal di epoch1 oleh userA
    keywords_test = ["alert", "pressure", "security", "override"]
    search_latency_e1 = []
    search_results_e1 = {}
    for kw in keywords_test:
        # trapdoor generation simulasi (1 run)
        t_trap, _ = run_cmd(KASE_BIN)
        # search simulasi (1 run)
        t_search, _ = run_cmd(KASE_BIN)
        search_latency_e1.append(t_search)

        visible_docs = simulate_search(access_e1["UserA"], kw, data_e1)
        search_results_e1[kw] = visible_docs

    avg_search_e1 = sum(search_latency_e1) / len(search_latency_e1)

    # anggap index_epoch1 adalah hasil build indeks E1
    # (di implementasi final, kita akan taruh artefak indeks di folder INDEX_E1_DIR)
    size_index_e1 = dirsize_bytes(INDEX_E1_DIR)

    # --------------------------------------------------------
    # TRANSISI KE EPOCH 2 (FULL REKEY)
    # --------------------------------------------------------
    print("🔁 Full rekey: regenerate all keys, re-encrypt semua dokumen, revoke UserA, aktifkan UserB")
    t_rekey_start = time.time()

    # keygen baru
    t_keygen_e2, _ = run_cmd(KASE_BIN)

    # encrypt ulang SEMUA dokumen epoch2 (termasuk dok baru doc4/doc5)
    enc_times_e2 = []
    for d in data_e2:
        t_enc2, _ = run_cmd(KASE_BIN)
        enc_times_e2.append(t_enc2)
    avg_enc_e2 = sum(enc_times_e2) / len(enc_times_e2)

    # buat access map epoch2: UserA dicabut, UserB aktif penuh
    access_e2 = build_access_map_epoch2(data_e2)

    # uji pencarian epoch2 oleh UserB (yang SAH)
    search_latency_e2 = []
    search_results_e2_userB = {}
    for kw in keywords_test:
        t_trap2, _ = run_cmd(KASE_BIN)
        t_search2, _ = run_cmd(KASE_BIN)
        search_latency_e2.append(t_search2)

        visible_docs_userB = simulate_search(access_e2["UserB"], kw, data_e2)
        search_results_e2_userB[kw] = visible_docs_userB

    avg_search_e2 = sum(search_latency_e2) / len(search_latency_e2)

    # anggap index_epoch2 adalah hasil indeks baru pasca rekey
    size_index_e2 = dirsize_bytes(INDEX_E2_DIR)

    t_rekey_end = time.time()
    full_rekey_time = t_rekey_end - t_rekey_start  # total biaya rekey penuh


    # --------------------------------------------------------
    # EVALUASI KEAMANAN (FORWARD/BACKWARD PRIVACY)
    # --------------------------------------------------------

    # Forward privacy:
    # Apakah UserA (yang cuma punya kunci E1) bisa melihat dokumen baru (doc4/doc5)?
    # Dokumen baru = apa yang hanya ada di epoch2 (doc4, doc5)
    new_docs = {d["id"] for d in data_e2} - {d["id"] for d in data_e1}

    forward_violations = 0
    forward_queries = 0
    for kw in keywords_test:
        # apa yang UserA tahu dari epoch1? -> akses_e1["UserA"] + data_e1
        # kita simulasikan UserA mencoba melihat keyword yang ada di epoch2
        visible_from_A_after = simulate_search(access_e1["UserA"], kw, data_e2)
        # cek apakah UserA melihat dokumen baru ini
        if any(doc_id in new_docs for doc_id in visible_from_A_after):
            forward_violations += 1
        forward_queries += 1
    forward_privacy_violation_rate = forward_violations / max(1, forward_queries)

    # Backward privacy:
    # Setelah rekey, UserA seharusnya dicabut total (tidak lagi memiliki akses).
    # Artinya, bahkan dokumen lama pun (doc1, doc2, doc3) tidak boleh lagi bisa diambil oleh AK_E1.
    old_docs = {d["id"] for d in data_e1}

    backward_violations = 0
    backward_queries = 0
    for kw in keywords_test:
        visible_from_A_after = simulate_search(access_e1["UserA"], kw, data_e2)
        # kalau UserA masih bisa lihat dokumen lama setelah rekey → violation
        if any(doc_id in old_docs for doc_id in visible_from_A_after):
            backward_violations += 1
        backward_queries += 1
    backward_privacy_violation_rate = backward_violations / max(1, backward_queries)

    # Authorized recall:
    # Seberapa lengkap UserB (yang SAH di epoch2) bisa melihat dokumen yang memang relevan?
    # Recall dihitung per-keyword.
    recall_values = []
    for kw in keywords_test:
        # ground truth dokumen yang mengandung keyword kw di epoch2
        true_docs = {d["id"] for d in data_e2 if kw in d["keywords"]}
        got_docs = set(simulate_search(access_e2["UserB"], kw, data_e2))
        if len(true_docs) == 0:
            continue
        recall_values.append(len(true_docs & got_docs) / len(true_docs))
    authorized_recall = sum(recall_values) / len(recall_values) if recall_values else 1.0


    # --------------------------------------------------------
    # CATAT SEMUA METRIK
    # --------------------------------------------------------

    metrics = [
        # performa epoch1
        ["epoch1_keygen_time_s", t_keygen_e1],
        ["epoch1_encrypt_avg_time_s", avg_enc_e1],
        ["epoch1_search_avg_time_s", avg_search_e1],
        ["epoch1_index_size_bytes", size_index_e1],

        # performa epoch2 (setelah rekey penuh)
        ["epoch2_keygen_time_s", t_keygen_e2],
        ["epoch2_encrypt_avg_time_s", avg_enc_e2],
        ["epoch2_search_avg_time_s", avg_search_e2],
        ["epoch2_index_size_bytes", size_index_e2],

        # biaya rekey total
        ["full_rekey_time_s", full_rekey_time],

        # properti keamanan
        ["forward_privacy_violation_rate", forward_privacy_violation_rate],
        ["backward_privacy_violation_rate", backward_privacy_violation_rate],
        ["authorized_recall", authorized_recall],
    ]

    # simpan metrik ini dalam CSV
    write_csv(metrics, LOG_FILE)

    # simpan juga hasil visible docs untuk audit/debug
    with open(f"{RESULT_DIR}/search_epoch1_userA.json", "w") as f:
        json.dump(search_results_e1, f, indent=2)

    with open(f"{RESULT_DIR}/search_epoch2_userB.json", "w") as f:
        json.dump(search_results_e2_userB, f, indent=2)

    print("\n✅ V1 Full Rekey experiment selesai.")
    print(f"📄 Metrik disimpan ke: {LOG_FILE}")
    print(f"🔎 Hasil pencarian UserA (E1): {RESULT_DIR}/search_epoch1_userA.json")
    print(f"🔎 Hasil pencarian UserB (E2): {RESULT_DIR}/search_epoch2_userB.json")

    print("\nRingkasan penting:")
    for k, v in metrics:
        print(f"{k:40s} : {v}")


if __name__ == "__main__":
    # Pastikan dynamic linker tahu lokasi libmcl.so
    os.environ["LD_LIBRARY_PATH"] = "/usr/local/lib:" + os.environ.get("LD_LIBRARY_PATH", "")
    run_experiment_v1()
