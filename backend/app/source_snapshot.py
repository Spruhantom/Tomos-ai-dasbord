"""Immutable source snapshots and isolated writable output directories."""
from __future__ import annotations
import os, shutil, stat
from pathlib import Path
IGNORED = {".git", "node_modules", ".venv", "venv", "__pycache__", ".pytest_cache", ".mypy_cache"}

def create_source_snapshot(source: Path, snapshot: Path, output: Path):
    source = source.absolute()
    if source.is_symlink() or not source.is_dir():
        raise ValueError("Source workspace must be a real directory.")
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
        for current, dirs, files in os.walk(source, topdown=True, followlinks=False):
            current_path = Path(current)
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
                if stat.S_ISLNK(info.st_mode) or not stat.S_ISREG(info.st_mode):
                    raise ValueError("Source snapshot refuses symbolic links and special files.")
                total_bytes += info.st_size
                total_files += 1
                if total_bytes > max_bytes or total_files > max_files:
                    raise ValueError("Source snapshot exceeds configured size or file-count limits.")
                target = target_dir / name
                with entry.open("rb") as src, target.open("xb") as dst:
                    shutil.copyfileobj(src, dst, length=1024 * 1024)
                target.chmod(stat.S_IMODE(info.st_mode) & ~0o222)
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
        try: path.chmod(0o700)
        except OSError: pass
        for name in files:
            try: (path / name).chmod(0o600)
            except OSError: pass
    shutil.rmtree(snapshot, ignore_errors=True)
