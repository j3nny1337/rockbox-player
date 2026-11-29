#!/usr/bin/env python3
"""Set up the Innioasis Y2: everything the Mac can do, in order, with checks.

  tools/y2/y2.py guide          the whole install, step by step (start here)
  tools/y2/y2.py status         what's connected, what's built
  tools/y2/y2.py updater        download Innioasis Updater CE for Mac (the installer)
  tools/y2/y2.py firmware       build/verify rom_y2.zip, hand it to the installer
  tools/y2/y2.py backup         copy the Y2's internal storage to ~/Backups
  tools/y2/y2.py format-card    erase a microSD as FAT32 "Y2MUSIC" (asks twice)
  tools/y2/y2.py music [--delete] [--dry-run]
                                copy/update the library on the card
  tools/y2/y2.py images         update artist photos / genre tiles on the Y2
  tools/y2/y2.py check          after first boot: is our build set up on the Y2?

What still needs hands: plugging in, the pinhole, pressing Start in the
Innioasis installer (its writes are its own, not scripted here), and turning
USB Storage on from the Y2's screen. Everything the firmware can do by itself
it does: theme, fonts, settings, artist/genre images and the database build
are all set up on the first boot.
"""
import datetime
import glob
import hashlib
import json
import os
import plistlib
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, HERE)
import card_sync  # noqa: E402

CARD_LABEL = "Y2MUSIC"
UPDATER_PAGE = "https://github.com/y1-community/Innioasis-Updater/releases"
BUILD_MARK = "rockbox-player-build.txt"


# ------------------------------------------------------------------ helpers
def env():
    if not hasattr(env, "cache"):
        out = subprocess.run(["zsh", "-c", f"source {REPO}/tools/env.sh; env"],
                             capture_output=True, text=True, check=True).stdout
        env.cache = dict(l.split("=", 1) for l in out.splitlines() if "=" in l)
    return env.cache


def say(msg=""):
    print(msg, flush=True)


def step(title):
    say(f"\n=== {title}")


def ask(prompt, default="y"):
    try:
        ans = input(f"{prompt} [{'Y/n' if default == 'y' else 'y/N'}] ").strip().lower()
    except EOFError:
        ans = ""
    return (ans or default) == "y"


def pause(msg):
    try:
        input(f"{msg}\n  Press Return when done (Ctrl-C to stop) ")
    except EOFError:
        pass


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def volumes():
    out = []
    for v in sorted(glob.glob("/Volumes/*")):
        if os.path.ismount(v) and v != "/Volumes/Macintosh HD":
            out.append(v)
    return out


def y2_internal():
    """The Y2's internal storage, when USB Storage is on."""
    for v in volumes():
        rb = os.path.join(v, ".rockbox")
        if os.path.exists(os.path.join(rb, "y2_resource_version.txt")) or \
           glob.glob(os.path.join(v, "y2_rockbox_*marker*.txt")):
            return v
    return None


def card():
    """The music card: label Y2MUSIC (card reader or the Y2's second volume)."""
    for v in volumes():
        if os.path.basename(v) == CARD_LABEL:
            return v
    return None


def wait_for(what, finder, timeout=600):
    say(f"  waiting for {what} ...")
    t0 = time.time()
    while time.time() - t0 < timeout:
        v = finder()
        if v:
            say(f"  found {v}")
            return v
        time.sleep(2)
    return None


def latest_package():
    pk = sorted(glob.glob(os.path.join(REPO, "dist", "y2-*", "rom_y2.zip")), key=os.path.getmtime)
    return pk[-1] if pk else None


def tree_version():
    r = subprocess.run(["git", "-C", env()["Y2_TREE"], "describe", "--tags", "--always", "--dirty"],
                       capture_output=True, text=True)
    return r.stdout.strip() or "dev"


def eject(path):
    subprocess.run(["diskutil", "eject", path], capture_output=True)


