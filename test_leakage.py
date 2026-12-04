import json
import unittest
from pathlib import Path
from textwrap import dedent

from leakage import Location, scan_file


class LeakageTests(unittest.TestCase):
    def scan_python(self, source):
        return scan_file("input.py", dedent(source).encode()).findings

    def test_demo_flags_all_three_rules(self):
        demo = Path(__file__).with_name("contoh_leakage.py")
        scan = scan_file(demo.name, demo.read_bytes())
        self.assertEqual([f.rule[:3] for f in scan.findings], ["L01", "L02", "L03"])

    def test_pipeline_and_train_only_preprocessing(self):
        findings = self.scan_python("""
            from sklearn.model_selection import train_test_split, cross_validate
            from sklearn.preprocessing import StandardScaler
            from sklearn.pipeline import make_pipeline
            X_train, X_val, y_train, y_val = train_test_split(X, y)
            scaler = StandardScaler().fit(X_train)
            scaler.transform(X_val)
            pipeline = make_pipeline(StandardScaler(), model)
            cross_validate(pipeline, X_train, y_train)
            pipeline.fit(X_train, y_train)
        """)
        self.assertEqual(findings, [])

    def test_notebook_locations_and_skipped_cells(self):
        notebook = {"cells": [
            {"cell_type": "markdown", "source": "Pendahuluan"},
            {"cell_type": "code", "source": [
                "from sklearn.preprocessing import StandardScaler as Scaler\n",
                "from sklearn.model_selection import train_test_split as split\n",
                "scaler = Scaler()\n",
                "scaler.fit(X)\n",
                "scaled = scaler.transform(X)\n",
            ]},
            {"cell_type": "code", "source": "%%bash\necho demo"},
            {"cell_type": "code", "source": "a, b = split(scaled)"},
        ]}
        scan = scan_file("input.ipynb", json.dumps(notebook).encode())
        self.assertEqual(scan.checked, 2)
        self.assertEqual(len(scan.skipped), 1)
        self.assertEqual(len(scan.findings), 1)
        self.assertEqual(scan.findings[0].location, Location(4, 1))
        self.assertEqual(scan.findings[0].origin, Location(2, 4))

    def test_reassigned_holdout_has_no_stale_warning(self):
        findings = self.scan_python("""
            from sklearn.model_selection import train_test_split
            train, valid = train_test_split(X)
            valid = train
            model.fit(valid)
        """)
        self.assertEqual(findings, [])

    def test_inline_preprocessing_is_flagged(self):
        findings = self.scan_python("""
            from sklearn.model_selection import cross_val_score
            from sklearn.preprocessing import StandardScaler
            cross_val_score(model, X=StandardScaler().fit_transform(X), y=y)
        """)
        self.assertEqual([f.rule[:3] for f in findings], ["L02"])

    def test_chained_fit_and_transformed_holdout_are_tracked(self):
        findings = self.scan_python("""
            from sklearn.model_selection import train_test_split, cross_validate
            from sklearn.preprocessing import StandardScaler
            train, valid = train_test_split(X)
            scaler = StandardScaler().fit(train)
            train = scaler.transform(train)
            valid = scaler.transform(valid)
            cross_validate(model, train, y_train)
            model.fit(valid, y_valid)
        """)
        self.assertEqual([f.rule[:3] for f in findings], ["L02", "L03"])

    def test_rejects_non_notebook_json(self):
        with self.assertRaisesRegex(ValueError, "Format notebook"):
            scan_file("input.ipynb", b"[]")


if __name__ == "__main__":
    unittest.main()
