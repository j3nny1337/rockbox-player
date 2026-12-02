#!/usr/bin/env python3
"""Headless Rockbox simulator control for the iPod Video and Innioasis Y2 builds.

Builds a self-contained disk (root) per device from the tree's built simulator,
the theme, config/<device>.cfg and the fixture library, then runs the simulator
with no window and no sound, driven through the RB_SIM_CMDS command pipe that
our simulator patch adds (key names, "hold <ms> <key>", "chord <k> <k>",
"wait <ms>", "shot <file.bmp>").

CLI:  simctl.py setup <ipod|y2>     build the disk
      simctl.py start <ipod|y2>     start (setup first if needed)
      simctl.py keys <ipod|y2> KEY... [-o out.png]
      simctl.py stop <ipod|y2>
"""
import errno
import os
import shutil
import signal
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", ".."))
WORK = os.path.join(REPO, "tests", ".work")
sys.path.insert(0, os.path.join(REPO, "tools", "sim"))


def env(name):
    """Paths from tools/env.sh (evaluated once)."""
    if not hasattr(env, "cache"):
        out = subprocess.run(["zsh", "-c", f"source {REPO}/tools/env.sh; env"],
                             capture_output=True, text=True, check=True).stdout
        env.cache = dict(l.split("=", 1) for l in out.splitlines() if "=" in l)
    return env.cache[name]


# Abstract buttons -> simulator keys.  hold:<ms> = long press.
KEYS = {
    "ipod": dict(select="Return", back="Escape", menu="Escape", down="Down", up="Up",
                 left="Left", right="Right", play="Space", context="h1500:Return", pf_menu="h1500:Escape", centre_double="double Return",
                 wps_context="h1500:Return", lyrics="F6", next="Right", prev="Left"),
    "y2":   dict(select="Return", back="Escape", menu="Escape", down="Down", up="Up",
                 left="Left", right="Right", play="Space", context="centrehold 1200", pf_menu="centrehold 1200", centre_double="double Return",
                 # Now Playing context menu: the Y2 keymap also binds a held
                 # Menu; the simulator can't reproduce the device's own
                 # long-Centre exactly there (checked on hardware instead)
                 wps_context="h1500:M", lyrics=None, next="]", prev="["),
}


