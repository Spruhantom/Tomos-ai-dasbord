#!/usr/bin/env python3
"""Create a deterministic, signed TomOS runtime manifest for a curated rootfs."""
from __future__ import annotations
import argparse, base64, gzip, hashlib, json, os, stat, tarfile
from pathlib import Path

def tree_digest(root: Path) -> str:
    digest = hashlib.sha256()
    for current, dirs, files in os.walk(root, topdown=True, followlinks=False):
        base = Path(current); dirs.sort(); files.sort()
        for name in list(dirs):
            path = base / name; info = path.lstat()
            if stat.S_ISLNK(info.st_mode) or not stat.S_ISDIR(info.st_mode):
                raise ValueError("Rootfs contains a symlink or non-directory entry: " + str(path))
            digest.update(b"D\0" + path.relative_to(root).as_posix().encode() + b"\0" +
                          str(stat.S_IMODE(info.st_mode)).encode() + b"\0")
        for name in files:
            path = base / name; info = path.lstat()
            if stat.S_ISLNK(info.st_mode) or not stat.S_ISREG(info.st_mode):
                raise ValueError("Rootfs contains a symlink or special file: " + str(path))
            digest.update(b"F\0" + path.relative_to(root).as_posix().encode() + b"\0" +
                          str(stat.S_IMODE(info.st_mode)).encode() + b"\0")
            with path.open("rb") as stream:
                for chunk in iter(lambda: stream.read(1024 * 1024), b""): digest.update(chunk)
            digest.update(b"\0")
    return digest.hexdigest()

def deterministic_tar(root: Path, destination: Path) -> None:
    with destination.open("wb") as raw:
        with gzip.GzipFile(fileobj=raw, mode="wb", filename="", mtime=0) as compressed:
            with tarfile.open(fileobj=compressed, mode="w", format=tarfile.PAX_FORMAT) as archive:
                for path in sorted(root.rglob("*")):
                    info = path.lstat()
                    if stat.S_ISLNK(info.st_mode) or not (stat.S_ISDIR(info.st_mode) or stat.S_ISREG(info.st_mode)):
                        raise ValueError("Unsupported rootfs entry: " + str(path))
                    item = archive.gettarinfo(str(path), arcname=path.relative_to(root.parent).as_posix())
                    item.uid = item.gid = 0; item.uname = item.gname = ""; item.mtime = 0
                    if item.isfile():
                        with path.open("rb") as stream: archive.addfile(item, stream)
                    else: archive.addfile(item)

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--name", required=True); parser.add_argument("--version", required=True)
    parser.add_argument("--rootfs", type=Path, required=True); parser.add_argument("--base-image", required=True)
    parser.add_argument("--output", type=Path, required=True); parser.add_argument("--executables", required=True)
    args = parser.parse_args()
    if not __import__("re").search(r"@sha256:[0-9a-f]{64}$", args.base_image):
        raise SystemExit("Base image must be pinned by a full @sha256 digest.")
    if args.rootfs.is_symlink(): raise SystemExit("Rootfs source cannot be a symbolic link.")
    root = args.rootfs.resolve(strict=True)
    tree_digest(root)  # Validate the source tree before copying; never follow source links.
    for mount in ("proc", "dev", "tmp"):
        if not (root / mount).is_dir(): raise SystemExit("Rootfs must contain " + mount + "/")
    executables = json.loads(args.executables)
    if not isinstance(executables, dict) or not executables: raise SystemExit("--executables must be a non-empty JSON object.")
    for name, relative in executables.items():
        rel = Path(relative); target = root / rel
        if rel.is_absolute() or ".." in rel.parts or not target.is_file() or not os.access(target, os.X_OK):
            raise SystemExit("Invalid or non-executable mapping: " + str(name))
    args.output.mkdir(parents=True, exist_ok=True)
    profile = args.output / args.name
    if profile.exists(): raise SystemExit("Output profile already exists: " + str(profile))
    profile.mkdir(); image = profile / "rootfs"
    import shutil
    shutil.copytree(root, image, symlinks=False)
    digest = tree_digest(image)
    manifest = {"name": args.name, "version": args.version, "rootfs": "rootfs",
                "rootfs_sha256": digest, "base_image": args.base_image, "executables": executables}
    key_text = os.environ.get("TOMOS_RUNTIME_SIGNING_PRIVATE_KEY", "")
    if not key_text: raise SystemExit("TOMOS_RUNTIME_SIGNING_PRIVATE_KEY is required.")
    try:
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
        private = Ed25519PrivateKey.from_private_bytes(base64.b64decode(key_text, validate=True))
    except Exception as exc: raise SystemExit("Invalid Ed25519 private key: " + str(exc))
    payload = json.dumps(manifest, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
    manifest["signature"] = base64.b64encode(private.sign(payload)).decode()
    (profile / "runtime.json").write_text(json.dumps(manifest, sort_keys=True, indent=2) + "\n", encoding="utf-8")
    deterministic_tar(image, args.output / (args.name + "-" + args.version + ".rootfs.tar.gz"))
    print(json.dumps({"name": args.name, "rootfs_sha256": digest, "profile": str(profile)}, sort_keys=True))

if __name__ == "__main__": main()
