#!/usr/bin/env python3
"""Android System App Remover: desktop window version of remover.sh / remover.bat.

Needs Python 3.8+ with Tk, and remover.sh in the same folder (the app lists are read from it).
"""
import os
import platform
import queue
import re
import shutil
import ssl
import subprocess
import sys
import threading
import urllib.request
import zipfile
from pathlib import Path

try:
    import tkinter as tk
    from tkinter import messagebox, ttk
except ImportError:
    tk = None

HERE = Path(__file__).resolve().parent
WINDOWS = os.name == "nt"
FROZEN = getattr(sys, "frozen", False)  # running as the packaged app (see .github/workflows)
# The packaged app unpacks to a temporary folder, so its ADB download has to live elsewhere.
TOOLS = Path.home() / ".android-app-remover" if FROZEN else HERE
# Apps opened from Finder don't get the shell's PATH, so look where Homebrew puts adb too.
ADB_DIRS = os.environ.get("PATH", os.defpath).split(os.pathsep) + (
    ["/opt/homebrew/bin", "/usr/local/bin"] if sys.platform == "darwin" else [])
ADB_ENV = dict(os.environ)
if FROZEN and sys.platform == "linux":  # don't make the system's adb load our bundled libraries
    ADB_ENV.pop("LD_LIBRARY_PATH", None)
    if "LD_LIBRARY_PATH_ORIG" in os.environ:
        ADB_ENV["LD_LIBRARY_PATH"] = os.environ["LD_LIBRARY_PATH_ORIG"]
ADB_PAGE = "https://developer.android.com/studio/releases/platform-tools"

# Search shows every installed package, so never offer the ones a phone can't run without.
PROTECTED = re.compile(
    r"android|com\.android\.(systemui|settings|phone|server\..+|providers\..+|shell|"
    r"(module)?packageinstaller|permissioncontroller)|"
    r"com\.google\.android\.((module)?packageinstaller|permissioncontroller|gms|gsf)"
)

USB_HELP = """1. On the phone, open Settings > About phone.
2. Tap Build number (or MIUI / HyperOS / Software version) 7 times.
3. Go back to Settings > System (or Additional settings) > Developer options.
4. Turn on USB debugging.
5. Xiaomi / Redmi / POCO: also turn on "USB debugging (Security settings)" and "Install via USB".
6. Connect the USB cable, choose File transfer, and tap Allow on the phone.

Then click Rescan. Steps for each brand:
https://github.com/intelQong/Android_System_App_Remover/blob/main/edo.md"""


# ---------------------------------------------------------------- app lists

def load_catalog(script=HERE / "remover.sh"):
    """Return ({profile: {package: name}}, [(brand regex, profile)]) parsed from remover.sh."""
    text = script.read_text(encoding="utf-8")
    body = text.split("load_profile_packages() {", 1)[1].split("\n}", 1)[0]
    profiles, common, current = {}, {}, None
    for line in body.splitlines():
        line = line.strip()
        case = re.fullmatch(r"(\w+)\)", line)
        pkg = re.fullmatch(r'add_pkg "([\w.]+)" "([^"]+)"', line)
        if case:
            current = profiles.setdefault(case[1], {})
        elif line == "esac":
            current = common
        elif pkg:
            current[pkg[1]] = pkg[2]
    brands = re.findall(r'=~ ([\w|]+) \]\]; then\s+DETECTED_PROFILE="(\w+)"', text)
    if not (profiles and common and brands):
        raise ValueError("no app lists found in remover.sh")
    profiles["generic"] = {}
    return {name: {**apps, **common} for name, apps in profiles.items()}, brands


def load_version(folder=HERE):
    """Full release number in the packaged app (2.1.3), else the main version (2.1)."""
    stamped = folder / "version.txt"  # written by .github/workflows/build.yml
    if stamped.exists():
        return stamped.read_text().strip()
    return re.search(r'^VERSION="([\d.]+)"', (folder / "remover.sh").read_text(encoding="utf-8"),
                     re.M)[1]


