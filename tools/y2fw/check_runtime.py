#!/usr/bin/env python3
"""Check a Y2 firmware package against where Rockbox Y2 V2.5 puts files on the
player, before it goes anywhere near the hardware.

The simulator lays plugins and resources out differently from the Y2, so a
path can pass every UI test and still fail on the player. That is how v1.1
shipped a cover flow that said "Can't open /data/.../pictureflow.rock": the
core looked for plugins in the app's data directory, and V2.5 unpacks them to
/sdcard/.rockbox instead.

This models the player instead of the simulator. The model is read from the
V2.5 source (the Rockbox app's RockboxService.java, the core's path mapping in
filesystem-app.c, build-android/autoconf.h); if that code changes shape, the
check stops rather than guessing.

  Where files are on the player
    libmisc.so  .rockbox/X            -> /sdcard/.rockbox/X           (first boot)
    /sdcard/.rockbox/rocks/viewers/*  -> <app data>/rocks/viewers/*   (next boot)
    /system/lib/*.so                     core and codecs
  How the core resolves a path
    /.rockbox/X     -> /sdcard/.rockbox/X if it exists, else <ROCKBOX_SHARE_PATH>/X
    <BINARY_PATH>/x -> itself, else /system/lib/x (plugin/codec loader)
    anything else   -> as written (/storage/sdcard0 = /sdcard)

Every resource path compiled into the core and into every plugin in the
package (plugins, bitmaps, fonts, languages, icons, skins, and the plugin and
resource directories), and every file config.cfg names, is resolved that way.

  FAIL  a path that resolves to nothing on the player, unless the official
        V2.5 package has the same gap (those are listed, not failed: they are
        upstream behaviour we didn't change)
  FAIL  the app would unpack libmisc.so again on every boot (a file it
        requires is missing), which would also overwrite config.cfg each time
  FAIL  the app would replace the shipped config.cfg or shortcuts with its own

  check_runtime.py --rom dist/.../rom_y2.zip --baseline OFFICIAL_rom_y2.zip --tree Y2_TREE

Paths the code assembles at run time ("%s/%s.rock") can't be seen here; the
UI tests cover those in the simulator.
"""
import argparse
import io
import os
import re
import sys
import tempfile
import zipfile

sys.path.insert(0, os.path.dirname(__file__))
import sparse  # noqa: E402
from make_rom import debugfs, dump  # noqa: E402

RESOURCE_EXT = {"rock", "bmp", "lng", "fnt", "icons", "wps", "sbs", "fms", "rwps", "rsbs", "ovl"}
RESOURCE_DIRS = {"rocks", "apps", "demos", "games", "viewers", "langs", "themes", "wps",
                 "fonts", "icons", "backdrops", "pictureflow"}
TEMPLATE_EXT = {"jpg", "jpeg", "png", "bmp"}   # images found by name at run time
CARD_PREFIX = "/storage/sdcard1"       # the microSD: music, not firmware resources
# folders the core makes itself before using them (so not shipped: an update
# would otherwise overwrite what's saved in them)
CREATED_BY_CORE = {
    "/.rockbox/fmpresets": "the FM radio makes it when its screen opens (favourites.fmr)",
}


class ModelError(SystemExit):
    pass


def _one(pattern, text, what):
    m = re.search(pattern, text, re.S)
    if not m:
        raise ModelError(f"model: can't find {what} in the V2.5 source; the app changed, "
                         f"update tools/y2fw/check_runtime.py")
    return m.group(1)


