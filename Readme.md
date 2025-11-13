# Incremental Rekey Mechanism for Key-Aggregate Searchable Encryption (KASE)

This repository contains the implementation and experimental framework for our research on an **Incremental Rekey Mechanism (IRM)** designed to enhance Key-Aggregate Searchable Encryption (KASE) with forward and backward privacy, efficient user revocation, and scalable ciphertext migration. The project extends the official KASE implementation by **Kamimura et al. (IEEE Access, 2020)** and introduces a selective re-encryption strategy that significantly reduces rekeying cost while maintaining strong privacy guarantees.

---

## Research Goals
- Add **dynamic access control** to KASE systems  
- Provide **forward and backward privacy** during user revocation  
- Reduce rekey complexity from **O(|D|)** to **O(|ΔD|)**  
- Offer a **fully reproducible experimental framework**  


## Setup & Installation

### 1. Python Environment
```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

### 2. Install MCL Library
```bash
cd src/mcl
make
sudo make install
export LD_LIBRARY_PATH=/usr/local/lib:$LD_LIBRARY_PATH
```

### 3. Compile KASE Code
```bash
cd src/main
make sample
```

---

## Running Experiments

```bash
python experiments/harness_baseline.py
python experiments/harness_v1_full_rekey.py
python experiments/harness_v2_incremental_rekey.py
python experiments/scalability_benchmark.py
```

Results are saved to:
```
experiments/results/
experiments/results/plots/
```

---

## Key Findings

### Privacy
- Forward Privacy: **0% leakage**  
- Backward Privacy: **0% leakage**  
- Authorized Recall: **100%**

### Efficiency
- V1 full rekey grows linearly with |D|: **0.38s → 39.82s**
- V2 incremental rekey remains constant at **~0.19s**

### Scalability (1000 documents)
- Full rekey (V1): **39.82s**  
- Incremental rekey (V2): **0.19s**  
- **Speedup: ~209×**

---

## Citation
Kamimura, M., Yanai, N., Okamura, S., & Cruz, J. P. (2020).  
*Key-Aggregate Searchable Encryption, Revisited: Formal Foundations for Cloud Applications, and Their Implementation.*  
IEEE Access, 8, 24153–24169.

# End of README