class Sim:
    def __init__(self, device, work=None):
        """work: a separate disk/work folder name (default: the device's)."""
        assert device in ("ipod", "y2")
        self.device = device
        self.tree = env("IPOD_TREE" if device == "ipod" else "Y2_TREE")
        self.build = os.path.join(self.tree, "build-sim")
        self.dir = os.path.join(WORK, work or device)
        self.root = os.path.join(self.dir, "root")
        self.fifo = os.path.join(self.dir, "cmds.fifo")
        self.log = os.path.join(self.dir, "sim.log")
        self.pidfile = os.path.join(self.dir, "sim.pid")
        self.size = (320, 240) if device == "ipod" else (480, 360)

    # ------------------------------------------------------------ disk
    def setup(self, fixtures=None):
        """Assemble a fresh disk: built files + theme + config + fixtures + database."""
        self.stop()
        if os.path.exists(self.dir):
            shutil.rmtree(self.dir)
        rb = os.path.join(self.root, ".rockbox")
        os.makedirs(self.root)
        src = os.path.join(self.build, "simdisk", ".rockbox")
        skip = shutil.ignore_patterns("database*.tcd", "config.cfg", "nvram.bin",
                                      "*.pfraw", "pictureflow_*.idx", "pictureflow.cfg",
                                      ".playlist_control", "most-recent.bmark",
                                      "pictureflow", "test*", "*.orig")
        clone(src, rb, skip)
        # the theme: the original download, then our files on top
        clone(os.path.join(env("ADW_THEME"), ".rockbox"), rb)
        if self.device == "ipod":
            for ext in ("wps", "sbs"):
                shutil.copy(os.path.join(REPO, "themes", "ipod", "adwaitapod_dark_simplified." + ext),
                            os.path.join(rb, "wps"))
        else:
            clone(os.path.join(REPO, "themes", "y2", ".rockbox"), rb)
            # `make install` stops at the plugins that don't build for the Y2
            codecs = os.path.join(self.build, "lib", "rbcodec", "codecs")
            os.makedirs(os.path.join(rb, "codecs"), exist_ok=True)
            for f in os.listdir(codecs):
                if f.endswith(".codec"):
                    shutil.copy(os.path.join(codecs, f), os.path.join(rb, "codecs"))
        self.write_config()
        fx = fixtures or ensure_fixtures()
        clone(os.path.join(fx, "Music"), os.path.join(self.root, "Music"))
        clone(os.path.join(fx, ".rockbox", "pictureflow"), os.path.join(rb, "pictureflow"))
        self.build_database()

    def write_config(self):
        """iPod: config/ipod.cfg. Y2: the config.cfg the firmware ships
        (tools/y2fw/device_config.py), with the storage paths of the test disk
        and auto update off (the first_boot scenario turns it on)."""
        dst = os.path.join(self.root, ".rockbox", "config.cfg")
        if self.device == "ipod":
            shutil.copy(os.path.join(REPO, "config", "ipod.cfg"), dst)
            return
        sys.path.insert(0, os.path.join(REPO, "tools", "y2fw"))
        import device_config
        text = device_config.build(env("Y2_TREE"), os.path.join(REPO, "config", "y2.cfg"),
                                   {"database scan paths": "/Music", "start directory": "/Music/",
                                    "tagcache_autoupdate": "off"})
        open(dst, "w", encoding="utf-8").write(text)

    def build_database(self):
        """Settings > Database > Initialize Now (via the pipe's dbinit), then a
        restart, which is when Rockbox commits a new database."""
        music = os.path.join(self.root, "Music")
        tracks = sum(f.endswith(".flac") for _, _, fs in os.walk(music) for f in fs)
        tmp = os.path.join(self.root, ".rockbox", "database_tmp.tcd")
        self.start()
        self.send("dbinit")
        deadline, last, stable = time.time() + 120, -1, 0
        while time.time() < deadline:
            time.sleep(0.5)
            done = self.log_text().count("Read metadata") >= tracks
            size = os.path.getsize(tmp) if os.path.exists(tmp) else -1
            stable = stable + 1 if (done and size == last and size > 0) else 0
            last = size
            if stable >= 4:
                break
        else:
            raise RuntimeError("database build didn't finish")
        self.stop()
        self.start()            # commits database_tmp.tcd
        idx = os.path.join(self.root, ".rockbox", "database_idx.tcd")
        for _ in range(40):
            if os.path.exists(idx):
                break
            time.sleep(0.5)
        self.stop()
        if not os.path.exists(idx):
            raise RuntimeError("database wasn't committed")

    def reset_state(self):
        """Forget settings changes, resume position, PictureFlow position,
        FM favourites, the tuner's and recorder's settings, recordings and the
        simulated microphone."""
        rb = os.path.join(self.root, ".rockbox")
        self.write_config()
        for f in ("nvram.bin", ".playlist_control", "most-recent.bmark",
                  "rocks/demos/pictureflow.cfg", "rocks.data/pictureflow.cfg",
                  "rocks/apps/tuner.cfg", "rocks.data/tuner.cfg", "../sim_mic.raw",
                  "rocks/apps/recorder.cfg", "rocks.data/recorder.cfg", "../sim_mic_headset"):
            p = os.path.join(rb, f)
            if os.path.exists(p):
                os.remove(p)
        # recordings
        if os.path.isdir(os.path.join(self.root, "Recordings")):
            shutil.rmtree(os.path.join(self.root, "Recordings"))
        # FM radio favourites
        if os.path.isdir(os.path.join(rb, "fmpresets")):
            shutil.rmtree(os.path.join(rb, "fmpresets"))

    # ------------------------------------------------------------ process
    def running(self):
        try:
            pid = int(open(self.pidfile).read())
            os.kill(pid, 0)
            return pid
        except (OSError, ValueError):
            return None

    def start(self, debugwps=True):
        if not os.path.isdir(self.root):
            self.setup()
        self.stop()
        if not os.path.exists(self.fifo):
            os.mkfifo(self.fifo)
        envv = dict(os.environ, SDL_VIDEODRIVER="dummy", SDL_AUDIODRIVER="dummy",
                    RB_SIM_CMDS=self.fifo)
        args = [os.path.join(self.build, "rockboxui"), "--root", self.root]
        if debugwps:
            args.append("--debugwps")
        logf = open(self.log, "w")
        p = subprocess.Popen(args, cwd=self.build, env=envv, stdout=logf,
                             stderr=subprocess.STDOUT, start_new_session=True)
        open(self.pidfile, "w").write(str(p.pid))
        deadline = time.time() + 20
        while time.time() < deadline:
            if p.poll() is not None:
                raise RuntimeError(f"simulator exited: see {self.log}")
            if "sim cmd: reading" in self.log_text():
                break
            time.sleep(0.2)
        time.sleep(2.5)     # boot to the home screen
        return p.pid

    def stop(self):
        pid = self.running()
        if pid:
            os.kill(pid, signal.SIGKILL)   # the simulator ignores SIGTERM
            for _ in range(50):
                if not self.running():
                    break
                time.sleep(0.1)
        if os.path.exists(self.pidfile):
            os.remove(self.pidfile)

    def log_text(self):
        try:
            return open(self.log, encoding="utf-8", errors="replace").read()
        except FileNotFoundError:
            return ""

    # ------------------------------------------------------------ input/output
    def send(self, *cmds):
        """Send raw pipe commands; returns once they've all been queued."""
        if not self.running():
            raise RuntimeError("simulator not running")
        fd = None
        for _ in range(50):
            try:
                fd = os.open(self.fifo, os.O_WRONLY | os.O_NONBLOCK)
                break
            except OSError as e:
                if e.errno != errno.ENXIO:
                    raise
                time.sleep(0.1)     # reader thread between opens
        if fd is None:
            raise RuntimeError("simulator isn't reading commands")
        os.set_blocking(fd, True)
        os.write(fd, ("\n".join(cmds) + "\n").encode())
        os.close(fd)

    def press(self, *buttons, wait=600):
        """Abstract buttons (see KEYS), raw key names, 'wNNN' waits, 'hNNN:Key' holds."""
        cmds = []
        for b in buttons:
            k = KEYS[self.device].get(b, b)
            if k is None:
                raise ValueError(f"no '{b}' button on {self.device}")
            if k.startswith("w") and k[1:].isdigit():
                cmds.append(f"wait {k[1:]}")
            elif k.startswith("h") and ":" in k:
                ms, key = k[1:].split(":", 1)
                cmds.append(f"hold {ms} {key}")
            elif k.startswith(("chord ", "centrehold ", "double ")):
                cmds.append(k)
            else:
                cmds.append(k)
        if wait:
            cmds.append(f"wait {wait}")
        self.send(*cmds)
        # commands run one after another (~0.6 s per key): wait for them
        n_keys = sum(1 for c in cmds if not c.startswith("wait"))
        total = sum(int(c.split()[1]) for c in cmds if c.startswith("wait"))
        total += sum(int(c.split()[1]) for c in cmds if c.startswith("hold"))
        total += sum(int(c.split()[1]) + 450 for c in cmds if c.startswith("centrehold"))
        total += sum(810 for c in cmds if c.startswith("double "))
        total += sum((int(c.split()[2]) if len(c.split()) > 2 else 100) + 330
                     for c in cmds if c.startswith("dpad "))
        time.sleep(n_keys * 0.62 + total / 1000 + 0.2)

    def shot(self, out_png):
        out_png = os.path.abspath(out_png)     # the simulator runs elsewhere
        bmp = out_png[:-4] + ".bmp"
        if os.path.exists(bmp):
            os.remove(bmp)
        self.send(f"shot {bmp}")
        # up to ~30 s: on first boot the simulator is building its database,
        # and the full suite runs both devices and the device build at once
        for _ in range(300):
            if os.path.exists(bmp) and os.path.getsize(bmp) > 0:
                s1 = os.path.getsize(bmp)
                time.sleep(0.15)
                if os.path.getsize(bmp) == s1:
                    break
            time.sleep(0.1)
        else:
            raise RuntimeError("no screenshot")
        from PIL import Image
        Image.open(bmp).convert("RGB").save(out_png)
        os.remove(bmp)
        return out_png


