{
  stdenv,
  libdrm,
  pkg-config,
  python3,
  pciutils,
  makeWrapper,
  makeDesktopItem,
  copyDesktopItems,
  qt6,
  waydroid-nftables,
}:
let
  python = python3.withPackages (packages: [ packages.pyside6 ]);
in
stdenv.mkDerivation {
  pname = "waydroid-settings";
  version = "0.1.0";
  src = ./.;
  buildPhase = ''
    runHook preBuild
    $CC -Wall -o drm-mode drm-mode.c $(pkg-config --cflags --libs libdrm)
    ${qt6.qttools}/bin/lrelease ru.ts -qm ru.qm
    runHook postBuild
  '';
  dontWrapQtApps = true;

  nativeBuildInputs = [
    makeWrapper
    pkg-config
    copyDesktopItems
    qt6.wrapQtAppsHook
  ];
  buildInputs = [
    libdrm
    qt6.qtbase
    qt6.qtwayland
  ];

  desktopItems = [
    (makeDesktopItem {
      name = "waydroid-settings";
      desktopName = "Waydroid Settings";
      extraConfig."Name[ru]" = "Настройки Waydroid";
      exec = "waydroid-settings";
      icon = "${./waydroid-settings.png}";
      categories = [ "Settings" ];
    })
  ];

  installPhase = ''
    runHook preInstall
    install -Dm755 drm-mode "$out/libexec/waydroid-settings/drm-mode"
    install -Dm644 displays.py "$out/libexec/waydroid-settings/displays.py"
    makeWrapper ${python3}/bin/python3 "$out/bin/waydroid-cage-resolution" \
      --add-flags "-I $out/libexec/waydroid-settings/displays.py"
    install -Dm644 backend.py "$out/libexec/waydroid-settings/backend.py"
    install -Dm644 ru.qm "$out/libexec/waydroid-settings/ru.qm"
    install -Dm644 ${qt6.qttranslations}/translations/qtbase_ru.qm "$out/libexec/waydroid-settings/qtbase_ru.qm"
    install -Dm644 gui.py "$out/libexec/waydroid-settings/gui.py"
    install -Dm644 profiles.json "$out/libexec/waydroid-settings/profiles.json"
    install -Dm644 waydroid-settings.png "$out/libexec/waydroid-settings/waydroid-settings.png"
    substituteInPlace "$out/libexec/waydroid-settings/backend.py" \
      --replace-fail '@lspci@' '${pciutils}/bin/lspci' \
      --replace-fail '@waydroid@' '${waydroid-nftables}/bin/waydroid'
    makeWrapper ${python}/bin/python3 "$out/bin/waydroid-settings" \
      --add-flags "$out/libexec/waydroid-settings/gui.py"
    makeWrapper ${python3}/bin/python3 "$out/bin/waydroid-gpu-check" \
      --add-flags "-I $out/libexec/waydroid-settings/backend.py gpu-check"
    runHook postInstall
  '';

  preFixup = ''
    wrapQtApp "$out/bin/waydroid-settings"
  '';
}
