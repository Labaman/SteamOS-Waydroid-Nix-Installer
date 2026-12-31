{ waydroid-nftables, python3, makeWrapper }:
waydroid-nftables.overrideAttrs (old: {
  nativeBuildInputs = old.nativeBuildInputs ++ [ makeWrapper ];
  postFixup = (old.postFixup or "") + ''
    # Android init needs writable container cgroups to restart netd.
    substituteInPlace "$out/lib/waydroid/data/configs/config_base" \
      --replace-fail 'lxc.mount.auto = cgroup:ro sys:ro proc' \
                     'lxc.mount.auto = cgroup:mixed:force sys:ro proc'

    gpu="$out/libexec/waydroid-gpu"
    install -Dm644 ${./backend.py} "$gpu/backend.py"
    install -Dm644 ${./profiles.json} "$gpu/profiles.json"
    makeWrapper ${python3}/bin/python3 "$out/bin/waydroid-gpu-sync" \
      --add-flags "-I $gpu/backend.py gpu-sync"
    makeWrapper ${python3}/bin/python3 "$out/bin/waydroid-gpu-resolve" \
      --add-flags "-I $gpu/backend.py gpu-resolve"

    cd "$out/lib/waydroid/tools/actions"
    substituteInPlace container_manager.py \
      --replace-fail 'def start(args):' "def start(args):
        import subprocess
        # Allow D-Bus startup without a GPU.
        if actions.initializer.is_initialized(args):
            subprocess.run(['$out/bin/waydroid-gpu-sync'], check=False)" \
      --replace-fail '    prepare_drivers_once(args)' "    import subprocess
        subprocess.run(['$out/bin/waydroid-gpu-sync'], check=True)
        prepare_drivers_once(args)"

    substituteInPlace session_manager.py \
      --replace-fail '    session = copy.copy(tools.config.session_defaults)' "    import subprocess
        if subprocess.run(['$out/bin/waydroid-gpu-resolve'], stdout=subprocess.DEVNULL).returncode:
            if os.geteuid() == 0 or not (os.getenv('DISPLAY') or os.getenv('WAYLAND_DISPLAY')):
                raise RuntimeError('Check the GPU in Waydroid Settings')
            prompt = '--gpu-game' if os.getenv('WAYDROID_CAGE_GPU') else '--gpu-prompt'
            subprocess.run(['waydroid-settings', prompt], check=True)
        session = copy.copy(tools.config.session_defaults)"
    ${python3}/bin/python3 -m py_compile container_manager.py session_manager.py
  '';
})
