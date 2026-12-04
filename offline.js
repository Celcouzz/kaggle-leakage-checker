const form = document.querySelector("#upload");
const source = document.querySelector("#source");
const demo = document.querySelector("#demo");
const status = document.querySelector("#status");
const results = document.querySelector("#results");
const buttons = form.querySelectorAll("button");

function element(tag, text) {
  const node = document.createElement(tag);
  node.textContent = text;
  return node;
}

function show(data) {
  status.textContent = `${data.name} · ${data.checked} blok kode terbaca · ${data.findings.length} potensi kebocoran`;
  if (data.skipped.length) {
    const skipped = document.createElement("details");
    const list = document.createElement("ul");
    for (const reason of data.skipped) list.append(element("li", reason));
    skipped.append(element("summary", `Bagian yang dilewati (${data.skipped.length})`), list);
    results.append(skipped);
  }

  if (!data.checked) {
    results.append(element("p", "Tidak ada blok kode Python yang berhasil dipindai."));
  } else if (!data.findings.length) {
    results.append(element("p", "Tidak ada pola yang cocok. Dataset dan hasil eksekusi belum diperiksa."));
  }

  for (const finding of data.findings) {
    const card = document.createElement("details");
    card.open = true;
    card.append(
      element("summary", `${finding.rule} · ${finding.location}`),
      element("pre", finding.evidence)
    );
    if (finding.origin) card.append(element("p", `Lokasi preprocessing · ${finding.origin}`));
    card.append(
      element("p", finding.detail.replaceAll("`", "")),
      element("p", `Saran perbaikan · ${finding.fix}`)
    );
    results.append(card);
  }
}

async function scan(file) {
  results.replaceChildren();
  status.classList.remove("error");
  status.textContent = "Memindai kode…";
  for (const button of buttons) button.disabled = true;
  try {
    if (file && file.size > 5 * 1024 * 1024) throw new Error("Ukuran file maksimum 5 MB.");
    const response = file
      ? await fetch(`/scan?${new URLSearchParams({ name: file.name })}`, {
          method: "POST",
          headers: { "Content-Type": "application/octet-stream" },
          body: file,
        })
      : await fetch("/demo");
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || "File gagal dipindai.");
    show(data);
  } catch (error) {
    status.classList.add("error");
    status.textContent = error instanceof TypeError
      ? "Aplikasi lokal tidak dapat dihubungi. Pastikan jendela peluncur masih terbuka."
      : error.message;
  } finally {
    for (const button of buttons) button.disabled = false;
  }
}

form.addEventListener("submit", (event) => {
  event.preventDefault();
  if (source.files[0]) scan(source.files[0]);
});
demo.addEventListener("click", () => scan());
scan();
