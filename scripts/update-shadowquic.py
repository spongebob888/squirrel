#!/usr/bin/env python3
"""Apply the next stable release from paginated GitHub release JSON."""

import json
from pathlib import Path
import re
import sys
import tomllib

ROOT = Path(__file__).resolve().parent.parent
VERSION = r"(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)"
RELEASE_TAG = re.compile("v" + VERSION)


def version_tuple(match):
    return tuple(map(int, match.groups()))


def replace_version(text, pattern, replacement, expected_count=1):
    updated, count = re.subn(pattern, replacement, text, flags=re.MULTILINE)
    if count != expected_count:
        raise SystemExit(f"Expected {expected_count} matches for {pattern}, found {count}")
    return updated


def update(release_pages):
    manifest_path = ROOT / "native/Cargo.toml"
    manifest_text = manifest_path.read_text()
    manifest = tomllib.loads(manifest_text)
    dependency = manifest["dependencies"]["shadowquic"]
    current_tag = dependency["tag"]
    current_release = RELEASE_TAG.fullmatch(current_tag)
    if current_release is None:
        raise SystemExit(f"Expected a stable ShadowQUIC tag, got {current_tag!r}")

    candidates = [
        version_tuple(match)
        for page in release_pages
        for release in page
        if not release["draft"] and not release["prerelease"]
        if (match := RELEASE_TAG.fullmatch(release["tag_name"])) is not None
        if version_tuple(match) > version_tuple(current_release)
    ]
    if not candidates:
        print(f"No stable ShadowQUIC release newer than {current_tag}", file=sys.stderr)
        return

    next_tag = "v" + ".".join(map(str, min(candidates)))
    current_version = manifest["package"]["version"]
    squirrel_version = re.fullmatch(VERSION, current_version)
    if squirrel_version is None:
        raise SystemExit(f"Expected a stable Squirrel version, got {current_version!r}")
    major, minor, patch = version_tuple(squirrel_version)
    next_version = f"{major}.{minor}.{patch + 1}"

    gradle_path = ROOT / "app/build.gradle.kts"
    gradle = gradle_path.read_text()
    gradle = replace_version(
        gradle, r'^(\s*versionName = System\.getenv\("SQUIRREL_VERSION_NAME"\) \?: )'
        + re.escape(f'"{current_version}"') + r"$",
        lambda match: f'{match[1]}"{next_version}"',
    )
    gradle = replace_version(
        gradle, r'^(\s*versionCode = System\.getenv\("SQUIRREL_VERSION_CODE"\)\?\.toInt\(\) \?: )([0-9]+)$',
        lambda match: f"{match[1]}{int(match[2]) + 1}",
    )
    manifest_text = replace_version(
        manifest_text, r"^(shadowquic = \{ git = " + re.escape(f'"{dependency["git"]}", tag = ')
        + r")" + re.escape(f'"{current_tag}"'),
        lambda match: f'{match[1]}"{next_tag}"', expected_count=2,
    )
    manifest_text = replace_version(
        manifest_text, "^" + re.escape(f'version = "{current_version}"') + "$",
        f'version = "{next_version}"',
    )

    manifest_path.write_text(manifest_text)
    gradle_path.write_text(gradle)
    print(f"shadowquic_tag={next_tag}\nsquirrel_version={next_version}")


if __name__ == "__main__":
    update(json.loads(Path(sys.argv[1]).read_text()))
