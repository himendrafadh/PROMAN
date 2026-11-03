#!/usr/bin/env python3
"""Build script for test manifest variant and test extension bundle.

Generates:
1. extension/manifest.test.json (with localhost and 127.0.0.1 included for testing)
2. build/test-extension/ (unpacked extension directory with manifest.json = manifest.test.json)
Leaves production extension/manifest.json completely clean.
"""

from __future__ import annotations

import json
from pathlib import Path
import shutil

ROOT = Path(__file__).resolve().parents[1]
EXT_DIR = ROOT / "extension"
BUILD_DIR = ROOT / "build" / "test-extension"


def build_test_manifest() -> Path:
    prod_manifest_path = EXT_DIR / "manifest.json"
    test_manifest_path = EXT_DIR / "manifest.test.json"

    with open(prod_manifest_path, "r", encoding="utf-8") as f:
        manifest = json.load(f)

    test_patterns = [
        "http://127.0.0.1:*/*",
        "http://127.0.0.1/*",
        "http://localhost:*/*",
        "http://localhost/*",
    ]

    # 1. Add test hosts to host_permissions
    host_perms = manifest.get("host_permissions", [])
    for p in test_patterns:
        if p not in host_perms:
            host_perms.append(p)
    manifest["host_permissions"] = host_perms

    # 2. Add test hosts to content_scripts matches
    for cs in manifest.get("content_scripts", []):
        matches = cs.get("matches", [])
        for p in test_patterns:
            if p not in matches:
                matches.append(p)
        cs["matches"] = matches

    # 3. Add test hosts to web_accessible_resources matches
    for war in manifest.get("web_accessible_resources", []):
        matches = war.get("matches", [])
        for p in test_patterns:
            if p not in matches:
                matches.append(p)
        war["matches"] = matches

    # Write out extension/manifest.test.json
    with open(test_manifest_path, "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2, ensure_ascii=False)
        f.write("\n")

    print(f"Generated {test_manifest_path}")

    # Build ready-to-load unpacked directory for Playwright
    if BUILD_DIR.exists():
        shutil.rmtree(BUILD_DIR)
    BUILD_DIR.mkdir(parents=True, exist_ok=True)

    # Copy extension contents (excluding legacy and test manifests)
    for item in EXT_DIR.iterdir():
        if item.name in ("legacy", "manifest.test.json", "manifest.json"):
            continue
        dest = BUILD_DIR / item.name
        if item.is_dir():
            shutil.copytree(item, dest)
        else:
            shutil.copy2(item, dest)

    # Place manifest.test.json as manifest.json inside build/test-extension/
    shutil.copy2(test_manifest_path, BUILD_DIR / "manifest.json")
    print(f"Prepared Playwright test extension bundle in {BUILD_DIR}")

    return BUILD_DIR


if __name__ == "__main__":
    build_test_manifest()
