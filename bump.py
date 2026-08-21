#!/usr/bin/env python3
"""Report and update every pinned dependency in this chezmoi source directory.

Two kinds of pin live here, and they resolve their versions differently:

    binary    an installer from binary-install-scripts, pinned by version in
              .chezmoidata/packages.yaml. The installer downloads a release
              asset, so a tag without a release is useless to it.
    external  files pulled from a git tag by .chezmoiexternal.toml, each with
              a recorded sha256. A tag needs no release to be usable, and
              passage in fact tags versions it never releases.

So "newest stable" is the latest GitHub release for both kinds, while "newest
unstable" means the newest release of any kind for a binary and the newest tag
for an external.

Distribution packages are not pinned at all; pacman -Syu updates those.
"""

import argparse
import hashlib
import json
import os
import pathlib
import re
import subprocess
import sys
import tomllib
import urllib.error
import urllib.request
from dataclasses import dataclass, field

SOURCE = pathlib.Path(__file__).resolve().parent
MANIFEST = SOURCE / ".chezmoidata" / "packages.yaml"
EXTERNALS = SOURCE / ".chezmoiexternal.toml"
INSTALLERS = pathlib.Path.home() / ".local" / "share" / "binary-install-scripts"

RAW_URL = re.compile(r"https://raw\.githubusercontent\.com/([^/]+/[^/]+)/([^/]+)/")
# Couples to the repo="owner/name" line every installer entry point declares.
INSTALLER_REPO = re.compile(r'repo="([^"]+)"')
VERSION = re.compile(r"^v?(\d+(?:\.\d+)*)[.\-_]?([A-Za-z]*)[.\-_]?(\d*)")


def version_key(version):
    """Order versions so a prerelease sorts below its own release but above the
    one before it: 1.12.0 < 1.12.1-prerelease-1 < 1.12.1. Best effort, since
    upstreams disagree about suffixes — passage writes 1.7.4a2, kanata writes
    1.12.1-prerelease-1."""
    found = VERSION.match(version)
    if not found:
        return ((), 0, version, 0)
    release = tuple(int(part) for part in found.group(1).split("."))
    suffix, ordinal = found.group(2).lower(), found.group(3)
    return (release, 0 if suffix else 1, suffix, int(ordinal or 0))


def is_unstable(version):
    found = VERSION.match(version)
    return bool(found and found.group(2))


def github(path):
    request = urllib.request.Request(
        f"https://api.github.com/{path}",
        headers={"Accept": "application/vnd.github+json"},
    )
    token = os.environ.get("GITHUB_TOKEN")
    if token:
        request.add_header("Authorization", f"Bearer {token}")
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.load(response)


def fetch(url):
    with urllib.request.urlopen(url, timeout=30) as response:
        return response.read()


@dataclass
class Pin:
    kind: str
    name: str
    version: str
    repo: str
    # External pins only: the .chezmoiexternal.toml entries sharing this tag.
    entries: list = field(default_factory=list)

    def stable(self):
        """Newest published release, prereleases excluded."""
        try:
            return github(f"repos/{self.repo}/releases/latest")["tag_name"].removeprefix("v")
        except urllib.error.HTTPError as error:
            if error.code == 404:
                return None
            raise

    def unstable(self):
        """Newest version of any kind, from whichever list this pin can use."""
        if self.kind == "binary":
            releases = github(f"repos/{self.repo}/releases?per_page=1")
            return releases[0]["tag_name"].removeprefix("v") if releases else None
        tags = github(f"repos/{self.repo}/tags?per_page=1")
        return tags[0]["name"].removeprefix("v") if tags else None

    def repin(self, version):
        if self.kind == "binary":
            self._repin_binary(version)
        else:
            self._repin_external(version)

    def _repin_binary(self, version):
        pattern = re.compile(
            r"(- script: " + re.escape(self.name) + r"\.sh\n\s+version: )(\S+)"
        )
        text, count = pattern.subn(
            lambda found: found.group(1) + version, MANIFEST.read_text()
        )
        if count != 1:
            sys.exit(f"expected one {self.name} pin in {MANIFEST.name}, found {count}")
        MANIFEST.write_text(text)

    def _repin_external(self, version):
        """Move every file of this repo to the new tag together, refetching each
        one to recompute its digest. A tag that does not carry a file fails
        here rather than silently later, during an apply."""
        text = EXTERNALS.read_text()
        for entry in self.entries:
            url = entry["url"]
            fresh = url.replace(f"/{self.version}/", f"/{version}/", 1)
            body = fetch(fresh)
            if not body:
                sys.exit(f"{fresh} is empty")
            replacements = [(url, fresh)]
            digest = entry.get("checksum", {}).get("sha256")
            if digest:
                replacements.append((digest, hashlib.sha256(body).hexdigest()))
            for old, new in replacements:
                if text.count(old) != 1:
                    sys.exit(f"expected exactly one {old} in {EXTERNALS.name}")
                text = text.replace(old, new)
        EXTERNALS.write_text(text)


