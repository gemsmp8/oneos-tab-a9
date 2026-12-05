#!/usr/bin/env python3
"""Create a persistent OneOS APK signing key and local GitHub Actions secret files.

Run from any checkout of this repository. Do not commit or share the generated
local-signing directory. Back up the JKS keystore privately: future APK updates
must use this exact signing identity.
"""
from __future__ import annotations

import base64
import os
import secrets
import shutil
import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "local-signing"
ALIAS = "oneos-release"


def private_write(path: Path, data: str) -> None:
    path.write_text(data, encoding="ascii")
    try:
        path.chmod(0o600)
    except OSError:
        pass


def main() -> int:
    keytool = shutil.which("keytool")
    if not keytool:
        print("Java keytool was not found. Install JDK 21, then rerun this script.", file=sys.stderr)
        return 2
    if OUT.exists():
        print(f"{OUT} already exists. Move it to a private backup before generating another key.", file=sys.stderr)
        return 2

    OUT.mkdir(mode=0o700)
    try:
        try:
            OUT.chmod(0o700)
        except OSError:
            pass
        password = secrets.token_hex(32)
        keystore = OUT / "oneos-release.jks"
        env = os.environ.copy()
        env["ONEOS_SIGNING_PASSWORD"] = password
        subprocess.run(
            [
                keytool,
                "-genkeypair",
                "-keystore", str(keystore),
                "-storetype", "JKS",
                "-storepass:env", "ONEOS_SIGNING_PASSWORD",
                "-keypass:env", "ONEOS_SIGNING_PASSWORD",
                "-alias", ALIAS,
                "-keyalg", "RSA",
                "-keysize", "2048",
                "-validity", "10000",
                "-dname", "CN=OneOS Tab A9 Signing, O=OneOS, C=RO",
            ],
            check=True,
            env=env,
        )
        try:
            keystore.chmod(0o600)
        except OSError:
            pass
        payload = base64.b64encode(keystore.read_bytes()).decode("ascii")
        private_write(OUT / "ONEOS_SIGNING_KEYSTORE_BASE64.txt", payload)
        private_write(OUT / "ONEOS_SIGNING_PASSWORD.txt", password)
        print("Persistent signing key created.")
        print("Add these local file contents as repository Actions secrets:")
        print("  ONEOS_SIGNING_KEYSTORE_BASE64  <- local-signing/ONEOS_SIGNING_KEYSTORE_BASE64.txt")
        print("  ONEOS_SIGNING_PASSWORD        <- local-signing/ONEOS_SIGNING_PASSWORD.txt")
        print("Keep local-signing/oneos-release.jks in a private encrypted backup.")
        print("Do not commit or upload the local-signing directory.")
        return 0
    except Exception:
        shutil.rmtree(OUT, ignore_errors=True)
        raise


if __name__ == "__main__":
    raise SystemExit(main())