def ensure_fixtures():
    """The generated test library (shared by both devices)."""
    fx = os.path.join(WORK, "fixtures")
    if not os.path.isdir(os.path.join(fx, "Music")):
        subprocess.run([sys.executable, "-I", os.path.join(REPO, "tests", "fixtures",
                                                           "make_fixtures.py"), fx],
                       check=True, stdout=subprocess.DEVNULL)
    return fx


def ensure_transition_fixtures():
    """The track-transition album (big track -> interlude -> closer)."""
    fx = os.path.join(WORK, "fixtures-transition")
    if not os.path.isdir(os.path.join(fx, "Music")):
        subprocess.run([sys.executable, "-I", os.path.join(REPO, "tests", "fixtures", "make_fixtures.py"),
                        "--transition", fx], check=True, stdout=subprocess.DEVNULL)
    return fx


def clone(src, dst, ignore=None):
    """Copy a tree using APFS clones where possible (fast, no extra space)."""
    if not os.path.exists(src):
        return
    if ignore is None:
        subprocess.run(["cp", "-cR", src.rstrip("/") + "/.", dst], check=False) \
            if os.path.isdir(dst) else subprocess.run(["cp", "-cR", src, dst], check=True)
    else:
        shutil.copytree(src, dst, ignore=ignore, dirs_exist_ok=True)


def main(argv):
    if len(argv) < 3:
        print(__doc__)
        return 2
    cmd, dev = argv[1], argv[2]
    sim = Sim(dev)
    if cmd == "setup":
        sim.setup()
        print(sim.root)
    elif cmd == "start":
        print(sim.start())
    elif cmd == "stop":
        sim.stop()
    elif cmd == "keys":
        rest = argv[3:]
        out = None
        if "-o" in rest:
            i = rest.index("-o")
            out = rest[i + 1]
            rest = rest[:i] + rest[i + 2:]
        if rest:
            sim.press(*rest)
        print(sim.shot(out or os.path.join(sim.dir, "shot.png")))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
