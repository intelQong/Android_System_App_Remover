<div align="center">

# Android System App Remover

**Remove preinstalled apps, ads and trackers from your Android phone. No root needed.**

[![Latest release](https://img.shields.io/github/v/release/intelQong/Android_System_App_Remover?label=release)](https://github.com/intelQong/Android_System_App_Remover/releases/latest)
[![Build](https://github.com/intelQong/Android_System_App_Remover/actions/workflows/build.yml/badge.svg?branch=main)](https://github.com/intelQong/Android_System_App_Remover/actions/workflows/build.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE_alt)
![Platforms](https://img.shields.io/badge/platform-Windows%20%7C%20macOS%20%7C%20Linux-lightgrey.svg)

<img src="docs/screenshot.png" alt="The app window listing removable apps on a connected Samsung phone, with three selected" width="760">

</div>

## Quick start

1. Turn on **USB debugging** on your phone ([steps for each brand](edo.md)) and connect it to your computer.
2. Run the command for your computer. It fetches everything it needs and opens the app.

   **Windows** (PowerShell)
   ```powershell
   irm https://raw.githubusercontent.com/intelQong/Android_System_App_Remover/main/remover.bat -OutFile $env:TEMP\remover.bat; & $env:TEMP\remover.bat
   ```

   **macOS and Linux**
   ```bash
   curl -fsSL https://raw.githubusercontent.com/intelQong/Android_System_App_Remover/main/remover.sh | bash
   ```

3. Tap **Allow** on the phone when it asks about USB debugging, then click **Rescan**.
4. Tick the apps you don't want and click **Remove selected**.

On Linux ARM computers, install `adb` with your package manager first; Google has no download for them.

## Features

- **Detects your phone** and loads the list of known bloatware for its brand.
- **Shows readable names**, such as "Xiaomi Analytics & Telemetry" instead of `com.miui.analytics`.
- **You choose what goes.** The window lists only apps that are on the phone, and nothing is selected for you.
- **Searches every installed app**, not just the known bloatware.
- **Restores removed system apps** from the same window.
- **Connects by USB or Wi-Fi** (Wi-Fi pairing needs Android 11 or newer).
- **Sets up ADB for you** if it isn't installed.
- **Works in a terminal too**, for servers, SSH or personal preference.

## Download

Prefer a normal download? Get the file for your computer from the [latest release](https://github.com/intelQong/Android_System_App_Remover/releases/latest).

| Computer | File | How to open it |
|---|---|---|
| Windows 10/11 | `AndroidAppRemover-Windows.exe` | Double-click. If SmartScreen appears: **More info → Run anyway**. |
| Mac (M1 or newer) | `AndroidAppRemover-macOS-AppleSilicon.zip` | Unzip and open. If macOS blocks it: **System Settings → Privacy & Security → Open Anyway**. |
| Mac (Intel) | `AndroidAppRemover-macOS-Intel.zip` | Same as above. |
| Linux (most PCs) | `AndroidAppRemover-Linux-x86_64.tar.gz` | Extract, then run `./AndroidAppRemover`. |
| Linux (ARM) | `AndroidAppRemover-Linux-arm64.tar.gz` | Same as above. |

Windows and macOS show those warnings because the apps aren't signed with a paid developer certificate. The apps are built from this repository by [GitHub Actions](.github/workflows/build.yml).

## Is it safe?

The tool runs Android's own command, `pm uninstall --user 0`. It removes an app for the phone's main user and leaves the original copy on the system partition, which is why system apps can be restored without a factory reset.

Before you remove anything, know that:

- **App data is deleted.** Restoring an app brings it back empty, so back up notes, recordings and similar first.
- **Apps you installed yourself can't be restored here.** Reinstall them from your app store.
- **The wrong system app can cause problems**, or even stop the phone from starting. The window hides the most critical apps and warns about system apps that aren't on the known list. If you don't recognize one, leave it alone.
- **Some listed apps are useful to some people**, such as Google Photos, wallets, or the phone maker's calculator. Read the list before you confirm.

## Restore an app

In the window, choose **Restore removed apps**, tick what you want back, and click **Restore selected**.

You can also use ADB directly:

```bash
adb shell pm install-existing <package_name>
```

## Terminal version

Add `--cli` to use the text menu. It also starts by itself when no window can open, such as over SSH.

**Windows** (PowerShell)
```powershell
irm https://raw.githubusercontent.com/intelQong/Android_System_App_Remover/main/remover.bat -OutFile $env:TEMP\remover.bat; & $env:TEMP\remover.bat --cli
```

**macOS and Linux**
```bash
curl -fsSL https://raw.githubusercontent.com/intelQong/Android_System_App_Remover/main/remover.sh | bash -s -- --cli
```

The text menu needs Bash 4 or newer. macOS includes an older version, so run `brew install bash` there first.

## Supported phones

| Brand | Software |
|---|---|
| Xiaomi, Redmi, POCO | MIUI, HyperOS |
| Samsung | One UI |
| Google Pixel | Android |
| OnePlus | OxygenOS |
| Realme | Realme UI |
| Oppo | ColorOS |
| Vivo, iQOO | FuntouchOS, OriginOS |
| Huawei, Honor | EMUI, MagicOS |
| Tecno, Infinix, Itel | HiOS, XOS |
| Motorola | My UX |

The lists are aimed at Android 11 to 15. On other brands, the tool offers a general list of common preinstalled apps, and search works on any phone.

## Troubleshooting

| Problem | Try this |
|---|---|
| No phone found | Use a data cable, set the USB mode to **File transfer**, and check that USB debugging is on. |
| Phone isn't authorized | Unlock the phone, tap **Allow** on the popup, then click **Rescan**. |
| Removal fails on Xiaomi, Redmi or POCO | Also turn on **USB debugging (Security settings)** in Developer options. |
| An app came back | System updates can reinstall apps. Remove it again. |

Still stuck? See the [USB and wireless debugging guide](edo.md).

## Run from source

```bash
git clone https://github.com/intelQong/Android_System_App_Remover.git
cd Android_System_App_Remover
python3 remover_gui.py      # Windows: py remover_gui.py
```

This needs Python 3.8 or newer with Tk:

- **Windows:** included with Python from [python.org](https://www.python.org/downloads/)
- **macOS:** `brew install python-tk`
- **Debian, Ubuntu:** `sudo apt install python3-tk`
- **Fedora:** `sudo dnf install python3-tkinter`
- **Arch:** `sudo pacman -S tk`

Run the tests with `python3 test_remover_gui.py`; they need neither a phone nor Tk.

The app lists live in `remover.sh`, and the window reads them from there. `remover.bat` has its own copy, so update both when you add an app.

## Credits

- Maintained by [Mahmudul Hoque Khan](https://x.com/intelQong)
- Original concept by [Reajul Hasan Raju](https://twitter.com/rhraju03)

Released under the [MIT License](LICENSE_alt).
