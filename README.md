# Batocera Sunshine Service

A Batocera user service for the official [Sunshine](https://github.com/SunshineStream/Sunshine) AppImage. Based on [n2qz/batocera-service-sunshine](https://github.com/n2qz/batocera-service-sunshine), with credit to maximumentropy/n2qz. Distributed under the same CC0-1.0 license.

This project maintains the Batocera integration. Sunshine is maintained separately by the upstream project.

## Features

- Offline boot: the service starts a locally installed, version-pinned AppImage.
- Explicit updates from official GitHub releases, with architecture selection, published SHA-256 verification, and atomic activation.
- Current versioned and older `sunshine.AppImage` asset names are recognized. Releases without a published digest are refused.
- Persistent configuration, applications, credentials, and Moonlight pairings.
- An optional compatibility-library directory, without replacing system libraries.
- Idempotent startup, process-group shutdown, PID reuse protection, and startup log rotation.

## Requirements

Batocera x86_64 using Xorg, Bash, Python 3.9+, `flock`, and the standard Linux process tools. ARM and Wayland hosting are outside the initial support scope.

The service runs as root, as Batocera user services normally do. Protect the whole installation, including the AppImage and updater. [Batocera security guidance](https://wiki.batocera.org/security) explains how to enable Enforce Security and restrict Samba access. Disable sharing when unnecessary. Anyone who can write userdata as root can replace the service itself, bypassing local permission checks.

## Before installing or upgrading

Run these steps as root from the unpacked, inspected source directory. **Leave the old service running during preparation.** For a fresh install, skip the backup. For an existing installation, save the scripts, launcher configuration and current AppImage selection **before editing anything**. Keep the printed backup path private.

```bash
(
    set -eu
    umask 077
    cd /userdata/system
    backup=$(mktemp -d .sunshine-backup.XXXXXX)
    if [ -d bin ]; then
        exec 9>>bin/.sunshine-update.lock
        flock -x 9
    fi
    for file in services/sunshine bin/sunshine-update configs/sunshine-service.conf; do
        if [ -L "$file" ]; then echo "Inspect link before proceeding: $file" >&2; exit 1; fi
        if [ -f "$file" ]; then cp -p "$file" "$backup/"; fi
    done
    if [ -L bin/sunshine-service-current ]; then
        readlink bin/sunshine-service-current > "$backup/selector"
    fi
    echo "Backup: $PWD/$backup"
)
```

### Migrate shared compatibility libraries if needed

Skip this step if the host needs no extra libraries and the default `extra-libs` directory is absent or passes validation. The launcher rejects symlinks anywhere in its library directory. Leave shared files and links intact. If the default directory contains links, point Sunshine to a separate private directory, empty if no libraries are needed.

The following example is specific to a Batocera 43.1 machine with NVIDIA driver 590.48.01. **Only copy libraries already required by your host.** Confirm the trusted, 64-bit source files match your installed versions. Adjust the versioned source names as needed and keep the exact loader names on the right. Use a fresh directory.

```bash
(
    set -eu
    cd /userdata/system
    mkdir -m 0700 sunshine-compat-libs
    install -m 0644 extra-libs/libwayland-client.so.0.21.0 sunshine-compat-libs/libwayland-client.so.0
    cmp extra-libs/libwayland-client.so.0.21.0 sunshine-compat-libs/libwayland-client.so.0
    install -m 0644 extra-libs/libnvidia-fbc.so.590.48.01 sunshine-compat-libs/libnvidia-fbc.so.1
    cmp extra-libs/libnvidia-fbc.so.590.48.01 sunshine-compat-libs/libnvidia-fbc.so.1
)
```

Create or edit `/userdata/system/configs/sunshine-service.conf` as a regular, root-owned file with mode `0600`. Preserve other supported [literal settings](#configuration-and-compatibility-libraries). Set the library path once:

```ini
SUNSHINE_LIBRARY_PATH=/userdata/system/sunshine-compat-libs
```

### Check before stopping Sunshine

Run `./sunshine check` from the **new source directory** while the old service is still running. This offline check validates the launcher configuration, library tree and log paths. Resolve any error before proceeding. It does not verify the AppImage or test streaming.

Wait until games and streams are idle before stopping or restarting Sunshine. Check active connections and recent disconnect events if a disconnected Desktop session still reports `BUSY`. Choose **one** of the following paths.

## Upgrade only the wrapper and updater

Use this path for an existing installation with the managed `bin/sunshine-service-current` selector and no custom `SUNSHINE_APPIMAGE` override. Skip the full installer. Confirm that the backup above contains both scripts and the selector record. Check the selected file against the publisher's size and SHA-256 for its exact release.

The example below is pinned to the [v2026.914.233613 x86_64 AppImage](https://api.github.com/repos/SunshineStream/Sunshine/releases/tags/v2026.914.233613). For a different release, substitute its published size and digest. The block takes the updater lock and stages each script on the destination filesystem. Each rename is atomic, so if the second fails, restore both scripts before restarting.

```bash
(
    set -eu
    umask 077
    root=/userdata/system
    exec 9>>"$root/bin/.sunshine-update.lock"
    flock -x 9
    ./sunshine check
    image="$root/bin/sunshine-service-current"
    test -L "$image" && test -f "$image" && test -x "$image" || exit 1
    test "$(stat -Lc %s "$image")" = 43883000
    echo "6f80297a853bcf8cda114ff131b5c0a8c9a4d96a2a9c3dee1f04c39c54206846  $image" | sha256sum -c -
    wrapper=$(mktemp "$root/services/.sunshine.XXXXXX")
    updater=$(mktemp "$root/bin/.sunshine-update.XXXXXX")
    install -m 0755 ./sunshine "$wrapper"
    install -m 0755 ./sunshine-update "$updater"
    mv -f "$wrapper" "$root/services/sunshine"
    mv -f "$updater" "$root/bin/sunshine-update"
)
```

After success, compare `readlink /userdata/system/bin/sunshine-service-current` with the saved selector. Restart only Sunshine with `/userdata/system/services/sunshine restart`, then [verify service and streaming](#troubleshooting). The procedure leaves the selected image, rollback history and `/userdata/system/.config/sunshine` (apps, pairings and credentials) untouched.

**Wrapper recovery:** Stop Sunshine when idle. Under the same updater lock, stage and rename the backed-up `sunshine` and `sunshine-update` as above. Restore the original launcher configuration with mode `0600`, or move the new override file aside if there was no previous file. Start Sunshine again. The updater's `--rollback` switches AppImages only.

## Full install or migration

Use this path for a new installation, migration from n2qz, or an intentional AppImage selection change. Skip the stop command on a fresh installation.

```bash
batocera-services stop sunshine
bash install.sh 2026.914.233613
batocera-services enable sunshine
batocera-services start sunshine
```

The installer verifies the AppImage before replacing the service. It keeps existing Sunshine data under `/userdata/system/.config/sunshine` and installs the updater under `/userdata/system/bin`. The original AppImage is not removed.

For a new installation, enable **Sunshine** under **System Settings → Services**, then open `https://<batocera-address>:47990` and follow the upstream pairing instructions.

## Manual updates

```bash
# Inspect the latest stable release without installing:
/userdata/system/bin/sunshine-update --check

# Download a pinned release without changing the active version:
/userdata/system/bin/sunshine-update 2026.914.233613

# Select a verified release and restart the service explicitly:
/userdata/system/bin/sunshine-update 2026.914.233613 --activate --restart

# Or explicitly select the latest stable release:
/userdata/system/bin/sunshine-update stable --activate --restart
```

Boot and status checks never contact GitHub. Updates do not select prereleases automatically. A failed download or checksum leaves the selected AppImage unchanged. Existing verified downloads can be reused, although resolving release metadata still requires GitHub access.

New downloads include both the release version and the SHA-256 digest in their filenames. This keeps reused asset names and republished builds separate. Cached files are checked in 1 MiB chunks. If a digest-named file fails verification, inspect it and move it aside before retrying. Old images stay on disk for recovery.

### Recovery and notices

```bash
# Check GitHub once and print a notice if a newer stable version is available
/userdata/system/bin/sunshine-update --notify

# Select the previous local image for the next start, without contacting GitHub
/userdata/system/bin/sunshine-update --rollback

# Alternatively, switch back and restart immediately
/userdata/system/bin/sunshine-update --rollback --restart
```

- Each successful change of selection records one previous image and its local checksum in `bin/.sunshine-previous`. Running rollback twice switches back again. Keep both images. An existing installation needs a change of selection before rollback is available. The checksum detects changes since selection and cannot establish the upstream origin of an older installation.
- If the updater's restart fails, it restores the previous selection, attempts to restart that image when available and returns an error even when recovery succeeds. A failed first activation with restart leaves no selection. A plain service start or a failure after the one-second startup check does not trigger recovery. Verify streaming separately.
- Notices compare the selected version with the latest stable tag. An unknown or missing selection gets an informational message. No scheduled checks, downloads of new binaries or automatic installs occur with `--notify`.
- These operations manage `bin/sunshine-service-current`. A custom `SUNSHINE_APPIMAGE` overrides what the service actually launches.

## Configuration and compatibility libraries

For a new configuration, install `sunshine-service.conf.example` as `/userdata/system/configs/sunshine-service.conf` with mode `0600`. Defaults use display `:0.0`, disable the system tray, and use `/userdata/system/extra-libs` if present. The launcher clears inherited `LD_LIBRARY_PATH`.

Before upgrading, review existing files. Keep only the five settings shown in the example, one literal assignment per line. Simple quotes and a leading `$ROOT/` or `${ROOT}/` are supported. Remove shell commands and put comments on separate lines. Keep the configuration root-owned with mode 600. Use absolute paths. The PID file override is environment-only.

Keep configuration, libraries and logs under root-owned directories without group or other write access. Use one dedicated library directory containing real files, including the required library under its exact loader filename. Links and writable library entries are rejected. Existing logs must be regular, single-link files without group or other write access. Startup sets log permissions to 600. Filesystems that cannot enforce these restrictions may fail validation. Run `./sunshine check` before installing to validate these settings offline. Stop and status remain available when validation fails.

Some Batocera 43.1 installations need a compatible **64-bit** `libwayland-client.so.0` even when capturing Xorg. Supply it from a trusted, license-compliant distribution in a persistent directory and configure `SUNSHINE_LIBRARY_PATH`. This repository does not bundle that library or install arbitrary system packages. Recheck ABI compatibility after OS or Sunshine updates.

Before a fresh start, the service moves a log of at least 10 MiB to `sunshine.log.1`, replacing the previous archive. Set `SUNSHINE_LOG_MAX_BYTES=0` to disable rotation. Logs can grow beyond this threshold during a running session.

## Troubleshooting

```bash
/userdata/system/bin/sunshine-update --diagnose
batocera-services status sunshine
tail -100 /userdata/system/logs/sunshine.log
```

- Offline diagnostics check required commands, the configured executable, the local X11 socket, input device access and encoder messages in the last 500 log lines (up to 1 MiB). Missing commands or executable give a nonzero exit. Display, input and encoder hints are advisory and may reflect a previous session.
- Stop waits up to about ten seconds for the process group. If children remain, it reports failure and blocks a duplicate start. Inspect the remaining processes before retrying.
- A running process or reachable web UI does not prove streaming works. Check hardware encoder detection, video, audio, controllers, and game launch/exit with Moonlight.
- Recent Sunshine releases changed virtual input. Check `/dev/uhid`, `/dev/uinput`, and controller mappings if input changes after an update.
- On supported NVIDIA hardware, expect H.264 and/or HEVC NVENC. Unsupported AV1 probing is not by itself a failure.
- Keep Sunshine's Web UI authentication enabled. Do not post credentials, pairing state, or unredacted configuration/logs in issues.
- Configuration and pairing state stay in userdata, but OS updates can still change libraries, drivers, and input support. Test again after reboot.

## Remove the integration

Stop and disable the service, then remove only its service script and updater:

```bash
batocera-services stop sunshine
batocera-services disable sunshine
rm /userdata/system/services/sunshine /userdata/system/bin/sunshine-update
```

Sunshine configuration, pairings, downloaded AppImages, logs, and optional compatibility libraries remain available for deliberate manual cleanup.

## Development

```bash
bash -n sunshine && bash -n install.sh
shellcheck sunshine install.sh
python3 -m unittest discover -s tests -v
```

The service lifecycle tests run on Linux; updater tests also run on macOS. GitHub Actions runs both on Ubuntu. Test fixtures use temporary directories and mock downloads; they do not operate the installed Sunshine service.

Live compatibility results are recorded in [COMPATIBILITY.md](COMPATIBILITY.md). Further Batocera versions and GPU combinations require their own validation.
