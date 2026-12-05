#!/usr/bin/env python3
"""Read-only ACCECN evidence collector for the OneOS SM-X110 guest stage.

Requires host adb and Python 3. Run with the tablet connected and KernelSU
available: python scripts/collect-oneui95-accecn.py [--serial SERIAL]

The device-side collector only reads files and procfs/sysfs/BPF metadata. It
mounts guest images read-only when needed, never loads/attaches BPF, then the
host packages the evidence and pushes one ZIP to /sdcard/Download.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import pathlib
import shlex
import shutil
import subprocess
import sys
import tempfile
import zipfile


DEVICE_SCRIPT = r'''#!/system/bin/sh
set -u
umask 077
OUT="$1"
STAGE=/data/local/tmp/oneos
ROOTFS="$STAGE/rootfs"
TMP="$OUT/mnt"
mkdir -p "$OUT" "$TMP"
exec >"$OUT/device-collection.log" 2>&1
echo "collection_started=$(date -Iseconds 2>/dev/null || date)"
echo "stage=$STAGE"

# Track only mounts and read-only loop devices created by this collector.
OWN_MOUNTS=""
OWN_LOOPS=""
cleanup() {
    for m in $OWN_MOUNTS; do umount "$m" >/dev/null 2>&1 || true; done
    for l in $OWN_LOOPS; do losetup -d "$l" >/dev/null 2>&1 || true; done
}
trap cleanup EXIT HUP INT TERM

copy_file() {
    src="$1"; rel="$2"
    [ -f "$src" ] || return 0
    mkdir -p "$OUT/$(dirname "$rel")"
    cp -p "$src" "$OUT/$rel" 2>/dev/null || cat "$src" >"$OUT/$rel" 2>/dev/null || true
}
copy_tree() {
    src="$1"; rel="$2"
    [ -d "$src" ] || return 0
    mkdir -p "$OUT/$rel"
    (cd "$src" && tar cf - . 2>/dev/null) | (cd "$OUT/$rel" && tar xf - 2>/dev/null) || true
}
ro_mount_image() {
    image="$1"; target="$2"
    [ -f "$image" ] && [ -d "$target" ] || return 1
    # Reuse an existing mount only when its source is this staged image and it
    # is explicitly read-only. Otherwise create a read-only loop and mount.
    if awk -v t="$target" '$2==t && $4 ~ /(^|,)ro(,|$)/ {found=1} END{exit !found}' /proc/mounts; then
        return 0
    fi
    command -v losetup >/dev/null 2>&1 || return 1
    lp=$(losetup -r -f "$image" 2>/dev/null) || return 1
    [ -n "$lp" ] || return 1
    OWN_LOOPS="$OWN_LOOPS $lp"
    magic=$(od -An -tx4 -j1024 -N4 "$image" 2>/dev/null | tr -d ' ')
    fstype=ext4
    [ "$magic" = e0f5e1e2 ] && fstype=erofs
    if [ "$fstype" = ext4 ]; then
      mount -t ext4 -o ro,noload "$lp" "$target" 2>/dev/null || { losetup -d "$lp"; OWN_LOOPS=""; return 1; }
    else
      mount -t erofs -o ro "$lp" "$target" 2>/dev/null || { losetup -d "$lp"; OWN_LOOPS=""; return 1; }
    fi
    OWN_MOUNTS="$OWN_MOUNTS $target"
    return 0
}

{
 echo '=== device identity ==='
 uname -a
 getprop ro.product.model; getprop ro.product.device; getprop ro.build.fingerprint
 getprop ro.build.version.release; getprop ro.build.version.sdk
 getprop ro.build.version.security_patch; getprop ro.bootimage.build.fingerprint
 echo '=== host kernel and mount capability context ==='
 cat /proc/version 2>/dev/null
 cat /proc/cmdline 2>/dev/null
 cat /proc/filesystems 2>/dev/null
 cat /proc/mounts 2>/dev/null | grep -E 'bpf|cgroup|oneos|tethering' || true
 echo '=== BPF-related kernel config ==='
 if [ -r /proc/config.gz ]; then zcat /proc/config.gz 2>/dev/null | grep -E '^(CONFIG_(BPF|BPF_SYSCALL|BPF_JIT|BPF_LSM|DEBUG_INFO_BTF|CGROUP_BPF|NETFILTER_XT_MATCH_BPF|NET_CLS_BPF|NET_ACT_BPF|INET|IPV6|TCP_CONG))=' || true; else echo '/proc/config.gz unavailable'; fi
 echo '=== TCP ECN sysctls ==='
 for f in /proc/sys/net/ipv4/tcp_ecn /proc/sys/net/ipv4/tcp_ecn_fallback /proc/sys/net/ipv4/tcp_ecn_option /proc/sys/net/ipv4/tcp_congestion_control; do
   if [ -r "$f" ]; then echo "$f=$(cat "$f")"; else echo "$f=ABSENT"; fi
 done
 echo '=== BTF and kallsyms evidence ==='
 ls -l /sys/kernel/btf/vmlinux 2>&1 || true
 if [ -r /sys/kernel/btf/vmlinux ]; then cp /sys/kernel/btf/vmlinux "$OUT/host-vmlinux.btf" 2>/dev/null || true; fi
 if command -v bpftool >/dev/null 2>&1 && [ -r /sys/kernel/btf/vmlinux ]; then bpftool btf dump file /sys/kernel/btf/vmlinux format raw 2>&1 | grep -Ei 'sock_ops|accecn|ecn|setsockopt|tcp_sock|tcp_congestion' > "$OUT/host-btf-relevant.txt" || true; fi
 if [ -r /proc/kallsyms ]; then grep -Ei 'bpf_sock_ops.*(accecn|ecn|cb_flags|setsockopt)|tcp.*(accecn|ecn)' /proc/kallsyms 2>/dev/null | head -300 || true; else echo '/proc/kallsyms unreadable'; fi
 echo '=== read-only BPF tool availability ==='
 command -v bpftool || true
 bpftool version 2>&1 || true
 echo '=== existing netd_shared entries ==='
 ls -laZ /sys/fs/bpf/netd_shared 2>&1 || ls -la /sys/fs/bpf/netd_shared 2>&1 || true
 if command -v bpftool >/dev/null 2>&1; then
   for p in /sys/fs/bpf/netd_shared/*; do [ -e "$p" ] || continue; echo "--- pin: $p"; bpftool -j prog show pinned "$p" 2>&1 || bpftool -j map show pinned "$p" 2>&1 || true; done
   bpftool -j cgroup tree /sys/fs/cgroup 2>&1 || true
 fi
 echo '=== stage inventory ==='
 ls -lZ "$STAGE" 2>&1 || ls -la "$STAGE" 2>&1 || true
 echo '=== BPF filesystem mount options ==='
 awk '$2=="/sys/fs/bpf" {print}' /proc/mounts 2>/dev/null || true
} > "$OUT/host-capabilities.txt"

# Gather source files from the already-mounted stage rootfs and tethering
# payload. If a staged image is not mounted, use a temporary RO mount only.
mkdir -p "$TMP/rootfs" "$TMP/tethering"
if [ -f "$STAGE/system.raw" ] && ! awk -v t="$ROOTFS" '$2==t {found=1} END{exit !found}' /proc/mounts; then
  ro_mount_image "$STAGE/system.raw" "$TMP/rootfs" && ROOT="$TMP/rootfs" || ROOT=""
else ROOT="$ROOTFS"; fi
# Mount the staged payload in its own temporary read-only view even if the
# guest APEX mountpoint directory already exists in rootfs. That directory can
# be an empty mountpoint when the guest is not active.
if [ -f "$STAGE/tethering_payload.img" ]; then
  ro_mount_image "$STAGE/tethering_payload.img" "$TMP/tethering" && TETHER="$TMP/tethering" || TETHER=""
else TETHER=""; fi

echo '=== guest source resolution ===' >> "$OUT/device-collection.log"
echo "ROOT=${ROOT:-unavailable}" >> "$OUT/device-collection.log"
echo "TETHER=${TETHER:-not-mounted}" >> "$OUT/device-collection.log"

# Rootfs locations, including active APEX mounts, are searched without
# modifying any image. The dedicated payload is the preferred source.
for base in "$TETHER" "$ROOTFS/apex/com.android.tethering" "$ROOTFS/system/apex/com.android.tethering" "$ROOT/apex/com.android.tethering" "$ROOT/system/apex/com.android.tethering"; do
  [ -n "$base" ] && [ -d "$base" ] || continue
  copy_file "$base/lib64/libnetd_updatable.so" guest/lib64/libnetd_updatable.so
  copy_file "$base/lib/libnetd_updatable.so" guest/lib/libnetd_updatable.so
  copy_file "$base/apex_manifest.pb" guest/apex/apex_manifest.pb
  copy_file "$base/apex_manifest.json" guest/apex/apex_manifest.json
  copy_file "$base/apex_pubkey" guest/apex/apex_pubkey
  copy_file "$base/etc/build.prop" guest/apex/build.prop
  copy_tree "$base/etc/bpf" guest/etc/bpf
done

# Preserve the compressed/signed APEX itself as metadata-only evidence when
# present, and include filenames/size/hash rather than copying the large blob.
for root in "$ROOTFS" "$ROOT"; do
  [ -n "$root" ] && [ -d "$root" ] || continue
  find "$root" -maxdepth 5 -type f \( -name 'com.android.tethering.apex' -o -name 'com.android.tethering.capex' \) 2>/dev/null | while read f; do
    { ls -lZ "$f" 2>&1; sha256sum "$f" 2>&1; } >> "$OUT/guest-apex-index.txt"
  done
done

# Include immutable identity of staged images for correlation, but never copy
# or alter the multi-gigabyte guest system image.
for f in "$STAGE/system.raw.id" "$STAGE/SHA256SUMS" "$STAGE/tethering_payload.img.sha256"; do
  [ -f "$f" ] && { ls -lZ "$f"; cat "$f"; } >> "$OUT/stage-image-identities.txt"
done
if [ -f "$STAGE/tethering_payload.img" ]; then
  { ls -lZ "$STAGE/tethering_payload.img"; sha256sum "$STAGE/tethering_payload.img"; } >> "$OUT/stage-image-identities.txt" 2>&1
fi

# Symbol strings from the exact guest library are supplemental. Full ELF
# sections, relocations and map references are parsed on the host by Python.
for f in "$OUT/guest/lib64/libnetd_updatable.so" "$OUT/guest/lib/libnetd_updatable.so"; do
  [ -f "$f" ] || continue
  strings "$f" 2>/dev/null | grep -Ei 'accecn|ecn|sock_ops|sockops|netd_shared|l4s|bpf' > "$OUT/guest/accecn-strings.txt" || true
done

echo "collection_finished=$(date -Iseconds 2>/dev/null || date)" >> "$OUT/device-collection.log"
# Let the unprivileged adb shell account pull the evidence directory. This is
# only the collector's temporary output; guest stage permissions are untouched.
chmod -R a+rX "$OUT" 2>/dev/null || true
chmod 755 "$OUT" 2>/dev/null || true
'''


def run(cmd: list[str], *, check: bool = True, capture: bool = True) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, check=check, text=True, stdout=subprocess.PIPE if capture else None,
                          stderr=subprocess.STDOUT if capture else None)


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--serial", help="ADB device serial when more than one device is connected")
    p.add_argument("--output", type=pathlib.Path, help="optional local ZIP path (also copied to Android Download)")
    return p.parse_args()


def parse_elf(path: pathlib.Path) -> str:
    """Best-effort ELF64 section/symbol/relocation report, no external tools."""
    b = path.read_bytes()
    if len(b) < 64 or b[:4] != b"\x7fELF" or b[4] != 2 or b[5] != 1:
        return f"{path.name}: not ELF64 little-endian (or truncated)\n"
    import struct
    hdr = struct.unpack_from("<16sHHIQQQIHHHHHH", b, 0)
    machine, shoff, shentsize, shnum, shstrndx = hdr[2], hdr[6], hdr[11], hdr[12], hdr[13]
    if shentsize < 64 or shoff + shentsize * shnum > len(b) or shstrndx >= shnum:
        return f"{path.name}: malformed ELF section table\n"
    sections = []
    for i in range(shnum):
        sections.append(struct.unpack_from("<IIQQQQIIQQ", b, shoff + i * shentsize))
    strings_sec = sections[shstrndx]
    st = b[strings_sec[4]:strings_sec[4] + strings_sec[5]]
    def cstr(buf: bytes, off: int) -> str:
        if off >= len(buf): return ""
        end = buf.find(b"\0", off)
        return buf[off:end if end >= 0 else len(buf)].decode("utf-8", "replace")
    names = [cstr(st, s[0]) for s in sections]
    out = [f"ELF {path.name}: e_machine={machine} (EM_BPF=247), sections={shnum}"]
    for i, sec in enumerate(sections):
        name, typ, off, size, link, entsize = names[i], sec[1], sec[4], sec[5], sec[6], sec[9]
        out.append(f"SECTION {i} name={name!r} type={typ} size={size} offset={off}")
        if typ in (2, 11) and link < shnum and entsize:
            symstrsec = sections[link]
            symstr = b[symstrsec[4]:symstrsec[4] + symstrsec[5]]
            for pos in range(off, min(off + size, len(b)), entsize):
                if pos + 24 > len(b): break
                no, info, other, shndx, value, sz = struct.unpack_from("<IBBHQQ", b, pos)
                symname = cstr(symstr, no)
                if symname: out.append(f"  SYMBOL table={name} name={symname} section={shndx} value={value:#x} size={sz} info={info}")
        if typ in (4, 9) and link < shnum and entsize:
            symsec = sections[link]
            symstridx = symsec[6]
            symstrsec = sections[symstridx] if symstridx < shnum else None
            symstr = b[symstrsec[4]:symstrsec[4] + symstrsec[5]] if symstrsec else b""
            for pos in range(off, min(off + size, len(b)), entsize):
                if typ == 4 and pos + 24 <= len(b):
                    roff, info, addend = struct.unpack_from("<QQq", b, pos)
                elif pos + 16 <= len(b):
                    roff, info = struct.unpack_from("<QQ", b, pos); addend = 0
                else: break
                symidx = info >> 32
                sympos = symsec[4] + symidx * symsec[9]
                symname = ""
                if symsec[9] and sympos + 24 <= len(b):
                    no = struct.unpack_from("<I", b, sympos)[0]; symname = cstr(symstr, no)
                out.append(f"  RELOC section={name} offset={roff:#x} type={info & 0xffffffff} symbol={symname!r} addend={addend}")
    return "\n".join(out) + "\n"


def enrich(local: pathlib.Path) -> None:
    report = ["Read-only static guest ELF/BPF inventory", "No object was loaded or attached."]
    for p in sorted(local.rglob("*")):
        if p.is_file() and (p.suffix == ".o" or p.name == "libnetd_updatable.so"):
            report.append(parse_elf(p))
    (local / "elf-sections-symbols-relocations.txt").write_text("\n".join(report), encoding="utf-8")
    hashes = []
    for p in sorted(local.rglob("*")):
        if p.is_file() and p.name not in ("SHA256SUMS.txt",):
            h = hashlib.sha256(p.read_bytes()).hexdigest()
            hashes.append(f"{h}  {p.relative_to(local).as_posix()}")
    (local / "SHA256SUMS.txt").write_text("\n".join(hashes) + "\n", encoding="utf-8")
    (local / "INVESTIGATION.md").write_text("""# One UI 9.5 Beta 2 ACCECN investigation bundle

