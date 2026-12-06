"""Immutable source snapshots and isolated writable output directories."""
from __future__ import annotations

import os
import shutil
import stat
from pathlib import Path

IGNORED = {".git", "node_modules", ".venv", "venv", "__pycache__", ".pytest_cache", ".mypy_cache"}


def _without_symlink_components(path: Path) -> Path:
    candidate = Path(os.path.abspath(path))
    current = Path(candidate.anchor)
    for part in candidate.parts[1:]:
        current = current / part
        try:
            info = current.lstat()
        except FileNotFoundError:
            continue
        if stat.S_ISLNK(info.st_mode):
            raise ValueError("Source snapshot paths must not contain symbolic links.")
    return candidate


def _same_file(left, right) -> bool:
    left_inode, right_inode = getattr(left, "st_ino", 0), getattr(right, "st_ino", 0)
    left_device, right_device = getattr(left, "st_dev", 0), getattr(right, "st_dev", 0)
    return (not left_inode or not right_inode or left_inode == right_inode) and (
        not left_device or not right_device or left_device == right_device
    )


def _copy_regular_file(entry: Path, target: Path, expected, remaining_bytes: int) -> int:
    flags = os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0)
    descriptor = os.open(entry, flags)
    copied = 0
    try:
        before = os.fstat(descriptor)
        current = entry.lstat()
        if (not stat.S_ISREG(before.st_mode) or not stat.S_ISREG(current.st_mode)
                or not _same_file(expected, before) or not _same_file(before, current)
                or expected.st_size != before.st_size
                or expected.st_mtime_ns != before.st_mtime_ns
                or expected.st_ctime_ns != before.st_ctime_ns or before.st_nlink > 1):
            raise ValueError("Source snapshot detected a changed, linked or non-regular file.")
        with os.fdopen(descriptor, "rb", closefd=False) as source, target.open("xb") as destination:
            while True:
                chunk = source.read(1024 * 1024)
                if not chunk:
                    break
                copied += len(chunk)
                if copied > remaining_bytes:
                    raise ValueError("Source snapshot exceeds the configured size limit.")
                destination.write(chunk)
        after = os.fstat(descriptor)
        if (not _same_file(before, after) or after.st_nlink > 1 or before.st_size != after.st_size
                or before.st_mtime_ns != after.st_mtime_ns
                or before.st_ctime_ns != after.st_ctime_ns
                or copied != before.st_size):
            raise ValueError("Source file changed while its snapshot was being copied.")
        target.chmod(stat.S_IMODE(expected.st_mode) & ~0o222)
        return copied
    finally:
        os.close(descriptor)


def create_source_snapshot(source: Path, snapshot: Path, output: Path):
    source = _without_symlink_components(source)
    snapshot = _without_symlink_components(snapshot)
    output = _without_symlink_components(output)
    if not source.is_dir():
        raise ValueError("Source workspace must be a real directory.")
    paths = (source, snapshot, output)
    for index, left in enumerate(paths):
        for right in paths[index + 1:]:
            if left == right or left in right.parents or right in left.parents:
                raise ValueError("Source, snapshot and output directories must be separate and non-nested.")
    if snapshot.exists() or output.exists():
        raise ValueError("Snapshot and output destinations must not already exist.")
    snapshot.parent.mkdir(parents=True, exist_ok=True)
    output.mkdir(parents=True, mode=0o700)
    snapshot.mkdir(mode=0o700)
    try:
        total_bytes = 0
        total_files = 0
        max_bytes = int(os.getenv("TOMOS_SOURCE_SNAPSHOT_MAX_BYTES", str(1024 * 1024 * 1024)))
        max_files = 250000
        if max_bytes < 1:
            raise ValueError("TOMOS_SOURCE_SNAPSHOT_MAX_BYTES must be positive.")
        for current, dirs, files in os.walk(source, topdown=True, followlinks=False):
            current_path = _without_symlink_components(Path(current))
            if current_path != source and source not in current_path.parents:
                raise ValueError("Source traversal escaped the selected workspace.")
            current_info = current_path.lstat()
            if stat.S_ISLNK(current_info.st_mode) or not stat.S_ISDIR(current_info.st_mode):
                raise ValueError("Source snapshot refuses changed or symbolic-link directories.")
            target_dir = snapshot / current_path.relative_to(source)
            target_dir.mkdir(parents=True, exist_ok=True)
            kept = []
            for name in sorted(dirs):
                entry = current_path / name
                info = entry.lstat()
                if stat.S_ISLNK(info.st_mode) or not stat.S_ISDIR(info.st_mode):
                    raise ValueError("Source snapshot refuses symbolic links and special directories.")
                if name not in IGNORED:
                    kept.append(name)
                    (target_dir / name).mkdir(exist_ok=True)
            dirs[:] = kept
            for name in sorted(files):
                entry = current_path / name
                info = entry.lstat()
                if stat.S_ISLNK(info.st_mode) or not stat.S_ISREG(info.st_mode) or info.st_nlink > 1:
                    raise ValueError("Source snapshot refuses symbolic links, hard links and special files.")
                total_files += 1
                if total_files > max_files:
                    raise ValueError("Source snapshot exceeds the configured file-count limit.")
                target = target_dir / name
                total_bytes += _copy_regular_file(entry, target, info, max_bytes - total_bytes)
        for current, _, _ in os.walk(snapshot, topdown=False):
            Path(current).chmod(0o555)
        output.chmod(0o700)
        return snapshot, output
    except Exception:
        remove_source_snapshot(snapshot)
        shutil.rmtree(output, ignore_errors=True)
        raise


def remove_source_snapshot(snapshot: Path):
    if not snapshot.exists():
        return
    for current, _, files in os.walk(snapshot):
        path = Path(current)
        try:
            path.chmod(0o700)
        except OSError:
            pass
        for name in files:
            try:
                (path / name).chmod(0o600)
            except OSError:
                pass
    shutil.rmtree(snapshot, ignore_errors=True)
