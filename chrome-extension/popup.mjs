import { notebookCells, scanCells } from "./scanner.mjs";
import { EDITOR_ORIGIN, readKaggleCode } from "./kaggle.mjs";

const MAX_BYTES = 5 * 1024 * 1024;
const editorAccess = { origins: [`${EDITOR_ORIGIN}/*`] };
const demo = `from sklearn.preprocessing import StandardScaler
from sklearn.model_selection import train_test_split, cross_val_score

scaled = StandardScaler().fit_transform(X)
X_train, X_valid, y_train, y_valid = train_test_split(scaled, y)
cross_val_score(model, scaled, y)
model.fit(X_valid, y_valid)`;

const status = document.querySelector("#status");
const results = document.querySelector("#results");
const buttons = document.querySelectorAll("button");
const allowEditor = document.querySelector("#allow-editor");

function element(tag, text) {
  const node = document.createElement(tag);
  node.textContent = text;
  return node;
}

async function showScan(source) {
  for (const button of buttons) button.disabled = true;
  results.replaceChildren();
  status.classList.remove("error");
  status.textContent = "Membaca kode…";
  try {
    const { label, cells, note } = await source();
    const { checked, skipped, findings } = scanCells(cells);
    status.textContent = `${label} · ${checked} blok kode · ${findings.length} potensi kebocoran`;
    if (note) results.append(element("p", note));
    if (skipped) results.append(element("p", `${skipped} sel dengan cell magic dilewati.`));
    if (!checked) results.append(element("p", "Tidak ada blok Python yang dapat dipindai."));
    else if (!findings.length) {
      results.append(element("p", "Tidak ada pola yang cocok dengan aturan versi ini. Dataset belum diperiksa."));
    }
    for (const finding of findings) {
      const card = document.createElement("details");
      card.open = true;
      card.append(
        element("summary", `${finding.rule} · ${finding.title} · ${finding.location}`),
        element("pre", finding.evidence),
        element("p", finding.detail)
      );
      if (finding.origin) card.append(element("p", `Lokasi preprocessing · ${finding.origin}`));
      card.append(element("p", `Saran · ${finding.fix}`));
      results.append(card);
    }
  } catch (error) {
    status.classList.add("error");
    status.textContent = error.message;
  } finally {
    for (const button of buttons) button.disabled = false;
  }
}

async function scanPage() {
  allowEditor.hidden = true;
  const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
  if (!tab?.id || !/^https:\/\/(?:www\.)?kaggle\.com\/code\//.test(tab.url || "")) {
    throw new Error("Buka halaman notebook di kaggle.com/code terlebih dahulu.");
  }
  const injection = { func: readKaggleCode, args: [EDITOR_ORIGIN, MAX_BYTES] };
  const [main] = await chrome.scripting.executeScript({ ...injection, target: { tabId: tab.id } });
  if (main.result?.editorOrigin === EDITOR_ORIGIN) {
    if (!await chrome.permissions.contains(editorAccess)) {
      allowEditor.hidden = false;
      throw new Error("Klik Izinkan akses editor Kaggle untuk membaca sel Python di editor.");
    }
    const frames = await chrome.scripting.executeScript({ ...injection, target: { tabId: tab.id, allFrames: true } });
    if (frames.some((frame) => frame.result?.oversized)) throw new Error("Kode terlalu besar untuk dipindai.");
    const cells = frames.find((frame) => frame.frameId !== 0 && frame.result?.cells?.length)?.result.cells;
    if (cells) {
      return {
        label: "Editor Kaggle",
        cells,
        note: "Pemindaian mencakup kode yang dimuat oleh editor. Gunakan file .ipynb untuk memeriksa notebook lengkap.",
      };
    }
    throw new Error("Sel kode belum terbaca. Buka atau perluas sel Python, lalu coba lagi. Kamu juga bisa memilih file .ipynb.");
  }
  if (main.result?.oversized) throw new Error("Kode terlalu panjang. Pilih bagian yang lebih pendek.");
  if (main.result?.selection) return { label: "Cuplikan Kaggle", cells: main.result.cells };
  throw new Error("Buka tab edit notebook Kaggle, sorot kode pada halaman publik, atau pilih file .ipynb.");
}

document.querySelector("#scan-page").addEventListener("click", () => showScan(scanPage));
allowEditor.addEventListener("click", () => {
  const permission = chrome.permissions.request(editorAccess);
  showScan(async () => {
    if (!await permission) throw new Error("Akses editor belum diberikan. Kamu masih bisa memindai file .ipynb.");
    return scanPage();
  });
});

document.querySelector("#upload").addEventListener("submit", (event) => {
  event.preventDefault();
  showScan(async () => {
    const file = document.querySelector("#file").files[0];
    if (!file || file.size > MAX_BYTES) throw new Error("Pilih file .ipynb atau .py maksimum 5 MB.");
    return { label: file.name, cells: notebookCells(file.name, await file.text()) };
  });
});

document.querySelector("#paste-form").addEventListener("submit", (event) => {
  event.preventDefault();
  showScan(() => {
    const source = document.querySelector("#paste").value;
    if (source.length > MAX_BYTES) throw new Error("Kode terlalu panjang. Pilih bagian yang lebih pendek.");
    return { label: "Kode yang ditempel", cells: [{ cell: null, source }] };
  });
});

document.querySelector("#demo").addEventListener("click", () => {
  showScan(() => ({ label: "Contoh bawaan", cells: [{ cell: null, source: demo }] }));
});
