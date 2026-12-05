#!/usr/bin/env python3
"""Offline Ed25519 signing helper for a verified runtime.json manifest."""
import argparse
import base64
import json
import os
import tempfile
from pathlib import Path

from cryptography.hazmat.primitives.serialization import load_pem_private_key

parser = argparse.ArgumentParser()
parser.add_argument("manifest", type=Path)
parser.add_argument("--private-key", type=Path, required=True,
                    help="PEM Ed25519 private key stored outside the runtime package")
args = parser.parse_args()
manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
manifest.pop("signature", None)
private_key = load_pem_private_key(args.private_key.read_bytes(), password=None)
if private_key.__class__.__name__ != "Ed25519PrivateKey":
    raise SystemExit("The signing key must be Ed25519.")
payload = json.dumps(manifest, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
manifest["signature"] = base64.b64encode(private_key.sign(payload)).decode("ascii")
fd, temporary = tempfile.mkstemp(prefix="runtime-manifest-", dir=args.manifest.parent)
try:
    with os.fdopen(fd, "w", encoding="utf-8") as stream:
        json.dump(manifest, stream, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
        stream.write("\n")
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(temporary, args.manifest)
except Exception:
    Path(temporary).unlink(missing_ok=True)
    raise
print("Signed manifest:", args.manifest)
