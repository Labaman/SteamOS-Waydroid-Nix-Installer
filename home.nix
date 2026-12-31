{ config, lib, pkgs, inputs, ... }:

# Home Manager config for SteamOS (non-NixOS) with Waydroid.
# Solves SteamOS-specific issues and installs Android via Waydroid in LXC.

let
  waydroidEnabled = true;
  waydroid = pkgs.callPackage ./scripts/waydroid-settings/waydroid.nix { };
  # Keep Flatpak first (set by /etc/profile -> flatpak.sh), append Nix+system.
  xdgDataDirsAppend =
    "\${XDG_DATA_DIRS:+\$XDG_DATA_DIRS:}${lib.concatStringsSep ":" config.xdg.systemDirs.data}";

  # POSIX dedup, keep-first, order preserved (works in zsh/bash and fish via babelfish).
  dedupXdgDataDirs = ''
    XDG_DATA_DIRS="$(printf '%s' "$XDG_DATA_DIRS" | awk -v RS=: -v ORS=: '!a[$0]++' | sed 's/:$//')"
    export XDG_DATA_DIRS
  '';
in
{
  home.username = "deck";
  home.homeDirectory = "/home/deck";
  home.stateVersion = "26.05";

  # If a file Home Manager wants to manage already exists (e.g. ~/.bashrc from /etc/skel
  # when enabling programs.bash), rename it to <file>.hm-backup instead of failing.
  home.backupFileExtension = "hm-backup";

  # ── Nix on SteamOS ───────────────────────────────────────────────────────────
  # Required on non-NixOS.
  targets.genericLinux.enable = true;
  xdg.enable = true;

  # GPU drivers for Nix GUI apps (mesa: OpenGL + Vulkan/RADV) via /run/opengl-driver,
  # like on NixOS — no per-package wrappers needed. The system part (tmpfiles.d in
  # /etc) is installed once with `nix-gpu-setup` (sudo); switch warns when the
  # drivers change and it has to be re-run.
  targets.genericLinux.gpu.enable = true;
  home.file.".local/bin/nix-gpu-setup" = {
    executable = true;
    source = ./scripts/nix-gpu-setup.sh;
  };

  # `nix shell nixpkgs#…` and `nix-shell -p` use the same nixpkgs as this config:
  # no channel re-downloads, and `nix-shell -p` works (the default NIX_PATH points
  # to channels that don't exist).
  nix.registry.nixpkgs.flake = inputs.nixpkgs;
  nix.nixPath = [ "nixpkgs=${inputs.nixpkgs}" ];
  nix.keepOldNixPath = false;

  # ── KDE desktop ──────────────────────────────────────────────────────────────
  # XDG_DATA_DIRS order fix: keep Flatpak ahead of the SteamOS "Install Firefox"
  # stub in the KDE menu (HM #8076 / #9356). Overrides prepend -> append.
  home.sessionVariables.XDG_DATA_DIRS = lib.mkForce xdgDataDirsAppend;
  systemd.user.sessionVariables.XDG_DATA_DIRS = lib.mkForce xdgDataDirsAppend;
  # Dedup for all shells via hm-session-vars.sh (zsh, bash, fish via babelfish).
  # bash needs one more pass in .bashrc — see programs.bash in the Shell section.
  home.sessionVariablesExtra = lib.mkAfter dedupXdgDataDirs;

  # Use Plasma's locale and data paths.
  home.activation.refreshPlasmaMenu =
    lib.hm.dag.entryAfter [ "linkGeneration" "onFilesChange" ] ''
      if [ -x /usr/bin/kbuildsycoca6 ]; then
        $DRY_RUN_CMD env -u LD_LIBRARY_PATH /usr/bin/systemd-run --user --wait --collect --pipe \
          /usr/bin/kbuildsycoca6 --noincremental ||
          $DRY_RUN_CMD env -u LD_LIBRARY_PATH PATH="/usr/bin:/usr/local/bin:$PATH" /usr/bin/kbuildsycoca6 --noincremental || true
      fi
    '';

  # Native Wayland for Electron/Chromium apps from nixpkgs (for bash, see also
  # nixos-ozone-wl.sh in the Shell section).
  # QT_QPA_PLATFORM is not set: Qt already picks wayland;xcb in a Wayland session.
  home.sessionVariables = {
    NIXOS_OZONE_WL = "1";
  };

  # genericLinux sets XCURSOR_PATH without the user theme dirs;
  # KDE installs downloaded cursor themes to ~/.icons.
  home.sessionSearchVariables.XCURSOR_PATH = lib.mkBefore [ "$HOME/.local/share/icons" "$HOME/.icons" ];

  # ── Shell ────────────────────────────────────────────────────────────────────
  # bash (the SteamOS login shell) is enabled by default: it loads the session
  # variables, ~/.local/bin and the prompt. To use zsh or fish instead, change the
  # login shell first (chsh, see README), then uncomment its block.
  programs.bash = {
    enable = true;
    initExtra = lib.mkMerge [
      # Your own lines for interactive bash (e.g. from the old ~/.bashrc):
      ''
      ''
      # bash only: genericLinux re-sources nix.sh in .bashrc after the guard, which
      # brings XDG_DATA_DIRS duplicates back — dedup again, last (mkAfter).
      (lib.mkAfter dedupXdgDataDirs)
    ];
  };

  # bash only: pushes NIXOS_OZONE_WL to KDE-launched apps via plasma-workspace/env,
  # since bash misses the non-interactive non-login startup path. Inert for zsh/fish
  # (guarded by lib.mkIf) — may be removed when switching to zsh or fish.
  home.file.".config/plasma-workspace/env/nixos-ozone-wl.sh" =
    lib.mkIf config.programs.bash.enable {
      text = ''
        export NIXOS_OZONE_WL=1
      '';
    };

  # programs.zsh = {
  #   enable = true;
  #   enableCompletion = true;
  #   autosuggestion.enable = true;
  #   syntaxHighlighting.enable = true;
  #   defaultKeymap = "emacs";
  # };
  #
  # programs.fish.enable = true;

  # ~/.local/bin in PATH: pip, cargo, and official installers put binaries there.
  # The scripts below (waydroid-setup, nix-gpu-setup, …) are installed there too.
  home.sessionPath = [ "$HOME/.local/bin" ];

  # Starship prompt — shell-independent (same toml renders in bash, zsh, and fish).
  # Matches the default SteamOS 3.9 bash style 1:1 (__holo_ps1/__holo_prompt_command
  # in /etc/bash.bashrc): (rc)(user@host dir)$ — rc only on a non-zero exit code with
  # just the number in red, user@host as one green block, dir in blue, parens (not
  # square brackets) and `$` uncolored. Git branch/status is our own addition — the
  # original bash prompt has no git info:
  #   (deck@steamdeck ~)$                outside a repo
  #   (deck@steamdeck myapp) [main]$     inside a repo
  programs.starship = {
    enable = true;
    settings = {
      # No space after $character: the module adds it itself ("$symbol ").
      format = "$status\\($username$hostname $directory\\)( \\[$git_branch$git_status\\])$character";
      add_newline = false;

      status = {
        disabled = false;
        style = "bold red";
        format = "\\([$status]($style)\\)";
      };

      username = {
        show_always = true;
        style_user = "bold green";
        style_root = "bold red";
        format = "[$user@]($style)";
      };

      hostname = {
        ssh_only = false;
        style = "bold green";
        format = "[$hostname]($style)";
      };

      directory = {
        style = "bold blue";
        truncation_length = 1;
        truncate_to_repo = false;
        format = "[$path]($style)";
      };

      git_branch = {
        format = "[$branch]($style)";
        style = "bold yellow";
      };

      git_status = {
        format = "[$all_status]($style)";
        style = "bold red";
        modified   = "*";
        staged     = "+";
        untracked  = "?";
        deleted    = "*";
        renamed    = "";
        conflicted = "!";
        stashed    = "";
        ahead      = "⇡";
        behind     = "⇣";
        diverged   = "⇕";
        up_to_date = "";
      };

      character = {
        success_symbol = "\\$";
        error_symbol   = "\\$";
      };
    };
  };

  # ── Waydroid: Android in an LXC container ────────────────────────────────────
  # After `home-manager switch`, run once to complete the setup:
  #   waydroid-setup
  #
  # Safe to re-run after SteamOS updates — already completed steps are skipped automatically.
  # What Nix/HM covers:   packages below + scripts in ~/.local/bin/
  # What the script does: /etc/systemd, /etc/dbus-1, firewalld
  #                       (require root; all survive SteamOS updates via /etc overlay)
  #                       + builds the binder_linux module into /etc/waydroid-binder/
  #                       when the kernel has no binder (SteamOS kernels 6.18+)
  home.packages = [
    # Add your own packages here, e.g.:
    # pkgs.ripgrep
    # pkgs.fd
  ] ++ lib.optionals waydroidEnabled [
    waydroid
    (pkgs.callPackage ./scripts/waydroid-settings { waydroid-nftables = waydroid; })
    pkgs.lxc               # lxc-start — used by waydroid as an external binary

    # Game Mode launcher uses cage (a nested Wayland compositor) because a direct
    # waydroid show-full-ui does not create a gamescope window (same approach as
    # ryanrudolfoba / Bazzite).
    pkgs.cage      # renders on GPU (drivers via /run/opengl-driver)
    pkgs.wlr-randr # sets output resolution inside cage
  ];

  # Setup script — run once after switch; safe to re-run.
  home.file.".local/bin/waydroid-setup" = lib.mkIf waydroidEnabled {
    executable = true;
    source = ./scripts/waydroid-setup.sh;
  };
  # Shim for building the kernel's in-tree binder out of tree (resolves the
  # symbols the kernel does not export to modules, via kallsyms).
  home.file.".local/share/waydroid-setup/shim.c" = lib.mkIf waydroidEnabled { source = ./scripts/binder-shim.c; };
  home.file.".local/share/waydroid-setup/shim.h" = lib.mkIf waydroidEnabled { source = ./scripts/binder-shim.h; };

  # Game Mode launcher — add to Steam as a non-Steam game:
  #   Games → Add a Non-Steam Game → Browse → ~/.local/bin/waydroid-gamemode
  home.file.".local/bin/waydroid-gamemode" = lib.mkIf waydroidEnabled {
    executable = true;
    source = ./scripts/waydroid-gamemode.sh;
  };

  # Desktop Mode: register gamepads connected before the session started
  # (Waydroid rewrites waydroid.prop on session start; Game Mode is handled by waydroid-gamemode).
  systemd.user.paths.waydroid-gamepads = lib.mkIf waydroidEnabled {
    Unit.Description = "Waydroid: watch for session start";
    Path.PathChanged = "/var/lib/waydroid/waydroid.prop";
    Install.WantedBy = [ "default.target" ];
  };
  systemd.user.services.waydroid-gamepads = lib.mkIf waydroidEnabled {
    Unit.Description = "Waydroid: register gamepads in Android (Desktop Mode)";
    Service = {
      Type = "oneshot";
      ExecStart = "${pkgs.writeShellScript "waydroid-gamepads" ''
        /usr/bin/systemctl --user --quiet is-active gamescope-session.service && exit 0
        for _ in $(seq 1 60); do /usr/bin/pgrep -x surfaceflinger >/dev/null && break; sleep 1; done
        sleep 5
        /usr/bin/sudo -n /etc/waydroid-fix-controllers physical || true
      ''}";
    };
  };

  # ── Your programs ────────────────────────────────────────────────────────────
  # Some programs have their own Home Manager module (programs.<name>). Besides installing
  # the program, a module can configure it from home.nix: settings, launch flags,
  # extensions, etc. Files a module generates are read-only symlinks into the Nix store,
  # so change those settings here, not in the app. Use a module only for what you want
  # kept in home.nix; otherwise add the package to home.packages and set it up as usual.
  # Find modules and their options:
  # https://search.nixos.org/options?channel=unstable&source=home_manager
  # (offline: `man home-configuration.nix`)
  #
  # Example: Chromium-based browser. commandLineArgs are built into the package, so the
  # flags apply however the browser is started, including from the KDE menu.
  # Swap pkgs.google-chrome for pkgs.chromium / pkgs.ungoogled-chromium etc.
  # programs.chromium = {
  #   enable = true;
  #   package = pkgs.google-chrome;
  #   commandLineArgs = [
  #     "--enable-features=VaapiIgnoreDriverChecks,AcceleratedVideoEncoder,ParallelDownloading"
  #     "--ignore-gpu-blocklist"
  #   ];
  # };

  # Example: git. Uncomment to manage it; this also enables ensureMutableGitconfig below.
  # programs.git = {
  #   enable = true;
  #   settings.user = {
  #     name  = "Your Name";
  #     email = "you@example.com";
  #   };
  # };

  # programs.git makes ~/.config/git/config a read-only symlink into the Nix store.
  # Tools that call `git config --global` during setup (EmuDeck, rustup, etc.) fail with
  # "could not lock config file ... Permission denied". Git writes --global to ~/.gitconfig
  # when that file exists, falling back to the XDG path otherwise. Ensuring a writable
  # ~/.gitconfig redirects those writes there; the managed config remains read-only
  # and is still read by git (it checks both files).
  home.activation.ensureMutableGitconfig = lib.mkIf config.programs.git.enable
    (lib.hm.dag.entryAfter [ "writeBoundary" ] ''
      if [ ! -e "$HOME/.gitconfig" ]; then
        $DRY_RUN_CMD touch "$HOME/.gitconfig"
      fi
    '');

  # Let Home Manager install and manage itself.
  programs.home-manager.enable = true;
}
