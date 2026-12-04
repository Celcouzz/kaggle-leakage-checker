# 🔍 Kaggle Leakage Checker — Chrome Extension

A Manifest V3 extension that scans Kaggle Python code for data leakage right in the browser. No server, no Python install, no external services.

## Installation

1. Open `chrome://extensions` and enable **Developer mode**.
2. Click **Load unpacked** and select this `chrome-extension` folder.
3. Open the extension from the puzzle icon and click **Coba contoh** to see three example findings.

## Ways to Scan

- **Kaggle editor** — open a notebook in edit mode and click **Pindai halaman Kaggle**. The first time, grant access to Kaggle's JupyterLab editor host (the editor runs inside an iframe).
- **Public notebook snippets** — select the code (including imports) and click **Pindai halaman Kaggle**, or paste it into **Tempel kode Python**.
- **Full notebook** — download the `.ipynb` from Kaggle and use **Pindai file** (`.py` also supported, max 5 MB).

Detects preprocessing before the split or fold creation, `fit` on the holdout from `train_test_split`, and resampling such as SMOTE before the split or on the holdout.

## Privacy

Tab access is granted only while you use the extension icon. Code is read only after you press a scan button, and it is never stored or sent anywhere.
