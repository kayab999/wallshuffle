# WallShuffle

A simple yet powerful wallpaper changer for Linux desktops, built with Python and GTK.

WallShuffle allows you to automatically change your desktop wallpaper at a defined interval, using images from a local folder or from the vast collection on Unsplash.

## ⚠️ Important: AppImage Requirements (Ubuntu/Debian)

On some modern distributions (Ubuntu 22.04+, Debian 12+), AppImages require **`libfuse2`** to run.
If the application does not start when you double-click the AppImage, please install this library:

```bash
sudo apt update && sudo apt install libfuse2
```

Alternatively, you can install WallShuffle in development mode (which avoids the AppImage wrapper issue):
```bash
pip install -e . --user
```

**Recommended:** Use the provided `./scripts/install.sh` script, which handles checking for this requirement.

## Features

- **Multiple Sources:** Use images from a local folder or fetch them from Unsplash using keywords.
- **Custom Intervals:** Set wallpapers to change automatically at any minute-based interval.
- **Display Ordering:** Choose between random or sequential (alphabetical) wallpaper display.
- **Image Effects:** Apply simple effects like Grayscale, Blur, or Sepia to your wallpapers.
- **Multi-Monitor Support:** Includes basic support for spanning a single image across multiple monitors.
- **Theming:** Customize the application's appearance with built-in themes (e.g., Ubuntu).
- **Manual Control:** A "Next Wallpaper" button allows you to change the wallpaper on demand.
- **Persistent Configuration:** Saves your settings between sessions.
- **Single Instance:** Ensures only one instance of the application runs at a time.

## Installation

### Method 1: AppImage (Recommended)
The **AppImage** is a single executable file that runs on most Linux distributions.

