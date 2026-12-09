"""Explicit public-metadata review of a Linux candidate; never imports HA."""

import hashlib
import json
import re
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]
SOURCE_EXCEPTIONS = {
    "mock-open": ("1.4.0", "c3ecb6b8c32a5899a4f5bf4495083b598b520c698bba00e1ce2ace6e9c239100"),
    "pyric": ("0.1.6.3", "b539b01cafebd2406c00097f94525ea0f8ecd1dd92f7731f43eac0ef16c2ccc9"),
}


def read_pins(text):
    pins = {}
    current = None
    for line in text.splitlines():
        if not line.strip() or line.startswith("#"):
            continue
        package = re.fullmatch(r"([a-zA-Z0-9_.-]+)==([a-zA-Z0-9_.+-]+)\s*\\?", line)
        digest = re.fullmatch(r"\s+--hash=sha256:([a-f0-9]{64})\s*\\?", line)
        if package:
            current = re.sub(r"[-_.]+", "-", package[1]).lower()
            if current in pins:
                raise ValueError("Duplicate locked package.")
            pins[current] = {"version": package[2], "hashes": set()}
        elif digest and current:
            pins[current]["hashes"].add(digest[1])
        else:
            raise ValueError("Only exact version/hash requirements are allowed.")
    if not pins or len(pins) > 300 or any(not item["hashes"] for item in pins.values()):
        raise ValueError("Incomplete or unbounded package lock.")
    return pins


def metadata_url(name, version):
    if not re.fullmatch(r"[a-z0-9-]+", name) or not re.fullmatch(r"[a-zA-Z0-9_.+-]+", version):
        raise ValueError("Unsafe package identity.")
    return f"https://pypi.org/pypi/{name}/{version}/json"


def supported_tags():
    # Optional maintenance dependency, never needed by the normal foundation gate.
    from packaging.tags import compatible_tags, cpython_tags

    platforms = [f"manylinux_2_{minor}_x86_64" for minor in range(28, 4, -1)]
    platforms += [
        "manylinux2014_x86_64",
        "manylinux2010_x86_64",
        "manylinux1_x86_64",
        "linux_x86_64",
    ]
    tags = list(cpython_tags((3, 14), abis=["cp314"], platforms=platforms))
    tags += list(compatible_tags((3, 14), interpreter="cp314", platforms=platforms))
    return {tag: index for index, tag in reversed(list(enumerate(tags)))}


def review_package(item, ranks):
    from packaging.utils import parse_wheel_filename

    name, pin = item
    url = metadata_url(name, pin["version"])
    with urlopen(url, timeout=20) as response:
        data = response.read(2_000_001)
    if len(data) > 2_000_000:
        raise ValueError("Package metadata exceeds limit.")
    metadata = json.loads(data)
    candidates = []
    for artifact in metadata["urls"]:
        if artifact.get("yanked") or artifact["digests"]["sha256"] not in pin["hashes"]:
            continue
        uri = urlsplit(artifact["url"])
        if (
            uri.scheme != "https"
            or uri.hostname != "files.pythonhosted.org"
            or uri.username
            or uri.password
            or uri.query
            or uri.fragment
        ):
            raise ValueError("Untrusted artifact URL.")
        filename = artifact["filename"]
        if filename.endswith(".whl"):
            _, _, _, tags = parse_wheel_filename(filename)
            positions = [ranks[tag] for tag in tags if tag in ranks]
            if positions:
                candidates.append((min(positions), filename, artifact))
        elif name in SOURCE_EXCEPTIONS:
            version, digest = SOURCE_EXCEPTIONS[name]
            if pin["version"] == version and artifact["digests"]["sha256"] == digest:
                candidates.append((1000000, filename, artifact))
    if not candidates:
        raise ValueError("No reviewed Linux-compatible artifact for " + name)
    artifact = min(candidates, key=lambda candidate: candidate[:2])[2]
    info = metadata["info"]
    return {
        "name": name,
        "version": pin["version"],
        "metadataUrl": url,
        "metadataSha256": hashlib.sha256(data).hexdigest(),
        "licenseExpression": info.get("license_expression"),
        "declaredLicense": (info.get("license") or "")[:512],
        "licenseClassifiers": [
            value for value in info.get("classifiers", []) if value.startswith("License ::")
        ],
        "vulnerabilities": [
            {"id": value["id"], "aliases": value.get("aliases", [])}
            for value in metadata["vulnerabilities"]
        ],
        "artifact": {
            "filename": artifact["filename"],
            "url": artifact["url"],
            "sha256": artifact["digests"]["sha256"],
        },
        "sourceException": not artifact["filename"].endswith(".whl"),
    }


def main():
    candidate = (ROOT / "artifacts/requirements-ha-linux.candidate.lock").read_bytes()
    pins = read_pins(candidate.decode("utf-8"))
    ranks = supported_tags()
    with ThreadPoolExecutor(max_workers=6) as executor:
        packages = list(
            executor.map(lambda item: review_package(item, ranks), sorted(pins.items()))
        )
    lines = ["# Generated Linux x64/CPython 3.14 artifact lock; review tools/review_ha_lock.py."]
    for package in packages:
        lines.extend(
            [
                f"{package['name']}=={package['version']} \\",
                f"    --hash=sha256:{package['artifact']['sha256']}",
            ]
        )
    lock = ("\n".join(lines) + "\n").encode("utf-8")
    (ROOT / "requirements/requirements-ha-linux.lock").write_bytes(lock)
    report = {
        "schemaVersion": 1,
        "reviewedDate": "2026-10-15",
        "target": "cp314-linux-x86_64",
        "candidateSha256": hashlib.sha256(candidate).hexdigest(),
        "lockSha256": hashlib.sha256(lock).hexdigest(),
        "packages": packages,
    }
    (ROOT / "docs/ha-dependencies.json").write_text(
        json.dumps(report, indent=2) + "\n", encoding="utf-8", newline="\n"
    )
    vulnerabilities = [package["name"] for package in packages if package["vulnerabilities"]]
    unknown = [
        package["name"]
        for package in packages
        if not (
            package["licenseExpression"]
            or package["declaredLicense"]
            or package["licenseClassifiers"]
        )
    ]
    print(
        json.dumps(
            {
                "packages": len(packages),
                "vulnerable": vulnerabilities,
                "unknownLicense": unknown,
                "sourceExceptions": [p["name"] for p in packages if p["sourceException"]],
            }
        )
    )
    return 1 if vulnerabilities or unknown else 0


if __name__ == "__main__":
    raise SystemExit(main())
