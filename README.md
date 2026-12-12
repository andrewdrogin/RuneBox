# RuneBox

> **1.0.0 is the first public release.** Expect rough edges, and please [tell us](#feedback) what works differently from Maya.

**A familiar workflow for people coming to Blender from Autodesk® Maya® software.** You get marking menus that you can fire with quick mouse strokes ("runes"), a Space-hold WarmBox, construction history you can edit in a Channel Box, and the Maya hotkeys your hands already know.

![Modeling workspace with the WarmBox](docs/img/modeling_layout.png)

> RuneBox is an independent, free GPL add-on for Blender. It is **not affiliated with, endorsed by or sponsored by Autodesk, Inc.** It contains no Autodesk code, assets, icons or documentation. Autodesk and Maya are registered trademarks of Autodesk, Inc. and/or its subsidiaries and/or affiliates in the USA and/or other countries. Maya names of tools and editors are used only to describe a familiar workflow. All other trademarks belong to their respective holders.

## Install

RuneBox is a Blender extension. It needs Blender 5.0 or newer and was tested on 5.3.

**Option 1. Drag and drop**

1. Download `runebox-x.y.z.zip` from [Releases](https://github.com/andrewdrogin/RuneBox/releases).
2. Drag the zip into the Blender window and confirm.

**Option 2. Repository with automatic updates**

1. Open *Edit > Preferences > Get Extensions*, then *Repositories* (the ▾ in the top right) > **+** > *Add Remote Repository*.
2. Use this URL:
   ```
   https://andrewdrogin.github.io/RuneBox/index.json
   ```
3. Search for **RuneBox** in *Get Extensions* and click *Install*. New versions appear under *Get Extensions > ▾ > Check for Updates*.

**Option 3. From disk**

*Edit > Preferences > Get Extensions > ▾ > Install from Disk…*, then pick the zip.

Once it is enabled, the **Modeling** workspace switches to a Maya layout: Outliner on the left, Channel Box on the right, a Time Slider below. The other workspaces are left alone.

## What's inside

| | |
|---|---|
| **Marking menus** | RMB / Shift+RMB / Ctrl+RMB / Ctrl+Shift+RMB give Components, Tools, Convert and Tool Options. Each menu depends on what is under the cursor (object, vertex, edge, face, UV, curve, bone…), and the same menus work in the Graph Editor, Dope Sheet and node editors. |
| **Runes** | A quick RMB stroke runs the item without drawing the menu. Each bend in the stroke goes one sub-menu deeper. Hold the mouse still and the menu appears. |
| **WarmBox** | Hold Space for menu rows and five zones. The bottom row follows the current workspace (menu set), and the centre switches cameras. |
| **Menu sets = workspaces** | F2 Modeling, F3 Rigging, F4 Animation, F5 FX (Geometry Nodes), F6 Rendering (Shading). |
| **Construction history** | Extrude, Bevel, Chamfer, Merge and other ops become editable inputs. They stay editable after you select other components, even under newer nodes. |
| **In-view drag** | After a history op its first value follows the mouse. Ctrl = slow, Shift = fast, Ctrl+Shift = snap, Tab = next value, wheel = segments, LMB = OK. |
| **Channel Box** | Click a channel name, then MMB-drag in the viewport (virtual slider). |
| **Maya hotkeys** | QWER, F8–F12, 1/2/3 smooth preview, 4–7 display, Alt-navigation, X/C/V snapping, D pivot, B soft selection, [ ] view undo, Shift+drag extrude, Ctrl+Shift+drag slide, and more. |
| **Maya editors** | Hypershade, Graph Editor, Outliner and others are listed by their Maya names and open either in the current panel or in a separate window. |
| **Option boxes** | The gear next to a menu item runs it with its settings open. |
| **Your own items** | Put your own marking-menu items in a plain text file. It survives updates. |

The full guide with every hotkey is in **[docs/MANUAL.md](docs/MANUAL.md)**.

## Feedback

- 🐞 [Report a bug](https://github.com/andrewdrogin/RuneBox/issues/new?template=bug_report.yml): something is broken, or not like Maya
- 💡 [Request a feature](https://github.com/andrewdrogin/RuneBox/issues/new?template=feature_request.yml): a missing Maya habit or an idea
- 💬 [Discussions](https://github.com/andrewdrogin/RuneBox/discussions): questions, setups, sharing your marking menus

The same buttons are in Blender, under *Preferences > Add-ons > RuneBox*. [CONTRIBUTING.md](CONTRIBUTING.md) explains how requests are handled, and [CHANGELOG.md](CHANGELOG.md) lists what changed in each release.

## License

GPL-3.0-or-later, like Blender itself. See [LICENSE](LICENSE).
