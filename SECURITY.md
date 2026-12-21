# Security policy

## Reporting a problem

If you find a security issue in a script or in advice that a skill gives
(for example a setting that exposes RCON or the forwarding secret, or a
restore path that could write outside the server folder), please report it
privately through
[GitHub private vulnerability reporting](https://github.com/Claniel/minecraft-server-agent-skills/security/advisories/new).
Please do not open a public issue for it.

You should get an answer within a week.

## What the scripts do

* Server downloads come only from the official PaperMC and Purpur APIs and are
  checked against the published SHA-256.
* `rcon.py` and `backup.py` read the RCON password from `server.properties`
  or an environment variable, never from the command line, and never print it.
* `backup.py restore` checks every archive member before it writes anything,
  and refuses paths that leave the server folder.
* No script sends data anywhere. The only network calls are downloads from
  the official PaperMC, Purpur and Mojang servers.
