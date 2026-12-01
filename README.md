# Groundwork Simulator mods

Unofficial Groundwork Simulator mods and tools by SetAName.

## Menu Map Selector v0.3.3

Adds support for **Groundwork Simulator 0.1.4.8 on Windows x64**. The same installer also supports the exact verified 0.1.3.1, 0.1.3.3, 0.1.3.5 and 0.1.4.7 executables.

1. Close the game, extract the full ZIP and run `Run.cmd`.
2. Place the custom map package in `assets\maps` inside the game installation.
3. Clear any old `--map` or `--no-menu` Steam launch options. Launch the game and choose the map under **New Game**.
4. To restore the verified original executable, close the game and run `Restore_Original.cmd`.

[Download the v0.3.3 ZIP](https://raw.githubusercontent.com/Set5dot0/groundwork-simulator-mods/main/downloads/Groundwork_Menu_Map_Selector_v0.3.3.zip) · [Releases](https://github.com/Set5dot0/groundwork-simulator-mods/releases) · [0.1.4.8 patch source and test scope](menu-map-selector/source/0.1.4.8/VALIDATION.txt)

## Map compatibility on 0.1.4.8

| Map | Offline validation |
| --- | --- |
| [Titan Canyon v0.36](https://github.com/Set5dot0/groundwork-simulator-mods/releases/tag/titan-canyon-v0.36) | Package passed integrity checks. Its map identity, path and source passed native new game and save reload handoff. |
| [Silverpine Reach v2.4](https://github.com/Set5dot0/groundwork-simulator-mods/releases/tag/silverpine-reach-v2.4) | The standalone and launcher map package passed integrity checks. Its map identity, path and source passed native new game and save reload handoff. |

The selector patch and reverse transform matched exact executable hashes. The native checks ran at both preferred and relocated image bases and stopped before world deserialization. Live Windows gameplay remains unverified.
