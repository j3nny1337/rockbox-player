#!/usr/bin/env python3
"""Make a Y2 firmware package (rom_y2.zip) = official Rockbox Y2 V2.5 with our
Rockbox core and changed resources swapped in. Nothing else changes: the
Rockbox app (APK, its signature, its Java code), boot images, partitions and
every other system file stay byte-identical to the official release.

  make_rom.py --official rom_y2.zip --vanilla BUILD --ours BUILD --out DIR

BUILD dirs come from tools/y2fw/build_native.sh: --vanilla is the unmodified
V2.5 source, --ours is our branch. What changed between those two builds is
exactly what our commits change; that delta is applied to the official files:

  /system/lib/librockbox.so   our core (replaced whole)
  /system/lib/libmisc.so      official resource zip, with the files that
                              differ between the two builds replaced (only
                              files the official zip already ships)

Android 4.4 loads a built-in app's native libraries from /system/lib, not from
inside its APK, so the APK is left alone. Checks on the way: the official
package's SHA-256, the official core matches the vanilla build (same source),
codecs unchanged, e2fsck on the new image, and a read-back of both files from
the final sparse image.
"""
import argparse
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile

sys.path.insert(0, os.path.dirname(__file__))
import sparse  # noqa: E402
import axml  # noqa: E402

OFFICIAL_SHA256 = "bbdd139a9a52f90570ef04dec4aeb143a361a1d28a90f7be6d37d44c554bee9a"
E2 = "/opt/homebrew/opt/e2fsprogs/sbin"
SELINUX = b"u:object_r:system_file:s0\0"
LIB_FILES = ("/lib/librockbox.so", "/lib/libmisc.so")
# differences between the two builds that are not functional
IGNORE = {".rockbox/themes/MacClassic.cfg", ".rockbox/themes/MacClassic-Dark.cfg"}


def sha256(path_or_bytes):
    h = hashlib.sha256()
    if isinstance(path_or_bytes, bytes):
        h.update(path_or_bytes)
    else:
        with open(path_or_bytes, "rb") as f:
            for b in iter(lambda: f.read(1 << 20), b""):
                h.update(b)
    return h.hexdigest()


def sb_wtime(image):
    """ext4 superblock s_wtime (last write time)."""
    with open(image, "rb") as f:
        f.seek(1024 + 0x30)
        return int.from_bytes(f.read(4), "little")


def debugfs(image, *cmds, write=False, fake_time=None):
    args = [f"{E2}/debugfs"] + (["-w"] if write else [])
    script = "\n".join(cmds) + "\n"
    env = dict(os.environ)
    if fake_time is not None:   # libext2fs stamps the superblock with this instead of now
        env["E2FSPROGS_FAKE_TIME"] = str(fake_time)
    r = subprocess.run(args + ["-f", "-", image], input=script, capture_output=True, text=True, env=env)
    errs = [l for l in r.stderr.splitlines() if l.strip() and not l.startswith("debugfs ")]
    if r.returncode or errs:
        raise SystemExit(f"debugfs failed: {errs or r.returncode}\n{script}")
    return r.stdout


FM_CUST = "/etc/fmr/mt6627_fm_cust.cfg"
FM_DEEMPHASIS_50 = "FM_RX_DEEMPHASIS_MT6627 = 0"
FM_DEEMPHASIS_75 = "FM_RX_DEEMPHASIS_MT6627 = 1"
FM_PERMISSIONS = open(os.path.join(os.path.dirname(__file__), "rockbox-fm.xml"), "rb").read()
# MediaTek's preloadfiles.sh, which init restarted every 5 s ("oneshot"
# misplaced in init.project.rc): ours does the same, then sleeps
PRELOAD = "/xbin/preloadfiles.sh"
PRELOAD_OFFICIAL_SHA256 = "957fb60dc84bf24664ca4a92b49d143328922445c4caab80de359fb4caf9b5e3"
PRELOAD_TAIL = b"""
# rockbox-player: stay alive. init.project.rc's "oneshot" for this service
# sits under the "on" trigger instead of the service, so init restarted the
# script every 5 seconds for as long as the Y2 was on (a shell, a failed
# mkdir and property changes each time). Sleeping keeps it from exiting.
while true; do sleep 86400; done
"""
# V2.5's broker helper, which the route guard runs every second: ours starts
# Android's `content` (a Java VM each) only when a request is waiting
BROKER = "/etc/y2_boot_route_broker.sh"
BROKER_OFFICIAL_SHA256 = "ae81c389b30d3461d21301e37432daca2c048f48411bf9be684580f2b04c4b56"
BROKER_POLL_OLD = b"""    poll)
        process_usb_cleanup_request
        process_clock_request
        process_route_request
        exit 0
        ;;"""
