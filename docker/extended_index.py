"""Compatibility entry point for the verified extended report."""
import argparse
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from equilane.canonical import dumps
from equilane.extended_report import write_report as index

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True)
    report = index(parser.parse_args().input)
    print(dumps(report))
    raise SystemExit(report["exit_code"])
