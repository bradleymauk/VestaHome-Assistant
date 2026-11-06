"""Public frontend content identity used to refresh the complete ES module graph."""

import hashlib


def asset_revision(directory):
    """Relative imports inherit a new URL directory when any module changes."""
    digest = hashlib.sha256()
    assets = list(directory.glob("*.js"))
    icon = directory / "icon.png"
    if icon.is_file():
        assets.append(icon)
    for asset in sorted(assets):
        name = asset.name.encode("utf-8")
        content = asset.read_bytes()
        digest.update(len(name).to_bytes(4, "big"))
        digest.update(name)
        digest.update(len(content).to_bytes(8, "big"))
        digest.update(content)
    return digest.hexdigest()[:24]
