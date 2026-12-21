# Brigadier commands on Paper

Official docs: https://docs.papermc.io/paper/dev/command-api/basics/introduction/

All snippets here compile against Paper API 26.3.

## Register in onEnable

```java
getLifecycleManager().registerEventHandler(LifecycleEvents.COMMANDS, event -> {
    Commands commands = event.registrar();
    commands.register(buildHeal(), "Heal players", List.of("h"));   // node, description, aliases
    commands.register("broadcast", "Broadcast a message", new Broadcast());   // BasicCommand
});
```

Paper re-registers whatever you register here each time it is needed (for
example after a data pack reload), so keep the handler free of side effects
other than registering. The PaperMC docs prefer registering in a bootstrapper
(see below), which needs paper-plugin.yml; registering in `onEnable` is the
option for plugin.yml plugins.

## A command tree

```java
LiteralCommandNode<CommandSourceStack> buildHeal() {
    return Commands.literal("heal")
            .requires(src -> src.getSender().hasPermission("example.heal"))
            .then(Commands.argument("targets", ArgumentTypes.players())
                    .then(Commands.argument("amount", IntegerArgumentType.integer(1, 20))
                            .executes(ctx -> {
                                var resolver = ctx.getArgument("targets", PlayerSelectorArgumentResolver.class);
                                int amount = IntegerArgumentType.getInteger(ctx, "amount");
                                for (Player p : resolver.resolve(ctx.getSource())) {
                                    p.heal(amount);
                                }
                                return Command.SINGLE_SUCCESS;
                            })))
            .build();
}
```

* `.requires(...)` hides the node from players without permission, including
  in tab completion.
* `ArgumentTypes.player()` / `players()` accept names and selectors like
  `@p`. Resolve them with `resolver.resolve(ctx.getSource())`.
* Other useful types: `ArgumentTypes.world()`, `blockPosition()`,
  `itemStack()`, `blockState()`, `component()`, `uuid()`, `time()`, plus
  Brigadier's `IntegerArgumentType`, `DoubleArgumentType`, `BoolArgumentType`,
  `StringArgumentType.word()`, `string()` (quoted) and `greedyString()` (rest of
  the line).
* Return `Command.SINGLE_SUCCESS` (1) on success. Throw a
  `CommandSyntaxException` for errors the client should show in red.

## Suggestions

```java
Commands.argument("text", StringArgumentType.greedyString())
        .suggests((ctx, builder) -> {
            builder.suggest("remember to vote");
            return builder.buildFuture();
        })
```

## BasicCommand (string arguments)

```java
final class Broadcast implements BasicCommand {
    @Override
    public void execute(CommandSourceStack source, String[] args) {
        source.getSender().getServer().broadcast(Component.text(String.join(" ", args)));
    }

    @Override
    public Collection<String> suggest(CommandSourceStack source, String[] args) {
        return List.of("hello", "world");
    }

    @Override
    public String permission() {
        return "example.broadcast";
    }
}
```

Good for porting old `CommandExecutor` code quickly.

## Register from a bootstrapper (paper-plugin.yml only)

```java
public final class ExampleBootstrap implements PluginBootstrap {
    @Override
    public void bootstrap(BootstrapContext context) {
        context.getLifecycleManager().registerEventHandler(LifecycleEvents.COMMANDS,
                event -> event.registrar().register(Commands.literal("ping")
                        .executes(ctx -> {
                            ctx.getSource().getSender().sendPlainMessage("pong");
                            return Command.SINGLE_SUCCESS;
                        }).build()));
    }
}
```

According to the PaperMC docs, registering in the bootstrapper makes the
commands available to data pack functions earlier in server startup.

## Who ran it

* `ctx.getSource().getSender()`: the CommandSender (player, console, command
  block).
* `ctx.getSource().getExecutor()`: the entity after `/execute as ...`, may be
  null.
* `ctx.getSource().getLocation()`: where it runs.