# ------------------------------------------------------------------ commands
def cmd_status(_=None):
    e = env()
    pk = latest_package()
    say(f"firmware package: {pk or 'not built (y2.py firmware)'}")
    if pk:
        m = json.load(open(os.path.join(os.path.dirname(pk), "MANIFEST.json")))
        say(f"  {m.get('label')}  sha256 {m['rom_y2.zip']['sha256'][:16]}...")
    say(f"official V2.5 package: {'ok' if os.path.exists(e['Y2_OFFICIAL_ROM']) else 'missing: ' + e['Y2_OFFICIAL_ROM']}")
    say(f"Updater CE installed: {updater_app() or 'no (' + UPDATER_PAGE + ')'}")
    say(f"Y2 internal storage: {y2_internal() or 'not connected (USB Storage on?)'}")
    say(f"music card: {card() or 'not connected'}")
    return 0


def updater_app():
    for pattern in ("/Applications/*Innioasis*Updater*.app", "/Applications/*Updater CE*.app",
                    os.path.expanduser("~/Applications/*Innioasis*.app")):
        hits = glob.glob(pattern)
        if hits:
            return hits[0]
    return None


UPDATER_API = "https://api.github.com/repos/y1-community/Innioasis-Updater/releases"
UPDATER_ASSET = "Innioasis.Updater.for.Mac.dmg"


def cmd_updater(_=None):
    """Download the newest Updater CE DMG with a Mac build, check it, open it."""
    step("Innioasis Updater CE")
    app = updater_app()
    if app:
        say(f"  installed: {app}")
        return 0
    import urllib.request
    with urllib.request.urlopen(UPDATER_API, timeout=30) as r:
        releases = json.load(r)
    rel = next((x for x in releases if not x.get("prerelease") and
                any(a["name"] == UPDATER_ASSET for a in x.get("assets", []))), None)
    if not rel:
        say(f"  no Mac build found: get it from {UPDATER_PAGE}")
        subprocess.run(["open", UPDATER_PAGE])
        return 1
    asset = next(a for a in rel["assets"] if a["name"] == UPDATER_ASSET)
    dmg = os.path.expanduser(f"~/Downloads/Innioasis-Updater-{rel['tag_name']}.dmg")
    if not (os.path.exists(dmg) and os.path.getsize(dmg) == asset["size"]):
        say(f"  downloading Updater CE {rel['tag_name']} ({card_sync.human(asset['size'])})")
        tmp = dmg + ".partial"
        urllib.request.urlretrieve(asset["browser_download_url"], tmp)
        os.replace(tmp, dmg)
    if os.path.getsize(dmg) != asset["size"]:
        say("FAIL download size doesn't match the release")
        return 1
    if subprocess.run(["hdiutil", "imageinfo", dmg], capture_output=True).returncode:
        say("FAIL not a disk image")
        return 1
    mnt = subprocess.run(["hdiutil", "attach", "-nobrowse", "-readonly", "-plist", dmg],
                         capture_output=True, check=True).stdout
    mounts = [e["mount-point"] for e in plistlib.loads(mnt)["system-entities"] if "mount-point" in e]
    apps = [a for m in mounts for a in glob.glob(os.path.join(m, "*.app"))]
    sig = subprocess.run(["codesign", "--verify", "--deep", "--strict", apps[0]], capture_output=True,
                         text=True) if apps else None
    who = subprocess.run(["codesign", "-dv", apps[0]], capture_output=True, text=True).stderr if apps else ""
    for m in mounts:
        subprocess.run(["hdiutil", "detach", m], capture_output=True)
    team = next((l.split("=", 1)[1] for l in who.splitlines() if l.startswith("TeamIdentifier=")), "none")
    if not (sig and sig.returncode == 0):
        signed = "NOT valid: don't install it"
    elif team in ("none", "not set"):
        signed = "intact, ad-hoc only (no Apple developer ID: macOS asks before the first open)"
    else:
        signed = f"valid, developer team {team}"
    say(f"  {dmg}\n  release {rel['tag_name']} ({rel['published_at'][:10]}), "
        f"app: {os.path.basename(apps[0]) if apps else '?'}\n  code signature: {signed}")
    subprocess.run(["open", dmg])
    say(">> Drag the app to Applications in the window that opened (macOS may ask to confirm opening it).")
    return 0


