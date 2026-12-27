"""Synthetic full catalog for disposable repositories and profiling tools."""

from pathlib import Path

from custom_components.vestahome.library_database import _off_loop
from custom_components.vestahome.library_installation import InstallationRepository


def fixture_catalog():
    _off_loop()
    return (
        Path(__file__).resolve().parents[1] / "contracts/spec/graphic-catalog-v1.json"
    ).read_text(encoding="utf-8")


def catalog_installation(path):
    # Keep exact production owner identity and its startup checks. Substitute
    # only the manifest source on this disposable instance, never process-wide.
    owner = InstallationRepository(path)
    owner._read_catalog = fixture_catalog
    return owner
