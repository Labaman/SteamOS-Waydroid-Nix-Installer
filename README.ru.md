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
| Сеть Android | В шаблоне LXC используется `cgroup:mixed:force`, чтобы Android мог перезапускать `netd`. Перед заменой штатного правила `cgroup:ro` установщик сохраняет резервную копию конфигурации. Нестандартные правила монтирования сохраняются. |
| Настройки Waydroid | Десктопное приложение для управления сессией Android, выбора GPU, профиля устройства и разрешения в Game Mode |
| Лаунчер для Game Mode | `waydroid-gamemode` — позволяет добавить Waydroid в Steam как стороннюю игру |
| Поддержка геймпада | Правый стик корректно маппируется для Android-игр; геймпады, подключённые до запуска сессии, подхватываются автоматически (Game Mode и Desktop Mode) |
| Binder | `waydroid-setup` использует встроенный binder или готовый системный модуль. Если их нет, скрипт собирает модуль под запущенное ядро. |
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
nix run home-manager/master -- switch
```

После первой активации используйте `home-manager switch`.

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

Повторно запустите `waydroid-setup` после обновления SteamOS или образов Waydroid, чтобы применить исправления. Если драйвер binder изменился, скрипт при необходимости обновит имена устройств в `waydroid.cfg`.

Свои пакеты и программы добавляйте в `home.nix` под комментарием `# Add your own packages here`.

