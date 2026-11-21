# SteamOS Waydroid Nix Installer

[English](README.md) | **Русский**

Устанавливает [Waydroid](https://waydro.id) (Android 13 + GAPPS) на SteamOS через Nix + Home Manager.

Включает общие настройки SteamOS из [nix-hm-conf-steamos](https://github.com/Labaman/nix-hm-conf-steamos), в том числе GPU-драйверы для графических приложений из Nix, приглашение оболочки и нативный Wayland для Electron, Chromium и Qt. Android запускается в LXC-контейнере с лаунчером для Game Mode и поддержкой геймпада.

Пакеты Nix и данные Android хранятся на `/home`. Для системных настроек Waydroid используется список сохранения SteamOS.

## Возможности

| Фикс / Фича | Описание |
|-------------|----------|
| Базовые фиксы SteamOS | Подробнее: [nix-hm-conf-steamos](https://github.com/Labaman/nix-hm-conf-steamos) |
| Waydroid | Android 13 + GAPPS в LXC-контейнере |
| Лаунчер для Game Mode | `waydroid-gamemode` — позволяет добавить Waydroid в Steam как стороннюю игру |
| Поддержка геймпада | Правый стик корректно маппируется для Android-игр; геймпады, подключённые до запуска сессии, подхватываются автоматически (Game Mode и Desktop Mode) |
| Binder | Встроенный C-драйвер подтверждён в стабильной SteamOS 3.8.10 (пакет ядра `6.16.12.valve24-1`). В проверенных сборках 3.8.28 и 3.9.2–3.9.4 binder отсутствовал. В SteamOS 3.9.5 поддержка binder вернулась со встроенным Rust-драйвером (пакет ядра `7.2.7.valve2-2`). `waydroid-setup` проверяет запущенное ядро, использует доступный драйвер и при необходимости собирает модуль. [ValveSoftware/SteamOS#2848](https://github.com/ValveSoftware/SteamOS/issues/2848) |
| ARM-трансляция | libhoudini через [casualsnek/waydroid_script](https://github.com/casualsnek/waydroid_script) |

## Требования

- SteamOS 3.5 и выше
- ~3 ГБ свободного места на встроенном накопителе под образ Android

## Использование

Установите Nix, если он ещё не установлен. Рекомендуется официальный установщик [NixOS/nix-installer](https://github.com/NixOS/nix-installer): он сам определяет SteamOS и выполняет начальную настройку:

```bash
curl -sSfL https://artifacts.nixos.org/nix-installer | sh -s -- install --enable-flakes
```

Затем:

```bash
git clone https://github.com/Labaman/SteamOS-Waydroid-Nix-Installer ~/.config/home-manager
nix run ~/.config/home-manager#homeConfigurations.deck.config.programs.home-manager.package -- \
  switch --flake ~/.config/home-manager#deck
```

Первая активация использует версию CLI Home Manager из флейка этой конфигурации. После активации команда `home-manager` появится в профиле, и дальше достаточно `home-manager switch`.

Если файл конфигурации, которым должен управлять Home Manager, уже существует (например, `~/.bashrc` при включении bash), он будет переименован в `<файл>.hm-backup`. Если такая копия уже есть, `switch` остановится: удалите или переименуйте старую копию и запустите его снова.

Затем откройте новое окно терминала: текущее запущено до `switch`, поэтому в его `PATH` ещё нет `~/.local/bin`, куда установлены `nix-gpu-setup` и `waydroid-setup`.

Настройте GPU-драйверы для Nix GUI-приложений (спросит пароль sudo; перезапускать, когда `switch` предупреждает, что драйверы требуют обновления):

```bash
nix-gpu-setup
```

Затем запустите скрипт установки Waydroid один раз (~3 ГБ для образа Android):

```bash
waydroid-setup
```

Повторно запустите `waydroid-setup` после обновления SteamOS или образов Waydroid, чтобы применить исправления. При переходе с внешнего модуля binder на встроенный драйвер скрипт также проверит имена устройств binder в конфигурации. Со старыми именами Android-сессия может завершиться, даже если служба контейнера запустилась.

Свои пакеты и программы добавляйте в `home.nix` под комментарием `# Add your own packages here`.

Для настройки мыши SteamOS через Piper см. [установку ratbagd в базовой конфигурации](https://github.com/Labaman/nix-hm-conf-steamos/blob/main/README.ru.md#piper-необязательно).

## Waydroid в Game Mode

После завершения `waydroid-setup` добавьте Waydroid в Steam:

**Desktop Mode** → Игры → Добавить игру не из Steam → Обзор → `~/.local/bin/waydroid-gamemode` → переименуйте в «Waydroid»

Затем включите встроенную поддержку сенсорного экрана в настройках контроллера для ярлыка Waydroid:

Изменить раскладку → Наборы действий → По умолчанию → Добавить всегда включённую команду → Система → Встр. поддержка сенсорного экрана

## Оболочка

Home Manager записывает переменные сессии (в том числе `~/.local/bin` в `PATH`, где лежит `waydroid-setup`) в `hm-session-vars.sh`, а подключает его только оболочка под управлением Home Manager. Оболочка входа в SteamOS — bash, поэтому `programs.bash` в `home.nix` включён по умолчанию. Существующие `~/.bashrc` и `~/.bash_profile` переименовываются в `*.hm-backup`.
Чтобы использовать zsh или fish, см. [nix-hm-conf-steamos](https://github.com/Labaman/nix-hm-conf-steamos).

## Обновление и удаление

Обновление пакетов, очистка старых поколений и удаление Home Manager и Nix — так же, как в [nix-hm-conf-steamos](https://github.com/Labaman/nix-hm-conf-steamos/blob/main/README.ru.md#обновление-и-обслуживание).

Чтобы удалить сам Waydroid — Android со всеми данными и всё, что `waydroid-setup` добавил в систему, — выполните перед удалением Home Manager и Nix (с `--dry-run` скрипт только покажет, что будет удалено):

```bash
waydroid-setup --uninstall
```

## Благодарности

- [SteamOS-Waydroid-Installer](https://github.com/ryanrudolfoba/SteamOS-Waydroid-Installer) от [ryanrudolfoba](https://github.com/ryanrudolfoba) — подход с cage-лаунчером для Game Mode и настройки udev/uevent в `waydroid_base.prop`
- [Bazzite](https://github.com/ublue-os/bazzite) — паттерн uevent-ретриггера для поддержки геймпада
- [casualsnek/waydroid_script](https://github.com/casualsnek/waydroid_script) — установщик libhoudini (ARM-трансляция)
- Linux kernel `drivers/android` — GPL-2.0 — штатный in-tree binder; исходники берутся при сборке с kernel.org под версию текущего ядра
- The Android Open Source Project — раскладка правого стика (Apache-2.0)

## Лицензия

Под **GNU General Public License v3.0 или новее** (GPL-3.0-or-later) — см. [LICENSE](LICENSE).

Атрибуции сторонних материалов — в [NOTICE](NOTICE). Рантайм-зависимости (Waydroid, waydroid_script, ARM-трансляторы) скачиваются или вызываются при установке и сохраняют свои лицензии — в репозитории они не бандлятся.
