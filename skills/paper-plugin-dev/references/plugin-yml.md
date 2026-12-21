# plugin.yml, paper-plugin.yml and paperweight

Official docs: https://docs.papermc.io/paper/dev/plugin-yml/ and
https://docs.papermc.io/paper/dev/getting-started/paper-plugins/

## plugin.yml

```yaml
name: ExamplePlugin              # letters, digits, underscore, dash, period
version: '1.0.0'
main: com.example.exampleplugin.ExamplePlugin
description: What it does
api-version: '26.3'              # oldest server version you support (1.13 up to 26.3 are valid)
author: YourName
website: https://example.com
load: POSTWORLD                  # or STARTUP (before worlds load)
depend: [Vault]                  # required plugins, loaded before yours
softdepend: [PlaceholderAPI]     # optional plugins, loaded before yours if present
loadbefore: [SomeOtherPlugin]
folia-supported: true            # only if all scheduling is region aware
libraries:                       # downloaded from Maven Central at startup
  - com.zaxxer:HikariCP:7.1.0
permissions:
  example.admin:
    description: Everything
    default: op                  # true, false, op, not op
    children:
      example.reload: true
  example.reload:
    default: op
```

* Quote versions (`'26.3'`), otherwise YAML may read `1.20` as the number 1.2.
* A server older than `api-version` refuses the plugin with
  `Unsupported API version`.
* `commands:` still works for `getCommand(...)` style commands, but new code
  should register Brigadier commands in code (see commands.md).
* The template fills `version`, `description` and `api-version` from Gradle
  (`processResources` in `build.gradle.kts`).

## paper-plugin.yml (experimental)

```yaml
name: ExamplePlugin
version: '1.0.0'
main: com.example.exampleplugin.ExamplePlugin
description: What it does
api-version: '26.3'
bootstrapper: com.example.exampleplugin.ExampleBootstrap   # optional, implements PluginBootstrap
loader: com.example.exampleplugin.ExampleLoader            # optional, implements PluginLoader
folia-supported: true
dependencies:
  server:
    LuckPerms:
      load: BEFORE          # BEFORE, AFTER or OMIT
      required: false       # default true
      join-classpath: true  # access its classes; default true
  bootstrap:
    SomeLibraryPlugin:
      load: BEFORE
permissions:
  example.reload:
    default: op
```

Differences that bite:

* No `commands:` field. Register Brigadier commands in the bootstrapper or in
  `onEnable` (see commands.md).
* Load order comes only from `dependencies`. `depend` and `softdepend` do
  nothing here.
* Paper plugins do not resolve dependency cycles; a cycle stops the server.
* Classloaders are isolated. Other plugins cannot see your classes, and you
  only see plugins you list with `join-classpath: true`.
* A jar can contain both files. Paper uses `paper-plugin.yml`, Spigot only
  reads `plugin.yml`.
* The loader class can add libraries at runtime (`MavenLibraryResolver`).
  Paper asks you to use its Maven Central mirror, not Central directly.

## paperweight-userdev (server internals)

Use it only when the API cannot do what you need. Code against internals
breaks with every Minecraft update.

```kotlin
plugins {
    java
    id("io.papermc.paperweight.userdev") version "2.0.0-beta.24"
}

dependencies {
    paperweight.paperDevBundle("26.3.build.+")      // replaces the paper-api dependency
}
```

Notes:

* Since 1.20.5 Paper runs with Mojang mappings, and from 26.1 Minecraft ships
  without obfuscation, so no reobfuscation step is needed. Ignore old guides
  that use `reobfJar` for current versions.
* The first build downloads and sets up the dev bundle, which takes a while.
* Import from `net.minecraft...` and `org.bukkit.craftbukkit...`. In the
  template there is no internal code on purpose.
* Mark your plugin as supporting only the exact versions you built for.
