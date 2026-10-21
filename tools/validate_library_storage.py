"""Pinned network-free 1k/2k/2.5k Library gate in owned temporary stores."""

import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from tools import catalog_storage_probe  # noqa: E402
from tools.library_storage_probe import SIZES, ordering_scale, report, scale  # noqa: E402
from tools.validate import check_toolchain, deny_network  # noqa: E402


def main():
    check_toolchain()
    sys.addaudithook(deny_network)
    for count in SIZES:
        with tempfile.TemporaryDirectory(prefix="vestahome-library-probe-") as directory:
            report(scale(Path(directory) / "library.sqlite3", count))
        with tempfile.TemporaryDirectory(prefix="vestahome-library-probe-") as directory:
            report(ordering_scale(Path(directory) / "library.sqlite3", count))
        with tempfile.TemporaryDirectory(prefix="vestahome-catalog-probe-") as directory:
            report(catalog_storage_probe.scale(Path(directory) / "catalog.sqlite3", count))
        with tempfile.TemporaryDirectory(prefix="vestahome-catalog-probe-") as directory:
            report(catalog_storage_probe.ordering_scale(Path(directory) / "catalog.sqlite3", count))
    print("Synthetic Library scale gate passed; no live HA/device or power-loss proof.")


if __name__ == "__main__":
    main()
