# Changelog

All notable changes to this project are listed here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and versions follow
[Semantic Versioning](https://semver.org/).

## [1.0.0] - 2026-12-21

First release, with eight skills checked against Paper 26.3, Paper 1.21.11,
Folia 26.3, Velocity 4.4.1 and LuckPerms 5.5.

### Added

- `paper-server-setup`: download Paper, Purpur, Folia or Velocity from the
  official APIs with checksum check, start script with the PaperMC JVM flags
  and memory sizing, systemd and Docker files, firewall notes.
- `server-lag-fix`: spark report reading, risky settings checker for
  `server.properties`, `bukkit.yml`, `spigot.yml` and the Paper configs.
- `crash-log-doctor`: log and crash report analyzer that names the plugin or
  mod at fault, for Paper, Folia, Velocity, Fabric and NeoForge.
- `paper-plugin-dev`: Gradle Kotlin DSL plugin template with Brigadier
  commands, events, config, permissions and Folia schedulers.
- `datapack-dev`: pack formats for 1.21 to 26.4, the 26.3 syntax change, a
  data pack linter, a vanilla data extractor and an example pack.
- `velocity-proxy-setup`: modern forwarding, a config checker and BungeeCord
  migration notes.
- `luckperms-permissions`: groups, tracks, contexts and a tested starter rank
  setup.
- `world-backup-restore`: live backups over RCON, retention, scheduled
  backups and restores.
- Claude Code plugin marketplace, and install support for Codex, Cursor,
  Gemini CLI and other Agent Skills tools.
- CI that runs real servers, the plugin template build, a Velocity login test,
  LuckPerms and a live backup on every change.

[1.0.0]: https://github.com/Claniel/minecraft-server-agent-skills/releases/tag/v1.0.0