def cmd_firmware(_=None):
    e = env()
    step("Firmware package")
    ver = tree_version()
    out = os.path.join(REPO, "dist", f"y2-v2.5-lyrics-coverflow-{ver}")
    rom = os.path.join(out, "rom_y2.zip")
    if not os.path.exists(rom) or ver.endswith("-dirty"):
        say(f"  building for {ver} (about 3 minutes)")
        if subprocess.run([os.path.join(REPO, "tools", "y2fw", "build_rom.sh"), out]).returncode:
            say("FAIL firmware build")
            return 1
    want = open(os.path.join(out, "SHA256SUMS.txt")).read().split()[0]
    if sha256(rom) != want:
        say("FAIL rom_y2.zip doesn't match its SHA256SUMS.txt: rebuild it")
        return 1
    say(f"  {rom}\n  sha256 {want}  (verified)")
    if not os.path.exists(e["Y2_OFFICIAL_ROM"]):
        say(f"  WARN keep the official V2.5 rom_y2.zip for recovery: {e['Y2_OFFICIAL_ROM']} is missing")
    subprocess.run(["pbcopy"], input=rom.encode())
    subprocess.run(["open", "-R", rom])
    app = updater_app()
    if app:
        subprocess.run(["open", app])
    else:
        say(f"  Updater CE isn't installed: opening {UPDATER_PAGE}")
        subprocess.run(["open", UPDATER_PAGE])
    say("""
  The file is selected in Finder and its path is on the clipboard.
  In Updater CE:
    1. Y2 powered OFF and UNPLUGGED, microSD removed.
    2. Install / Restore -> Browse Files -> paste the path (Cmd-Shift-G, Cmd-V).
       (If Smart Drop opens: cancel, quit and reopen Updater CE, try again.)
    3. "Almost there - one small step" -> Get Started. It hands over to the
       Innioasis Y2 Install Tool: choose the same rom_y2.zip -> Start Flash.
    4. Plug in the powered-off Y2 only when the tool asks. Don't press anything.
    5. Wait for the tool to say it has finished (a long pause near the end is
       verification). Then unplug, press the pinhole once, power on.
  This erases the Y2's internal storage (back it up first: y2.py backup).
  To go back: the same steps with the official rom_y2.zip.""")
    return 0


def cmd_backup(_=None):
    step("Back up the Y2's internal storage")
    v = y2_internal() or wait_for("the Y2's internal storage (turn USB Storage on)", y2_internal, 300)
    if not v:
        say("FAIL Y2 not found")
        return 1
    dest = os.path.expanduser(f"~/Backups/Y2-internal-{datetime.datetime.now():%Y-%m-%d-%H%M}")
    os.makedirs(dest, exist_ok=True)
    r = subprocess.run(["rsync", "-rt", "--exclude", ".Spotlight-V100", "--exclude", ".Trashes",
                        "--exclude", ".fseventsd", f"{v}/", f"{dest}/"])
    n_src = sum(len(f) for _, _, f in os.walk(v))
    n_dst = sum(len(f) for _, _, f in os.walk(dest))
    if r.returncode or n_dst < n_src * 0.99:
        say(f"FAIL backup incomplete ({n_dst} of {n_src} files) in {dest}")
        return 1
    say(f"PASS backup: {n_dst} files in {dest}")
    return 0


def external_disks():
    out = subprocess.run(["diskutil", "list", "-plist", "external", "physical"],
                         capture_output=True, check=True).stdout
    disks = []
    for d in plistlib.loads(out).get("AllDisksAndPartitions", []):
        info = plistlib.loads(subprocess.run(["diskutil", "info", "-plist", d["DeviceIdentifier"]],
                                             capture_output=True, check=True).stdout)
        vols = [p.get("VolumeName", "") for p in d.get("Partitions", [])]
        disks.append({"id": d["DeviceIdentifier"], "size": d.get("Size", 0), "internal": info.get("Internal", True),
                      "name": info.get("MediaName", "?"), "volumes": vols,
                      "removable": info.get("RemovableMedia", False) or info.get("Ejectable", False)})
    return disks


