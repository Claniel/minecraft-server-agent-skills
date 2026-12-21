package demo.enablefail;

import org.bukkit.plugin.java.JavaPlugin;

/** Test plugin whose onEnable throws, like a plugin with a broken config. */
public final class EnableFail extends JavaPlugin {
    @Override
    public void onEnable() {
        String host = getConfig().getString("database.host");
        if (host == null) {
            throw new IllegalArgumentException("database.host is not set in config.yml");
        }
    }
}