def read_model(tree):
    """Device layout constants, read from the V2.5 source in `tree`."""
    java = open(os.path.join(tree, "android/src/org/rockbox/RockboxService.java")).read()
    fsapp = open(os.path.join(tree, "firmware/target/hosted/filesystem-app.c")).read()
    autoconf = open(os.path.join(tree, "build-android/autoconf.h")).read()
    android_branch = _one(r"#if \(CONFIG_PLATFORM & PLATFORM_ANDROID\)\s*\n\s*if \(path_append\(buf, (\"[^\"]+\")",
                          fsapp, "the Android /.rockbox mapping")
    m = {
        "extract_dir": _one(r'String rockboxDirPath = "([^"]+)"', java, "rockboxDirPath"),
        "extract_sd_dir": _one(r'String rockboxSdDirPath = "([^"]+)"', java, "rockboxSdDirPath"),
        "viewers_src": _one(r'String sdViewersPath = "([^"]+)"', java, "sdViewersPath"),
        "viewers_dst": _one(r'String rockboxCreditsPath = "([^"]+)"', java, "rockboxCreditsPath"),
        "user_dir": android_branch.strip('"'),
        "share": _one(r'#define ROCKBOX_SHARE_PATH "([^"]+)"', autoconf, "ROCKBOX_SHARE_PATH"),
        "library": _one(r'#define ROCKBOX_LIBRARY_PATH "([^"]+)"', autoconf, "ROCKBOX_LIBRARY_PATH"),
        "binary": _one(r'#define ROCKBOX_BINARY_PATH "([^"]+)"', autoconf, "ROCKBOX_BINARY_PATH"),
        "rockbox_dir": _one(r'#define ROCKBOX_DIR "([^"]+)"', autoconf, "ROCKBOX_DIR"),
        "marker": _one(r'Y2_RESOURCE_MARKER = "([^"]+)"', java, "Y2_RESOURCE_MARKER"),
        "config_mark": _one(r'line\.startsWith\("(# y2 config version: )"\)', java, "the config.cfg marker"),
        "shortcuts_mark": _one(r'line\.startsWith\("(# y2 shortcuts version: )"\)', java, "the shortcuts marker"),
    }
    req = _one(r"Y2_REQUIRED_RESOURCE_FILES = \{(.*?)\};", java, "Y2_REQUIRED_RESOURCE_FILES")
    m["required"] = re.findall(r'"([^"]+)"', req)
    # the copy of viewers runs before the unzip, from the folder the unzip fills
    if "rockbox/rocks/viewers" not in m["viewers_dst"]:
        raise ModelError("model: viewers are no longer copied to the app's data dir; update the model")
    return m


def norm(path):
    """One spelling per place: /storage/sdcard0 is /sdcard on the Y2."""
    path = re.sub(r"/+", "/", path)
    if path.startswith("/storage/sdcard0"):
        path = "/sdcard" + path[len("/storage/sdcard0"):]
    return path.rstrip("/") or "/"


def device_files(model, libmisc_names, system_lib_names):
    """{boot: set of files on the player} after the first and second boot."""
    lib = {norm("/system/lib/" + n) for n in system_lib_names}
    sd = set()
    for name in libmisc_names:
        if name.endswith("/"):
            continue
        slash = name.find("/", 1)
        rel = name[slash:]          # the app strips the first component (.rockbox)
        base = model["extract_dir"] if rel.startswith("/rocks") else model["extract_sd_dir"]
        sd.add(norm(base + rel))
    boot1 = lib | sd
    src, dst = norm(model["viewers_src"]), norm(model["viewers_dst"])
    viewers = {dst + f[len(src):] for f in sd if f.startswith(src + "/")}
    return {1: boot1, 2: boot1 | viewers}


def strings(blob, minlen=6):
    return [s.decode("ascii") for s in re.findall(rb"[\x20-\x7e]{%d,}" % minlen, blob)]


def is_resource(path, model):
    """A read-only file or directory the firmware has to provide."""
    if "%" in path or "rocks.data" in path or " " in path:
        return False
    roots = ("/.rockbox", model["rockbox_dir"], model["share"], model["library"],
             model["binary"], "/sdcard/", "/storage/sdcard0/", "/system/lib/")
    if not path.startswith(roots):
        return False
    last = path.rstrip("/").rsplit("/", 1)[-1]
    if "." in last:
        return last.rsplit(".", 1)[-1].lower() in RESOURCE_EXT
    return last in RESOURCE_DIRS


def template_dir(path, model):
    """For a path built at run time ("/.rockbox/pictureflow/%s/%08x.jpg"), the
    fixed folder it reads from, if it is a resource; else None."""
    if "%" not in path or "rocks.data" in path:
        return None
    ext = path.rsplit(".", 1)[-1].lower() if "." in path.rsplit("/", 1)[-1] else ""
    if ext not in RESOURCE_EXT | TEMPLATE_EXT:
        return None
    fixed = path[:path.index("%")].rsplit("/", 1)[0]
    return fixed if fixed.count("/") >= 2 and is_resource(fixed + "/x.rock", model) else None


