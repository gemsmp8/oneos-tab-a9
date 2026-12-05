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
ROOT_LOOP=""; ROOT_MOUNT=""; PAYLOAD_LOOP=""; PAYLOAD_MOUNT=""
cleanup() {
  [ -n "$PAYLOAD_MOUNT" ] && umount "$PAYLOAD_MOUNT" >/dev/null 2>&1 || true
  [ -n "$PAYLOAD_LOOP" ] && losetup -d "$PAYLOAD_LOOP" >/dev/null 2>&1 || true
  [ -n "$ROOT_MOUNT" ] && umount "$ROOT_MOUNT" >/dev/null 2>&1 || true
  [ -n "$ROOT_LOOP" ] && losetup -d "$ROOT_LOOP" >/dev/null 2>&1 || true
  [ -n "$PAYLOAD_MOUNT" ] && rm -rf "$PAYLOAD_MOUNT"
  [ -n "$ROOT_MOUNT" ] && rm -rf "$ROOT_MOUNT"
}
trap cleanup EXIT HUP INT TERM
copy_guest_loader() {
  loader="$1"; [ -f "$loader" ] || return 1
  copy_one "$loader" guest/netbpfload || return 1
  base=${loader%/bin/netbpfload}
  copy_one "$base/apex_manifest.pb" guest/apex_manifest.pb || true
  copy_one "$base/apex_manifest.json" guest/apex_manifest.json || true
  echo "guest_loader_source=$loader" >> "$OUT/host-loader-report.txt"
  FOUND=1
  return 0
}
# Never use the active /apex path as guest evidence: in this port it resolves
# to the Android 16 host APEX. Read the stored guest image only.
GUEST_ROOT=""
if [ -f "$STAGE/rootfs/system/apex/com.android.tethering.apex" ] ||
   [ -f "$STAGE/rootfs/system/apex/com.android.tethering.capex" ]; then
  GUEST_ROOT="$STAGE/rootfs"
fi
if [ -z "$GUEST_ROOT" ] && [ -f "$STAGE/system.raw" ] && command -v losetup >/dev/null 2>&1; then
  ROOT_MOUNT="$OUT/.guest-system-ro"; mkdir -p "$ROOT_MOUNT"
  ROOT_LOOP=$(losetup -f 2>/dev/null || true)
  if [ -n "$ROOT_LOOP" ] && losetup -r "$ROOT_LOOP" "$STAGE/system.raw" 2>/dev/null; then
    ROOT_FS=ext4; MAGIC=$(od -An -tx4 -j1024 -N4 "$STAGE/system.raw" 2>/dev/null | tr -d ' ')
    [ "$MAGIC" = e0f5e1e2 ] && ROOT_FS=erofs
    if mount -t "$ROOT_FS" -o ro,noload "$ROOT_LOOP" "$ROOT_MOUNT" 2>/dev/null || mount -t "$ROOT_FS" -o ro "$ROOT_LOOP" "$ROOT_MOUNT" 2>/dev/null; then
      GUEST_ROOT="$ROOT_MOUNT"
      echo "guest_system_raw=mounted_read_only fs=$ROOT_FS" >> "$OUT/host-loader-report.txt"
    else
      losetup -d "$ROOT_LOOP" >/dev/null 2>&1 || true; ROOT_LOOP=""
      echo 'guest_system_raw_mount=failed_read_only' >> "$OUT/host-loader-report.txt"
    fi
  fi
