# Runs once after every (re)load, through #minecraft:load
scoreboard objectives add example.timer dummy
scoreboard players set #ticks example.timer 0
say [example] data pack loaded