1.  **Download** the latest `WallShuffle-x86_64.AppImage` from the [Releases page](https://github.com/kayab999/wallshuffle/releases).
2.  **Make it executable:**
    ```bash
    chmod +x WallShuffle-x86_64.AppImage
    ```
3.  **Run it:** Double-click the file or run `./WallShuffle-x86_64.AppImage`.

*Note for Ubuntu 22.04+ users:* If the AppImage does not start, install `libfuse2`:
```bash
sudo apt update && sudo apt install libfuse2
```

### Method 2: Debian Package (.deb)
For Debian, Ubuntu, Linux Mint, and derivatives:

1.  **Download** the `wallshuffle_1.0.4_all.deb` file.
2.  **Install** via terminal:
    ```bash
    sudo apt install ./wallshuffle_1.0.4_all.deb
    ```
    (Using `apt` instead of `dpkg` automatically handles dependencies like `python3-gi`).

### Method 3: From Source (Developers)
```bash
git clone https://github.com/kayab999/wallshuffle.git
cd wallshuffle
make setup
```

## Usage

**Launch:**
- If installed via AppImage: Double-click the file.
- If installed via `.deb` or source: Search for **WallShuffle** in your application menu.

---

## Troubleshooting

- **Tray Icon Not Showing:** The application uses `AppIndicator3` (or `AyatanaAppIndicator3`) for the tray icon. If the icon is missing, ensure you have the required system libraries installed:
  - **Ubuntu/Debian:** `sudo apt install gir1.2-ayatanaappindicator3-0.1` or `gir1.2-appindicator3-0.1`
  - **Fedora:** `sudo dnf install libappindicator-gtk3`
  - **Arch:** `sudo pacman -S libappindicator-gtk3`
- **Wayland Compatibility:** If you are running a Wayland session (common in Ubuntu 22.04+), WallShuffle prefers the **X11 backend (via XWayland)** for stability and automatically falls back to native Wayland if XWayland is unavailable.
  - To force native Wayland, set: `WALLSHUFFLE_FORCE_WAYLAND=1`.
- **Systemd Dependency:** Wallshuffle uses `systemd` timers for scheduling. This will not work on non-systemd distros (e.g., Devuan, Artix).
- **App Won't Open From Dock/Menu:** After updating to v1.0.3, unpin the old icon and re-pin the running app once (the application identity changed to `io.github.kayab999.WallShuffle`). A second click never opens a duplicate window — it wakes the existing one via single-instance. If nothing appears, check `~/.config/wallshuffle/logs/wallshuffle.log` for `CRITICAL` lines.
- **libfuse2:** AppImages require `libfuse2`. If the app won't start, run: `sudo apt install libfuse2`.

## Configuration Options

When you launch the application, you will be presented with the following options:

- **Source:** Choose between "Local Folder", "Unsplash", or "URL / Hyperlink".
- **Local Folder:** If you choose this source, click "Browse..." to select the folder containing your images.
- **Unsplash Keywords:** If you choose Unsplash, enter some keywords (e.g., "nature, landscapes") to guide the image selection.
- **Display Mode:** Control how the image is displayed (e.g., Zoom, Scaled, Centered).
- **Change Interval:** Minutes between automatic wallpaper changes. **Set to 0 to disable** automatic rotation.
- **Also on login:** When automation is enabled (interval > 0), also trigger a change shortly after login (systemd `OnBootSec`).
- **Random Order:** Toggle whether to display wallpapers in a random or sequential order.
- **Image Effect:** Apply an optional visual effect to the wallpapers.
- **Multi-Monitor Mode:** Choose how the wallpaper should be handled on multi-monitor setups.

Click **Save** to apply your settings. If a tray icon is available, the window may hide and WallShuffle keeps running in the background. Without a tray, closing or Escape quits the app.

**Scheduling:** Prefer **systemd --user** timers. On systems without systemd, Save installs a user **crontab** entry tagged `WALLSHUFFLE_TIMER` (interval mapped to valid cron syntax).

## 🚀 Recent Releases

See [CHANGELOG.md](CHANGELOG.md) for full details — current release is **v1.0.3** (dock-launch fix). Earlier hardening highlights:

The following critical features and deep security/stability fixes define the hardening iterations of WallShuffle:

- **Bulletproof Concurrency:** Implemented non-blocking `fcntl.flock` with timeouts to strictly serialize `change_wallpaper` requests. The system gracefully handles simultaneous calls from systemd timers and user GUI interactions without thread exhaustion or race conditions.
- **Atomic IPC Security:** Implemented `FrameLengthSocket` protocol for all Unix socket communications, guaranteeing atomic message reception and eliminating vulnerabilities to 'Partial IPC Reads'.
- **Resilient Exception Handling:** Exception handling was refactored toward specific handlers with logging to reduce silent failures and improve observability.
- **Smart LRU Cache Management:** Added an intelligent caching policy for online sources (default 500MB limit). It proactively purges the oldest images using a Least Recently Used (LRU) algorithm, keeping your disk space clean out-of-the-box.
- **Dynamic Systemd Integration:** Replaced static environment variable capture with dynamic specifiers (`%U`, `%t`) and live session imports. The background service now survives session changes and dbus restarts flawlessly.
- **Strict Security & Privacy (0o700):** Hardened directory creation permissions. All config, cache, and log folders are now created with `0o700` mode. Command injection risks via cron have been neutralized using `shlex.quote`.
- **Network Resilience:** Added a configurable Circuit Breaker for online sources (retries and timeouts) to prevent thread locking on unstable connections.
- **Clean Environment Separation:** Removed all hardcoded API keys. Users must supply their own Unsplash API Key via `config.ini`, ensuring a truly clean, sovereign installation.
- **Wayland Native Stability:** Fixed critical library collisions causing segmentation faults on Ubuntu 22.04+ by intelligently forcing the X11 backend (XWayland) when necessary.

## ⌨ Keyboard Shortcut

WallShuffle changes wallpaper on demand via a **one-shot CLI** (same entrypoint as the systemd timer). Bind a **single** system shortcut to:

```bash
wallshuffle --change
```

Prefer the installed wrapper on your PATH (typical after pip/editable install):

```bash
~/.local/bin/wallshuffle --change
```

Or the AppImage:

```bash
~/Applications/WallShuffle.AppImage --change
```

**Tips for reliability**

- Use **only one** custom shortcut per key chord (e.g. Super+W). Duplicate bindings race and look “intermittent”.
- Point the command at an executable that still exists (avoid old project paths like `…/wallshuffle.py` after refactors).
- Holding or double-tapping the shortcut repeats the command via GNOME key-repeat. The wrapper and `--change` gate debounce triggers to one change per 3 seconds, so repeats are safe.
- The desktop file also exposes a **Next Wallpaper** action (`wallshuffle --change`) you can pick when creating shortcuts on some desktops.
- Success/failure is logged under `~/.config/wallshuffle/logs/wallshuffle.log` (`CLI --change requested` / `CLI wallpaper change finished successfully`).

### GNOME
Settings → Keyboard → Custom Shortcuts → add command `wallshuffle --change` (or the full path above) → assign Super+W (or any free chord).

### KDE
System Settings → Shortcuts → Custom Shortcuts

### XFCE
Settings → Keyboard → Application Shortcuts

## Building from Source

Scripts live under `scripts/`. From the repo root:

```bash
make setup          # venv + editable install
make test           # pytest
make lint           # ruff + mypy
make build          # AppImage via scripts/build_appimage.sh
./scripts/install.sh   # install AppImage wrapper (after build)
./scripts/build_deb.sh # produce a .deb
./scripts/uninstall.sh # remove install; --purge drops config
```

If you prefer to build the AppImage yourself step by step:

1.  **Clone the repository:**
    ```bash
    git clone https://github.com/kayab999/wallshuffle.git
    cd wallshuffle
    ```
2.  **Set up the environment:**
    Ensure you have Python 3, a virtual environment, and `pip` installed.
    ```bash
    python3 -m venv venv
    source venv/bin/activate
    pip install -r requirements.txt
    pip install pyinstaller
    ```
3.  **Run the build script:**
    ```bash
    ./scripts/build_appimage.sh
    ```
    The final AppImage will be located in the project's root directory.

## 🛡️ Sovereignty & Limitations

- **Privacy First:** WallShuffle does not collect metrics, telemetry, or crash reports. It is 100% local-first.
- **Wayland Note:** On Wayland sessions, the app prefers the X11 backend (via XWayland) for GTK3 stability, with automatic fallback to native Wayland.
- **Dependencies:** If using the `.deb` package, ensure you have `gir1.2-gtk-3.0`, `python3-pil`, `python3-requests`, and `gir1.2-appindicator3-0.1` (or `gir1.2-ayatanaappindicator3-0.1`) installed (`apt` handles these automatically).

## ☕ Support Development

- **Buy Me A Coffee:** [https://buymeacoffee.com/kayabsoftware](https://buymeacoffee.com/kayabsoftware)

## Uninstall

To completely remove Wallshuffle from your system, use the provided uninstall script:

```bash
./scripts/uninstall.sh
```

This script will safely remove the AppImage, wrapper, desktop entries, icons, and disable any active systemd timers.

Options:
- `./scripts/uninstall.sh --purge`: Also removes configuration files and logs.
- `./scripts/uninstall.sh --help`: Show usage information.

## License

This project is licensed under the MIT License - see the LICENSE file for details.
