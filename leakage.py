"""Static checks for common scikit-learn evaluation leaks."""

import ast
import json
from dataclasses import dataclass


@dataclass(frozen=True)
class Location:
    cell: int | None
    line: int

    def __str__(self):
        if self.cell is None:
            return f"Baris {self.line}"
        return f"Sel {self.cell}, baris {self.line}"


@dataclass(frozen=True)
class Finding:
    rule: str
    location: Location
    evidence: str
    detail: str
    fix: str
    origin: Location | None = None


TRANSFORMERS = (
    "sklearn.preprocessing.",
    "sklearn.impute.",
    "sklearn.feature_selection.",
    "sklearn.decomposition.",
    "sklearn.pipeline.",
    "sklearn.compose.ColumnTransformer",
    "sklearn.compose.make_column_transformer",
)
MODEL_SELECTION = "sklearn.model_selection."
CV_FUNCTIONS = {"cross_val_score", "cross_validate", "cross_val_predict"}
FIX = "Masukkan preprocessing dan model ke Pipeline, lalu jalankan split atau cross-validation pada fitur mentah."


def python_cells(filename, content):
    source = content.decode("utf-8-sig")
    if filename.lower().endswith(".py"):
        yield None, source
        return

    notebook = json.loads(source)
    if not isinstance(notebook, dict) or not isinstance(notebook.get("cells"), list):
        raise ValueError("Format notebook tidak valid. Pilih file Jupyter .ipynb.")
    metadata = notebook.get("metadata")
    if isinstance(metadata, dict):
        for key, field in (("language_info", "name"), ("kernelspec", "language")):
            entry = metadata.get(key)
            if isinstance(entry, dict) and isinstance(entry.get(field), str):
                if entry[field].lower() not in {"python", "python3"}:
                    raise ValueError("Notebook harus menggunakan kernel Python.")
    for number, cell in enumerate(notebook["cells"], start=1):
        if not isinstance(cell, dict):
            raise ValueError(f"Format sel {number} tidak valid.")
        if cell.get("cell_type") != "code":
            continue
        source = cell.get("source", "")
        if isinstance(source, list) and all(isinstance(line, str) for line in source):
            source = "".join(source)
        if not isinstance(source, str):
            raise ValueError(f"Kode pada sel {number} tidak valid.")
        yield number, source


