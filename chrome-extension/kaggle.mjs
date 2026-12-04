export const EDITOR_ORIGIN = "https://kkb-production.jupyter-proxy.kaggle.net";

// Chrome serializes the function for each frame, so it takes all dependencies as arguments.
export function readKaggleCode(editorOrigin, limit) {
  if (location.origin === editorOrigin && document.querySelector(".jp-Notebook")) {
    const cells = [];
    let size = 0;
    for (const node of document.querySelectorAll(".jp-Notebook .jp-CodeCell")) {
      const editor = node.querySelector(".jp-InputArea-editor .cm-content");
      if (!editor || !editor.getClientRects().length) continue;
      const source = [...editor.querySelectorAll(".cm-line")]
        .map((line) => line.textContent.replace(/\u200B/g, ""))
        .join("\n");
      if (!source.trim()) continue;
      size += source.length;
      if (size > limit) return { oversized: true };
      const index = node.getAttribute("data-windowed-list-index");
      cells.push({ cell: index && /^\d+$/.test(index) ? Number(index) + 1 : null, source });
    }
    return { cells };
  }

  if (!/^https:\/\/(?:www\.)?kaggle\.com\/code\//.test(location.href)) return null;
  const editor = document.querySelector('iframe[title="Notebook editor cells"]');
  if (editor) {
    return { editorOrigin: new URL(editor.src, location.href).origin };
  }
  const selection = window.getSelection();
  if (!selection || selection.isCollapsed) return null;
  const source = selection.toString();
  if (source.length > limit) return { oversized: true };
  return source.trim() ? { cells: [{ cell: null, source }], selection: true } : null;
}
