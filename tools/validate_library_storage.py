"""Pinned network-free 1k/2k/2.5k Library gate in owned temporary stores."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from tools.connected_storage_probe import (  # noqa: E402
    PRODUCTS,
    SIZES,
    StorageFixture,
    ordering_scale,
    report,
    scale,
)
from tools.validate import check_toolchain, deny_network  # noqa: E402


def main():
    check_toolchain()
    sys.addaudithook(deny_network)
    for count in SIZES:
        for product in PRODUCTS:
            for concentrated, probe in ((False, scale), (True, ordering_scale)):
                fixture = StorageFixture(count, product, concentrated=concentrated)
                try:
                    report(probe(fixture))
                finally:
                    fixture.close()
    print("Synthetic Library scale gate passed; no live HA/device or power-loss proof.")


if __name__ == "__main__":
    main()
