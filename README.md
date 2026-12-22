<p align="center">
  <img src="docs/img/mark.png" alt="" width="200">
</p>

# Plasma OLED Care

Burn-in protection for OLED displays on KDE Plasma 6 (Wayland). It dims and nudges the parts of the desktop that never change, and dims further when nobody is using the computer.

Burn-in cannot be repaired by software. It can only be delayed, in three ways, and that is all this program does:

1. **Emit less light** where the picture is static: the taskbar and the other panels.
2. **Spread the wear** by moving the edges of static content a few pixels.
3. **Dim or turn off sooner** when nobody is looking.

It works with any brand of display and any GPU. It needs no root, uses no network and collects nothing.

<p align="center">
  <img src="docs/img/kcm-ryoku.png" alt="The settings window with the Ryoku Neon color scheme" width="46%">
  <img src="docs/img/kcm-breeze-dark.png" alt="The same settings window with Breeze Dark" width="46%">
</p>

The settings follow your color scheme. Left: [Ryoku Neon](https://github.com/eduardojvieira/plasma-ryoku-neon-theme). Right: Breeze Dark.

Project page: <https://eduardojvieira.github.io/plasma-oled-care/>

## Status

**Pre-release, version 0.9.** The features below are complete and covered by 56 automated tests, most of them in a nested KWin, without touching the real session. What is missing is everything that needs other machines:

| Done | Not yet |
|------|---------|
| Dimming, shifting, idle guard, pause | Tested on one laptop only. External OLED monitors and other GPUs are untested |
| Settings module, tray applet, command line | Direct scanout in a real full-screen game is not verified yet |
| Settings review with undoable fixes | Detection of static regions inside windows (planned) |
| Keyboard and screen reader use, English and Spanish | |
| Packages for Arch Linux, Fedora and Kubuntu | Nobody has installed a package on a real machine yet, only in the containers of the CI |

If you have an OLED display and Plasma 6, the most useful thing you can do is [try it and report](#help-wanted).

## What it does

| Feature | What happens | Default |
|---------|--------------|---------|
| Dim the taskbar and panels | They are shown at reduced brightness, and at full brightness while the pointer is over them | 60 % |
| Move them | They shift by whole device pixels, so text stays sharp at any scale | Up to 4 px every 3 min |
| Dim windows not in use | Windows without focus are dimmed | Off |
| Idle guard | After a while without keyboard or mouse, panels are dimmed further. The whole screen too, unless an application is keeping it on, as a video player does | After 5 min: panels 20 %, screen 70 % |
| Full screen | Protection steps aside on a display that shows a full-screen window | On |
| Settings review | Checks when the screen turns off, whether panels hide, the color scheme, the average brightness and how long the display has gone without a rest | Changes nothing until you press a button, and every change can be undone |
| Pause | 15 minutes, 1 hour or until resumed, for example to edit photos | From the tray, the settings, a shortcut or the command line |

Only OLED displays are touched. They are recognized from their EDID and from a list of panel models in [`data/panels.json`](data/panels.json). When the answer is a guess, a notification asks you once, and you can correct it in the settings.

What it does not do: it cannot start the compensation cycle of a display's firmware, and it sends no vendor commands to the hardware. It only changes what Plasma draws.

<p align="center">
  <img src="docs/img/audit-breeze-dark.png" alt="The settings review, with one proposed change, one applied change that can be undone, and two pieces of advice" width="70%">
</p>

### A theme for OLED

A black pixel on an OLED display is switched off, so a color scheme with pure black backgrounds leaves most of the screen unlit. The recommended one is [Ryoku Neon](https://github.com/eduardojvieira/plasma-ryoku-neon-theme), the theme in the first screenshot: a color scheme, a window decoration, a Konsole color scheme and a wallpaper for Plasma 6.

<p align="center">
  <a href="https://github.com/eduardojvieira/plasma-ryoku-neon-theme"><img src="https://raw.githubusercontent.com/eduardojvieira/plasma-ryoku-neon-theme/main/screenshots/windows.png" alt="A Plasma desktop with Ryoku Neon: the file manager, System Settings and a terminal in black windows with pink and cyan accents" width="80%"></a>
</p>

The settings review proposes a dark color scheme when yours is light, from those that are installed. It does not install one.

## Install

Requirements: KDE Plasma 6 on Wayland with graphics acceleration, and a systemd user session. It is developed on Plasma 6.8. X11 is not supported.

### From a package

The [latest release](https://github.com/eduardojvieira/plasma-oled-care/releases/latest) has one package for each of these distributions. Download yours and install it:

| Distribution | Command |
|--------------|---------|
| Arch Linux | `sudo pacman -U plasma-oled-care-*.pkg.tar.zst` |
| Fedora | `sudo dnf install ./plasma-oled-care-*.rpm` |
| Kubuntu 26.04 | `sudo apt install ./plasma-oled-care_*.deb` |

The CI builds each package in a container of its distribution and installs it in a new one, without Plasma and without the build tools. There it checks that the libraries, the programs and the QML modules it needs came with it, removes it, and fails if any of its files is left. That does not prove that it works: a container has no Plasma session, and nobody has installed a package on a real machine yet. Kubuntu 26.04 has Plasma 6.6, older than the 6.8 that OLED Care is developed on.

Then start it, as your own user:

```bash
systemctl --user enable --now oledcared
```

Open **OLED Care** from the application launcher or from System Settings. If it says that the desktop effect is turned off, press **Turn On**.

To remove it, stop the service first, which returns the screen to normal, and then remove the package `plasma-oled-care` with your package manager. On Kubuntu, use `sudo apt purge plasma-oled-care`: that is the removal the CI checks.

```bash
systemctl --user disable --now oledcared
```

### From source

Build dependencies: a C++23 compiler, CMake 3.25, Ninja, extra-cmake-modules, Qt 6.8 (Core, DBus, Gui, Quick), KDE Frameworks 6 (Config, CoreAddons, GlobalAccel, I18n, KCMUtils, Notifications), Wayland, wayland-protocols 1.43, plasma-wayland-protocols and libdrm.

Into your home directory, without root:

```bash
cmake -B build -G Ninja -DCMAKE_BUILD_TYPE=Release -DCMAKE_INSTALL_PREFIX="$HOME/.local" -DKDE_INSTALL_SYSTEMDUSERUNITDIR=share/systemd/user
```

```bash
cmake --build build
```

```bash
cmake --install build && cmake --install build --component externalmodule
```

```bash
systemctl --user daemon-reload && systemctl --user enable --now oledcared
```

Then open **OLED Care**, as above.

The `externalmodule` component is only for prefixes where Qt does not look for plugins, such as `~/.local`. A package that installs into `/usr` does not need it.

To remove it, stop the service and delete the files that the install step listed:

```bash
systemctl --user disable --now oledcared
```

```bash
cat build/install_manifest.txt build/install_manifest_externalmodule.txt | xargs rm -f
```

Stopping the service returns the screen to normal.

## Use

- **Settings:** search for "OLED" in the application launcher, or open System Settings and look under the display settings.
- **Tray:** the applet shows whether protection is active and pauses it.
- **Command line:**

| Command | What it does |
|---------|--------------|
| `oledcarectl status` | What is being protected, and whether it works |
| `oledcarectl set-type <connector> <oled\|lcd\|auto>` | Says what a display is |
| `oledcarectl pause [time]` | Pauses for `90s`, `15m`, `1h`, or until `resume` |
| `oledcarectl resume` | Ends the pause |
| `oledcarectl audit` | Reviews other settings that wear OLED displays |
| `oledcarectl fix <id> [choice]` / `undo <id>` | Applies or undoes one fix of the review |
| `oledcarectl reset` | Returns the displays to normal. The emergency exit |

## How it works

A small daemon, `oledcared`, decides what to do and writes it for a scripted KWin effect, which only applies it: the effect has no timers of its own. Nothing is drawn while the picture is still, and the daemon wakes once per shift step. If the daemon dies, systemd runs `oledcarectl reset` and the screen returns to normal.

The reasons behind each decision, with sources, are in [docs/RESEARCH.md](docs/RESEARCH.md), and the full specification in [docs/SPEC.md](docs/SPEC.md). Both are in Spanish.

## Help wanted

Reports from real hardware are what the 1.0 release is waiting for. If you try it, please open an issue with:

- The output of `oledcarectl status`.
- Your distribution, Plasma version and GPU.
- The display: laptop or external monitor, and its model.
- Whether a full-screen game still runs as smoothly as without it.

A display that is OLED and is not recognized is a one-line fix in `data/panels.json`.

## Development

```bash
cmake -B build -G Ninja -DCMAKE_BUILD_TYPE=Debug && cmake --build build
```

```bash
ctest --test-dir build --output-on-failure -j8
```

Every test runs in its own sandbox with a nested KWin: none of them touches your session. Code, comments and commits are in English, in the KDE Frameworks style. [CLAUDE.md](CLAUDE.md) lists what is not obvious about KWin and Plasma, in Spanish.

The packaging files are in [`packaging/`](packaging). `tests/packaging/check-package.sh` builds a package and, given one, installs, checks and removes it. It only runs in the CI containers: it installs software as root.

### Releasing

1. Change the version in `CMakeLists.txt`. The `versions` test then fails and names the five other files that carry it, among them the release list of the metainfo and the changelogs of the RPM and the DEB.
2. Push to `main` and wait for the CI.
3. Create the release with its tag: `gh release create vX.Y.Z --generate-notes`.

The tag starts the CI again, and its last job attaches the three packages to the release.

## Credits and license

GPL-2.0-or-later. See [LICENSES](LICENSES).

The screenshots are real, taken by the test suite with made-up data. The logo and the burn-in picture on the project page were generated with an image model.

Not affiliated with KDE or with any display manufacturer.
