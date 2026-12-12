<p align="center"><img src="docs/img/hero.png" alt="RuneBox: Maya muscle memory, now in Blender"></p>

<p align="center">
  <a href="https://github.com/andrewdrogin/RuneBox/releases/latest"><b>⬇ Download</b></a> ·
  <a href="#install-in-30-seconds">Install</a> ·
  <a href="docs/MANUAL.md">Manual</a> ·
  <a href="#feedback">Feedback</a>
  <br><sub>Free · open source (GPL) · Blender 5.0+</sub>
</p>

You've modeled in Maya for years. Then you open Blender, and your hands betray you. RMB doesn't open a menu, Space plays the timeline, Q isn't select, and your Extrude is gone the moment you click away.

**RuneBox gives your hands their habits back.** You get the radial menus you flick without looking, the box of everything under Space, construction history you can come back to, and the hotkeys you stopped thinking about a decade ago. It's all still Blender underneath.

![A quick RMB flick runs Extrude without the menu ever appearing](docs/img/rune_extrude.gif)

## Your hands already know this

| You do this, like in Maya | RuneBox does |
|---|---|
| **Hold RMB** over a mesh | Components menu: vertex, edge, face, UV, object |
| **Shift+RMB** in face mode | Extrude, Bevel, Bridge, Poke, Knife… |
| **Flick RMB** without waiting | Runs the item. The menu never even draws |
| **Hold Space** | WarmBox: every menu, five zones, cameras |
| **Q W E R** | Select, Move, Rotate, Scale |
| **F8 / F9 / F10 / F11** | Object / Vertex / Edge / Face |
| **1 / 2 / 3** | Smooth preview off / cage / smooth |
| **Alt + LMB / MMB / RMB** | Tumble / Track / Dolly |
| **Hold X / C / V** | Snap to grid / edge / vertex |
| **F2 – F6** | Menu sets: Modeling, Rigging, Animation, FX, Rendering |
| **Change the Bevel later** | Bevel1 is still in the Channels panel. Drag its width |

## Runes: menus you don't have to look at

<table>
<tr>
<td width="50%"><img src="docs/img/rune_merge.gif" alt="Bent stroke into a sub-menu"></td>
<td width="50%"><img src="docs/img/rune_hold.gif" alt="Hold still to see the menu"></td>
</tr>
<tr>
<td><b>Bend the stroke</b> to go one sub-menu deeper. <i>Up, then left</i> is Merge Vertices › Merge, and the distance follows the mouse.</td>
<td><b>Hold the mouse still</b> and the menu appears, so you can learn the directions first. Soon you won't need to.</td>
</tr>
</table>

Every menu depends on what is under the cursor: object, vertex, edge, face, UV, curve or bone. Rune menus also work in the Graph Editor, Dope Sheet and node editors. You can add your own items in a plain text file.

| RMB over an object | Shift+RMB in face mode |
|---|---|
| ![Components menu](docs/img/rune_menu_components.png) | ![Face tools menu](docs/img/rune_menu_face_tools.png) |

## WarmBox: everything under the Space bar

![Hold Space for the WarmBox](docs/img/warmbox.gif)

Hold Space and every menu is around the cursor. The bottom row follows your menu set, the centre zone switches cameras, and *WarmBox Controls* switches workspaces.

## Construction history, the way you expect

<img align="right" src="docs/img/channels_history.png" width="260" alt="Channels panel with a Bevel input">

Turn on **History** in the header. Extrude, Bevel, Chamfer, Merge, Reduce, Smooth and friends become **inputs** in the Channels panel: ExtrudeFace1, Bevel1, MergeVertices1.

- Change a value ten steps later, and everything built on top is rebuilt.
- Inputs stay editable after you select other components.
- Right after an operation, its first value **follows the mouse**. Ctrl is slow, Shift is fast, Ctrl+Shift snaps, Tab goes to the next value, the wheel changes segments.
- Click a channel name, then MMB-drag in the viewport (virtual slider).
- **Alt+Shift+D** deletes history when you're happy with the result.

<br clear="right">

## And the little things

| | |
|---|---|
| **Modeling layout** | Outliner left, Channels right, Timeline below, set up the first time a file shows the Modeling workspace |
| **Option boxes** | The ⚙ next to a menu item runs it with its settings open |
| **Soft selection** | B, and hold B + MMB-drag for the falloff |
| **Pivot** | Hold D or Insert to edit the pivot |
| **View undo** | [ and ] step through camera moves |
| **Shift+drag the manipulator** | Extrude while moving, like you always did |
| **Ctrl+Shift+drag** | Slide edges and vertices |
| **K + drag** | Scrub time in the viewport |
| **Editors** | *WarmBox › Windows* opens any editor in place or in a new window |

![Modeling layout](docs/img/modeling_layout.png)

Every key and menu is in the **[manual](docs/MANUAL.md)**. Want the whole thing in motion? Watch the **[37-second demo](docs/store/runebox_demo.mp4)**.

## Install in 30 seconds

1. Download `runebox-x.y.z.zip` from **[Releases](https://github.com/andrewdrogin/RuneBox/releases/latest)**.
2. Drag it into the Blender window.
3. Press **F2**. You're home.

<details>
<summary><b>Get updates automatically</b></summary>

In *Edit › Preferences › Get Extensions*, open *Repositories* (▾ top right) › **+** › *Add Remote Repository*, and paste:

```
https://andrewdrogin.github.io/RuneBox/index.json
```

Search for **RuneBox** and click *Install*. New versions show up under *▾ › Check for Updates*.
</details>

<details>
<summary><b>Install from disk</b></summary>

*Edit › Preferences › Get Extensions › ▾ › Install from Disk…*, then pick the zip.
</details>

> RuneBox changes many keys in the 3D View, UV Editor and 2D editors: Space, RMB, F2–F6, F9 and others. Disable it, and you get Blender's keys back.

## Feedback

This is an early version, written by a Maya modeler for Maya modelers. If something feels off, or a habit is missing, say so. That's exactly what I need.

- 🐞 [Report a bug](https://github.com/andrewdrogin/RuneBox/issues/new?template=bug_report.yml): something is broken, or isn't how Maya does it
- 💡 [Request a feature](https://github.com/andrewdrogin/RuneBox/issues/new?template=feature_request.yml): a missing habit or an idea
- 💬 [Discussions](https://github.com/andrewdrogin/RuneBox/discussions): questions, setups, sharing your rune menus

The same buttons are in Blender, under *Preferences › Add-ons › RuneBox*. See [CONTRIBUTING.md](CONTRIBUTING.md) and [CHANGELOG.md](CHANGELOG.md).

If RuneBox saved your sanity, ⭐ the repo so other Maya people can find it.

## License

GPL-3.0-or-later, like Blender itself. See [LICENSE](LICENSE).

---

<sub>RuneBox is an independent, free GPL add-on for Blender. It is not affiliated with, endorsed by or sponsored by Autodesk, Inc. It contains no Autodesk code, assets, icons or documentation. Autodesk and Maya are registered trademarks of Autodesk, Inc. and/or its subsidiaries and/or affiliates in the USA and/or other countries. Maya is named only to describe who the add-on is for. All other trademarks belong to their respective holders.</sub>