def detect_profile(brand, brands):
    return next((p for rx, p in brands if re.search(rx, brand.lower())), "generic")


# ---------------------------------------------------------------- adb

def find_adb():
    # Not shutil.which: on Windows it can pick an adb lying in the current folder. Skipping
    # relative and empty PATH entries avoids the same problem everywhere.
    name = "adb.exe" if WINDOWS else "adb"
    for folder in [*ADB_DIRS, str(TOOLS / "platform-tools")]:
        path = os.path.join(folder, name)
        if os.path.isabs(folder) and os.path.isfile(path) and os.access(path, os.X_OK):
            return path
    return None


def ssl_context():
    if FROZEN:  # the build machine's certificate paths don't exist on the user's computer
        import certifi
        return ssl.create_default_context(cafile=certifi.where())
    return ssl.create_default_context()


def install_adb():
    """Download Google's platform-tools into TOOLS (no admin rights needed)."""
    system = {"Windows": "windows", "Darwin": "darwin", "Linux": "linux"}.get(platform.system())
    if not system or (system == "linux" and platform.machine() not in ("x86_64", "AMD64")):
        raise RuntimeError("Google has no ADB download for this computer. "
                           "Install 'adb' or 'android-tools' with your package manager.")
    TOOLS.mkdir(exist_ok=True)
    archive = TOOLS / "platform-tools.zip"
    url = f"https://dl.google.com/android/repository/platform-tools-latest-{system}.zip"
    try:
        with urllib.request.urlopen(url, timeout=60, context=ssl_context()) as src, \
                open(archive, "wb") as dst:
            shutil.copyfileobj(src, dst)
        with zipfile.ZipFile(archive) as z:
            z.extractall(TOOLS)
    except OSError as e:
        raise RuntimeError(f"Could not download ADB: {e}\n\nInstall it manually from {ADB_PAGE}")
    finally:
        archive.unlink(missing_ok=True)
    if not WINDOWS:
        (TOOLS / "platform-tools" / "adb").chmod(0o755)  # zipfile drops the executable bit


def run_adb(*args, serial=None, timeout=60):
    """Return (ok, combined output)."""
    adb = find_adb()
    if not adb:
        raise RuntimeError("ADB is not installed. Click Rescan to install it.")
    cmd = [adb, *(["-s", serial] if serial else []), *args]
    try:
        p = subprocess.run(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                           stderr=subprocess.STDOUT, timeout=timeout,
                           encoding="utf-8", errors="replace",
                           env=ADB_ENV, creationflags=subprocess.CREATE_NO_WINDOW if WINDOWS else 0)
    except subprocess.TimeoutExpired:
        return False, "the phone did not answer in time"
    return p.returncode == 0, p.stdout.strip()


def list_devices():
    """Return [(serial, state)]."""
    # Start the server without pipes: it would inherit them and block run_adb on Windows.
    subprocess.run([find_adb(), "start-server"], stdin=subprocess.DEVNULL,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=60,
                   env=ADB_ENV, creationflags=subprocess.CREATE_NO_WINDOW if WINDOWS else 0)
    ok, out = run_adb("devices")
    if not ok:
        raise RuntimeError(out)
    return [tuple(line.split("\t", 1)) for line in out.splitlines() if "\t" in line]


def list_packages(serial, *flags):
    ok, out = run_adb("shell", "pm", "list", "packages", *flags, "--user", "0", serial=serial)
    found = set(re.findall(r"^package:([\w.]+)\s*$", out, re.M))
    if not ok or (not found and "-u" not in flags):
        raise RuntimeError(f"Could not read the app list from the phone.\n\n{out}")
    return found


