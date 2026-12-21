package com.example.exampleplugin;

import java.util.concurrent.TimeUnit;
import org.bukkit.event.EventHandler;
import org.bukkit.event.EventPriority;
import org.bukkit.event.Listener;
import org.bukkit.event.player.PlayerJoinEvent;

final class JoinListener implements Listener {
    private final ExamplePlugin plugin;

    JoinListener(ExamplePlugin plugin) {
        this.plugin = plugin;
    }

    @EventHandler(priority = EventPriority.MONITOR, ignoreCancelled = true)
    public void onJoin(PlayerJoinEvent event) {
        var player = event.getPlayer();
        // Send the welcome a second after joining, on the player's own scheduler (Folia safe).
        plugin.later(player, () -> player.sendMessage(plugin.message("join-message", player.getName())), 1, TimeUnit.SECONDS);
    }
}
