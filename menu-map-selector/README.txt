Created by SetAName

Groundwork Simulator Menu Map Selector v0.3.4
Windows x64 game executable patch

SUPPORTED BUILDS

The installer checks game.exe by SHA-256 and chooses the matching patch and
backup. It supports the exact 0.1.3.1, 0.1.3.3, 0.1.3.5, 0.1.4.7 and 0.1.4.8 Windows
x64 player executables listed below.

Game build   Original SHA-256
0.1.3.1     8c084be0f38f2cfc450394639b9ea8f9a307d8879e7b99ba6a175a8390cfb008
0.1.3.3     5683fbbba0d3ac74033b01a461245a4030afcc89046c674ef8817f2a9c2dd947
0.1.3.5     d6022a93ed5a5c9577e72962e335917e7699a6c00a0695e53c31c25bfc73dc2b
0.1.4.7     2651a16bac519ed5c8d9838aec82a4d8dc225f092bdadbe17349aa9702e9975d
0.1.4.8     c16d7b048c2492c731de1aa2f9dfa5c05ec05dbfb58a4da1aab1987f1b050d7c

For 0.1.3.1, the installer also recognizes and upgrades the CLI-only patch
and menu patches v0.2 through v0.2.5 to the v0.2.6 implementation.

INSTALL AND USE

Follow START_HERE.txt. Run.cmd and Enable_Menu_Maps.cmd launch the same
installer. It checks for game.exe next to the patcher
and in the default Steam library. The file picker handles other paths.

For a fresh test, put a compatible custom map in assets\maps, launch normally,
select it from New Game and use an unused save slot. Restart the game after
adding more packages. The game's extension, manifest and compatibility checks
still apply. On 0.1.4.7 and 0.1.4.8, use the New Game menu with any old --map or --no-menu
Steam launch options cleared.

MAP IDENTITIES

Use a distinct internal slug for every independent map. The game's resume
resolver routes main-map and main-map-v2 identities through the official
campaign package, even when a saved custom path is present. Keep the official
Spruce Valley package in assets\maps. An existing save retains its world.

BACKUP AND RESTORE

Enable_Menu_Maps.cmd verifies the input, backup and finished executable
before replacement. Restore_Original.cmd restores the matching original from
the verified backup in the game folder. If the standalone backup is
missing, it checks the Mod Launcher's original backup for that build.

0.1.3.1 backup  game.exe.before-custom-maps.bak
0.1.3.3 backup  game.exe.before-custom-maps-0.1.3.3.bak
0.1.3.5 backup  game.exe.before-custom-maps-0.1.3.5.bak
0.1.4.7 backup  game.exe.before-custom-maps-0.1.4.7.bak
0.1.4.8 backup  game.exe.before-custom-maps-0.1.4.8.bak

Keep each backup next to game.exe so the restore script can find it. If
Steam replaces game.exe during an update, run Enable_Menu_Maps.cmd again
using a selector package that supports the new build. The installer uses a
separate backup for each game build. Steam's file verification can also
restore the game executable.

The 0.1.4.7 and 0.1.4.8 executables have Windows signatures. The patch changes game.exe,
so the original signature cannot verify while the selector is enabled.
Restore_Original.cmd restores the signed executable byte for byte from its
verified original backup.

DIAGNOSTICS

Collect_Diagnostics.cmd creates Groundwork_Menu_Report.txt with the installed
executable hash, detected map files and catalog details if the patched game is
running. Open the map-selection screen before collecting live diagnostics.
Review the report before sharing it because it can include paths and map names.

PACKAGE CONTENTS

START_HERE.txt                       Install and sharing instructions
Run.cmd / Enable_Menu_Maps.cmd       Install the selector
Restore_Original.cmd                 Restore the original executable
Collect_Diagnostics.cmd              Collect a local diagnostic report
menu-patch-data.json / menu-payload.bin
                                     Game build 0.1.3.1 patch
builds/0.1.3.3                       Game build 0.1.3.3 patch
builds/0.1.3.5                       Game build 0.1.3.5 patch
builds/0.1.4.7                       Game build 0.1.4.7 patch
builds/0.1.4.8                       Game build 0.1.4.8 patch
source/                              Patch source and verification notes
source/0.1.3.3                       Source and tests for the 0.1.3.3 patch
source/0.1.3.5                       Source and tests for the 0.1.3.5 patch
source/0.1.4.7                       Source and tests for the 0.1.4.7 patch
source/0.1.4.8                       Source and tests for the 0.1.4.8 patch

VERIFICATION

Native tests on 0.1.3.5 passed for map selection, new-game routing and
save-path routing. Applying the patch and restoring the original executable
both matched their expected hashes. Windows installation and live gameplay
remain untested for this build.
See source/0.1.3.5/VALIDATION.txt for the test scope.

The 0.1.4.7 native tests exercised the map catalog, menu rows, map labels
and map selection, including new-game and saved-map paths through the world
loader. Output tests verified the PE layout and restoration to the exact
original executable. Windows installation, Steam launch and live gameplay
on 0.1.4.7 remain untested. See source/0.1.4.7/VALIDATION.txt for test scope.

The 0.1.4.8 offline tests exercised map discovery, menu rows and labels, map
selection, save reload and world-path handoff at two image bases. The binary
transform restored the exact stock executable. See source/0.1.4.8/VALIDATION.txt
for test scope. Windows gameplay still needs a live test.

ASSET USE

See ASSET_LICENSE.txt for SetAName's original mod assets. You may install
and play. Ask SetAName for permission before reuploading or reusing the
covered assets. Third-party material follows its existing licenses.