Для настройки мыши SteamOS через Piper см. [установку ratbagd в базовой конфигурации](https://github.com/Labaman/nix-hm-conf-steamos/blob/main/README.ru.md#piper-необязательно).

### Запуск Waydroid через sudo

После полной установки пользователю, запустившему установщик, доступны команды вроде `sudo waydroid upgrade`. Установщик добавляет отдельный каталог в путь поиска команд sudo для этого пользователя и защищает пакет Waydroid от сборки мусора Nix. Пароль для sudo по-прежнему требуется, если это предусмотрено правилами системы.

Если Waydroid уже установлен, выполняйте следующую команду после `home-manager switch` при смене сборки Waydroid, даже если номер версии остался прежним.

```bash
waydroid-setup --install-cli
```

Команда обновляет привязку без обновления Android и перезапуска контейнера. После обновления образов Android запустите `waydroid-setup` для повторного применения исправлений. При удалении установщик убирает правило sudo, ссылку на команду и защиту пакета от сборки мусора Nix.

## Настройки Waydroid

После установки откройте **Настройки Waydroid** в режиме рабочего стола или выполните `waydroid-settings` от обычного пользователя. При необходимости приложение запросит права через Polkit.

- Запускайте и останавливайте сессию Android, перезапускайте службу контейнера и проверяйте, какая видеокарта выполняет отрисовку в Android.
- Выберите GPU или оставьте автовыбор. Перед отключением дока остановите Android. Если выбранная карта недоступна, откройте `waydroid-settings --gpu` в режиме рабочего стола и смените её.
- Выберите профиль устройства или измените отдельные свойства. Перед применением сохраните работу, так как Android перезапустится. На случай ошибки записи или запуска службы приложение сохраняет исходные настройки в памяти.
- Скопируйте идентификатор Google Services Framework и откройте страницу регистрации Google. Очистка данных Сервисов Google Play и Play Маркета сбрасывает их локальные настройки. Может потребоваться повторный вход.

Команда `waydroid-gpu-resolve` показывает выбранное устройство отрисовки без изменения конфигурации. Команда `waydroid-gpu-check` дополнительно проверяет конфигурацию контейнера.

На вкладке **Игровой режим** выберите разрешение вложенного экрана Cage. По умолчанию используется 1280×800. В автоматическом режиме приоритет у активного внешнего экрана. Команда `waydroid-cage-resolution` показывает результат выбора. Для отдельного ярлыка можно задать разрешение в параметрах запуска Steam, например `WAYDROID_RES=1920x1080 %command%`.

## Waydroid в Game Mode

После завершения `waydroid-setup` добавьте Waydroid в Steam:

**Desktop Mode** → Игры → Добавить игру не из Steam → Обзор → `~/.local/bin/waydroid-gamemode` → переименуйте в «Waydroid»

Затем включите встроенную поддержку сенсорного экрана в настройках контроллера для ярлыка Waydroid:

Изменить раскладку → Наборы действий → По умолчанию → Добавить всегда включённую команду → Система → Встр. поддержка сенсорного экрана

## Оболочка

Home Manager записывает переменные сессии (в том числе `~/.local/bin` в `PATH`, где лежит `waydroid-setup`) в `hm-session-vars.sh`, а подключает его только оболочка под управлением Home Manager. Оболочка входа в SteamOS — bash, поэтому `programs.bash` в `home.nix` включён по умолчанию. Существующие `~/.bashrc` и `~/.bash_profile` переименовываются в `*.hm-backup`.
Чтобы использовать zsh или fish, см. [nix-hm-conf-steamos](https://github.com/Labaman/nix-hm-conf-steamos).

## Обновление и удаление

Если Waydroid уже установлен, завершите сессию Android перед обновлением. Выполните `home-manager switch`, затем `waydroid-setup`. Установщик перезапустит службу контейнера.

Обновление пакетов, очистка старых поколений и удаление Home Manager и Nix — так же, как в [nix-hm-conf-steamos](https://github.com/Labaman/nix-hm-conf-steamos/blob/main/README.ru.md#обновление-и-обслуживание).

Закройте приложение «Настройки Waydroid». Проверьте план удаления и сохраните нужные данные Android перед запуском второй команды.

```bash
waydroid-setup --uninstall --dry-run
waydroid-setup --uninstall
```

Первое подтверждение удаляет Android со всеми данными, системную интеграцию, локальные ярлыки приложений и настройки. Из каталога `Waydroid` в `${XDG_CONFIG_HOME:-$HOME/.config}` удаляются только `waydroid-settings.conf` и `cage-resolution`. Ярлык в Steam удалите вручную.

Второе подтверждение меняет `waydroidEnabled` в `home.nix` на `false` и запускает `home-manager switch`. Применятся все отложенные изменения профиля. Home Manager уберёт Waydroid, настройщик с ярлыком, вспомогательные команды и юниты геймпадов. Если пропустить этот шаг, пакеты останутся в профиле.

Если скрипт не распознал конфигурацию, задайте `waydroidEnabled = false;` вручную и выполните `home-manager switch`. Для повторной установки верните `true`, выполните `home-manager switch`, затем `waydroid-setup`.

## Благодарности

- [SteamOS-Waydroid-Installer](https://github.com/ryanrudolfoba/SteamOS-Waydroid-Installer) от [ryanrudolfoba](https://github.com/ryanrudolfoba) — подход с cage-лаунчером для Game Mode и настройки udev/uevent в `waydroid_base.prop`
- [Bazzite](https://github.com/ublue-os/bazzite) — паттерн uevent-ретриггера для поддержки геймпада
- [casualsnek/waydroid_script](https://github.com/casualsnek/waydroid_script) — установщик libhoudini (ARM-трансляция)
- Linux kernel `drivers/android` — GPL-2.0 — штатный in-tree binder; исходники берутся при сборке с kernel.org под версию текущего ядра
- The Android Open Source Project — раскладка правого стика (Apache-2.0)

## Лицензия

Под **GNU General Public License v3.0 или новее** (GPL-3.0-or-later) — см. [LICENSE](LICENSE).

Атрибуции сторонних материалов — в [NOTICE](NOTICE). Рантайм-зависимости (Waydroid, waydroid_script, ARM-трансляторы) скачиваются или вызываются при установке и сохраняют свои лицензии — в репозитории они не бандлятся.
