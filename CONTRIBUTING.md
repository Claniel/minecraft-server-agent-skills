# Contributing

Thanks for helping Minecraft server owners and plugin developers get better
answers from their AI agents. Fixes, new facts and new skills are welcome.

## The one rule: verify it

Every version number, default value, command and error message in a skill
must be checked, not remembered. Good sources, in order:

1. A real server or proxy run (paste the log lines in your pull request).
2. The official docs: [PaperMC docs](https://docs.papermc.io/), the
   [Minecraft Wiki](https://minecraft.wiki/), the
   [LuckPerms wiki](https://luckperms.net/wiki/Home),
   [spark docs](https://spark.lucko.me/docs/).
3. The official APIs: `https://fill.papermc.io/v3/projects/paper`,
   `https://api.purpurmc.org/v2/purpur`, Mojang's version manifest.

If something changed between versions, say which version it applies to.

## Layout

```
skills/<skill-name>/SKILL.md         instructions the agent reads first (under 500 lines)
skills/<skill-name>/references/      longer docs the agent opens when needed
skills/<skill-name>/scripts/         Python 3.9+ standard library scripts, or POSIX shell
skills/<skill-name>/assets/          templates and examples
tests/unit/                          unit tests for every script
tests/fixtures/                      real or realistic logs, configs and packs
```

The folder name must equal `name:` in the frontmatter. Keep the
`description:` specific: say what the skill does and when to use it, with the
words people actually type ("lag", "crash", "won't start").

## Before you open a pull request

```bash
python3 tools/lint_skills.py
python3 -m unittest discover -s tests/unit
```

The CI workflow then starts real Paper, Folia and Velocity servers, builds the
plugin template, and runs LuckPerms and the backup scripts against them. A
pull request needs a green CI run.

## Writing style

* Plain English, short sentences, concrete commands.
* No em dashes or en dashes (the linter checks this).
* Scripts must never print or log passwords, RCON secrets or forwarding secrets.
* Do not name real server networks or private hosts in examples; use
  `example.com`, `lobby`, `survival` and so on.
