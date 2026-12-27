Remove preinstalled apps, ads and trackers from your Android phone. No root needed, and removed system apps can be restored.

## Quickest way: one command

It opens the app window and fetches everything it needs.

**Linux and macOS**
```bash
curl -fsSL https://raw.githubusercontent.com/intelQong/Android_System_App_Remover/main/remover.sh | bash
```
**Windows (PowerShell)**
```powershell
irm https://raw.githubusercontent.com/intelQong/Android_System_App_Remover/main/remover.bat -OutFile $env:TEMP\remover.bat; & $env:TEMP\remover.bat
```

## Or download the app

| Computer | File | How to open it |
|---|---|---|
| Windows 10/11 | `AndroidAppRemover-Windows.exe` | Double-click. If SmartScreen appears: **More info → Run anyway**. |
| Mac (M1 or newer) | `AndroidAppRemover-macOS-AppleSilicon.zip` | Unzip and open. If macOS blocks it: **System Settings → Privacy & Security → Open Anyway**. |
| Mac (Intel) | `AndroidAppRemover-macOS-Intel.zip` | Same as above. |
| Linux (most PCs) | `AndroidAppRemover-Linux-x86_64.tar.gz` | Extract, then run `./AndroidAppRemover`. |
| Linux (ARM) | `AndroidAppRemover-Linux-arm64.tar.gz` | Same as above. Install `adb` with your package manager first. |

Windows and macOS show those warnings because the apps aren't signed with a paid developer certificate.

**Before you start:** turn on USB debugging on the phone ([steps for each brand](https://github.com/intelQong/Android_System_App_Remover/blob/main/edo.md)). Removing an app also deletes its data, and apps you installed yourself can't be restored by this tool.
