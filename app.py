from pathlib import Path

import streamlit as st

from leakage import scan_file


DEMO = Path(__file__).with_name("contoh_leakage.py")
MAX_BYTES = 5 * 1024 * 1024


st.set_page_config(page_title="Kaggle Leakage Checker", page_icon="🔎")
st.title("Kaggle Leakage Checker")
st.write("Cari potensi data leakage pada notebook Python dan pipeline scikit-learn.")
st.caption("Pemindaian berjalan lokal dan hanya membaca kode. Sel notebook tidak dijalankan.")

uploaded = st.file_uploader("Unggah notebook Kaggle atau skrip Python", type=["ipynb", "py"])
use_demo = st.checkbox("Gunakan contoh bawaan", value=uploaded is None, disabled=uploaded is not None)
if uploaded is not None:
    if uploaded.size > MAX_BYTES:
        st.error("Ukuran file maksimum 5 MB.")
        st.stop()
    filename, content = uploaded.name, uploaded.getvalue()
elif use_demo:
    filename, content = DEMO.name, DEMO.read_bytes()
else:
    st.info("Pilih file atau aktifkan contoh bawaan untuk memulai.")
    st.stop()

try:
    scan = scan_file(filename, content)
except (ValueError, RecursionError) as error:
    st.error(f"File gagal dibaca. {error}")
    st.stop()

st.subheader("Hasil pemindaian")
st.text(filename)
left, right = st.columns(2)
left.metric("Blok kode terbaca", scan.checked)
right.metric("Potensi kebocoran", len(scan.findings))

if scan.skipped:
    with st.expander(f"Bagian yang dilewati ({len(scan.skipped)})"):
        for reason in scan.skipped:
            st.text(reason)

if not scan.checked:
    st.warning("Tidak ada blok kode Python yang berhasil dipindai.")
elif not scan.findings:
    st.info("Tidak ada pola yang cocok dengan tiga aturan pemindaian. Dataset dan hasil eksekusi belum diperiksa.")

for finding in scan.findings:
    with st.expander(f"{finding.rule} · {finding.location}", expanded=True):
        st.code(finding.evidence, language="python")
        if finding.origin:
            st.caption(f"Lokasi preprocessing · {finding.origin}")
        st.markdown(finding.detail)
        st.write(f"**Saran perbaikan** · {finding.fix}")

if use_demo and uploaded is None:
    with st.expander("Lihat kode contoh"):
        st.code(content.decode("utf-8"), language="python")
