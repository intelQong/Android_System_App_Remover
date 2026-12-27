"""Run: python3 test_remover_gui.py  (no phone or Tk needed)"""
import remover_gui as g

profiles, brands = g.load_catalog()
assert len(profiles) == 11, sorted(profiles)
assert profiles["samsung"]["com.samsung.android.bixby.agent"] == "Bixby Voice Assistant"
assert all("com.facebook.katana" in apps for apps in profiles.values())
assert "com.miui.analytics" not in profiles["generic"]
assert len({p for apps in profiles.values() for p in apps}) == len(
    set(g.re.findall(r'add_pkg "([\w.]+)"', (g.HERE / "remover.sh").read_text(encoding="utf-8"))))

assert f'set "VERSION={g.load_version()}"' in (g.HERE / "remover.bat").read_text(encoding="utf-8")

for brand, want in {"Redmi Xiaomi": "xiaomi", "google Google": "google", "HONOR HONOR": "huawei",
                    "Infinix INFINIX": "transsion", "Nokia HMD": "generic"}.items():
    assert g.detect_profile(brand, brands) == want, brand

for pkg in ("android", "com.android.systemui", "com.android.providers.telephony"):
    assert g.PROTECTED.fullmatch(pkg), pkg
assert not g.PROTECTED.fullmatch("com.android.chrome")

for restore, out, want in (
        (False, "Success", True),
        (False, "Failure [not installed for 0]", True),
        (False, "Failure [DELETE_FAILED_INTERNAL_ERROR]", False),
        (True, "Package a.b installed for user: 0", True),
        (True, "NameNotFoundException: Package a.b doesn't exist", False)):
    g.run_adb = lambda *a, out=out, **k: (True, out)
    assert g.change_package("serial", "a.b", restore)[0] is want, out

g.run_adb = lambda *a, **k: (False, "error: device offline")
try:
    g.list_packages("serial")
except RuntimeError:
    pass
else:
    raise AssertionError("a failed scan must not look like an empty phone")

# adb must never be picked up from the current folder
import os, tempfile
with tempfile.TemporaryDirectory() as tmp:
    adb = os.path.join(os.path.realpath(tmp), "adb.exe" if g.WINDOWS else "adb")
    open(adb, "w").close()
    os.chmod(adb, 0o755)
    start = os.getcwd()
    os.chdir(tmp)
    g.TOOLS = g.Path(tmp, "none")
    g.ADB_DIRS = ["", "."]
    assert g.find_adb() is None
    g.ADB_DIRS = ["", os.path.dirname(adb)]
    assert g.find_adb() == adb
    os.chdir(start)
print("ok")
