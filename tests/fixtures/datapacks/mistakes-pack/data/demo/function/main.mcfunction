/say leading slash
function demo:does_not_exist
give @s $(item)
execute if predicate demo:missing run say no
