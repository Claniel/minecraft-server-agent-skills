# Run from the console: function example:selftest
# Each line prints a result only when that part of the pack works.
execute if predicate example:always run say [example] predicate ok
forceload add 0 0
loot spawn 0 200 0 loot example:starter_kit
forceload remove 0 0
say [example] selftest done
