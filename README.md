# Minecraft Server Agent Skills for Claude Code, Codex, Cursor and Gemini CLI

**Eight tested Agent Skills that teach your AI coding agent to set up, fix and develop for Minecraft Java servers: Paper, Purpur, Folia, Velocity, LuckPerms, spark, data packs and backups.**

[![CI](https://github.com/Claniel/minecraft-server-agent-skills/actions/workflows/ci.yml/badge.svg)](https://github.com/Claniel/minecraft-server-agent-skills/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/Claniel/minecraft-server-agent-skills)](https://github.com/Claniel/minecraft-server-agent-skills/releases)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
![Minecraft 26.x and 1.21.x](https://img.shields.io/badge/Minecraft-26.x%20%7C%201.21.x-62b47a)

Ask your agent "why does my server lag?" or "make me a Paper plugin with a
/heal command" and it follows a checked procedure instead of guessing from old
forum posts. Every skill is a plain `SKILL.md` folder in the open
[Agent Skills](https://agentskills.io) format, with small Python scripts that
need nothing but the standard library.

![The crash log doctor reading a real Paper 26.3 log](docs/demo.svg)

*Real output: `log_doctor.py` on a log from Paper 26.3 with deliberately broken test plugins.*

## Install

**Claude Code** (plugin marketplace):

```
/plugin marketplace add Claniel/minecraft-server-agent-skills
/plugin install minecraft-server@minecraft-server-agent-skills
```

**Any agent** with the [skills CLI](https://github.com/vercel-labs/skills) (Codex, Cursor, Gemini CLI, Antigravity CLI, Claude Code and many more):

```bash
npx skills add Claniel/minecraft-server-agent-skills
```

<details>
<summary><b>OpenAI Codex</b></summary>

```bash
npx skills add Claniel/minecraft-server-agent-skills -a codex -g     # into ~/.agents/skills
```

Codex reads skills from `.agents/skills` in your project and `~/.agents/skills`.
Inside Codex you can also ask `$skill-installer` to install one folder, for
example `https://github.com/Claniel/minecraft-server-agent-skills/tree/main/skills/server-lag-fix`.
Use a skill with `$server-lag-fix` or pick it from `/skills`.
</details>

<details>
<summary><b>Gemini CLI and Antigravity CLI</b></summary>

```bash
gemini skills install https://github.com/Claniel/minecraft-server-agent-skills.git --path skills
gemini skills list
```

Antigravity CLI, which follows Gemini CLI, reads `.agents/skills` too:
`npx skills add Claniel/minecraft-server-agent-skills -a antigravity-cli`.
</details>

<details>
<summary><b>Cursor</b></summary>

```bash
npx skills add Claniel/minecraft-server-agent-skills -a cursor          # project: .agents/skills
npx skills add Claniel/minecraft-server-agent-skills -a cursor -g       # all projects
```

Cursor also picks up skills in `.cursor/skills/`.
</details>

<details>
<summary><b>By hand (any tool that reads SKILL.md folders)</b></summary>

```bash
git clone https://github.com/Claniel/minecraft-server-agent-skills.git
cp -r minecraft-server-agent-skills/skills/* ~/.agents/skills/      # or .claude/skills, .cursor/skills ...
```
</details>

The install commands for Claude Code, the skills CLI and Gemini CLI run in CI on every change.

## The skills

| Skill | What it does | Try asking |
|-------|--------------|------------|
| [paper-server-setup](skills/paper-server-setup/SKILL.md) | Downloads Paper, Purpur, Folia or Velocity from the official API with checksum check, picks the right Java, writes a start script with the PaperMC recommended JVM flags and memory sizing, systemd and Docker files, firewall notes | "Set up a Paper server on my 8 GB VPS" |
| [server-lag-fix](skills/server-lag-fix/SKILL.md) | Reads spark reports and server configs, flags risky values in `server.properties`, `bukkit.yml`, `spigot.yml` and Paper configs, finds the chunks full of entities | "My TPS drops to 15 in the evening, here is my spark link" |
| [crash-log-doctor](skills/crash-log-doctor/SKILL.md) | Reads `latest.log`, crash reports and `hs_err` files, names the plugin or mod at fault and the fix (Paper, Velocity, Fabric, NeoForge) | "My server will not start, here is the log" |
| [paper-plugin-dev](skills/paper-plugin-dev/SKILL.md) | Gradle Kotlin DSL plugin template for Paper 26.x and 1.21.x with Brigadier commands, events, config, permissions and Folia-safe schedulers | "Make a Paper plugin with a /heal command for moderators" |
| [datapack-dev](skills/datapack-dev/SKILL.md) | `pack.mcmeta` formats for 1.21 to 26.4, functions, predicates, loot tables, tags, the 26.3 syntax change, a linter and a vanilla file extractor | "Why does my data pack say Unknown function?" |
| [velocity-proxy-setup](skills/velocity-proxy-setup/SKILL.md) | Velocity with modern forwarding, backend settings, a config checker, BungeeCord and Waterfall migration | "Connect my lobby and survival servers with Velocity" |
| [luckperms-permissions](skills/luckperms-permissions/SKILL.md) | Groups, tracks, contexts, prefixes, verbose, networks and a tested starter rank setup with EssentialsX style basics | "Give my moderators /kick and /ban but not op" |
| [world-backup-restore](skills/world-backup-restore/SKILL.md) | Safe live backups with `save-off` and `save-all flush` over RCON, retention, scheduled backups, full and single region restores | "Back up my world every 6 hours" |

Each skill folder has its own scripts and references, so you can install only
the ones you need.

## Example: fix server lag with spark

```text
$ python3 skills/server-lag-fix/scripts/lag_doctor.py --spark spark.json --min-severity warn
Lag doctor: spark sampler from Paper 26.3-277-1f0289c (MC: 26.3)
TPS (1m): 17.4   MSPT mean: 57.3 ms   95th percentile: 96.8 ms
Entities loaded: 9240 (top: minecraft:chicken 2100, minecraft:item 1350, minecraft:cow 640, ...)
Busiest chunks:
  world chunk -12,40 (block -184 ~ 648): 612 entities
  world chunk 3,5 (block 56 ~ 88): 74 entities

HIGH  spark: mspt.mean = 57.3
      Average tick takes more than 50 ms, so the server cannot hold 20 TPS.
      Fix: Reduce simulation-distance and entity counts first, then look at plugins in the spark tree.
WARN  jvm: G1 Old Generation = 2
      Full (old generation) garbage collections happened. They pause the whole server.
      Fix: The heap is too small or something leaks memory. Take /spark heapsummary.
WARN  spark: hot chunk = 612 entities
      Chunk -12,40 in world holds 612 entities (minecraft:chicken 590, minecraft:item 22).
      Fix: Go there (world 'world'): /tp @s -184 ~ 648
...
2 high, 5 warnings, 0 tips. Change one thing at a time, restart, and measure again with /spark tps.
```

Shortened output for the example spark report in `tests/fixtures/spark/`. Get the JSON of your own report by adding `?raw=1` to the spark viewer link.

## What is tested

Nothing here is copied from memory. Versions, defaults and messages were
checked against the official APIs and docs and against real servers, and CI
checks them again on every change and every week:

* **Real servers:** the latest stable Paper (26.3), Paper 1.21.11 and Folia
  are downloaded with the setup skill, started headless with its `start.sh`,
  sent console commands, and stopped cleanly. The EULA is accepted only for
  these test servers.
* **Plugin template:** compiled against Paper API 26.3 (Java 25), 1.21.11
  (Java 21) and with paperweight-userdev, then loaded on the servers above
  where `/example hello` and `/example reload` must answer.
* **Data pack:** the example pack is loaded on 26.3 and 1.21.11, its self
  test runs and its loot table must drop exactly 3 bread on both (new syntax
  on 26.3, overlay with the old syntax on 1.21.11).
* **Crash doctor:** broken test plugins (missing dependency, bad plugin.yml,
  wrong Java, exception in onEnable, a command that throws, a task that
  throws, a plugin that freezes the server) run on a real server, and the log
  doctor must name every culprit.
* **Velocity:** a small test client joins a Paper backend through Velocity
  with modern forwarding; a wrong secret, a backend left in online mode and a
  direct join must fail with the messages the skill documents.
* **LuckPerms:** the starter rank file runs on a real server, a test player
  joins, and permission checks must resolve through the ranks.
* **Backups:** a live backup over RCON while the server runs, then a restore
  and a restart.
* **Unit tests** for every script (Python 3.9 and 3.13), and a linter for
  every `SKILL.md` (frontmatter, length limits, links).

## FAQ

### How do I fix Minecraft server lag?

Measure first: `/spark tps` and a `/spark profiler` for 5 minutes during the
lag. Most lag comes from too many entities (mob farms, item piles), a high
`simulation-distance`, or one plugin doing heavy work on the main thread.
Lower `simulation-distance` to around 6, find the entity heavy chunks, and
check the plugins at the top of the spark report. The
[server-lag-fix](skills/server-lag-fix/SKILL.md) skill walks through it and
its script flags risky settings for you.

### Why does my Minecraft server crash on startup?

The usual reasons: the EULA is not accepted, the Java version is too old
(Minecraft 26.x needs Java 25, 1.21.x needs Java 21), the port is already in
use by another server, a plugin is made for a different version, or a broken
data pack. Read `logs/latest.log` from the first `ERROR` line; the
[crash-log-doctor](skills/crash-log-doctor/SKILL.md) script finds these for
you and names the plugin responsible.

### How do I make a Paper plugin?

Copy the template in
[skills/paper-plugin-dev/assets/plugin-template](skills/paper-plugin-dev/assets/plugin-template),
run `./gradlew build`, and put the jar from `build/libs/` into your server's
`plugins/` folder. `./gradlew runServer` starts a test server with the plugin.
The [paper-plugin-dev](skills/paper-plugin-dev/SKILL.md) skill explains
commands, events, config, permissions and Folia support.

### Which Java version does my Minecraft server need?

Java 25 for Minecraft 26.1 and newer, Java 21 for 1.20.5 to 1.21.11, Java 17
for 1.18 to 1.20.4. The setup script reads the exact minimum from the PaperMC
API.

### How do I back up a Minecraft server while it is running?

Run `save-off`, then `save-all flush`, copy the world, then `save-on`. The
[world-backup-restore](skills/world-backup-restore/SKILL.md) script does that
over RCON and always turns saving back on, even if the copy fails.

### Do the scripts need anything installed?

Python 3.9 or newer, no packages. The server downloads need internet access;
everything else works offline. The plugin template needs a JDK (Gradle comes
with it).

### Does this work with Spigot, Fabric or NeoForge?

Most server advice applies to Spigot and Purpur too. The crash doctor reads
Fabric and NeoForge crash reports and mod loading errors. Plugin development
targets Paper.

## Related projects

- [Minecraft Server Optimization Guide, measured](https://github.com/Claniel/minecraft-server-optimization):
  the Paper, Purpur, Spigot and Leaf settings that the lag fix skill suggests,
  measured on real servers with simulated players where CI can measure them, plus a
  [config helper](https://claniel.github.io/minecraft-server-optimization/config-helper/)
  and a [JVM flags calculator](https://claniel.github.io/minecraft-server-optimization/jvm-flags/).
  Its [recommendations.json](https://github.com/Claniel/minecraft-server-optimization/blob/main/data/recommendations.json)
  and [plugin-profiles.json](https://github.com/Claniel/minecraft-server-optimization/blob/main/data/plugin-profiles.json)
  are machine readable for tools and agents.

## Contributing

Corrections and new skills are welcome, especially with a link to official
docs or a log that shows the behavior. See [CONTRIBUTING.md](CONTRIBUTING.md).
Run `python3 tools/lint_skills.py` and `python3 -m unittest discover -s tests/unit`
before opening a pull request.

Minecraft is a trademark of Mojang Synergies AB. This project is not affiliated
with Mojang, Microsoft or PaperMC.

## License

[MIT](LICENSE)
