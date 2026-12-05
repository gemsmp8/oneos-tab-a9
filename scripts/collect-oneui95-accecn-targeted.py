#!/usr/bin/env python3
"""Collect only the remaining One UI Beta 2 ACCECN loader/map evidence.

Windows: py -3 collect-oneui95-accecn-targeted.py [--serial SERIAL]
Requires adb and the ARM64 read-only helper from the GitHub Actions artifact.
The focused ZIP is saved locally and copied to Android's Download folder.
"""
from __future__ import annotations
import argparse
import datetime as dt
import hashlib
import pathlib
import re
import shlex
import shutil
import struct
import subprocess
import sys
import tempfile
import zipfile

# Transferred with write_bytes(ASCII); Windows newline translation cannot
# turn this generated Android shell program into CRLF.
DEVICE_SCRIPT = r'''#!/system/bin/sh
set -u
umask 077
OUT="$1"
HELPER="$2"
STAGE=/data/local/tmp/oneos
mkdir -p "$OUT"
exec >"$OUT/targeted-collection.log" 2>&1
copy_one() {
  src="$1"; rel="$2"
  [ -f "$src" ] || return 1
  mkdir -p "$OUT/$(dirname "$rel")"
  cp "$src" "$OUT/$rel" 2>/dev/null || cat "$src" >"$OUT/$rel" 2>/dev/null
}
{
  echo '=== host identity ==='
  for prop in ro.build.version.sdk ro.build.version.release ro.build.fingerprint ro.product.model; do printf '%s=' "$prop"; getprop "$prop"; done
  for path in /apex/com.android.tethering/bin/netbpfload /system/bin/bpfloader; do
    if [ -e "$path" ]; then ls -lZ "$path"; sha256sum "$path"; copy_one "$path" "host/$(basename "$path")" || true; else echo "missing=$path"; fi
  done
  for path in /apex/com.android.tethering/apex_manifest.pb /apex/com.android.tethering/apex_manifest.json; do copy_one "$path" "host/$(basename "$path")" || true; done
  dumpsys package com.android.tethering 2>&1 | grep -E 'version(Name|Code)|codePath|path:' | head -40 || true
  echo '=== loader logs ==='
  logcat -b all -d -v threadtime 2>/dev/null | grep -Ei 'NetBpfLoad v|BpfLoader version|bpfloader.*(version|skip|ignore)|ignoring ELF object|netbpfload|netd\.o|accecn_option|Failed to load object|failed.*BPF' | tail -n 600 > "$OUT/host-loader.log" || true
  cat "$OUT/host-loader.log"
} > "$OUT/host-loader-report.txt"

FOUND=0
for base in "$STAGE/rootfs/apex/com.android.tethering" "$STAGE/rootfs/apex/com.android.tethering"@* "$STAGE/rootfs/system/apex/com.android.tethering" "$STAGE/rootfs/system/apex/com.android.tethering"@* /apex/com.android.tethering /apex/com.android.tethering@*; do
  [ -d "$base" ] || continue
  if [ -f "$base/bin/netbpfload" ]; then
    copy_one "$base/bin/netbpfload" guest/netbpfload && FOUND=1
    copy_one "$base/apex_manifest.pb" guest/apex_manifest.pb || true
    copy_one "$base/apex_manifest.json" guest/apex_manifest.json || true
    echo "guest_loader_source=$base/bin/netbpfload" >> "$OUT/host-loader-report.txt"
    break
  fi
done
# If only the staged tethering payload is available, make a temporary
# read-only mount and copy just netbpfload + manifest. Always remove our loop.
OWN_LOOP=""; OWN_MOUNT=""
cleanup() { [ -n "$OWN_MOUNT" ] && umount "$OWN_MOUNT" >/dev/null 2>&1 || true; [ -n "$OWN_LOOP" ] && losetup -d "$OWN_LOOP" >/dev/null 2>&1 || true; }
trap cleanup EXIT HUP INT TERM
if [ "$FOUND" -eq 0 ] && [ -f "$STAGE/tethering_payload.img" ] && command -v losetup >/dev/null 2>&1; then
  MNT="$OUT/guest-apex-ro"; mkdir -p "$MNT"
  OWN_LOOP=$(losetup -r -f "$STAGE/tethering_payload.img" 2>/dev/null || true)
  if [ -n "$OWN_LOOP" ]; then
    MAGIC=$(od -An -tx4 -j1024 -N4 "$STAGE/tethering_payload.img" 2>/dev/null | tr -d ' '); FS=ext4; [ "$MAGIC" = e0f5e1e2 ] && FS=erofs
    if mount -t "$FS" -o ro,noload "$OWN_LOOP" "$MNT" 2>/dev/null || mount -t "$FS" -o ro "$OWN_LOOP" "$MNT" 2>/dev/null; then
      OWN_MOUNT="$MNT"; copy_one "$MNT/bin/netbpfload" guest/netbpfload && FOUND=1
      copy_one "$MNT/apex_manifest.pb" guest/apex_manifest.pb || true
      copy_one "$MNT/apex_manifest.json" guest/apex_manifest.json || true
      echo "guest_loader_source=$STAGE/tethering_payload.img (read-only)" >> "$OUT/host-loader-report.txt"
    else echo 'guest_payload_mount=failed (read-only)' >> "$OUT/host-loader-report.txt"; losetup -d "$OWN_LOOP" >/dev/null 2>&1 || true; OWN_LOOP=""; fi
  fi
fi
[ "$FOUND" -eq 1 ] || echo 'guest_netbpfload=not_found_in_staged_or_mounted_apex_paths' >> "$OUT/host-loader-report.txt"
{
  echo '=== pinned map metadata (read-only BPF object queries) ==='
  if [ -x "$HELPER" ]; then "$HELPER"
  elif command -v bpftool >/dev/null 2>&1; then
    for name in sk_storage l4s_accecn_enabled_map tcp_metrics_ringbuf; do bpftool -j map show pinned "/sys/fs/bpf/netd_shared/map_netd_$name" 2>&1 || true; done
  else echo "metadata_helper_missing=$HELPER; bpftool=unavailable"; fi
} > "$OUT/map-metadata.txt" 2>&1
echo "finished=$(date -Iseconds 2>/dev/null || date)" >> "$OUT/targeted-collection.log"
chmod -R a+rX "$OUT" 2>/dev/null || true
'''


