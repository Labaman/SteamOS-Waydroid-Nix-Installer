# SteamOS Waydroid Nix Installer

**English** | [Русский](README.ru.md)

Installs [Waydroid](https://waydro.id) (Android 13 + GAPPS) on SteamOS via Nix + Home Manager.

Includes the shared SteamOS settings from [nix-hm-conf-steamos](https://github.com/Labaman/nix-hm-conf-steamos), including GPU drivers for Nix GUI apps, the shell prompt and native Wayland for Electron, Chromium and Qt apps. Android runs in an LXC container with a Game Mode launcher and gamepad support.

Nix packages and Android data live on `/home`. Waydroid uses the SteamOS keep-list for its system configuration.

## Features

| Feature | Notes |
|---------|-------|
| Base SteamOS fixes | See [nix-hm-conf-steamos](https://github.com/Labaman/nix-hm-conf-steamos) for details |
| Waydroid | Android 13 + GAPPS in an LXC container |
| Android networking | The LXC template uses `cgroup:mixed:force` so Android can restart `netd`. Setup backs up the existing configuration before replacing the default `cgroup:ro` rule. Custom mount rules are preserved. |
| Waydroid Settings | Desktop app for Android sessions, GPU selection, device profiles and Game Mode resolution |
| Game Mode launcher | `waydroid-gamemode` lets you add Waydroid to Steam as a non-Steam game |
| Gamepad support | Right stick mapped correctly for Android games; gamepads connected before the session starts are picked up automatically (Game Mode and Desktop Mode) |
| Binder | `waydroid-setup` uses built-in binder or a system-provided module when available. Otherwise it builds a module for the running kernel. |
| ARM translation | libhoudini via [casualsnek/waydroid_script](https://github.com/casualsnek/waydroid_script) |

## Requirements

- SteamOS 3.5 or newer
- ~3 GB free space on internal storage for the Android image

## Usage

If Nix isn't installed yet, install it. The official installer [NixOS/nix-installer](https://github.com/NixOS/nix-installer) is recommended: it detects SteamOS automatically and handles the initial setup:

```bash
curl -sSfL https://artifacts.nixos.org/nix-installer | sh -s -- install --enable-flakes
```

Then:

```bash
git clone https://github.com/Labaman/SteamOS-Waydroid-Nix-Installer ~/.config/home-manager
nix run home-manager/master -- switch
```

After the first activation, use `home-manager switch`.

If a config file that Home Manager needs to manage already exists (for example, `~/.bashrc` when you enable bash), it gets renamed to `<file>.hm-backup`. If that backup already exists, `switch` stops: delete or rename the old backup and run it again.

Then open a new terminal window: the current one was started before `switch`, so `~/.local/bin` (where `nix-gpu-setup` and `waydroid-setup` are installed) isn't in its `PATH` yet.

Set up GPU drivers for Nix GUI apps (asks for the sudo password; re-run it when `switch` warns that GPU drivers require an update):

```bash
nix-gpu-setup
```

Then run the Waydroid setup script once (~3 GB download for the Android image):

```bash
waydroid-setup
```

Re-run `waydroid-setup` after SteamOS or Waydroid image updates to apply the fixes again. If the binder driver changes, the setup also updates the device names in `waydroid.cfg` as needed.

Add your own packages and programs to `home.nix`, below the `# Add your own packages here` comment.

For host mouse configuration with Piper, use the optional [ratbagd setup in the base SteamOS config](https://github.com/Labaman/nix-hm-conf-steamos#piper-optional).

### Running Waydroid with sudo

The full installer makes commands such as `sudo waydroid upgrade` available to the installing user. It adds a dedicated directory to that user's sudo search path and pins the Waydroid package in the Nix store. This does not grant passwordless access.

For an existing installation, run the following command after `home-manager switch` whenever the Waydroid build changes, even if its version number stays the same.

```bash
waydroid-setup --install-cli
```

This updates the command without upgrading Android or restarting the container. After an Android image upgrade, run `waydroid-setup` to reapply the fixes. Uninstalling removes the sudo rule, command link and Nix GC root.

## Waydroid Settings

After setup, open **Waydroid Settings** in Desktop Mode or run `waydroid-settings`.
Run it as your normal user. The app asks for authorization through Polkit when needed.

- Start or stop the Android session, restart the container service and check the Android renderer.
- Choose a GPU or keep automatic selection. Stop Android before disconnecting a dock. If a pinned GPU is unavailable, open `waydroid-settings --gpu` in Desktop Mode to change it.
- Select a device profile or edit individual properties. Applying a profile restarts Android. Save your work first. The helper keeps the previous settings in memory for rollback if writing files or starting the service fails.
- Copy the Google Services Framework ID and open Google's registration page. Clearing data for Google Play services and the Play Store resets their local settings and may require signing in again.

To check the selected render node without making changes, run `waydroid-gpu-resolve`. Run `waydroid-gpu-check` to check the container configuration as well.

The Game Mode tab controls the nested Cage display. The default is 1280×800. Automatic selection prefers an active external display. Preview the saved choice with `waydroid-cage-resolution`. Steam launch options such as `WAYDROID_RES=1920x1080 %command%` override it for one shortcut.

## Waydroid Game Mode

After `waydroid-setup` completes, add Waydroid to Steam:

**Desktop Mode** → Games → Add a Non-Steam Game → Browse → `~/.local/bin/waydroid-gamemode` → rename to "Waydroid"

Then turn on native touchscreen support in the controller settings of the Waydroid shortcut:

Edit Layout → Action Sets → Default → Add Always-On command → System → Touchscreen Native Support

## Shell

Home Manager writes session variables (including `~/.local/bin` in `PATH`, where `waydroid-setup` lives) to `hm-session-vars.sh`, which only a Home Manager-managed shell loads. The SteamOS login shell is bash, so `programs.bash` is enabled in `home.nix` by default. Your existing `~/.bashrc` and `~/.bash_profile` are renamed to `*.hm-backup`.
To use zsh or fish instead, see [nix-hm-conf-steamos](https://github.com/Labaman/nix-hm-conf-steamos).

## Updating & uninstalling

On an existing installation, close Android before updating. Run `home-manager switch` and then `waydroid-setup`. Setup restarts the container service.

Updating packages, cleaning up old generations and uninstalling Home Manager and Nix work the same way as in [nix-hm-conf-steamos](https://github.com/Labaman/nix-hm-conf-steamos#updating--maintenance).

Close Waydroid Settings. Preview the removal and save any Android data you need before running the second command.

```bash
waydroid-setup --uninstall --dry-run
waydroid-setup --uninstall
```

The first confirmation removes Android and all its data, system integration, local application shortcuts and preferences. Only `waydroid-settings.conf` and `cage-resolution` are removed from the `Waydroid` directory under `${XDG_CONFIG_HOME:-$HOME/.config}`. Remove the Steam shortcut manually.

The second confirmation sets `waydroidEnabled` in `home.nix` to `false` and runs `home-manager switch`. This applies all pending profile changes. Home Manager removes Waydroid, Waydroid Settings and its launcher, the helper commands and the gamepad units. Skipping this step leaves the packages in your profile.

If the script cannot identify your configuration, set `waydroidEnabled = false;` manually and run `home-manager switch`. To reinstall, restore `true`, run `home-manager switch`, then run `waydroid-setup`.

## Credits

- [SteamOS-Waydroid-Installer](https://github.com/ryanrudolfoba/SteamOS-Waydroid-Installer) by [ryanrudolfoba](https://github.com/ryanrudolfoba) — Game Mode cage launcher approach and `waydroid_base.prop` udev/uevent props
- [Bazzite](https://github.com/ublue-os/bazzite) — uevent retrigger pattern for gamepad support
- [casualsnek/waydroid_script](https://github.com/casualsnek/waydroid_script) — libhoudini ARM translation installer
- Linux kernel `drivers/android` — GPL-2.0 — in-tree binder; sources fetched at build time from kernel.org for the running kernel version
- The Android Open Source Project — the right-stick key layout (Apache-2.0)

## License

Licensed under the **GNU General Public License v3.0 or later** (GPL-3.0-or-later) — see [LICENSE](LICENSE).

Third-party attributions are in [NOTICE](NOTICE). Runtime dependencies (Waydroid, waydroid_script, ARM translators) are fetched or invoked at install time and keep their own licenses — they are not bundled in this repository.