def scan(serial):
    def prop(name):
        return run_adb("shell", "getprop", name, serial=serial)[1]

    installed = list_packages(serial)
    battery = re.search(r"level: (\d+)", run_adb("shell", "dumpsys", "battery", serial=serial)[1])
    return {
        "installed": installed,
        "system": list_packages(serial, "-s"),
        "removed": list_packages(serial, "-u") - installed,
        "info": {
            "Manufacturer": prop("ro.product.manufacturer"),
            "Brand": prop("ro.product.brand"),
            "Model": prop("ro.product.model"),
            "Android version": prop("ro.build.version.release"),
            "SDK level": prop("ro.build.version.sdk"),
            "Security patch": prop("ro.build.version.security_patch"),
            "Build": prop("ro.build.fingerprint"),
            "Battery": battery[1] + "%" if battery else "unknown",
            "Serial": serial,
        },
    }


def change_package(serial, pkg, restore):
    """Remove or restore one package for user 0. Return (ok, message)."""
    if restore:
        _, out = run_adb("shell", "pm", "install-existing", "--user", "0", pkg, serial=serial)
        return "installed for user" in out, out
    _, out = run_adb("shell", "pm", "uninstall", "--user", "0", pkg, serial=serial)
    return "Success" in out or "not installed for" in out, out


# ---------------------------------------------------------------- window