def cmd_format(_=None):
    step("Format the microSD as FAT32 (erases it)")
    lib = env()["MUSIC_LIBRARY"]
    need = sum(os.path.getsize(os.path.join(d, f)) for d, _, fs in os.walk(lib) for f in fs)
    disks = [d for d in external_disks() if not d["internal"]]
    if not disks:
        say("  no external disk found: put the card in the reader")
        return 1
    for d in disks:
        say(f"  {d['id']:8} {card_sync.human(d['size']):>9}  {d['name']}  volumes: {', '.join(v for v in d['volumes'] if v) or '-'}")
    choice = input("  Which disk is the microSD? (e.g. disk6, empty to stop) ").strip()
    d = next((x for x in disks if x["id"] == choice), None)
    if not d:
        say("  stopped")
        return 1
    if d["size"] > 2 * 1024 ** 4 or d["size"] < 16 * 1024 ** 3:
        say(f"  refusing: {card_sync.human(d['size'])} doesn't look like a microSD for the library")
        return 1
    if d["size"] < need * 1.03:
        say(f"  refusing: the library ({card_sync.human(need)}) doesn't fit on {card_sync.human(d['size'])}")
        return 1
    confirm = input(f"  Everything on {d['id']} ({card_sync.human(d['size'])} {d['name']}) will be erased.\n"
                    f"  Type ERASE {d['id']} to continue: ").strip()
    if confirm != f"ERASE {d['id']}":
        say("  stopped")
        return 1
    if subprocess.run(["diskutil", "eraseDisk", "FAT32", CARD_LABEL, "MBRFormat", f"/dev/{d['id']}"]).returncode:
        say("FAIL diskutil eraseDisk")
        return 1
    v = wait_for("the formatted card", card, 60)
    if not v:
        say("FAIL formatted card didn't mount")
        return 1
    open(os.path.join(v, ".metadata_never_index"), "w").close()
    subprocess.run(["mdutil", "-i", "off", v], capture_output=True)
    os.makedirs(os.path.join(v, "Music"), exist_ok=True)
    say(f"PASS {v} is FAT32 (MBR), Spotlight off, Music/ created")
    return 0


def cmd_music(args=()):
    step("Copy the library to the card")
    v = card() or wait_for(f"the card ({CARD_LABEL}) in the reader, or the Y2 with USB Storage on", card, 300)
    if not v:
        say(f"FAIL no volume named {CARD_LABEL} (format it first: y2.py format-card)")
        return 1
    fs = subprocess.run(["diskutil", "info", v], capture_output=True, text=True).stdout
    if "FAT32" not in fs and "MS-DOS" not in fs:
        say(f"FAIL {v} isn't FAT32: the Y2 (Android 4.4) needs FAT32 (y2.py format-card)")
        return 1
    rc = card_sync.main([env()["MUSIC_LIBRARY"], os.path.join(v, "Music"), *args])
    subprocess.run(["dot_clean", "-m", v], capture_output=True)
    if rc == 0 and "--dry-run" not in args and ask(f"  Eject {v} now?"):
        eject(v)
        say("  ejected: you can take the card out")
    return rc


def cmd_images(_=None):
    step("Artist photos and genre tiles")
    v = y2_internal() or wait_for("the Y2's internal storage (USB Storage on)", y2_internal, 300)
    if not v:
        return 1
    src = os.path.join(env()["RB_DATA"], "pictureflow") + "/"
    r = subprocess.run(["rsync", "-rt", "--exclude", ".DS_Store", "--exclude", "._*", src,
                        os.path.join(v, ".rockbox", "pictureflow") + "/"])
    say("PASS images updated" if r.returncode == 0 else "FAIL rsync")
    return r.returncode


