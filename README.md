# SteamOS Waydroid Nix Installer

**English** | [Русский](README.ru.md)

This script installs [Waydroid](https://waydro.id) on SteamOS using Nix and Home Manager. Waydroid runs Android 13 with Google apps (GAPPS) in an LXC container. You can launch Waydroid directly from your Steam library.

The installer also applies the [base SteamOS configuration](https://github.com/Labaman/nix-hm-conf-steamos), which includes GPU drivers for graphical apps installed through Nix, a custom shell prompt, and Wayland support for Electron, Chromium, and Qt apps.

Nix packages and Android data are stored on the `/home` partition. The installer tells SteamOS which Waydroid system files to keep during updates.

## Features

| Feature | Description |
|---------|-------------|
| Base SteamOS configuration | See [nix-hm-conf-steamos](https://github.com/Labaman/nix-hm-conf-steamos) for details. |
| Waydroid | Android 13 with GAPPS runs in an LXC container. |
| Android networking | The LXC template uses `cgroup:mixed:force` so Android can restart its network daemon, `netd`. If the container still uses the default `cgroup:ro` setting, the installer backs up the configuration file before replacing that setting. It leaves custom mount rules intact. |
| Waydroid Settings | Manage your Android session, choose a GPU and a device profile, and set the display resolution for Game Mode. |
| Steam integration | Use `waydroid-gamemode` to add Waydroid to your Steam library as a non-Steam game. |
| Gamepad support | Both axes of the right stick work correctly in Android games. In both Game Mode and Desktop Mode, Android detects gamepads even if you connected them before starting the session. |
| Binder | `waydroid-setup` uses the kernel’s built-in Binder driver or a module provided by the system. If neither is available, the script builds a module for the running kernel. |
| ARM app support | The installer uses [casualsnek/waydroid_script](https://github.com/casualsnek/waydroid_script) to download libhoudini. |

## Requirements

- SteamOS 3.5 or later
- About 3 GB of free space on the internal drive for the Android image

## Usage

If you don’t have Nix yet, use the [official installer](https://github.com/NixOS/nix-installer). It detects SteamOS and handles the initial setup.

```bash
curl -sSfL https://artifacts.nixos.org/nix-installer | sh -s -- install --enable-flakes
```

Clone the repository and apply the Home Manager configuration.

```bash
git clone https://github.com/Labaman/SteamOS-Waydroid-Nix-Installer ~/.config/home-manager
nix run home-manager/master -- switch
```

From then on, run `home-manager switch` to apply changes.

If a file Home Manager needs to create already exists, Home Manager adds `.hm-backup` to the existing file’s name. For example, `~/.bashrc` becomes `~/.bashrc.hm-backup`. If a backup with that name already exists, Home Manager stops. Rename the backup or delete it if you no longer need it, then run the command again.

Open a new terminal window. The old window still uses the previous `PATH`, so your shell may not find `nix-gpu-setup` and `waydroid-setup` in `~/.local/bin`.

Set up the GPU drivers for graphical apps installed through Nix. The script will prompt you for your `sudo` password.

```bash
nix-gpu-setup
```

If `home-manager switch` later warns you that the drivers need an update, run `nix-gpu-setup` again.

Now install Waydroid. The script downloads the Android image (about 3 GB).

```bash
waydroid-setup
```

After updating SteamOS or the Waydroid images, run `waydroid-setup` again to reapply the fixes. If the Binder driver has changed, the script updates the device names in `waydroid.cfg` as needed.

To add your own packages, list them in `home.nix` below the comment `# Add your own packages here`.

To configure your mouse in SteamOS with Piper, follow the [ratbagd setup instructions](https://github.com/Labaman/nix-hm-conf-steamos#piper-optional).

### Running Waydroid with sudo

Once Waydroid is installed, you can run commands like `sudo waydroid upgrade`. The installer adds a dedicated directory to the `sudo` search path for your account only. Your existing password requirements still apply.

If `home-manager switch` installs a different build of Waydroid, update the link to the new build even if the version number hasn’t changed.

```bash
waydroid-setup --install-cli
```

Now `sudo waydroid` and `waydroid` both run the same build. As long as the link points to that build, Nix keeps it during garbage collection. Updating the link leaves the Android images and the running container untouched. When you uninstall Waydroid, the script removes the `sudo` rule, the command link, and the Nix garbage collection root.

## Waydroid Settings

In Desktop Mode, open **Waydroid Settings** from the application menu or run `waydroid-settings` in a terminal as your regular user. If an action requires additional privileges, the app prompts you for authorization through Polkit.

### Settings tabs

- **Controls** — Start or stop your Android session, or restart the Waydroid container service.
- **GPU** — Choose a GPU for Android or let Waydroid select one automatically. Stop your Android session before disconnecting an external GPU (eGPU). After reconnecting it, click **Reload** and check which GPU is selected.
- **GSF ID** — If Google Play says your device isn’t certified, use this tab to look up and copy your Google Services Framework ID (GSF ID) and open Google’s device registration page. You can also clear the data for Google Play services and the Google Play Store inside the container. You may need to sign in again afterward.
- **Device profile** — Choose a preset, enter your own values, or restore the default Waydroid profile. Changing the profile restarts Android. Save your work before applying the changes.
- **Game Mode** — Set the display resolution for Cage. The default is 1280×800, the native resolution of the Steam Deck’s screen. Automatic mode gives priority to an active external display. Look for “Native for …” next to your display’s native resolution.

To set a resolution for a single Steam shortcut, specify it in the launch options. For example, use `WAYDROID_RES=1920x1080 %command%` for 1920×1080. For that shortcut, `WAYDROID_RES` overrides the setting in the app.

## Using Waydroid in Game Mode

After installation, add Waydroid to your Steam library.

1. In Desktop Mode, open Steam and select **Games → Add a Non-Steam Game**.
2. Click **Browse**, select `~/.local/bin/waydroid-gamemode`, and add it to your library.
3. Rename the shortcut to **Waydroid**.

To enable native touchscreen support, open the controller settings for the Waydroid shortcut and follow this menu path.

**Edit Layout → Action Sets → Default → Add Always-On Command → System → Touchscreen Native Support**

## Shell

SteamOS uses Bash as its login shell, so `home.nix` enables `programs.bash` by default. This lets Bash load environment variables from `hm-session-vars.sh`, a file Home Manager generates. It adds `~/.local/bin` to your `PATH` so your shell can find `waydroid-setup`.

If you already have `~/.bashrc` and `~/.bash_profile`, Home Manager appends `.hm-backup` to their filenames.

For instructions on switching to Zsh or Fish, see [nix-hm-conf-steamos](https://github.com/Labaman/nix-hm-conf-steamos).

## Updating and uninstalling

### Updating the Android images

Stop your Android session, then run the following command to update the images.

```bash
sudo waydroid upgrade
```

Once the update finishes, run `waydroid-setup` to restore any settings the update overwrote.

For instructions on updating packages, removing old configuration generations, or uninstalling Home Manager and Nix entirely, see [Updating & Maintenance](https://github.com/Labaman/nix-hm-conf-steamos#updating--maintenance).

### Uninstalling Waydroid

Close Waydroid Settings and preview what the script will remove. This command makes no changes.

```bash
waydroid-setup --uninstall --dry-run
```

**Uninstalling Waydroid deletes all your Android data.** Back up any files you want to keep, then run the following command and confirm the removal.

```bash
waydroid-setup --uninstall
```

The script removes the Android container and its data, Waydroid’s system settings, and local app shortcuts. You’ll need to remove the shortcut from your Steam library yourself.

In the `Waydroid` directory under `${XDG_CONFIG_HOME:-$HOME/.config}`, the script removes only `waydroid-settings.conf` and `cage-resolution`.

Packages and scripts installed through Home Manager stay in place. To reinstall Android, run `waydroid-setup`.

## Credits

- [ryanrudolfoba](https://github.com/ryanrudolfoba) for showing how to launch Waydroid in Game Mode with Cage and the udev/uevent settings in `waydroid_base.prop` from [SteamOS-Waydroid-Installer](https://github.com/ryanrudolfoba/SteamOS-Waydroid-Installer).
- [Bazzite](https://github.com/ublue-os/bazzite) for the technique of retriggering uevents to detect gamepads.
- [casualsnek/waydroid_script](https://github.com/casualsnek/waydroid_script) for the libhoudini installer for running ARM apps.
- The Linux kernel developers for the Binder driver (`drivers/android`, GPL-2.0). When building the module, the installer downloads the source code for the running kernel from kernel.org.
- The Android Open Source Project for the right stick key layout (Apache-2.0).

## License

This project is licensed under the [GNU General Public License, version 3 or later](LICENSE) (GPL-3.0-or-later).

See [NOTICE](NOTICE) for third-party attributions. Waydroid, waydroid_script, and the ARM translation tools each have their own licenses. The installer downloads these tools or runs copies already installed on your system. This repository doesn’t include them.
