<h1 align="center">🔍 Kaggle Leakage Checker</h1>

<p align="center">
  <b>Static analysis tool that flags potential data leakage in Kaggle notebooks and Python scripts.</b><br/>
  Runs locally — your code is parsed with Python's AST, never executed, and never sent anywhere.
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Python-3.10+-3776AB?style=for-the-badge&logo=python&logoColor=white" />
  <img src="https://img.shields.io/badge/Streamlit-FF4B4B?style=for-the-badge&logo=streamlit&logoColor=white" />
  <img src="https://img.shields.io/badge/scikit--learn-F7931E?style=for-the-badge&logo=scikitlearn&logoColor=white" />
  <img src="https://img.shields.io/badge/Chrome-Extension-4285F4?style=for-the-badge&logo=googlechrome&logoColor=white" />
</p>

---

## 🤔 Why?

Data leakage is one of the most common mistakes in ML notebooks: fitting a scaler on the full dataset before splitting, or resampling before cross-validation, gives overly optimistic scores that won't hold up on real data. This tool catches those patterns automatically.

## 🧪 Detection Rules

| Rule | What it catches |
|:--:|---|
| **L01** | `train_test_split` receives features that were already transformed by a fitted scikit-learn preprocessor |
| **L02** | `cross_val_score` / `cross_validate` / `cross_val_predict` receives features transformed *before* the folds were created |
| **L03** | `fit` or `fit_transform` is called on the holdout part returned by `train_test_split` |

Each finding includes the cell or line number, the code snippet, the preprocessing location, and a suggested fix. The Chrome extension additionally flags resampling (e.g. SMOTE) applied before the split or on the holdout.

## 🚀 Three Ways to Run

### 1. Offline web UI (no dependencies)
```bash
python offline.py
```
On Windows you can just double-click **`Jalankan.cmd`**. A local page opens with an example scan; upload your own `.ipynb` or `.py` (max 5 MB).

### 2. Streamlit app
```bash
python -m venv .venv
.venv/bin/pip install -r requirements.txt        # Windows: .venv\Scripts\pip
.venv/bin/streamlit run app.py --server.address 127.0.0.1
```

### 3. Chrome extension
Scan code directly on Kaggle — no Python needed. See [`chrome-extension/`](chrome-extension/README.md).

## ✅ Tests

```bash
python -m unittest -v
```

## 🗂️ Project Structure

```
KaggleLeakageChecker/
├── leakage.py          # Core scanner: notebook parsing + AST analysis
├── app.py              # Streamlit interface
├── offline.py/.html/.js/.css  # Dependency-free local web UI
├── contoh_leakage.py   # Example code that triggers all three rules
├── test_leakage.py     # Unit tests
└── chrome-extension/   # Manifest V3 extension (JS port of the scanner)
```

## ⚠️ Limitations

The scanner follows the saved cell order and tracks direct, top-level variable flow. Custom functions, branching, out-of-order interactive execution, and leakage that only shows up in the data itself (target leakage, future features, duplicates across splits) need manual review. Treat findings as hints, not verdicts.

## 📚 References

- [scikit-learn: Common pitfalls — Data leakage](https://scikit-learn.org/stable/common_pitfalls.html#data-leakage)

---

<p align="center">Made by <a href="https://github.com/Celcouzz">Celvin Saputra</a></p>