class Scan:
    def __init__(self):
        self.imports = {}
        self.objects = {}
        self.origins = {}
        self.holdouts = set()
        self.fitted = {}
        self.findings = []
        self.skipped = []
        self.checked = 0

    def qualified(self, node):
        if isinstance(node, ast.Name):
            return self.imports.get(node.id, "")
        if isinstance(node, ast.Attribute):
            prefix = self.qualified(node.value)
            return f"{prefix}.{node.attr}" if prefix else ""
        return ""

    def object_type(self, node):
        if isinstance(node, ast.Call):
            if isinstance(node.func, ast.Attribute) and node.func.attr == "fit":
                return self.object_type(node.func.value)
            return self.qualified(node.func)
        if isinstance(node, ast.Name):
            return self.objects.get(node.id, "")
        return ""

    def data_name(self, node):
        while isinstance(node, (ast.Attribute, ast.Subscript)):
            node = node.value
        return node.id if isinstance(node, ast.Name) else None

    def data_arg(self, call, index=0):
        for keyword in call.keywords:
            if keyword.arg == "X":
                return keyword.value
        return call.args[index] if len(call.args) > index else None

    def report(self, rule, call, detail, fix, origin=None):
        finding = Finding(
            rule,
            Location(self.cell, call.lineno),
            ast.get_source_segment(self.source, call) or ast.unparse(call),
            detail,
            fix,
            origin,
        )
        if finding not in self.findings:
            self.findings.append(finding)

    def check_call(self, call):
        function = self.qualified(call.func)
        if function == MODEL_SELECTION + "train_test_split":
            for arg in call.args:
                origin = self.transform_origin(arg)
                if origin:
                    self.report(
                        "L01 · Preprocessing sebelum split", call,
                        "Split menerima hasil preprocessing yang sebelumnya di-fit pada data masukan. "
                        "Statistik preprocessing dapat membawa informasi dari bagian evaluasi.",
                        FIX, origin,
                    )

        if function.startswith(MODEL_SELECTION) and function.removeprefix(MODEL_SELECTION) in CV_FUNCTIONS:
            origin = self.transform_origin(self.data_arg(call, index=1))
            if origin:
                self.report(
                    "L02 · Preprocessing di luar cross-validation", call,
                    "Cross-validation menerima fitur yang sudah ditransformasi dengan preprocessing "
                    "yang di-fit sebelum pembagian fold.",
                    FIX, origin,
                )

        if isinstance(call.func, ast.Attribute) and call.func.attr in {"fit", "fit_transform"}:
            name = self.data_name(self.data_arg(call))
            if name in self.holdouts:
                self.report(
                    "L03 · Fit pada data evaluasi", call,
                    f"`{name}` ditelusuri ke bagian holdout dari train_test_split. "
                    "Jika bagian ini dipakai untuk evaluasi, fit ini dapat membocorkan informasinya.",
                    "Fit pada data latih. Gunakan transform, predict, atau score pada data evaluasi sesuai kebutuhan.",
                )

    def transform_origin(self, node):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
            method = node.func
            if method.attr == "fit_transform" and self.object_type(method.value).startswith(TRANSFORMERS):
                return Location(self.cell, node.lineno)
            if method.attr == "transform" and isinstance(method.value, ast.Name):
                return self.fitted.get(method.value.id)
        return self.origins.get(self.data_name(node))

    def bind(self, name, *, object_type="", origin=None, holdout=False):
        for mapping in (self.imports, self.objects, self.origins, self.fitted):
            mapping.pop(name, None)
        self.holdouts.discard(name)
        if object_type:
            self.objects[name] = object_type
        if origin:
            self.origins[name] = origin
        if holdout:
            self.holdouts.add(name)

    def assign(self, targets, value):
        object_type = self.object_type(value)
        origin = self.transform_origin(value)
        holdout = self.data_name(value) in self.holdouts
        fitted = None
        if isinstance(value, ast.Name):
            fitted = self.fitted.get(value.id)
        if isinstance(value, ast.Call) and isinstance(value.func, ast.Attribute):
            if value.func.attr == "fit" and object_type.startswith(TRANSFORMERS):
                fitted = Location(self.cell, value.lineno)
            if value.func.attr in {"transform", "fit_transform"}:
                holdout = self.data_name(self.data_arg(value)) in self.holdouts
        is_split = isinstance(value, ast.Call) and (
            self.qualified(value.func) == MODEL_SELECTION + "train_test_split"
        )
        for target in targets:
            if isinstance(target, ast.Name):
                self.bind(target.id, object_type=object_type, origin=origin, holdout=holdout)
                if fitted:
                    self.fitted[target.id] = fitted
            elif isinstance(target, (ast.Tuple, ast.List)):
                for index, item in enumerate(target.elts):
                    if isinstance(item, ast.Name):
                        self.bind(item.id, holdout=is_split and index % 2 == 1)

    def statement(self, statement):
        if isinstance(statement, (ast.Import, ast.ImportFrom)):
            for item in statement.names:
                if isinstance(statement, ast.ImportFrom):
                    if statement.level or not statement.module or item.name == "*":
                        continue
                    name = item.asname or item.name
                    qualified = f"{statement.module}.{item.name}"
                else:
                    name = item.asname or item.name.split(".")[0]
                    qualified = item.name if item.asname else name
                self.bind(name)
                self.imports[name] = qualified
            return
        if not isinstance(statement, (ast.Expr, ast.Assign, ast.AnnAssign)):
            return

        value = statement.value
        if value is None:
            return
        for node in ast.walk(value):
            if isinstance(node, ast.Call):
                self.check_call(node)
        if isinstance(statement, ast.Assign):
            self.assign(statement.targets, value)
        elif isinstance(statement, ast.AnnAssign):
            self.assign([statement.target], value)

        if isinstance(value, ast.Call) and isinstance(value.func, ast.Attribute):
            receiver = value.func.value
            if (value.func.attr in {"fit", "fit_transform"} and isinstance(receiver, ast.Name)
                    and self.object_type(receiver).startswith(TRANSFORMERS)):
                self.fitted[receiver.id] = Location(self.cell, value.lineno)

    def check_cell(self, number, source):
        lines = source.splitlines()
        first = next((line.strip() for line in lines if line.strip()), "")
        if number is not None and first.startswith("%%"):
            self.skipped.append(f"Sel {number} memakai cell magic dan dilewati.")
            return
        try:
            tree = ast.parse(source)
        except SyntaxError as error:
            self.skipped.append(f"{Location(number, error.lineno or 1)} tidak bisa diproses sebagai Python.")
            return
        self.cell, self.source = number, source
        self.checked += 1
        for statement in tree.body:
            self.statement(statement)


def scan_file(filename, content):
    scan = Scan()
    for number, source in python_cells(filename, content):
        if source.strip():
            scan.check_cell(number, source)
    return scan