fi
if [ -n "$GUEST_ROOT" ]; then
  if [ "$FOUND" -eq 0 ]; then
    APEX=""
    for candidate in "$GUEST_ROOT/system/apex/com.android.tethering.apex" "$GUEST_ROOT/system/apex/com.android.tethering.capex"; do
      [ -f "$candidate" ] && { APEX="$candidate"; break; }
    done
    if [ -n "$APEX" ]; then
      TMP_APEX="$OUT/.guest-tethering.apex"; PAYLOAD="$OUT/.guest-tethering-payload.img"
      case "$APEX" in
        *.capex) unzip -p "$APEX" original_apex > "$TMP_APEX" 2>/dev/null || : ;;
        *) cp "$APEX" "$TMP_APEX" 2>/dev/null || : ;;
      esac
      unzip -p "$TMP_APEX" apex_payload.img > "$PAYLOAD" 2>/dev/null || :
      rm -f "$TMP_APEX"
      if [ -s "$PAYLOAD" ]; then
        PAYLOAD_LOOP=$(losetup -f 2>/dev/null || true); PAYLOAD_MOUNT="$OUT/.guest-apex-ro"; mkdir -p "$PAYLOAD_MOUNT"
        if [ -n "$PAYLOAD_LOOP" ] && losetup -r "$PAYLOAD_LOOP" "$PAYLOAD" 2>/dev/null; then
          PAYLOAD_FS=ext4; MAGIC=$(od -An -tx4 -j1024 -N4 "$PAYLOAD" 2>/dev/null | tr -d ' '); [ "$MAGIC" = e0f5e1e2 ] && PAYLOAD_FS=erofs
          if mount -t "$PAYLOAD_FS" -o ro,noload "$PAYLOAD_LOOP" "$PAYLOAD_MOUNT" 2>/dev/null || mount -t "$PAYLOAD_FS" -o ro "$PAYLOAD_LOOP" "$PAYLOAD_MOUNT" 2>/dev/null; then
            copy_guest_loader "$PAYLOAD_MOUNT/bin/netbpfload" || true
            copy_one "$PAYLOAD_MOUNT/apex_manifest.pb" guest/apex_manifest.pb || true
            copy_one "$PAYLOAD_MOUNT/apex_manifest.json" guest/apex_manifest.json || true
            echo "guest_loader_source=$APEX (extracted and mounted read-only)" >> "$OUT/host-loader-report.txt"
          else
            losetup -d "$PAYLOAD_LOOP" >/dev/null 2>&1 || true; PAYLOAD_LOOP=""
            echo 'guest_tethering_apex_mount=failed_read_only' >> "$OUT/host-loader-report.txt"
          fi
        fi
      fi
      rm -f "$PAYLOAD"
    fi
  fi
fi
if [ "$FOUND" -eq 0 ] && [ -f "$STAGE/tethering_payload.img" ] && command -v losetup >/dev/null 2>&1; then
  PAYLOAD_LOOP=$(losetup -f 2>/dev/null || true); PAYLOAD_MOUNT="$OUT/.guest-apex-ro"; mkdir -p "$PAYLOAD_MOUNT"
  if [ -n "$PAYLOAD_LOOP" ] && losetup -r "$PAYLOAD_LOOP" "$STAGE/tethering_payload.img" 2>/dev/null; then
    PAYLOAD_FS=ext4; MAGIC=$(od -An -tx4 -j1024 -N4 "$STAGE/tethering_payload.img" 2>/dev/null | tr -d ' '); [ "$MAGIC" = e0f5e1e2 ] && PAYLOAD_FS=erofs
    if mount -t "$PAYLOAD_FS" -o ro,noload "$PAYLOAD_LOOP" "$PAYLOAD_MOUNT" 2>/dev/null || mount -t "$PAYLOAD_FS" -o ro "$PAYLOAD_LOOP" "$PAYLOAD_MOUNT" 2>/dev/null; then
      copy_guest_loader "$PAYLOAD_MOUNT/bin/netbpfload" || true
      copy_one "$PAYLOAD_MOUNT/apex_manifest.pb" guest/apex_manifest.pb || true
      copy_one "$PAYLOAD_MOUNT/apex_manifest.json" guest/apex_manifest.json || true
      echo 'guest_loader_source=staged_tethering_payload.img (mounted read-only)' >> "$OUT/host-loader-report.txt"
    else losetup -d "$PAYLOAD_LOOP" >/dev/null 2>&1 || true; PAYLOAD_LOOP=""; fi
  fi