def cmd_check(_=None):
    step("Check the Y2 (USB Storage on)")
    v = y2_internal() or wait_for("the Y2's internal storage (USB Storage on)", y2_internal, 300)
    if not v:
        return 1
    rb = os.path.join(v, ".rockbox")
    ok = True

    def chk(cond, msg):
        nonlocal ok
        say(f"  {'PASS' if cond else 'FAIL'} {msg}")
        ok &= bool(cond)

    mark = os.path.join(rb, BUILD_MARK)
    chk(os.path.exists(mark), f"our firmware is installed ({open(mark).read().strip() if os.path.exists(mark) else 'no ' + BUILD_MARK})")
    cfg = open(os.path.join(rb, "config.cfg"), errors="replace").read() if os.path.exists(os.path.join(rb, "config.cfg")) else ""
    chk("adwaitapod_dark_simplified.wps" in cfg, "settings use the Adwaitapod theme")
    chk("# config generated by RockboxService" not in cfg, "V2.5 didn't replace our settings with its defaults")
    for f in ("wps/adwaitapod_dark_simplified.wps", "fonts/27-Cantarell-Regular-Padded.fnt", "rocks/demos/pictureflow.rock"):
        chk(os.path.exists(os.path.join(rb, f)), f"{f} unpacked")
    chk(glob.glob(os.path.join(rb, "pictureflow", "artists", "*.jpg")), "artist photos unpacked")
    chk(os.path.exists(os.path.join(rb, "database_idx.tcd")),
        "database built (if not: leave the Y2 on with the card in for a few minutes)")
    c = card()
    if c:
        n = sum(len(f) for _, _, f in os.walk(os.path.join(c, "Music")))
        say(f"  card {c}: {n} files in Music/")
    say("PASS the Y2 is set up" if ok else "Some checks failed (see above)")
    return 0 if ok else 1


def cmd_guide(_=None):
    say(__doc__.split("\n\n")[0])
    say("Hands-on steps are marked >>.  Ctrl-C stops at any time; every step can be re-run on its own.")
    cmd_status()

    step("1. Back up the Y2 (its internal storage is erased by the install)")
    if ask(">> Turn the Y2 on (stock), connect it, turn USB Storage on. Back it up now?"):
        if cmd_backup():
            if not ask("  Backup failed. Continue anyway?", "n"):
                return 1
        v = y2_internal()
        if v:
            eject(v)
        say(">> Turn USB Storage off, unplug, power the Y2 off and take its microSD out.")

    step("2. The music card")
    sync = None
    if ask(">> Put the microSD in the card reader. Format it (only needed once)?", "n" if card() else "y"):
        if cmd_format():
            return 1
    if card() or wait_for(f"the card ({CARD_LABEL})", card, 600):
        log = os.path.join(REPO, "tests", ".work", "card_sync.log")
        os.makedirs(os.path.dirname(log), exist_ok=True)
        say(f"  copying the library in the background (log: {log}); carry on with the firmware meanwhile")
        sync = subprocess.Popen([sys.executable, "-I", os.path.join(HERE, "card_sync.py"),
                                 env()["MUSIC_LIBRARY"], os.path.join(card(), "Music")],
                                stdout=open(log, "w"), stderr=subprocess.STDOUT)

    step("3. Install the firmware")
    if not updater_app():
        cmd_updater()
        pause(">> Install Updater CE (drag it to Applications).")
    if cmd_firmware():
        return 1
    pause(">> Follow the steps above in Updater CE until the installer says it has finished,\n"
          "   then unplug, press the pinhole once and power the Y2 on.")

    if sync:
        step("Waiting for the card copy to finish")
        while sync.poll() is None:
            time.sleep(10)
            tail = open(os.path.join(REPO, "tests", ".work", "card_sync.log")).read().strip().splitlines()[-1:]
            if tail:
                say(f"  {tail[0].strip()}")
        if sync.returncode:
            say("FAIL card copy (see the log); re-run: y2.py music")
            return 1
        subprocess.run(["dot_clean", "-m", card()], capture_output=True)
        eject(card())
        say("PASS library on the card; ejected")

    step("4. First boot with the card")
    pause(">> Power the Y2 off, put the microSD in, power it on. Rockbox starts with the\n"
          "   Adwaitapod theme and builds the music database by itself (about 10-20 minutes\n"
          "   for the whole library; keep it on, ideally charging). Then turn USB Storage on.")
    return cmd_check()


COMMANDS = {"guide": cmd_guide, "status": cmd_status, "updater": cmd_updater, "firmware": cmd_firmware, "backup": cmd_backup,
            "format-card": cmd_format, "music": cmd_music, "images": cmd_images, "check": cmd_check}

if __name__ == "__main__":
    if len(sys.argv) < 2 or sys.argv[1] not in COMMANDS:
        print(__doc__)
        sys.exit(2)
    try:
        sys.exit(COMMANDS[sys.argv[1]](sys.argv[2:]))
    except KeyboardInterrupt:
        print("\nstopped")
        sys.exit(130)
