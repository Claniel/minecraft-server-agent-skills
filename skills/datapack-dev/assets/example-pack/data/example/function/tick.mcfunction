# Runs every game tick, through #minecraft:tick. Keep it cheap.
scoreboard players add #ticks example.timer 1
execute if score #ticks example.timer matches 1200.. run function example:every_minute
