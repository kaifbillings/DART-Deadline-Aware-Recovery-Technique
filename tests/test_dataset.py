import json
from pathlib import Path
import tempfile
import unittest

from dart.dataset import load_records
from dart.planning import arrivals


class DatasetTests(unittest.TestCase):
    def test_labels_and_reproducible_selection(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            records = []
            for i in range(4):
                (root / f"{i}.jpg").touch()
                records.append({"path": f"{i}.jpg", "label": i + 10})
            manifest = root / "manifest.json"
            manifest.write_text(json.dumps({"dataset": "ILSVRC2012 validation", "records": records}))
            selected = load_records(manifest, limit=3, seed=42)
            self.assertEqual(selected, load_records(manifest, limit=3, seed=42))
            self.assertEqual(len(selected), 3)
            for path, label, image_id in selected:
                self.assertEqual(label, int(Path(path).stem) + 10)
                self.assertEqual(Path(path).name, image_id)
            records[0]["path"] = "../outside.jpg"
            manifest.write_text(json.dumps({"dataset": "ILSVRC2012 validation", "records": records}))
            with self.assertRaises(ValueError):
                load_records(manifest, limit=4)

    def test_fixed_arrivals_exclude_end_boundary(self):
        self.assertEqual(len(arrivals(5, 2, 0)), 10)
        self.assertEqual(len(arrivals(100, .1, 0)), 10)
