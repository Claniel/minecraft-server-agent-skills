package demo.broken;

import org.bukkit.command.Command;
import org.bukkit.command.CommandSender;
import org.bukkit.plugin.java.JavaPlugin;

/** Test plugin that fails on purpose so the log doctor can be checked against real Paper logs. */
public final class BrokenDemo extends JavaPlugin {
    private String missing;

    @Override
    public void onEnable() {
        getServer().getScheduler().runTaskLater(this, () -> {
            throw new IllegalStateException("scheduled task failed on purpose");
        }, 40L);
    }

    @Override
    public boolean onCommand(CommandSender sender, Command command, String label, String[] args) {
        switch (command.getName()) {
            case "boom":
                return missing.isEmpty(); // NullPointerException on purpose
            case "freeze":
                long seconds = args.length > 0 ? Long.parseLong(args[0]) : 15L;
                try {
                    Thread.sleep(seconds * 1000L); // blocks the main thread on purpose
                } catch (InterruptedException e) {
                    Thread.currentThread().interrupt();
                }
                sender.sendMessage("unfrozen");
                return true;
            default:
                return false;
        }
    }
}