def run(cmd: list[str], check: bool = True) -> subprocess.CompletedProcess[str]:
    return subprocess.run(cmd, check=check, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)


def elf_metadata(path: pathlib.Path) -> str:
    data = path.read_bytes()
    lines = [f"file={path.name} size={len(data)} sha256={hashlib.sha256(data).hexdigest()}"]
    if len(data) < 64 or data[:4] != b"\x7fELF":
        return "\n".join(lines + ["elf=not-an-ELF-or-truncated"])
    lines.append(f"elf_class={data[4]} endian={data[5]}")
    if data[4:6] == b"\x02\x01":
        try:
            h = struct.unpack_from("<16sHHIQQQIHHHHHH", data, 0)
            lines.append(f"machine={h[2]} entry={h[4]:#x}")
            phoff, entsize, count = h[5], h[9], h[10]
            for i in range(count):
                off = phoff + i * entsize
                if off + 56 > len(data): break
                typ, _, poff, _, _, size, _, _ = struct.unpack_from("<IIQQQQQQ", data, off)
                if typ != 4 or poff + size > len(data): continue
                pos, end = poff, poff + size
                while pos + 12 <= end:
                    ns, ds, nt = struct.unpack_from("<III", data, pos); pos += 12
                    name = data[pos:pos + ns].rstrip(b"\0"); pos += (ns + 3) & ~3
                    desc = data[pos:pos + ds]; pos += (ds + 3) & ~3
                    if name == b"GNU" and nt == 3: lines.append(f"gnu_build_id={desc.hex()}")
        except (ValueError, IndexError, struct.error) as exc:
            lines.append(f"elf_parse_error={exc}")
    strings = re.findall(rb"[\x20-\x7e]{5,}", data)
    selected = [s.decode("ascii", "replace") for s in strings if re.search(rb"(?i)(netbfpload|bpfloader|version|build.?id|Android [0-9])", s)]
    lines.append("version_strings:")
    lines.extend("  " + s for s in selected[:100])
    return "\n".join(lines)