def discover():
    """Every pin in the repository, binaries first."""
    pins = []

    data = json.loads(
        subprocess.run(
            ["chezmoi", "data", "--format", "json"],
            capture_output=True,
            check=True,
            text=True,
        ).stdout
    )
    for role in data["packages"]["arch"]["roles"].values():
        for binary in role.get("binaries") or []:
            script = INSTALLERS / binary["script"]
            if not script.is_file():
                sys.exit(f"missing installer: {script}")
            found = INSTALLER_REPO.search(script.read_text())
            if not found:
                sys.exit(f"no repo= line in {script}")
            pins.append(
                Pin(
                    kind="binary",
                    name=binary["script"].removesuffix(".sh"),
                    version=binary["version"],
                    repo=found.group(1),
                )
            )

    # Entries sharing a repository share its tag, so they are one pin.
    with EXTERNALS.open("rb") as handle:
        entries = tomllib.load(handle)
    grouped = {}
    for entry in entries.values():
        found = RAW_URL.match(entry.get("url", ""))
        if found:
            repo, tag = found.groups()
            grouped.setdefault((repo, tag), []).append(entry)
    for (repo, tag), shared in grouped.items():
        pins.append(
            Pin(
                kind="external",
                name=repo.split("/")[-1],
                version=tag,
                repo=repo,
                entries=shared,
            )
        )
    return pins


def select(pins, names):
    if not names:
        return pins
    by_name = {pin.name: pin for pin in pins}
    unknown = [name for name in names if name not in by_name]
    if unknown:
        sys.exit(f"not pinned in this repo: {', '.join(unknown)}")
    return [by_name[name] for name in names]


def confirm(question, assume_yes):
    if assume_yes:
        return True
    if not sys.stdin.isatty():
        print("  not a terminal, so refusing to decide; rerun with --yes")
        return False
    return input(f"  {question} [y/N] ").strip().lower() in ("y", "yes")


def bump(pins, version, allow_unstable, assume_yes, dry_run):
    changed = 0
    failed = False
    for pin in pins:
        target = version or (pin.unstable() if allow_unstable else pin.stable())
        if not target:
            channel = "tag" if allow_unstable else "stable release"
            print(f"{pin.name}: no {channel} found upstream", file=sys.stderr)
            failed = True
            continue

        if target == pin.version:
            print(f"{pin.name}: already pinned to {target}")
            continue

        rollback = version_key(target) < version_key(pin.version)
        if rollback:
            print(f"{pin.name}: WARNING, {target} is older than the pinned {pin.version}.")
            if is_unstable(pin.version) and not allow_unstable:
                print(
                    "  The pin is an unstable version ahead of the newest stable one."
                    " Use --allow-unstable to stay on that track."
                )

        if dry_run:
            verb = "would roll back" if rollback else "would update"
            pending = " (would ask first)" if rollback and not assume_yes else ""
            print(f"{pin.name}: {verb} {pin.version} -> {target}{pending}")
            changed += 1
            continue

        if rollback and not confirm(f"Roll {pin.name} back to {target}?", assume_yes):
            print(f"  left at {pin.version}")
            continue

        pin.repin(target)
        print(f"{pin.name}: {pin.version} -> {target}")
        changed += 1

    if changed:
        print("\nDry run, nothing written." if dry_run else "\nRun 'chezmoi apply' to install.")
    if failed:
        sys.exit(1)


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("names", nargs="*", help="pins to update (default: every pin)")
    parser.add_argument("--version", help="exact version, for a single named pin")
    parser.add_argument(
        "--allow-unstable",
        action="store_true",
        help="take the newest prerelease or tag instead of the newest stable release",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="report what each pin would do, changing nothing",
    )
    parser.add_argument(
        "--yes", action="store_true", help="do not prompt before rolling a pin back"
    )
    args = parser.parse_args()

    if args.version and len(args.names) != 1:
        parser.error("--version applies to exactly one named pin")
    bump(
        select(discover(), args.names),
        args.version,
        args.allow_unstable,
        args.yes,
        args.dry_run,
    )


if __name__ == "__main__":
    main()