def references(blob, model):
    out = set()
    for s in strings(blob):
        if is_resource(s, model):
            out.add(s)
        else:
            d = template_dir(s, model)
            if d:
                out.add(d)
    return out


def candidates(path, model):
    """Where the core will look for `path`, in order."""
    rd = model["rockbox_dir"]
    if path == rd or path.startswith(rd + "/"):
        rel = path[len(rd):].lstrip("/")
        return [norm(model["user_dir"] + "/" + rel), norm(model["share"] + "/" + rel)]
    if path.startswith(model["binary"] + "/"):
        return [norm(path), norm("/system/lib/" + path.rsplit("/", 1)[-1])]
    return [norm(path)]


def resolve(cands, files):
    """'ok', 'second boot' (only after the viewers copy) or 'missing'."""
    def present(fs):
        return any(c in fs or any(f.startswith(c + "/") for f in fs) for c in cands)
    if present(files[1]):
        return "ok"
    return "second boot" if present(files[2]) else "missing"


def config_refs(cfg_text, model):
    out = set()
    for line in cfg_text.splitlines():
        if ":" not in line or line.lstrip().startswith("#"):
            continue
        val = line.split(":", 1)[1].strip()
        if val.startswith("/") and not val.startswith(CARD_PREFIX) and val != model["rockbox_dir"] + "/-":
            out.add(val.rstrip("/") if val.endswith("/") and len(val) > 1 else val)
    return out


SKIN_EXT = (".wps", ".sbs", ".fms", ".rwps", ".rsbs")


def skin_refs(skin_path, text, model):
    """Images, backdrops and fonts a skin loads: %xl(label,file,...) and
    %X(file) from <skin name>/ next to it, %Fl(n,file,...) from fonts/."""
    rd = model["rockbox_dir"]
    folder = skin_path.rsplit(".", 1)[0]
    out = set()
    for f in re.findall(r"%xl\([^,()]+,([^,()]+)", text):
        out.add(f"{folder}/{f.strip()}")
    for f in re.findall(r"%X\(([^,()]+)\)", text):
        if f.strip() not in ("-", "d"):
            out.add(f"{folder}/{f.strip()}")
    for f in re.findall(r"%Fl\(\s*\d+\s*,([^,()]+)", text):
        out.add(f"{rd}/fonts/{f.strip()}")
    return out


def load_rom(rom, tmp):
    """(names in /system/lib, librockbox.so bytes, libmisc.so bytes) from a rom_y2.zip."""
    with zipfile.ZipFile(rom) as z:
        name = next(n for n in z.namelist() if n.rsplit("/", 1)[-1] == "system.img")
        sp = os.path.join(tmp, "system.img")
        with z.open(name) as src, open(sp, "wb") as dst:
            while True:
                b = src.read(1 << 20)
                if not b:
                    break
                dst.write(b)
    raw = os.path.join(tmp, "system.raw")
    sparse.unsparse(sp, raw)
    os.remove(sp)
    names = [l.strip("/").split("/")[4] for l in debugfs(raw, "ls -p /lib").splitlines()
             if l.startswith("/") and l.count("/") >= 6]
    core = dump(raw, "/lib/librockbox.so", os.path.join(tmp, "core.so"))
    misc = dump(raw, "/lib/libmisc.so", os.path.join(tmp, "misc.so"))
    os.remove(raw)
    return [n for n in names if n not in (".", "..")], core, misc


