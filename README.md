# Groundwork Simulator mods

Unofficial Groundwork Simulator mods and tools by SetAName.

## Menu Map Selector v0.3.4

Supports **Groundwork Simulator 0.1.4.8 on Windows x64**. The same installer also supports the exact verified 0.1.3.1, 0.1.3.3, 0.1.3.5 and 0.1.4.7 executables.

1. Close the game, extract the full ZIP and run `Run.cmd`.
2. Place the custom map package in `assets\maps` inside the game installation.
3. Clear any old `--map` or `--no-menu` Steam launch options. Launch the game and choose the map under **New Game**.
4. To restore the verified original executable, close the game and run `Restore_Original.cmd`. The installer can also restore from the launcher’s verified stock backup.

[Download the v0.3.4 ZIP](https://github.com/Set5dot0/groundwork-simulator-mods/releases/download/menu-map-selector-v0.3.4/Groundwork_Menu_Map_Selector_v0.3.4.zip) · [Releases](https://github.com/Set5dot0/groundwork-simulator-mods/releases) · [0.1.4.8 patch source and test scope](menu-map-selector/source/0.1.4.8/VALIDATION.txt)

## Map compatibility on 0.1.4.8

| Map | Offline validation |
| --- | --- |
| [Titan Canyon v0.36](https://github.com/Set5dot0/groundwork-simulator-mods/releases/tag/titan-canyon-v0.36-r1) | Package passed integrity checks. Its map identity, path and source passed native new game and save reload handoff. |
| [Silverpine Reach v2.6](https://github.com/Set5dot0/groundwork-simulator-mods/releases/tag/silverpine-reach-v2.6-r1) | Four former gravel pads blend into the surrounding terrain, and three road stretches have ruts and washouts. The archive, access lanes and bay heights passed offline checks. Temporarily unavailable in the current launcher. |
| [Silverpine Reach v2.4](https://github.com/Set5dot0/groundwork-simulator-mods/releases/tag/silverpine-reach-v2.4) | The standalone and launcher map package passed integrity checks. Its map identity, path and source passed native new game and save reload handoff. |

The selector patch and reverse transform matched exact executable hashes. The native checks ran at both preferred and relocated image bases and stopped before world deserialization. Live Windows gameplay remains unverified.

## Launcher and additional mods

| Project | GitHub release |
| --- | --- |
| Groundwork Mod Launcher | [v0.2.56](https://github.com/Set5dot0/groundwork-mod-loader/releases/tag/v0.2.56) |
| Orange Lambo Campaign | [v0.1.27](https://github.com/Set5dot0/groundwork-sim-sports-car/releases/tag/v0.1.27) |
| Paydirt Slots | [v0.1.17](https://github.com/Set5dot0/Groundwork-Sim-Slots/releases/tag/v0.1.17) |
| Railway Shuttle | [v0.2.11](https://github.com/Set5dot0/Groundwork-Sim-Train/releases/tag/v0.2.11) |
| Ready-Set-Gas Semi | [v0.3.19](https://github.com/Set5dot0/Groundwork-Sim-Tanker/releases/tag/v0.3.19) |
| Quarry Side Dump | [v0.1.22 in the launcher](https://github.com/Set5dot0/groundwork-mod-loader/releases/tag/v0.2.56) |
| Groundwork Save Editor | [v0.1.0](https://github.com/Set5dot0/Groundwork-Sim-Save-Editor/releases/tag/v0.1.0) |

## Asset use

You may install and play using SetAName’s original mod assets. Get written permission before reuploading or reusing them. Third-party material follows its existing licenses. [Asset license](ASSET_LICENSE.txt)
