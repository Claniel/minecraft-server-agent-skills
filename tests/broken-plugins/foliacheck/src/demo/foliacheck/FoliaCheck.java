package demo.foliacheck;

import org.bukkit.plugin.java.JavaPlugin;

/** Logs what happens when a plugin uses the old BukkitScheduler. Used on Folia in CI. */
public final class FoliaCheck extends JavaPlugin {
    @Override
    public void onEnable() {
        try {
            getServer().getScheduler().runTask(this, () -> getLogger().info("BukkitScheduler task ran"));
            getLogger().info("BukkitScheduler accepted the task");
        } catch (RuntimeException e) {
            getLogger().info("BukkitScheduler threw " + e.getClass().getName());
        }
        getServer().getGlobalRegionScheduler().run(this, task -> getLogger().info("GlobalRegionScheduler task ran"));
    }
}