BROKER_POLL_NEW = b"""    poll)
        # rockbox-player: each `content` query starts a Java VM, and the
        # guard polls every second for as long as the Y2 is on: three VMs a
        # second, about a third of the CPU, even with the screen off. The
        # provider keeps each mailbox in a SharedPreferences file (written
        # with commit(), so at once), so ask it only when a file holds a
        # request, and every minute anyway in case that ever changes.
        if [ "$(uptime_mod 60)" -lt 2 ]; then
            process_usb_cleanup_request
            process_clock_request
            process_route_request
            exit 0
        fi
        request_waiting y2_usb_cleanup_ipc && process_usb_cleanup_request
        request_waiting y2_clock_ipc && process_clock_request
        request_waiting y2_boot_route_ipc && process_route_request
        exit 0
        ;;"""
BROKER_HELPERS = b"""
# rockbox-player: is a request waiting in the provider's store? (shell
# built-ins only: no process is started)
request_waiting() {
    WAIT_FILE="/data/data/org.rockbox/shared_prefs/$1.xml"
    [ -r "$WAIT_FILE" ] || return 1
    while IFS= read -r WAIT_LINE || [ -n "$WAIT_LINE" ]; do
        case "$WAIT_LINE" in
            *'<string name="kind">request</string>'*) return 0 ;;
        esac
    done < "$WAIT_FILE"
    return 1
}

uptime_mod() {
    read UPTIME_NOW UPTIME_REST < /proc/uptime
    UPTIME_NOW=${UPTIME_NOW%%.*}
    echo $((UPTIME_NOW % $1))
}
"""


def fix_broker(official):
    """V2.5's broker helper with the poll above (applied to the official
    file at build time: the repo carries our change, not V2.5's script)."""
    out = official.replace(BROKER_POLL_OLD, BROKER_POLL_NEW)
    marker = b'\ncase "$ACTION" in'
    if out == official or out.count(marker) != 1:
        raise SystemExit(f"{BROKER}: its poll or dispatch isn't where we expect")
    return out.replace(marker, BROKER_HELPERS + marker)
# the power button's double/triple press reads /dev/input: the input group
INPUT_PERMISSIONS = open(os.path.join(os.path.dirname(__file__), "rockbox-input.xml"), "rb").read()
# Our plugins the official package has no place for: shipped as additions
NEW_PLUGINS = [".rockbox/rocks/apps/tuner.rock",     # the guitar tuner
               ".rockbox/rocks/apps/recorder.rock"]  # the recorder
# The microphone helper the tuner and the recorder need (tools/y2fw/y2mic: Rockbox.apk ships
# unchanged and has no RECORD_AUDIO), as a system app
MIC_APK = os.path.join(os.path.dirname(__file__), "y2mic", "build", "y2mic.apk")
MIC_APK_PATH = "/app/RockboxMic.apk"


def dump(image, path, dest):
    debugfs(image, f"dump {path} {dest}")
    return open(dest, "rb").read()


def zip_members(path):
    with zipfile.ZipFile(path) as z:
        return {i.filename: z.read(i) for i in z.infolist() if not i.is_dir()}