def analyse(model, lib_names, core, misc):
    """{path: (status, [where it is referenced])}, plus libmisc's names and members."""
    z = zipfile.ZipFile(io.BytesIO(misc))
    names = z.namelist()
    files = device_files(model, names, lib_names)
    refs = {}
    for p in references(core, model):
        refs.setdefault(p, []).append("librockbox.so")
    for n in names:
        if n.endswith(".rock"):
            for p in references(z.read(n), model):
                refs.setdefault(p, []).append(n.rsplit("/", 1)[-1])
    cfg = next((n for n in names if n.split("/", 1)[-1] == "config.cfg"), None)
    if cfg:
        for p in config_refs(z.read(cfg).decode("utf-8", "replace"), model):
            refs.setdefault(p, []).append("config.cfg")
            # the skins config.cfg selects, and what they load
            member = ".rockbox" + p[len(model["rockbox_dir"]):] if p.startswith(model["rockbox_dir"] + "/") else None
            if p.endswith(SKIN_EXT) and member in names:
                name = p.rsplit("/", 1)[-1]
                for q in skin_refs(p, z.read(member).decode("utf-8", "replace"), model):
                    refs.setdefault(q, []).append(name)
    out = {p: (resolve(candidates(p, model), files), sorted(set(w))) for p, w in refs.items()}
    return out, z, names


def app_checks(model, z, names):
    """Problems with how the V2.5 app will treat this libmisc.so."""
    errs = []
    rel = {n.split("/", 1)[-1] for n in names if "/" in n}
    missing = [r for r in model["required"] if r not in rel]
    if missing:
        errs.append(f"the app requires {missing} and would unpack libmisc.so again on every boot "
                    "(slow start, config.cfg overwritten each time)")
    for fname, mark in (("config.cfg", model["config_mark"]), ("shortcuts.txt", model["shortcuts_mark"])):
        n = next((n for n in names if n.split("/", 1)[-1] == fname), None)
        if n and any(l.startswith(mark) for l in z.read(n).decode("utf-8", "replace").splitlines()):
            errs.append(f"the shipped {fname} carries the app's '{mark.strip()}' line: the app would replace it")
    n = next((n for n in names if n.split("/", 1)[-1] == "config.cfg"), None)
    if n:
        cfg = z.read(n).decode("utf-8", "replace")
        if re.search(r"^tagcache_autoupdate:\s*on\s*$", cfg, re.M):
            errs.append("the shipped config.cfg turns database auto update on: with a full database "
                        "it takes Rockbox down shortly after every start on the Y2 (black screen)")
    return errs


def report(ours, base, ours_app_errs):
    fails = list(ours_app_errs)
    new_missing, known, late = [], [], []
    for p, (st, where) in sorted(ours.items()):
        if st == "ok" or p in CREATED_BY_CORE:
            continue
        bst = base.get(p, (None,))[0]
        rank = {"ok": 0, "second boot": 1, "missing": 2}
        if bst is not None and rank[st] <= rank[bst]:
            known.append((p, st, where))          # no worse than the official package
        elif st == "second boot":
            late.append((p, where))
        else:
            new_missing.append((p, where))
    for p, where in new_missing:
        fails.append(f"not on the player: {p}  (used by {', '.join(where)})")
    for p, where in late:
        fails.append(f"only there from the second boot: {p}  (used by {', '.join(where)})")
    return fails, known


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--rom", required=True)
    ap.add_argument("--baseline", required=True, help="the official V2.5 rom_y2.zip")
    ap.add_argument("--tree", required=True, help="Y2 source tree (with build-android/)")
    a = ap.parse_args(argv)
    model = read_model(a.tree)
    with tempfile.TemporaryDirectory() as tmp:
        ours, oz, onames = analyse(model, *load_rom(a.rom, tmp))
        base, _, _ = analyse(model, *load_rom(a.baseline, tmp))
    fails, known = report(ours, base, app_checks(model, oz, onames))
    ok = sum(1 for st, _ in ours.values() if st == "ok")
    print(f"device model: plugins and resources in {model['user_dir']} (fallback {model['share']}), "
          f"{len(model['required'])} files the app requires")
    print(f"{len(ours)} resource paths in the core, plugins and config.cfg; {ok} resolve on the player")
    if known:
        print(f"{len(known)} also unresolved in the official V2.5 package (upstream, unchanged by us):")
        for p, st, where in known:
            print(f"  {'from 2nd boot' if st == 'second boot' else 'missing':13}  {p}  ({', '.join(where)})")
    for f in fails:
        print("FAIL " + f)
    if fails:
        return 1
    print("PASS every resource path our firmware adds or changes resolves on the player")
    return 0


if __name__ == "__main__":
    sys.exit(main())