class App:
    def __init__(self, root, profiles, brands):
        self.root, self.profiles, self.brands = root, profiles, brands
        self.names = {pkg: name for apps in profiles.values() for pkg, name in apps.items()}
        self.phone = None       # result of scan()
        self.serial = None
        self.checked = set()
        self.busy = False
        self.events = queue.Queue()  # callables from the worker thread, run on the Tk thread

        root.title(f"Android System App Remover v{load_version()}")
        root.geometry("860x620")
        root.minsize(680, 420)
        if root.tk.call("tk", "windowingsystem") == "x11":
            ttk.Style().theme_use("clam")

        self.device = tk.StringVar()
        self.profile = tk.StringVar(value="generic")
        self.search = tk.StringVar()
        self.mode = tk.StringVar(value="remove")
        self.status = tk.StringVar()
        self.count = tk.StringVar()
        self.controls = []  # (widget, state when idle)

        def bar():
            frame = ttk.Frame(root, padding=(12, 6))
            frame.pack(fill="x")
            return frame

        def add(widget, side="left", idle="normal"):
            widget.pack(side=side, padx=(0, 8))
            self.controls.append((widget, idle))
            return widget

        top = bar()
        self.title = ttk.Label(top, text="No phone connected", font=("TkDefaultFont", 13, "bold"))
        self.title.pack(side="left")
        add(ttk.Button(top, text="USB help", command=lambda: messagebox.showinfo(
            "Turn on USB debugging", USB_HELP)), "right")
        add(ttk.Button(top, text="Wi-Fi…", command=self.wifi_dialog), "right")
        add(ttk.Button(top, text="Rescan", command=self.rescan), "right")

        row = bar()
        ttk.Label(row, text="Phone").pack(side="left", padx=(0, 4))
        self.device_box = add(ttk.Combobox(row, textvariable=self.device, width=20), idle="readonly")
        self.device_box.bind("<<ComboboxSelected>>", lambda _: self.rescan())
        ttk.Label(row, text="Brand").pack(side="left", padx=(0, 4))
        box = add(ttk.Combobox(row, textvariable=self.profile, values=sorted(profiles), width=11),
                  idle="readonly")
        box.bind("<<ComboboxSelected>>", lambda _: self.reset_list())
        ttk.Label(row, text="Search all apps").pack(side="left", padx=(0, 4))
        entry = add(ttk.Entry(row, textvariable=self.search))
        entry.pack(fill="x", expand=True)
        self.search.trace_add("write", lambda *_: self.refresh())

        row = bar()
        for text, value in (("Remove apps", "remove"), ("Restore removed apps", "restore")):
            add(ttk.Radiobutton(row, text=text, value=value, variable=self.mode,
                                command=self.reset_list))
        add(ttk.Button(row, text="Device info", command=self.show_info), "right")

        # Packed before the table so a small window shrinks the table, not the buttons.
        ttk.Label(root, textvariable=self.status, padding=(12, 0, 12, 10)).pack(
            side="bottom", fill="x")
        self.progress = ttk.Progressbar(root)
        self.progress.pack(side="bottom", fill="x", padx=12, pady=6)
        row = ttk.Frame(root, padding=(12, 6))
        row.pack(side="bottom", fill="x")
        add(ttk.Button(row, text="Select all shown", command=self.check_all))
        add(ttk.Button(row, text="Clear", command=self.reset_list))
        self.action = add(ttk.Button(row, command=self.apply), "right")
        ttk.Label(row, textvariable=self.count).pack(side="right", padx=12)

        frame = ttk.Frame(root, padding=(12, 0))
        frame.pack(fill="both", expand=True)
        self.table = ttk.Treeview(frame, columns=("name", "package", "kind"), show="headings",
                                  selectmode="browse")
        for col, text, width in (("name", "App", 330), ("package", "Package", 330),
                                 ("kind", "Type", 110)):
            self.table.heading(col, text=text, anchor="w")
            self.table.column(col, width=width, stretch=col != "kind")
        scroll = ttk.Scrollbar(frame, command=self.table.yview)
        self.table.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.table.pack(fill="both", expand=True)
        self.table.bind("<ButtonRelease-1>", lambda e: self.toggle(self.table.identify_row(e.y)))
        self.table.bind("<space>", lambda _: self.toggle(self.table.focus()))

        self.refresh()
        self.poll()
        root.after(100, self.rescan)

    # ---- background work

    def poll(self):
        while True:
            try:
                event = self.events.get_nowait()
            except queue.Empty:
                break
            event()
        self.root.after(50, self.poll)

    def start(self, message, work, done):
        """Run work() on a thread, then done(result) on the Tk thread."""
        if self.busy:
            return
        self.set_busy(True)
        self.status.set(message)

        def finish(callback, value):
            self.set_busy(False)
            self.status.set("")
            callback(value)

        def run():
            try:
                callback, value = done, work()
            except Exception as e:  # shown to the user; a silent thread death would freeze the UI
                callback, value = self.fail, str(e) or repr(e)
            self.events.put(lambda: finish(callback, value))

        threading.Thread(target=run, daemon=True).start()

    def set_busy(self, busy):
        self.busy = busy
        for widget, idle in self.controls:
            widget.configure(state="disabled" if busy else idle)
        if not busy:
            self.refresh()

    def fail(self, message):
        self.status.set("Something went wrong. Click Rescan to try again.")
        messagebox.showerror("Error", message)

    # ---- phone

    def rescan(self, note=""):
        if not find_adb():
            self.start("Getting ADB (Google's phone connection tool)…", install_adb,
                       lambda _: self.rescan())
            return
        wanted = self.device.get()

        def work():
            devices = list_devices()
            ready = [s for s, state in devices if state == "device"]
            serial = wanted if wanted in ready else (ready[0] if ready else None)
            return devices, ready, serial, scan(serial) if serial else None

        self.phone = None  # never act on a stale list if the scan fails
        self.checked.clear()
        self.title.configure(text="No phone connected")
        self.start("Looking for your phone…", work, lambda result: self.scanned(result, note))

    def scanned(self, result, note):
        devices, ready, serial, phone = result
        same_phone = serial == self.serial
        self.device_box.configure(values=ready)
        self.device.set(serial or "")
        self.phone, self.serial = phone, serial
        if phone:
            info = phone["info"]
            self.title.configure(text=f"{info['Brand']} {info['Model']} · Android "
                                      f"{info['Android version']} · {info['Battery']}")
            if not same_phone:  # keep a manually chosen brand when rescanning the same phone
                self.profile.set(detect_profile(f"{info['Brand']} {info['Manufacturer']}",
                                                self.brands))
            self.status.set(note or "Ready. Tick the apps you want to remove.")
        elif any(state == "unauthorized" for _, state in devices):
            self.status.set("Unlock the phone and tap Allow on the USB debugging popup, "
                            "then click Rescan.")
        elif devices:
            self.status.set(f"The phone is {devices[0][1]}. Reconnect it, then click Rescan.")
        else:
            self.status.set("No phone found. Connect it with USB debugging on, then click Rescan.")
        self.refresh()

    def wifi_dialog(self):
        win = tk.Toplevel(self.root, padx=16, pady=12)
        win.title("Connect over Wi-Fi")
        win.transient(self.root)
        win.wait_visibility()  # X11 refuses a grab on a window that is not mapped yet
        win.grab_set()
        ttk.Label(win, justify="left", text=(
            "On the phone, open Developer options > Wireless debugging.\n"
            "First time: tap 'Pair device with pairing code' and fill in both pairing boxes.\n"
            "The connection address is the one on the main Wireless debugging screen."
        )).grid(columnspan=2, pady=(0, 10))
        fields = []
        for i, text in enumerate(("Pairing address (IP:port)", "Pairing code",
                                  "Connection address (IP:port)"), 1):
            ttk.Label(win, text=text).grid(row=i, column=0, sticky="w", pady=3)
            fields.append(ttk.Entry(win, width=28))
            fields[-1].grid(row=i, column=1, sticky="ew", pady=3)

        def connect():
            pair, code, address = (f.get().strip() for f in fields)
            if not address or bool(pair) != bool(code):
                messagebox.showwarning("Missing details", "Enter the connection address. To pair, "
                                       "enter both the pairing address and code.", parent=win)
                return
            win.destroy()

            def work():
                # adb can exit 0 on failure here, so check the text.
                if pair:
                    out = run_adb("pair", pair, code)[1]
                    if "Successfully paired" not in out:
                        raise RuntimeError(f"Pairing failed.\n\n{out}")
                out = run_adb("connect", address)[1]
                if "connected to" not in out:
                    raise RuntimeError(f"Could not connect.\n\n{out}")

            def connected(_):
                self.device.set(address)
                self.rescan()

            self.start("Connecting…", work, connected)

        ttk.Button(win, text="Connect", command=connect).grid(row=4, column=1, sticky="e", pady=8)
        win.bind("<Return>", lambda _: connect())
        win.bind("<Escape>", lambda _: win.destroy())
        fields[0].focus()

    def show_info(self):
        if not self.phone:
            messagebox.showinfo("Device info", "Connect a phone first.")
            return
        apps = self.profiles[self.profile.get()]
        lines = [f"{k}: {v}" for k, v in self.phone["info"].items()]
        lines.append(f"\nListed bloatware on this phone: "
                     f"{len(self.phone['installed'] & set(apps))} of {len(apps)}")
        messagebox.showinfo("Device info", "\n".join(lines))

    # ---- table

    def shown(self):
        """Packages to list. Ticked ones always stay visible, whatever the search says."""
        if not self.phone:
            return []
        query = self.search.get().strip().lower()
        if self.mode.get() == "restore":
            pool = self.phone["removed"]
        elif query:
            pool = {p for p in self.phone["installed"] if not PROTECTED.fullmatch(p)}
        else:
            pool = self.phone["installed"] & set(self.profiles[self.profile.get()])
        pool = {p for p in pool if query in f"{p} {self.names.get(p, '')}".lower()}
        return sorted(pool | self.checked, key=lambda p: self.names.get(p, p).lower())

    def refresh(self):
        rows = self.shown()
        self.table.delete(*self.table.get_children())
        for pkg in rows:
            system = self.mode.get() == "restore" or pkg in self.phone["system"]
            self.table.insert("", "end", iid=pkg, values=(
                self.label(pkg), pkg, "System" if system else "User-installed"))
        self.update_count()

    def label(self, pkg):
        return f"{'☑' if pkg in self.checked else '☐'}  {self.names.get(pkg, pkg)}"

    def update_count(self):
        self.count.set(f"{len(self.checked)} selected")
        restore = self.mode.get() == "restore"
        self.action.configure(text="Restore selected" if restore else "Remove selected",
                              state="normal" if self.checked and not self.busy else "disabled")

    def toggle(self, pkg):
        if pkg and not self.busy:
            self.checked ^= {pkg}
            self.table.set(pkg, "name", self.label(pkg))
            self.update_count()

    def check_all(self):
        self.checked.update(self.shown())
        self.refresh()

    def reset_list(self):
        self.checked.clear()
        self.refresh()

    # ---- remove / restore

    def confirm_text(self, pkgs):
        names = [self.names.get(p, p) for p in pkgs]
        text = "\n".join(f"• {n}" for n in names[:15])
        if len(names) > 15:
            text += f"\n…and {len(names) - 15} more"
        text += "\n\nTheir data on the phone is deleted. System apps can be restored later."
        user = [p for p in pkgs if p not in self.phone["system"]]
        if user:
            text += (f"\n\n{len(user)} user-installed app(s) can NOT be restored here; you would "
                     "have to install them again.")
        unlisted = [p for p in pkgs if p in self.phone["system"] and p not in self.names]
        if unlisted:
            text += (f"\n\nWARNING: {len(unlisted)} system app(s) are not on the known bloatware "
                     "list. Removing the wrong one can stop the phone from working.")
        return text

    def apply(self):
        restore = self.mode.get() == "restore"
        pkgs, serial = sorted(self.checked), self.serial
        if not pkgs or not self.phone:
            return
        if not restore and not messagebox.askyesno(
                f"Remove {len(pkgs)} app(s)?", self.confirm_text(pkgs), icon="warning",
                default="no"):
            return
        verb = "Restoring" if restore else "Removing"
        self.progress.configure(maximum=len(pkgs), value=0)

        def step(i, pkg):
            self.progress.configure(value=i)
            self.status.set(f"{verb} {i + 1} of {len(pkgs)}: {self.names.get(pkg, pkg)}")

        def work():
            failed = []
            for i, pkg in enumerate(pkgs):
                self.events.put(lambda i=i, pkg=pkg: step(i, pkg))
                ok, out = change_package(serial, pkg, restore)
                if not ok:
                    failed.append(f"{self.names.get(pkg, pkg)}: {out[:200]}")
            return failed

        def done(failed):
            self.progress.configure(value=0)
            note = f"{'Restored' if restore else 'Removed'} {len(pkgs) - len(failed)} of {len(pkgs)}."
            if failed:
                more = f"\n\n…and {len(failed) - 8} more" if len(failed) > 8 else ""
                messagebox.showwarning(f"{len(failed)} failed", "\n\n".join(failed[:8]) + more)
            self.rescan(note)

        self.start(f"{verb}…", work, done)


def main():
    if tk is None:
        sys.exit("The window needs Tk for Python. Install it with one of:\n"
                 "  Debian/Ubuntu: sudo apt install python3-tk\n"
                 "  Fedora:        sudo dnf install python3-tkinter\n"
                 "  Arch:          sudo pacman -S tk\n"
                 "  macOS:         brew install python-tk\n"
                 "Or use the terminal version: ./remover.sh")
    root = tk.Tk()
    try:
        profiles, brands = load_catalog()
    except (OSError, ValueError, IndexError) as e:
        root.withdraw()
        messagebox.showerror("App list missing",
                             f"Keep remover.sh in the same folder as this file.\n\n{e}")
        sys.exit(1)
    App(root, profiles, brands)
    if "--self-test" in sys.argv:  # used by the build to prove the packaged app starts
        root.update_idletasks()
        ssl_context()
        return
    root.mainloop()


if __name__ == "__main__":
    main()
