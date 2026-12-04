const MODEL_SELECTION = "sklearn.model_selection.";
const CV = new Set(["cross_val_score", "cross_validate", "cross_val_predict"]);
const TRANSFORMERS = [
  "sklearn.preprocessing.", "sklearn.impute.", "sklearn.feature_selection.",
  "sklearn.decomposition.", "sklearn.pipeline.", "sklearn.compose.",
];
const MATCHING = { "(": ")", "[": "]", "{": "}" };
const RULES = {
  L01: {
    title: "Preprocessing sebelum split",
    detail: "Data yang masuk ke split sudah ditransformasi oleh preprocessing yang di-fit sebelumnya.",
    fix: "Split fitur mentah. Fit preprocessing hanya pada data latih, lalu transform data evaluasi.",
  },
  L02: {
    title: "Preprocessing di luar cross-validation",
    detail: "Fitur yang masuk ke cross-validation sudah ditransformasi sebelum fold dibuat.",
    fix: "Gabungkan preprocessing dan model di Pipeline, lalu berikan fitur mentah ke cross-validation.",
  },
  L03: {
    title: "Fit pada data evaluasi",
    detail: "Pemanggilan fit menerima variabel yang ditelusuri ke bagian holdout dari train_test_split.",
    fix: "Fit pada data latih. Gunakan transform, predict, atau score pada data evaluasi.",
  },
  L04: {
    title: "Resampling melibatkan data evaluasi",
    detail: "Kode menggunakan hasil resampling untuk membagi data atau menjalankan resampling pada bagian holdout.",
    fix: "Jalankan SMOTE atau resampling lain hanya pada data latih di setiap fold. Untuk cross-validation, gunakan Pipeline dari imbalanced-learn.",
  },
};

// Keep offsets and line breaks while masking comments, strings, and line continuations.
function maskPython(source) {
  const ignored = /#[^\n]*|"""[\s\S]*?(?:"""|$)|'''[\s\S]*?(?:'''|$)|"(?:\\[\s\S]|[^"\\\n])*"|(?:')(?:\\[\s\S]|[^'\\\n])*'|\\(?=\n)/g;
  return source.replace(ignored, (part) => part.replace(/[^\n]/g, " "));
}

function topLevelParts(text, separator) {
  const parts = [];
  const stack = [];
  let start = 0;
  for (let index = 0; index < text.length; index++) {
    const char = text[index];
    if (MATCHING[char]) stack.push(MATCHING[char]);
    else if (char === stack.at(-1)) stack.pop();
    else if (!stack.length && char === separator) {
      parts.push(text.slice(start, index).trim());
      start = index + 1;
    }
  }
  parts.push(text.slice(start).trim());
  return parts;
}

function* statements(code) {
  const masked = maskPython(code);
  const lines = masked.split("\n");
  const rawLines = code.split("\n");
  let start = 0;
  const stack = [];
  for (let index = 0; index < lines.length; index++) {
    if (index === start && /^\s*[!%?]/.test(lines[index])) {
      start++;
      continue;
    }
    for (const char of lines[index]) {
      if (MATCHING[char]) stack.push(MATCHING[char]);
      else if (char === stack.at(-1)) stack.pop();
    }
    if (stack.length || rawLines[index].trimEnd().endsWith("\\")) continue;
    if (/^\S/.test(lines[start])) {
      const text = lines.slice(start, index + 1).join("\n").trim();
      if (!/^[!%?]/.test(text)) {
        yield { text, line: start + 1, evidence: rawLines.slice(start, index + 1).join("\n") };
      }
    }
    start = index + 1;
  }
}

function call(expression) {
  if (!expression.endsWith(")")) return null;
  let depth = 0;
  for (let index = expression.length - 1; index >= 0; index--) {
    if (expression[index] === ")") depth++;
    else if (expression[index] === "(" && --depth === 0) {
      return {
        head: expression.slice(0, index).trim(),
        args: topLevelParts(expression.slice(index + 1, -1), ","),
      };
    }
  }
  return null;
}