def patch_zip(official_bytes, replace, add=None):
    """Rewrite the official zip with the same entries, order and metadata,
    swapping the data of the names in `replace`; then append `add` (names the
    official zip doesn't have), deflated, mode 0644, dated like its first entry."""
    src = zipfile.ZipFile(io.BytesIO(official_bytes))
    out = io.BytesIO()
    have = {i.filename for i in src.infolist()}
    with zipfile.ZipFile(out, "w") as dst:
        for info in src.infolist():
            data = replace.get(info.filename, None)
            if data is None:
                data = src.read(info)
            new = zipfile.ZipInfo(info.filename, info.date_time)
            new.compress_type = info.compress_type
            new.external_attr = info.external_attr
            new.create_system = info.create_system
            dst.writestr(new, data)
        stamp = src.infolist()[0].date_time
        for name in sorted(add or {}):
            if name in have:
                raise ValueError(f"{name} is already in the zip: replace it instead")
            new = zipfile.ZipInfo(name, stamp)
            new.compress_type = zipfile.ZIP_DEFLATED
            new.external_attr = 0o100644 << 16
            new.create_system = 3
            dst.writestr(new, add[name])
    return out.getvalue()


def tree_files(root, prefix):
    """{zip name: bytes} for every file under root, named prefix + relative path."""
    out = {}
    for d, dirs, fs in os.walk(root):
        dirs.sort()
        for f in sorted(fs):
            if f == ".DS_Store" or f.startswith("._"):
                continue
            rel = os.path.relpath(os.path.join(d, f), root).replace(os.sep, "/")
            out[prefix + rel] = open(os.path.join(d, f), "rb").read()
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--official", required=True)
    ap.add_argument("--vanilla", required=True)
    ap.add_argument("--ours", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--label", default="")
    ap.add_argument("--rockbox-dir", action="append", default=[],
                    help="a .rockbox folder to ship (theme, fonts); repeat to layer, later wins")
    ap.add_argument("--config", help="config.cfg to ship (tools/y2fw/device_config.py)")
    ap.add_argument("--pictureflow", help="artist/genre images to ship as .rockbox/pictureflow/")
    a = ap.parse_args()

    if sha256(a.official) != OFFICIAL_SHA256:
        raise SystemExit("official rom_y2.zip SHA-256 mismatch (expected Rockbox Y2 V2.5)")
    os.makedirs(a.out, exist_ok=True)
    work = tempfile.mkdtemp(prefix="y2rom-", dir=a.out)
    try:
        with zipfile.ZipFile(a.official) as z:
            z.extract("system.img", work)
        off_img = os.path.join(work, "system.img")
        raw = os.path.join(work, "system.raw")
        sparse.unsparse(off_img, raw)
        off_core = dump(raw, "/lib/librockbox.so", os.path.join(work, "off-core"))
        off_misc = dump(raw, "/lib/libmisc.so", os.path.join(work, "off-misc"))

        van_core = open(os.path.join(a.vanilla, "librockbox.so"), "rb").read()
        our_core = open(os.path.join(a.ours, "librockbox.so"), "rb").read()
        ndiff = sum(x != y for x, y in zip(off_core, van_core)) if len(off_core) == len(van_core) else -1
        if not 0 <= ndiff <= 64:
            raise SystemExit(f"official core is not the vanilla V2.5 source build ({ndiff} bytes differ)")
        print(f"official core = vanilla source build ({ndiff} bytes differ: build date only)")

        for c in sorted(os.listdir(os.path.join(a.ours, "lib/rbcodec/codecs"))):
            if c.endswith(".codec"):
                p, q = (os.path.join(d, "lib/rbcodec/codecs", c) for d in (a.ours, a.vanilla))
                if open(p, "rb").read() != open(q, "rb").read():
                    raise SystemExit(f"codec {c} changed: the package would need its /system/lib copy too")
        print("codecs unchanged")

        # FM radio: our core starts MediaTek's FM app itself, because the
        # stock Innioasis FM screen V2.5 tries first can't be started by
        # another app (not exported); check both still hold for this image
        fm = {}
        for apk, cls in (("/app/FMRadio.apk", "com.mediatek.FMRadio.FMRadioActivity"),
                         ("/priv-app/MyLauncher.apk", "com.innioasis.y1.fm.FMMainActivity")):
            with zipfile.ZipFile(io.BytesIO(dump(raw, apk, os.path.join(work, "fm.apk")))) as z:
                acts = axml.components(z.read("AndroidManifest.xml"))["activities"]
            fm[cls] = acts.get(cls)
        mtk = fm["com.mediatek.FMRadio.FMRadioActivity"]
        if not mtk or not axml.startable_by_others(mtk):
            raise SystemExit("FM radio: com.mediatek.FMRadio/.FMRadioActivity missing or not startable")
        stock = fm["com.innioasis.y1.fm.FMMainActivity"]
        print("FM radio: MediaTek FMRadioActivity startable; stock FM screen "
              + ("not exported (as expected)" if stock and not axml.startable_by_others(stock)
                 else "now startable or gone: V2.5's own launcher may work, check"))

        van = zip_members(os.path.join(a.vanilla, "rockbox.zip"))
        ours = zip_members(os.path.join(a.ours, "rockbox.zip"))
        off = zip_members(io.BytesIO(off_misc))
        changed = sorted(n for n in ours if van.get(n) != ours[n] and n not in IGNORE)
        replace = {n: ours[n] for n in changed if n in off}
        skipped = [n for n in changed if n not in off]
        # the official package keeps some plugins in other folders than the
        # build (e.g. rocks/credits.rock for rocks/viewers/credits.rock): match
        # those by file name, so no plugin in the package is from another build
        by_base = {}
        for n in ours:
            if n.endswith((".rock", ".ovl")):
                by_base.setdefault(n.rsplit("/", 1)[-1], []).append(n)
        moved = []
        for n in sorted(off):
            if n.endswith((".rock", ".ovl")) and n not in ours:
                cands = by_base.get(n.rsplit("/", 1)[-1], [])
                if len(cands) == 1 and cands[0] in changed:
                    replace[n] = ours[cands[0]]
                    moved.append(n)
        skipped = [n for n in skipped if n.rsplit("/", 1)[-1] not in {m.rsplit("/", 1)[-1] for m in moved}]
        print(f"resources: {len(replace)} replaced ({len(moved)} plugins matched by name in other folders), "
              f"{len(skipped)} not shipped by the official package: {skipped}")
        ship = {}
        for n in NEW_PLUGINS:
            if n not in ours:
                raise SystemExit(f"{n} missing from our build")
            if n in off:
                raise SystemExit(f"{n} is in the official package now: replace it instead")
            ship[n] = ours[n]
            skipped = [x for x in skipped if x != n]
        print(f"new plugins: {', '.join(NEW_PLUGINS)}")
        for d in a.rockbox_dir:
            ship.update(tree_files(d, ".rockbox/"))
        if a.pictureflow:
            ship.update(tree_files(a.pictureflow, ".rockbox/pictureflow/"))
        if a.config:
            ship[".rockbox/config.cfg"] = open(a.config, "rb").read()
        theme_replaces = sorted(n for n in ship if n in off)
        for n in theme_replaces:
            replace[n] = ship.pop(n)
        print(f"shipped setup: {len(ship)} files added, {len(theme_replaces)} official files replaced"
              f"{': ' + ', '.join(theme_replaces) if theme_replaces else ''}")
        new_misc = patch_zip(off_misc, replace, ship)
        final = zipfile.ZipFile(io.BytesIO(new_misc))
        if final.testzip() is not None:
            raise SystemExit("patched libmisc.so is corrupt")
        names = set(final.namelist())
        # every plugin must come from our build when the build changed it:
        # the core refuses plugins of another API version
        stale = []
        for n in names:
            if n.endswith((".rock", ".ovl")):
                cands = [n] if n in ours else by_base.get(n.rsplit("/", 1)[-1], [])
                if any(c in changed for c in cands) and final.read(n) not in [ours[c] for c in cands]:
                    stale.append(n)
        if stale:
            raise SystemExit(f"plugins from another build left in the package: {sorted(stale)}")
        print("plugins: all from this build")
        if ".rockbox/config.cfg" in names:
            # every file the shipped settings point at must be in the package
            for line in final.read(".rockbox/config.cfg").decode().splitlines():
                v = line.split(":", 1)[1].strip() if ":" in line and not line.startswith("#") else ""
                if v.startswith("/.rockbox/") and v[1:] not in names:
                    raise SystemExit(f"config.cfg refers to {v}, which the package doesn't ship")
            print("config.cfg: every theme/font/icon file it names is in the package")

        files = {"/lib/librockbox.so": our_core, "/lib/libmisc.so": new_misc}
        # FM radio (Rockbox's own, radio-android.c): /dev/fm is 0660
        # system:media, so BLUETOOTH holders (Rockbox and built-in apps) also
        # get the media group (rockbox-fm.xml says why that permission); and
        # the receiver de-emphasis for the US
        # (75 us; MediaTek ships the Chinese 50 us)
        files["/etc/permissions/rockbox-fm.xml"] = FM_PERMISSIONS
        files["/etc/permissions/rockbox-input.xml"] = INPUT_PERMISSIONS
        preload = dump(raw, PRELOAD, os.path.join(work, "preload"))
        if sha256(preload) != PRELOAD_OFFICIAL_SHA256:
            raise SystemExit(f"{PRELOAD} isn't the script we fix: check it")
        files[PRELOAD] = preload.rstrip(b"\n") + b"\n" + PRELOAD_TAIL
        broker = dump(raw, BROKER, os.path.join(work, "broker"))
        if sha256(broker) != BROKER_OFFICIAL_SHA256:
            raise SystemExit(f"{BROKER} isn't the script we fix: check it")
        files[BROKER] = fix_broker(broker)
        # the tuner's microphone: the helper app, checked to be what Rockbox's
        # core opens (mic-android.c) and to have the permission
        mic = open(MIC_APK, "rb").read()
        with zipfile.ZipFile(io.BytesIO(mic)) as z:
            xml = z.read("AndroidManifest.xml")
            if "classes.dex" not in z.namelist():
                raise SystemExit("y2mic.apk has no code")
        for want in (b"org.rockbox.y2mic", b"android.permission.RECORD_AUDIO", b".MicProvider"):
            if want not in xml and want.decode().encode("utf-16le") not in xml:
                raise SystemExit(f"y2mic.apk: {want.decode()} missing from its manifest")
        files[MIC_APK_PATH] = mic
        print(f"microphone helper: {MIC_APK_PATH} ({len(mic)} bytes)")
        cust = dump(raw, FM_CUST, os.path.join(work, "fm_cust")).decode()
        if FM_DEEMPHASIS_50 not in cust:
            raise SystemExit(f"{FM_CUST}: no '{FM_DEEMPHASIS_50}' to change")
        files[FM_CUST] = cust.replace(FM_DEEMPHASIS_50, FM_DEEMPHASIS_75).encode()
        stat = debugfs(raw, "stat /lib/libmisc.so")
        mtime = [l for l in stat.splitlines() if l.strip().startswith("mtime:")][0].split()[1].split(":")[0]
        se = os.path.join(work, "selinux")
        open(se, "wb").write(SELINUX)
        cmds = []
        for path, data in files.items():
            local = os.path.join(work, os.path.basename(path))
            open(local, "wb").write(data)
            st = subprocess.run([f"{E2}/debugfs", "-R", f"stat {path}", raw],
                                capture_output=True, text=True)
            exists = "File not found" not in st.stderr
            # a replaced file keeps the official one's permissions (an
            # executable script stays executable); new files are 0644
            m = re.search(r"Mode:\s+(0?[0-7]{3,4})", st.stdout) if exists else None
            mode = "0100" + m.group(1)[-3:] if m else "0100644"
            cmds += ([f"rm {path}"] if exists else []) + [f"write {local} {path}",
                     f"sif {path} mode {mode}", f"sif {path} uid 0", f"sif {path} gid 0",
                     *(f"sif {path} {t} {mtime}" for t in ("atime", "ctime", "mtime", "crtime")),
                     f"ea_set -f {se} {path} security.selinux"]
        # editing a folder stamps it with the current time; put the official
        # times back so the image matches the release apart from our files
        # (and the same source always gives the same package)
        for folder in sorted({p.rsplit("/", 1)[0] for p in files}):
            dir_stat = debugfs(raw, f"stat {folder}")
            for t in ("atime", "ctime", "mtime", "crtime"):
                line = [l for l in dir_stat.splitlines() if l.strip().startswith(t + ":")]
                if line:
                    cmds.append(f"sif {folder} {t} {line[0].split()[1].split(':')[0]}")
        wtime = sb_wtime(raw)
        debugfs(raw, *cmds, write=True, fake_time=wtime)
        if sb_wtime(raw) != wtime:
            raise SystemExit("superblock write time changed")
        r = subprocess.run([f"{E2}/e2fsck", "-fn", raw], capture_output=True, text=True)
        if r.returncode:
            raise SystemExit(f"e2fsck found problems:\n{r.stdout[-2000:]}")
        print("e2fsck clean")

        new_img = os.path.join(work, "system.new.img")
        sparse.sparse(raw, new_img, off_img)
        check = os.path.join(work, "check.raw")
        sparse.unsparse(new_img, check)
        for path, data in files.items():
            if dump(check, path, os.path.join(work, "rb")) != data:
                raise SystemExit(f"read-back mismatch for {path}")
            ea = debugfs(check, f"ea_get {path} security.selinux")
            if "system_file" not in ea:
                raise SystemExit(f"SELinux label missing on {path}")
        print(f"read-back of all {len(files)} files from the new image OK")

        rom = os.path.join(a.out, "rom_y2.zip")
        with zipfile.ZipFile(a.official) as src, zipfile.ZipFile(rom, "w") as dst:
            for info in src.infolist():
                new = zipfile.ZipInfo(info.filename, info.date_time)
                new.compress_type = info.compress_type
                new.external_attr = info.external_attr
                new.create_system = info.create_system
                if info.filename == "system.img":
                    with open(new_img, "rb") as f, dst.open(new, "w", force_zip64=True) as w:
                        shutil.copyfileobj(f, w, 1 << 20)
                else:
                    dst.writestr(new, src.read(info))
        if zipfile.ZipFile(rom).testzip() is not None:
            raise SystemExit("rom_y2.zip is corrupt")

        manifest = {
            "label": a.label,
            "base": {"package": "Rockbox Y2 V2.5 rom_y2.zip", "sha256": OFFICIAL_SHA256},
            "rom_y2.zip": {"bytes": os.path.getsize(rom), "sha256": sha256(rom)},
            "system.img changes": {p: {"bytes": len(d), "sha256": sha256(d)} for p, d in files.items()},
            "libmisc.so entries replaced": sorted(replace),
            "not added (official package leaves them out)": skipped,
            "libmisc.so entries added (theme, fonts, config, pictureflow)": sorted(ship),
            "libmisc.so official entries replaced by the shipped setup": theme_replaces,
            "unchanged": "every other zip member, every other system file, Rockbox.apk",
            "system apps added": {MIC_APK_PATH: "org.rockbox.y2mic, the tuner's microphone"},
        }
        json.dump(manifest, open(os.path.join(a.out, "MANIFEST.json"), "w"), indent=2, ensure_ascii=False)
        with open(os.path.join(a.out, "SHA256SUMS.txt"), "w") as f:
            f.write(f"{manifest['rom_y2.zip']['sha256']}  rom_y2.zip\n")
        print(f"wrote {rom} ({manifest['rom_y2.zip']['bytes']} bytes)\nsha256 {manifest['rom_y2.zip']['sha256']}")
    finally:
        shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    main()
