#!/usr/bin/env python3
"""Publish GitHub Releases listed in .github/release-requests/*.json.

The tag is created at the workflow commit when it does not already exist.
A tag is never moved. The packaged zip has the repository files at the
archive root, without dotfiles or .github.
Set DRY_RUN=1 to build the zip without tagging or publishing.
"""

import glob
import io
import json
import os
import subprocess
import sys
import tarfile
import time
import zipfile

REQUESTS = sorted(glob.glob(".github/release-requests/*.json"))
ASSET_PREFIX = "Temperature_Control_in_My_Room"


def run(args, check=True, text=True):
    result = subprocess.run(args, capture_output=True, text=text)
    if check and result.returncode != 0:
        err = result.stderr if text else result.stderr.decode("utf-8", "replace")
        sys.stderr.write(err)
        raise SystemExit(result.returncode)
    return result


def valid_tag(tag):
    if not tag.startswith("v"):
        return False
    parts = tag[1:].split(".")
    return len(parts) == 3 and all(part.isdigit() for part in parts)


def git_bytes(args):
    result = run(args, text=False)
    return result.stdout


def tree_files(commit):
    raw = git_bytes(["git", "archive", "--format=tar", commit])
    archive = tarfile.open(fileobj=io.BytesIO(raw), mode="r:")
    files = {}
    for member in archive.getmembers():
        if not member.isfile():
            continue
        path = member.name
        if any(part.startswith(".") for part in path.split("/")):
            continue
        files[path] = archive.extractfile(member).read()
    if not files:
        raise SystemExit(f"{commit} has no files to pack")
    return files


def resolve_commit(tag):
    peeled = run(["git", "rev-parse", "--verify", f"{tag}^{{commit}}"], check=False)
    if peeled.returncode == 0:
        return peeled.stdout.strip()
    return (os.environ.get("GITHUB_SHA") or run(["git", "rev-parse", "HEAD"]).stdout).strip()


def build_zip(files, commit, dest):
    stamp = int(git_bytes(["git", "log", "-1", "--format=%ct", commit]).decode().strip())
    date_time = time.gmtime(stamp)[:6]
    with zipfile.ZipFile(dest, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for path in sorted(files):
            info = zipfile.ZipInfo(path)
            info.date_time = date_time
            info.compress_type = zipfile.ZIP_DEFLATED
            info.flag_bits |= 0x800
            info.external_attr = 0o644 << 16
            archive.writestr(info, files[path])


def release_exists(tag):
    existing = run(["gh", "release", "view", tag], check=False)
    if existing.returncode == 0:
        return True
    message = (existing.stderr + existing.stdout).lower()
    if "release not found" in message or "not found" in message:
        return False
    sys.stderr.write(existing.stderr)
    raise SystemExit(existing.returncode or 1)


def asset_names(tag):
    raw = run(["gh", "release", "view", tag, "--json", "assets"]).stdout
    data = json.loads(raw)
    return [item.get("name", "") for item in data.get("assets", [])]


def ensure_tag(tag, commit, message, dry_run):
    peeled = run(["git", "rev-parse", "--verify", f"{tag}^{{commit}}"], check=False)
    if peeled.returncode == 0:
        actual = peeled.stdout.strip()
        if actual != commit:
            raise SystemExit(f"{tag} points at {actual}, this run resolved {commit}")
        return
    if dry_run:
        print(f"would tag {tag} at {commit}")
        return
    run(["git", "config", "user.name", "github-actions[bot]"])
    run(
        [
            "git",
            "config",
            "user.email",
            "41898282+github-actions[bot]@users.noreply.github.com",
        ]
    )
    run(["git", "tag", "-a", tag, commit, "-m", message])
    run(["git", "push", "origin", f"refs/tags/{tag}"])


def retire(tag, dry_run):
    if not release_exists(tag):
        if not dry_run:
            run(["git", "push", "origin", f":refs/tags/{tag}"], check=False)
        print(f"no release to remove: {tag}")
        return
    print(f"remove: {tag}")
    if dry_run:
        return
    run(["gh", "release", "delete", tag, "--yes", "--cleanup-tag"])


def main():
    if not REQUESTS:
        raise SystemExit("no release requests in .github/release-requests/")

    dry_run = os.environ.get("DRY_RUN") == "1"
    for path in REQUESTS:
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
        tag = data["tag"]
        title = data["title"]
        body = data["body"]
        replaces = data.get("replaces") or []
        if not valid_tag(tag):
            raise SystemExit(f"{path}: tag must look like v1.2.3")
        if not title.strip() or not body.strip():
            raise SystemExit(f"{path}: title and body are required")

        commit = resolve_commit(tag)
        files = tree_files(commit)
        init = files.get("roomfan/__init__.py", b"")
        expected = f'__version__ = "{tag[1:]}"'.encode()
        if expected not in init:
            raise SystemExit(f"{commit} roomfan/__init__.py is not {tag}")

        asset = f"{ASSET_PREFIX}-{tag}.zip"
        zip_path = f"/tmp/{asset}"
        build_zip(files, commit, zip_path)
        print(f"zip: {zip_path} ({os.path.getsize(zip_path)} bytes) from {commit}")

        if release_exists(tag):
            print(f"exists: {tag}")
            if asset not in asset_names(tag):
                print(f"upload: {asset}")
                if not dry_run:
                    run(["gh", "release", "upload", tag, zip_path, "--clobber"])
        else:
            print(f"create: {tag} -> {commit}")
            ensure_tag(tag, commit, title, dry_run)
            if not dry_run:
                notes = f"/tmp/{tag}-notes.txt"
                with open(notes, "w", encoding="utf-8") as handle:
                    handle.write(body if body.endswith("\n") else body + "\n")
                run(
                    [
                        "gh",
                        "release",
                        "create",
                        tag,
                        zip_path,
                        "--title",
                        title,
                        "--notes-file",
                        notes,
                        "--verify-tag",
                    ]
                )
            print(f"published: {tag}")

        for old in replaces:
            if old == tag or not valid_tag(old):
                raise SystemExit(f"{path}: cannot replace {old}")
            retire(old, dry_run)


if __name__ == "__main__":
    main()