function baseName(expression) {
  return /^([A-Za-z_]\w*)\s*(?:$|[.\[])/.exec(expression || "")?.[1];
}

function dataArgument(args, position = 0) {
  const keyword = args.find((arg) => /^X\s*=/.test(arg));
  return keyword ? keyword.replace(/^X\s*=\s*/, "") : args[position] || "";
}

function transformer(type) {
  return TRANSFORMERS.some((prefix) => type.startsWith(prefix));
}

function sampler(type) {
  return /^imblearn\.(?:over_sampling|under_sampling|combine)\./.test(type);
}

export function scanCells(cells) {
  const imports = new Map();
  const bindings = new Map();
  const findings = [];
  let checked = 0;
  let skipped = 0;

  function qualify(expression) {
    const [name, ...rest] = expression.split(".");
    const imported = imports.get(name);
    return imported ? [imported, ...rest].join(".") : "";
  }

  function binding(expression) {
    return bindings.get(baseName(expression)) || {};
  }

  function typeOf(expression) {
    const invocation = call(expression);
    if (!invocation) return binding(expression).type || "";
    if (invocation.head.endsWith(".fit")) {
      const receiver = invocation.head.slice(0, -4);
      return binding(receiver).type || qualify(call(receiver)?.head || "");
    }
    return qualify(invocation.head);
  }

  function originOf(expression, location) {
    const invocation = call(expression);
    if (!invocation) return binding(expression).origin;
    const method = /^(.*)\.(fit_transform|transform|fit_resample)$/s.exec(invocation.head);
    if (!method) return undefined;
    if (method[2] === "fit_transform" && transformer(typeOf(method[1]))) return { location };
    if (method[2] === "fit_resample" && sampler(typeOf(method[1]))) return { location, resampled: true };
    if (method[2] === "transform") return binding(method[1]).fit;
    return undefined;
  }

  for (const { cell, source } of cells) {
    if (!source.trim()) continue;
    if (source.trimStart().startsWith("%%")) {
      skipped++;
      continue;
    }
    checked++;
    for (const statement of statements(source.replace(/\r\n?/g, "\n"))) {
      const { text, line, evidence } = statement;
      const location = cell == null ? `Baris ${line}` : `Sel ${cell}, baris ${line}`;
      const imported = /^(?:from\s+([\w.]+)\s+)?import\s+([\s\S]+)$/.exec(text);
      if (imported) {
        const names = imported[2].replace(/^\(\s*|\s*\)$/g, "");
        for (const part of topLevelParts(names, ",")) {
          const name = /^([\w.]+)(?:\s+as\s+(\w+))?$/.exec(part);
          if (!name) continue;
          const key = name[2] || name[1].split(".")[0];
          const qualified = imported[1] ? `${imported[1]}.${name[1]}` : name[2] ? name[1] : key;
          bindings.delete(key);
          imports.set(key, qualified);
        }
        continue;
      }

      const candidate = /^([\w,\s()[\]]+?)\s*=(?!=)\s*([\s\S]*)$/.exec(text);
      const targets = candidate?.[1].trim().replace(/^[([]|[)\]]$/g, "").trim().replace(/,$/, "")
        .split(",").map((part) => part.trim());
      const assignment = targets?.every((target) => /^[A-Za-z_]\w*$/.test(target)) ? candidate : null;
      const loop = /^for\s+.+?\s+in\s+([\s\S]+):$/.exec(text);
      const value = assignment ? assignment[2] : loop?.[1] || text;
      const invocation = call(value);
      const qualified = invocation ? qualify(invocation.head) : "";
      const isSplit = qualified === MODEL_SELECTION + "train_test_split";
      const report = (rule, origin) => findings.push({ rule, ...RULES[rule], location, evidence, origin });
      const method = invocation && /^(.*)\.(fit|fit_transform|transform|fit_resample|split)$/s.exec(invocation.head);
      const data = invocation && dataArgument(invocation.args);

      if (isSplit) {
        const origin = invocation.args.map((arg) => originOf(arg, location)).find(Boolean);
        if (origin) report(origin.resampled ? "L04" : "L01", origin.location);
      }
      if (qualified.startsWith(MODEL_SELECTION) && CV.has(qualified.slice(MODEL_SELECTION.length))) {
        const origin = originOf(dataArgument(invocation.args, 1), location);
        if (origin) report(origin.resampled ? "L04" : "L02", origin.location);
      }
      if (method?.[2] === "split" && typeOf(method[1]).startsWith(MODEL_SELECTION)) {
        const origin = originOf(data, location);
        if (origin?.resampled) report("L04", origin.location);
      }
      if (binding(data).holdout && method) {
        if (method[2] === "fit_resample" && sampler(typeOf(method[1]))) report("L04");
        else if (["fit", "fit_transform"].includes(method[2])) report("L03");
      }

      const type = typeOf(value);
      const next = {
        type,
        origin: originOf(value, location),
        holdout: method && ["fit_transform", "transform", "fit_resample"].includes(method[2])
          ? binding(data).holdout : binding(value).holdout,
        fit: method?.[2] === "fit" && transformer(type) ? { location } : binding(value).fit,
      };
      if (method && ["fit", "fit_transform"].includes(method[2])
          && /^\w+$/.test(method[1]) && transformer(typeOf(method[1]))) {
        binding(method[1]).fit = { location };
      }
      if (assignment) {
        for (const [index, target] of targets.entries()) {
          imports.delete(target);
          bindings.set(target, isSplit && targets.length > 1 ? { holdout: index % 2 === 1 } : { ...next });
        }
      }
    }
  }
  return { findings, checked, skipped };
}

export function notebookCells(filename, source) {
  source = source.replace(/^\uFEFF/, "");
  if (/\.py$/i.test(filename)) return [{ cell: null, source }];
  if (!/\.ipynb$/i.test(filename)) throw new Error("Pilih file .ipynb atau .py.");
  let notebook;
  try {
    notebook = JSON.parse(source);
  } catch {
    throw new Error("File notebook tidak berisi JSON yang valid.");
  }
  if (!Array.isArray(notebook?.cells)) throw new Error("Format notebook tidak valid.");
  const language = notebook.metadata?.language_info?.name || notebook.metadata?.kernelspec?.language;
  if (language && !/^python3?$/i.test(language)) throw new Error("Pilih notebook dengan kernel Python.");
  return notebook.cells.flatMap((cell, index) => {
    if (cell?.cell_type !== "code") return [];
    if (typeof cell.source === "string") return [{ cell: index + 1, source: cell.source }];
    if (Array.isArray(cell.source) && cell.source.every((line) => typeof line === "string")) {
      return [{ cell: index + 1, source: cell.source.join("") }];
    }
    throw new Error(`Format kode di sel ${index + 1} tidak valid.`);
  });
}
