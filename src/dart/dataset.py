"""Verify official ILSVRC2012 archives and prepare a portable labeled manifest."""
import argparse
import json
import random
from collections import Counter
from pathlib import Path

from torchvision.datasets import ImageNet
from torchvision.datasets.imagenet import ARCHIVE_META
from torchvision.datasets.utils import check_integrity

from .runtime import write_json, file_hash


def load_records(manifest, root=None, limit=32, seed=0):
    """Read a bounded development subset; never infer labels from predictions."""
    path = Path(manifest).resolve()
    base = Path(root).expanduser().resolve() if root else path.parent
    data = json.loads(path.read_text(encoding="utf-8"))
    if data.get("dataset") != "ILSVRC2012 validation" or limit < 1:
        raise ValueError("Expected an ILSVRC2012 manifest and positive image limit")
    selected = random.Random(seed).sample(data["records"], min(limit, len(data["records"])))
    if not selected:
        raise ValueError("Empty manifest")
    result = []
    for record in selected:
        image = (base / record["path"]).resolve()
        if not image.is_relative_to(base) or not image.is_file():
            raise ValueError("Image must exist inside the dataset root")
        if record.get("sha256") and file_hash(image) != record["sha256"]:
            raise ValueError("Image content differs from frozen manifest")
        label = record["label"]
        if type(label) is not int or not 0 <= label < 1000:
            raise ValueError("Invalid ImageNet class index")
        result.append((str(image), label, record["path"]))
    return result


def prepare(root):
    root = Path(root).expanduser().resolve()
    root.mkdir(parents=True, exist_ok=True)
    for kind in ("val", "devkit"):
        filename, md5 = ARCHIVE_META[kind]
        if not check_integrity(str(root / filename), md5):
            raise ValueError(f"Missing or invalid official archive: {root / filename}")
    dataset = ImageNet(str(root), split="val")
    counts = Counter(dataset.targets)
    if len(dataset) != 50000 or len(counts) != 1000 or set(counts.values()) != {50}:
        raise ValueError("Expected 50,000 validation images, 50 in each of 1,000 classes")
    records = [{"path": Path(path).relative_to(root).as_posix(), "label": label,
                "wnid": dataset.wnids[label]} for path, label in dataset.samples]
    report = {"dataset": "ILSVRC2012 validation", "root": str(root),
              "label_convention": "zero-based torchvision ImageNet class index; sorted WNIDs",
              "count": len(records), "classes": dataset.wnids,
              "verified_archives": {ARCHIVE_META[k][0]: {"md5": ARCHIVE_META[k][1]}
                                    for k in ("val", "devkit")}, "records": records}
    write_json(root / "validation_manifest.json", report)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", default="data/imagenet")
    args = parser.parse_args()
    report = prepare(args.root)
    print(f"Prepared {report['count']} labeled images in {report['root']}/val")


if __name__ == "__main__":
    main()


def validate_partition(path, purpose):
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if purpose == "development" and data.get("partition") in (None, "development"):
        return
    if (data.get("partition_schema") != 1 or data.get("partition") != purpose
            or data.get("count") != len(data["records"])
            or any(not r.get("sha256") for r in data["records"])):
        raise ValueError("Frozen input partition does not match experiment purpose")