def enrich(root: pathlib.Path) -> None:
    report = ["Targeted ACCECN follow-up evidence", "No BPF program was loaded or attached."]
    for rel in ("host/netbpfload", "host/bpfloader", "guest/netbpfload"):
        f = root / rel
        if f.is_file(): report.append(elf_metadata(f))
    manifest = root / "guest/apex_manifest.pb"
    if manifest.is_file():
        report.append("guest_apex_manifest_printable_strings:")
        report.extend("  " + x.decode("ascii", "replace") for x in re.findall(rb"[\x20-\x7e]{3,}", manifest.read_bytes())[:80])
    info = root / "host-loader-report.txt"
    if info.is_file(): report.append(info.read_text(encoding="utf-8", errors="replace"))
    log = root / "host-loader.log"
    text = log.read_text(encoding="utf-8", errors="replace") if log.exists() else ""
    versions = re.findall(r"NetBpfLoad\s+v(?:0\.)?([0-9]+)", text, re.IGNORECASE)
    if versions:
        report += ["loader_version_comparison:", "  guest_program_bpfloader_min_ver=3700 (from the previously collected Beta 2 netd.o)",
                   "  host_logged_netbpfload_versions=" + ",".join(versions),
                   "  compare the logged numeric version with 3700; eligible only when host version >= 3700"]
    else: report.append("loader_version_comparison=indeterminate; no numeric NetBpfLoad version line was captured")
    (root / "version-and-gating-report.txt").write_text("\n".join(report) + "\n", encoding="utf-8", newline="\n")


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--serial", help="ADB serial if more than one device is connected")
    p.add_argument("--output", type=pathlib.Path, help="local ZIP output path")
    p.add_argument("--helper", type=pathlib.Path, help="ARM64 metadata helper path")
    a = p.parse_args()
    adb = shutil.which("adb")
    if not adb: print("adb is required (install Android platform-tools and add adb to PATH)", file=sys.stderr); return 2
    base = [adb] + (["-s", a.serial] if a.serial else [])
    devices = run(base + ["devices"], check=False).stdout
    ready = [ln.split()[0] for ln in devices.splitlines()[1:] if len(ln.split()) >= 2 and ln.split()[1] == "device"]
    if not ready: print("No authorized ADB device found", file=sys.stderr); return 2
    if not a.serial and len(ready) != 1: print("Multiple ADB devices; pass --serial: " + ", ".join(ready), file=sys.stderr); return 2
    helper = (a.helper or pathlib.Path(__file__).with_name("oneos_bpf_map_info")).resolve()
    if not helper.is_file(): print("Metadata helper missing; extract oneos-accecn-targeted-collector beside this script or pass --helper.", file=sys.stderr); return 2
    with tempfile.TemporaryDirectory(prefix="oneos-accecn-targeted-") as temp:
        work = pathlib.Path(temp); remote = "/data/local/tmp/oneos_accecn_targeted"
        shell_script = work / "collect.sh"; shell_script.write_bytes(DEVICE_SCRIPT.replace("\r\n", "\n").replace("\r", "\n").encode("ascii"))
        if b"\r" in shell_script.read_bytes(): raise RuntimeError("generated Android shell script contains CR bytes")
        run(base + ["push", str(shell_script), remote + ".sh"])
        run(base + ["push", str(helper), remote + ".helper"])
        run(base + ["shell", "su -c " + shlex.quote("chmod 700 " + remote + ".helper")])
        root_command = "su -c " + shlex.quote("sh " + remote + ".sh " + remote + " " + remote + ".helper")
        result = run(base + ["shell", root_command], check=False)
        if result.returncode: print(result.stdout, file=sys.stderr); return 3
        pulled = work / "pulled"; pulled.mkdir()
        pull = run(base + ["pull", remote, str(pulled)], check=False)
        if pull.returncode: print(pull.stdout, file=sys.stderr); return 4
        source = pulled / pathlib.Path(remote).name
        if not source.is_dir():
            dirs = [x for x in pulled.iterdir() if x.is_dir()]
            if len(dirs) != 1: print("Could not find collected output directory", file=sys.stderr); return 4
            source = dirs[0]
        enrich(source)
        stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        output = (a.output or pathlib.Path.cwd() / f"oneos-accecn-targeted-{stamp}.zip").resolve()
        output.parent.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
            for f in sorted(source.rglob("*")):
                if f.is_file(): z.write(f, f.relative_to(source).as_posix())
        pushed = run(base + ["push", str(output), f"/sdcard/Download/{output.name}"], check=False)
        cleanup_command = "su -c " + shlex.quote("rm -rf " + remote + " " + remote + ".sh " + remote + ".helper")
        run(base + ["shell", cleanup_command], check=False)
        if pushed.returncode: print(f"ZIP is local at {output}, but copying to Android Download failed:\n{pushed.stdout}", file=sys.stderr); return 5
        print(f"Local ZIP: {output}")
        print(f"Android Download: /sdcard/Download/{output.name}")
        print(f"SHA-256: {hashlib.sha256(output.read_bytes()).hexdigest()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
