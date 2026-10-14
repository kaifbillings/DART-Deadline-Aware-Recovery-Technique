"""Verify official ILSVRC2012 archives and prepare a portable labeled manifest."""
import argparse
from collections import Counter
from pathlib import Path

from torchvision.datasets import ImageNet
from torchvision.datasets.imagenet import ARCHIVE_META
from torchvision.datasets.utils import check_integrity

from .runtime import write_json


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
