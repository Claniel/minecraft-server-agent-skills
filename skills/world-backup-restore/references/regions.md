# Region files and partial restores

## Files

| Folder | Holds |
|--------|-------|
| `region/r.X.Z.mca` | Blocks, block entities (chests), biomes |
| `entities/r.X.Z.mca` | Mobs, item frames, armor stands, dropped items |
| `poi/r.X.Z.mca` | Points of interest (villager beds and workstations, portals) |

Each `.mca` file covers 32 x 32 chunks, which is 512 x 512 blocks.

## From coordinates to a file

```
chunkX  = floor(blockX / 16)        chunkZ  = floor(blockZ / 16)
regionX = floor(chunkX / 32)        regionZ = floor(chunkZ / 32)
file    = r.<regionX>.<regionZ>.mca
```

Use floor, not truncation: block -1 is chunk -1 and region -1.

| Block X, Z | Chunk | Region file |
|-----------|-------|-------------|
| 0, 0 | 0, 0 | r.0.0.mca |
| 511, 511 | 31, 31 | r.0.0.mca |
| 512, -1 | 32, -1 | r.1.-1.mca |
| -184, 648 | -12, 40 | r.-1.1.mca |

In game, the F3 screen shows your block position and chunk.

## Where the folders are

| Dimension | 26.x | 1.21.x Paper/Spigot | 1.21.x vanilla |
|-----------|------|---------------------|----------------|
| Overworld | `world/dimensions/minecraft/overworld/` | `world/` | `world/` |
| Nether | `world/dimensions/minecraft/the_nether/` | `world_nether/DIM-1/` | `world/DIM-1/` |
| End | `world/dimensions/minecraft/the_end/` | `world_the_end/DIM1/` | `world/DIM1/` |

## Partial restore steps

1. Stop the server.
2. Copy the live region file somewhere safe (so you can undo).
3. Extract the same file from the backup, for example:

   ```bash
   mkdir -p ~/restore
   tar -xzf minecraft-20261221-040000.tar.gz -C ~/restore \
     world/dimensions/minecraft/overworld/region/r.-1.1.mca \
     world/dimensions/minecraft/overworld/entities/r.-1.1.mca
   ```

4. Copy it over the live file, start the server, check the area.

Everything in that 512 x 512 area goes back to the backup time, including
builds other players made since then. Tell them first. To restore smaller
areas, use a world editing tool that can paste from a backup world instead.

## Corrupted chunks

`Failed to read chunk` or `Failed to load chunk` in the log, or a hole in the
world, often means a damaged region file after a crash or a full disk.
Restore that region file from a backup. Check `df -h` first; a full disk
causes new corruption right away.
