#!/usr/bin/env python3
"""Safely extract an OCI container export into a symlink-free runtime rootfs."""
import argparse, os, stat, tarfile
from pathlib import Path, PurePosixPath

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--archive", type=Path, required=True)
    parser.add_argument("--destination", type=Path, required=True)
    args = parser.parse_args()
    root = args.destination.resolve()
    root.mkdir(parents=True, exist_ok=False)
    seen = set()
    with tarfile.open(args.archive, "r:*") as archive:
        for member in archive:
            name = member.name.removeprefix("./")
            rel = PurePosixPath(name)
            if name in {"", "."} and member.isdir():
                continue
            if not name or rel.is_absolute() or any(part in {"", ".", ".."} for part in rel.parts):
                raise SystemExit("Unsafe archive path: " + member.name)
            if name in seen:
                raise SystemExit("Duplicate archive path: " + name)
            seen.add(name)
            target = root.joinpath(*rel.parts)
            if target != root and root not in target.parents:
                raise SystemExit("Archive entry escapes rootfs: " + name)
            if member.issym() or member.islnk() or member.isdev() or member.isfifo():
                raise SystemExit("Symlinks, hardlinks and special files are not supported: " + name)
            if member.isdir():
                target.mkdir(parents=True, exist_ok=True)
                target.chmod(stat.S_IMODE(member.mode) & 0o777)
            elif member.isfile():
                target.parent.mkdir(parents=True, exist_ok=True)
                source = archive.extractfile(member)
                if source is None:
                    raise SystemExit("Could not read archive member: " + name)
                with source, target.open("xb") as output:
                    while True:
                        chunk = source.read(1024 * 1024)
                        if not chunk: break
                        output.write(chunk)
                target.chmod(stat.S_IMODE(member.mode) & 0o777)
            else:
                raise SystemExit("Unsupported archive entry: " + name)

if __name__ == "__main__":
    main()