This collection is read-only. Device-side images are mounted read-only when a
temporary mount is needed. No BPF program is loaded or attached and no host
networking setting is changed.

## Decision paths

1. **Load the genuine Beta 2 program:** inspect `elf-sections-symbols-relocations.txt`
   and all collected BPF objects for program section/type, attach type, map
   definitions, relocations and kfunc/helper calls. This is viable only when
   the host kernel supports every required verifier operation and map ABI, and
   Android's BPF loader can load/pin the exact program under the expected
   SELinux policy. Kernel version alone is not proof; absent BTF/kfunc evidence
   is inconclusive where vendor backports are possible.
2. **Behaviorally compatible implementation:** derive the callback behavior,
   map state and intended socket-option effects from the genuine program and
   netd library. A replacement must produce the same per-socket AccECN behavior
   using verified host-supported interfaces. A pin-only stub, constant return,
   global sysctl change or packet mangling is not equivalent.
3. **Android 16 networking component set:** compare the Beta 2 library/APEX
   metadata and required symbols with Android 16 netd, framework Connectivity
   APIs/JNI, tethering service classes, APEX versioning and BPF map/pin
   contracts. Components must be selected as a matched framework/APEX set;
   replacing a library or APEX alone can create ABI and service-classpath
   failures.

The host report captures only observable interfaces. A capability is confirmed
only by positive kernel/BTF/object evidence; inaccessible procfs data is marked
as such and should not be inferred as unsupported.
""", encoding="utf-8")


def main() -> int:
    a = parse_args()
    adb = shutil.which("adb")
    if not adb:
        print("adb is required on the host", file=sys.stderr); return 2
    base = [adb] + (["-s", a.serial] if a.serial else [])
    devices = run(base + ["devices"], check=False).stdout
    ready = [ln.split()[0] for ln in devices.splitlines()[1:] if len(ln.split()) >= 2 and ln.split()[1] == "device"]
    if not ready:
        print("No authorized ADB device found. Check cable/debugging authorization.", file=sys.stderr); return 2
    if not a.serial and len(ready) != 1:
        print("Multiple ADB devices; pass --serial. Devices: " + ", ".join(ready), file=sys.stderr); return 2
    with tempfile.TemporaryDirectory(prefix="oneos-accecn-") as td:
        work = pathlib.Path(td); remote = "/data/local/tmp/oneos_accecn_collect"
        script = work / "collect.sh"; script.write_text(DEVICE_SCRIPT, encoding="utf-8")
        run(base + ["push", str(script), remote + ".sh"])
        root_command = f"su -c {shlex.quote(f'sh {remote}.sh {remote}') }"
        root = run(base + ["shell", root_command], check=False)
        if root.returncode:
            print(root.stdout or "KernelSU root collection failed", file=sys.stderr); return 3
        pulled = work / "pulled"; pulled.mkdir()
        pull = run(base + ["pull", remote, str(pulled)], check=False)
        if pull.returncode:
            print(pull.stdout, file=sys.stderr); return 4
        # adb pull <remote-dir> <existing-dir> places the remote basename below it.
        src = pulled / pathlib.Path(remote).name
        if not src.is_dir():
            candidates = [p for p in pulled.iterdir() if p.is_dir()]
            if len(candidates) != 1:
                print("Could not locate pulled evidence directory", file=sys.stderr); return 4
            src = candidates[0]
        enrich(src)
        stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        out = a.output or pathlib.Path.cwd() / f"oneos-accecn-investigation-{stamp}.zip"
        out = out.resolve(); out.parent.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
            for f in sorted(src.rglob("*")):
                if f.is_file(): z.write(f, f.relative_to(src).as_posix())
        # Copy the finished single archive to the user's Android Download folder.
        remote_zip = f"/sdcard/Download/{out.name}"
        push = run(base + ["push", str(out), remote_zip], check=False)
        # Remove only this collector's temporary script/data, not guest stage.
        cleanup_command = f"su -c {shlex.quote(f'rm -rf {remote} {remote}.sh')}"
        run(base + ["shell", cleanup_command], check=False)
        if push.returncode:
            print(f"ZIP created locally at {out}, but copy to {remote_zip} failed:\n{push.stdout}", file=sys.stderr)
            return 5
        print(f"Local ZIP: {out}")
        print(f"Android Download: {remote_zip}")
        print(f"SHA-256: {hashlib.sha256(out.read_bytes()).hexdigest()}")
        print("Review device-collection.log for any missing source paths or unreadable capabilities.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
