package com.example.exampleplugin;

import io.papermc.paper.plugin.lifecycle.event.types.LifecycleEvents;
import io.papermc.paper.threadedregions.scheduler.ScheduledTask;
import java.util.List;
import java.util.concurrent.TimeUnit;
import net.kyori.adventure.text.Component;
import net.kyori.adventure.text.minimessage.MiniMessage;
import net.kyori.adventure.text.minimessage.tag.resolver.Placeholder;
import org.bukkit.plugin.java.JavaPlugin;

public final class ExamplePlugin extends JavaPlugin {
    private final MiniMessage miniMessage = MiniMessage.miniMessage();
    private ScheduledTask tipTask;

    @Override
    public void onEnable() {
        saveDefaultConfig();

        // Brigadier commands through Paper's lifecycle API. They also show up in
        // the client's command suggestions with proper argument types.
        getLifecycleManager().registerEventHandler(LifecycleEvents.COMMANDS, event ->
                event.registrar().register(ExampleCommand.create(this), "Example plugin commands", List.of("ex")));

        getServer().getPluginManager().registerEvents(new JoinListener(this), this);
        scheduleTip();
        getLogger().info("ExamplePlugin enabled");
    }

    @Override
    public void onDisable() {
        if (tipTask != null) {
            tipTask.cancel();
        }
    }

    /** Re-read config.yml and restart the repeating task. */
    public void reload() {
        reloadConfig();
        if (tipTask != null) {
            tipTask.cancel();
        }
        scheduleTip();
    }

    private void scheduleTip() {
        long minutes = getConfig().getLong("tip-interval-minutes", 10);
        if (minutes <= 0) {
            tipTask = null;
            return;
        }
        // The global region scheduler works on Paper and on Folia. Broadcasting is
        // not tied to any region, so this is the right scheduler for it.
        tipTask = getServer().getGlobalRegionScheduler().runAtFixedRate(this,
                task -> getServer().broadcast(message("tip", null)),
                minutes * 60 * 20, minutes * 60 * 20);
    }

    /** Render a MiniMessage string from config.yml, with an optional <player> placeholder. */
    public Component message(String key, String playerName) {
        String raw = getConfig().getString(key, "");
        if (playerName == null) {
            return miniMessage.deserialize(raw);
        }
        return miniMessage.deserialize(raw, Placeholder.unparsed("player", playerName));
    }

    /** Folia safe delay: runs on the thread that owns the player, wherever they are. */
    public void later(org.bukkit.entity.Player player, Runnable action, long delay, TimeUnit unit) {
        long ticks = Math.max(1, unit.toMillis(delay) / 50);
        player.getScheduler().runDelayed(this, task -> action.run(), null, ticks);
    }
}
