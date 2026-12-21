package com.example.exampleplugin;

import com.mojang.brigadier.Command;
import com.mojang.brigadier.context.CommandContext;
import com.mojang.brigadier.exceptions.CommandSyntaxException;
import com.mojang.brigadier.tree.LiteralCommandNode;
import io.papermc.paper.command.brigadier.CommandSourceStack;
import io.papermc.paper.command.brigadier.Commands;
import io.papermc.paper.command.brigadier.argument.ArgumentTypes;
import io.papermc.paper.command.brigadier.argument.resolvers.selector.PlayerSelectorArgumentResolver;
import org.bukkit.command.CommandSender;
import org.bukkit.entity.Player;

/** /example hello [player] and /example reload, built as a Brigadier tree. */
final class ExampleCommand {
    private ExampleCommand() {
    }

    static LiteralCommandNode<CommandSourceStack> create(ExamplePlugin plugin) {
        return Commands.literal("example")
                .then(Commands.literal("hello")
                        .requires(source -> source.getSender().hasPermission("example.hello"))
                        .executes(ctx -> greet(plugin, ctx.getSource().getSender(), ctx.getSource().getSender()))
                        .then(Commands.argument("target", ArgumentTypes.player())
                                .requires(source -> source.getSender().hasPermission("example.hello.others"))
                                .executes(ctx -> greet(plugin, ctx.getSource().getSender(), target(ctx)))))
                .then(Commands.literal("reload")
                        .requires(source -> source.getSender().hasPermission("example.reload"))
                        .executes(ctx -> {
                            plugin.reload();
                            ctx.getSource().getSender().sendRichMessage("<green>ExamplePlugin config reloaded.");
                            return Command.SINGLE_SUCCESS;
                        }))
                .build();
    }

    private static Player target(CommandContext<CommandSourceStack> ctx) throws CommandSyntaxException {
        PlayerSelectorArgumentResolver resolver = ctx.getArgument("target", PlayerSelectorArgumentResolver.class);
        return resolver.resolve(ctx.getSource()).getFirst();
    }

    private static int greet(ExamplePlugin plugin, CommandSender from, CommandSender to) {
        to.sendMessage(plugin.message("greeting", to.getName()));
        if (from != to) {
            from.sendRichMessage("<gray>Greeted " + to.getName() + ".");
        }
        return Command.SINGLE_SUCCESS;
    }
}
