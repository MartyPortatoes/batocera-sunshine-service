# Batocera Sunshine Service

A Batocera user service for the official [Sunshine](https://github.com/LizardByte/Sunshine) AppImage. Based on [n2qz/batocera-service-sunshine](https://github.com/n2qz/batocera-service-sunshine), with credit to maximumentropy/n2qz. Distributed under the same CC0-1.0 license.

This project maintains the Batocera integration; Sunshine itself remains an upstream LizardByte project.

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

## Install or migrate

Download a tagged project release or clone this repository, inspect the scripts, and run them on Batocera. For an existing n2qz installation, stop the old service first:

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

Copy `sunshine-service.conf.example` to `/userdata/system/configs/sunshine-service.conf` if needed. Defaults use display `:0.0`, disable the system tray, and use `/userdata/system/extra-libs` if present. The launcher clears inherited `LD_LIBRARY_PATH`.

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
