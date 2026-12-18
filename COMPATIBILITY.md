# Compatibility

Initial deployment target: Batocera **43.1 x86_64 / Xorg**, Intel Core i5-12400F, NVIDIA RTX 3060 Ti, NVIDIA driver 590.48.01, Sunshine **2026.914.233613**.

The existing persistent 64-bit `libwayland-client.so.0` workaround is retained. This is a tested-machine configuration, not a blanket compatibility claim for every Batocera or GPU release.

## Wrapper upgrade reported December 17, 2026

The operator tested the `ba368dd` wrapper on Batocera 43.1 with a local updater fix for the SunshineStream release URLs. The host kept Sunshine 2026.914.233613 selected and used a [dedicated compatibility directory](README.md#migrate-shared-compatibility-libraries-if-needed) with regular files named `libwayland-client.so.0` and `libnvidia-fbc.so.1`.

- The operator reported 29 passing tests, successful stable and pinned release checks, and unchanged application settings, pairings and TLS credentials.
- After a Sunshine-only restart, the operator confirmed one instance, Xorg capture via NvFBC, H.264 and HEVC NVENC, writable input devices, discovery and an authenticated web interface.
- Boot dispatch passed with a stub AppImage in isolation. A real reboot and paired Moonlight streaming test remain outstanding for this upgrade.

## Earlier validation (November 2026)

- Ten updater integrity/failure and Linux service lifecycle tests passed on the target Batocera version; ShellCheck 0.11.0 passed locally and GitHub Actions passed on Ubuntu.
- Real Sunshine deployment: passed, using the existing persistent library workaround.
- X11 capture and H.264/HEVC NVENC initialization: passed.
- Web UI authentication endpoint reachable over LAN and Tailscale: passed before and after reboot (HTTP 401 without credentials).
- Real service stop/start cycle: passed with one Sunshine instance and the existing configuration retained.
- Automatic startup after an orderly Batocera reboot: passed, with one Sunshine instance and H.264/HEVC NVENC initialized.
- Existing paired Moonlight client: user reported that the requested video, audio, controller input, and game launch/exit checks looked good after reboot (2026-11-01).

Server checks were observed directly; the Moonlight client result was reported by the user. These results cover this machine and client setup; they are not a performance benchmark or validation of every controller mapping.
