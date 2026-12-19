# License and Third-Party Notices

All original API code, native bridge code, host utilities, and documentation authored in this project are distributed under **GNU Affero General Public License v3.0 only** (`AGPL-3.0-only`); see [LICENSE](LICENSE).

This license applies only to the software and documentation in this repository. It grants no rights to the *StarCraft* game, its assets, or its trademarks, which remain the property of Blizzard Entertainment, Inc.

## Summary of Components and Licenses

| Component | Repository Path / Scope | License / Terms | Attribution / Source |
| --- | --- | --- | --- |
| Project-authored API, bridge & docs | `scapi/`, `native/`, `tools/`, `docs/` (except third-party items below) | GNU AGPL-3.0-only ([LICENSE](LICENSE)) | SC Singleplayer AI Bridge contributors |
| BWAPI 4.4.0 reference semantics | Terrain/placement rules and VF4 tile-flag semantics adapted in `native/stage5_terrain.h` | GNU LGPL v3 ([LICENSES/LGPL-3.0.txt](LICENSES/LGPL-3.0.txt)) / GPL v3 ([LICENSES/GPL-3.0.txt](LICENSES/GPL-3.0.txt)) | [BWAPI v4.4.0](https://github.com/bwapi/bwapi/tree/v4.4.0) |
| Chkdraft terrain label data | `scapi/terrain_labels.json` | MIT ([scapi/terrain_labels.LICENSE.txt](scapi/terrain_labels.LICENSE.txt)) | Copyright (c) 2015-2026 Justin Forsberg |
| Curated runtime Tips | `scapi/tips_runtime.json` | Project-curated API guidance; game names/concepts remain Blizzard's property | Inspired by original in-game *StarCraft* Tips |

## BWAPI

BWAPI 4.4.0 served as an upstream technical reference for *StarCraft* terrain, building placement, and VF4 walkability/tile flag meanings, as documented in `native/stage5_terrain.h`. Any copyrightable BWAPI-derived material remains subject to the upstream GNU LGPL v3 terms and attribution requirements:

- Upstream release: https://github.com/bwapi/bwapi/tree/v4.4.0
- Upstream license: https://github.com/bwapi/bwapi/blob/v4.4.0/LICENSE
- Included license texts: [LGPL v3](LICENSES/LGPL-3.0.txt) and [GPL v3](LICENSES/GPL-3.0.txt)

## Chkdraft Terrain Labels

`scapi/terrain_labels.json` records its upstream repository, source file, and revision metadata. That dataset and its terrain label definitions are distributed under the MIT License in [scapi/terrain_labels.LICENSE.txt](scapi/terrain_labels.LICENSE.txt), Copyright (c) 2015-2026 Justin Forsberg. Preserve that notice when redistributing `scapi/terrain_labels.json` or derived label tables.

## Tips and Game Data

`scapi/tips_runtime.json` contains project-curated, API-oriented gameplay Tips and their source identifiers, recording original-game inspiration in source metadata. Blizzard Entertainment retains all rights to *StarCraft* names, terminology, and game materials.

## Standalone Repository Scope and Redistributor Note

This standalone checkout packages the `Stage5` Python API, the x86 native bridge (`v68 / ABI 27` default, plus optional `v50 / ABI 28` visible-phase diagnostic sources), and offline build, episode-image, event-collection, and native-cleanup utilities. It excludes any compiler binary, game installation, GUI host, or model runtime:

- `tools/build_native.py` and `tools/native_episode_artifacts.py` compile native artifacts offline using a caller-supplied 32-bit TinyCC (`--tcc` or `SCAPI_TCC`) without launching or attaching to the game.
- The native loader enforces an exact compiled DLL path allowlist and exact match against the host-selected `StarCraft.exe` local drive path.
- Redistributors who bundle a compiler, Python runtime, or host application alongside this repository are responsible for complying with the licenses of those bundled components.