fi
[ "$FOUND" -eq 1 ] || echo 'guest_netbpfload=not_found_in_staged_guest_payload; host APEX was not used as guest evidence' >> "$OUT/host-loader-report.txt"
{
  echo '=== pinned map metadata (read-only BPF object queries) ==='
  if [ -x "$HELPER" ]; then ONEOS_BPF_BTF_DUMP="$OUT/host/sk_storage.btf" "$HELPER"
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


def parse_btf_layout(data: bytes, metadata_path: pathlib.Path) -> list[str]:
    """Print the actual BTF layout attached to the pinned socket-storage map."""
    report = ["host_sk_storage_value_btf_layout:"]
    metadata = metadata_path.read_text(encoding="utf-8", errors="replace") if metadata_path.exists() else ""
    match = re.search(r"pin=.*/map_netd_sk_storage .*?btf_value_type_id=(\d+)", metadata)
    if not match:
        return report + ["  value_type_id=unavailable"]
    wanted = int(match.group(1))
    magic, version, _flags, hdr_len, type_off, type_len, str_off, str_len = struct.unpack_from("<HBBIIIII", data)
    if magic != 0xEB9F or version != 1:
        raise ValueError("unsupported BTF header")
    strings = data[hdr_len + str_off:hdr_len + str_off + str_len]

    def btf_string(offset: int) -> str:
        if offset >= len(strings):
            return ""
        end = strings.find(b"\0", offset)
        return strings[offset:end if end >= 0 else len(strings)].decode("utf-8", "replace")

    types: dict[int, tuple[int, str, int, int, list[tuple[str, int, int]]]] = {}
    pos = hdr_len + type_off
    end = pos + type_len
    type_id = 1
    while pos < end:
        name_off, info, size_type = struct.unpack_from("<III", data, pos)
        pos += 12
        kind = (info >> 24) & 0x1f
        vlen = info & 0xffff
        kflag = info >> 31
        members: list[tuple[str, int, int]] = []
        if kind in (4, 5):
            for _ in range(vlen):
                no, member_type, bit_offset = struct.unpack_from("<III", data, pos)
                pos += 12
                members.append((btf_string(no), member_type, bit_offset))
        elif kind == 1:
            pos += 4
        elif kind == 3:
            pos += 12
        elif kind in (6, 13):
            pos += (8 if kind == 6 else 8) * vlen
        elif kind in (14, 17):
            pos += 4
        elif kind == 15:
            pos += 12 * vlen
        elif kind == 19:
            pos += 12 * vlen
        types[type_id] = (kind, btf_string(name_off), size_type, kflag, members)
        type_id += 1
    resolved = wanted
    seen: set[int] = set()
    while resolved in types and types[resolved][0] in (8, 9, 10, 11, 18):
        if resolved in seen:
            raise ValueError("cyclic BTF typedef")
        seen.add(resolved)
        resolved = types[resolved][2]
    if resolved not in types or types[resolved][0] != 4:
        return report + [f"  typedef_id={wanted} resolved_type_id={resolved} is_not_struct"]
    _kind, name, size, kflag, members = types[resolved]
    report.append(f"  typedef_id={wanted} struct_id={resolved} name={name or '(anonymous)'} size={size}")
    for field, field_type, encoded_offset in members:
        bit_offset = encoded_offset & 0x00ffffff if kflag else encoded_offset
        bit_size = encoded_offset >> 24 if kflag else 0
        report.append(f"  offset={bit_offset // 8} bit={bit_offset % 8} bits={bit_size} name={field} type_id={field_type}")
    return report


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
    host_loader = root / "host/netbpfload"
    guest_loader = root / "guest/netbpfload"
    if host_loader.is_file() and guest_loader.is_file():
        host_hash = hashlib.sha256(host_loader.read_bytes()).hexdigest()
        guest_hash = hashlib.sha256(guest_loader.read_bytes()).hexdigest()
        report.append(f"guest_loader_identity: host_sha256={host_hash} guest_sha256={guest_hash} identical={host_hash == guest_hash}")
        if host_hash == guest_hash:
            report.append("guest_loader_evidence=INVALID_HOST_COPY; loader gating cannot be inferred from this binary")
    else:
        report.append("guest_loader_evidence=missing; host binary was not substituted")
    btf = root / "host/sk_storage.btf"
    if btf.is_file():
        try:
            report.extend(parse_btf_layout(btf.read_bytes(), root / "map-metadata.txt"))
        except (ValueError, struct.error, IndexError) as exc:
            report.append(f"host_sk_storage_btf_parse_error={exc}")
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
