#!/usr/bin/env python3
"""Verify, optionally externally anchor, and rotate the active sandbox audit segment."""
import json
from app.sandbox_runner import SandboxRunner, SandboxUnavailable

try:
    result = SandboxRunner().rotate_audit_log()
except SandboxUnavailable as exc:
    raise SystemExit("Audit rotation failed closed: " + str(exc)) from exc
print(json.dumps(result, indent=2))
