# RuneBox manual

RuneBox gives people coming from Autodesk® Maya® software a familiar way to model in Blender: the same hotkeys, marking menus, the hotbox (here called the **WarmBox**), the Channel Box and construction history. Everything else still works the Blender way, and you can mix both.

- [1. First start](#1-first-start)
- [2. Navigation and selection](#2-navigation-and-selection)
- [3. Marking menus](#3-marking-menus)
- [4. Runes: marking menus without menus](#4-runes-marking-menus-without-menus)
- [5. WarmBox (hold Space)](#5-warmbox-hold-space)
- [6. Construction history and the Channel Box](#6-construction-history-and-the-channel-box)
- [7. Dragging values in the view](#7-dragging-values-in-the-view)
- [8. Maya editors](#8-maya-editors)
- [9. Your own marking menu items](#9-your-own-marking-menu-items)
- [10. Hotkey reference](#10-hotkey-reference)
- [11. Differences from Maya](#11-differences-from-maya)

## 1. First start

After installing (see the [README](../README.md#install)), open a new file. The **Modeling** workspace now has a Maya layout:

- Outliner on the left;
- Channel Box on the right (sidebar tab *Channel Box*, also **Ctrl+A**);
- a Time Slider at the bottom;
- a **History** toggle and the current menu set in the 3D view header.

![Modeling layout](img/modeling_layout.png)

Files you already saved keep their own layout. Hold Space and use **WarmBox Controls > Modeling** to apply the layout to them.

Your settings are in *Edit > Preferences > Add-ons > RuneBox*: the WarmBox hold delay, the marking menu delay, and *Edit My Marking Menus*.

## 2. Navigation and selection

| Keys | Action |
|---|---|
| Alt+LMB / Alt+MMB / Alt+RMB | Tumble / track / dolly |
| Ctrl+Alt+LMB drag | Box zoom |
| F / A | Frame selected / frame all (Shift = all views) |
| [ / ] | Undo / redo a view change |
| Space tap / Shift+Space | Maximize the panel |
| Q W E R | Select / move / rotate / scale |
| Hold Q, W, E, R + LMB | Tool marking menus (axis orientation, pivots, select modes) |
| F8, F9, F10, F11, F7 | Object, vertex, edge, face, multi-component |
| Ctrl+F9 / F10 / F11 | Convert the selection to vertices / edges / faces |
| Shift+click | Toggle |
| Ctrl+click | Deselect |
| Ctrl+Shift+click | Add (also with marquee and lasso) |
| Double-click an edge | Edge loop (Shift adds another loop) |
| Shift+> / Shift+< | Grow / shrink |
| Ctrl+Shift+A / Ctrl+Shift+I | Select all / invert |
| B / hold B + LMB / MMB drag | Soft selection on/off / falloff radius (MMB starts from zero) |
| Arrows | Pick-walk |

Converting a selection works like Maya: an edge becomes its two vertices, a vertex becomes every face around it, and so on.

## 3. Marking menus

Press and hold the right mouse button over the model:

| Keys | Menu |
|---|---|
| RMB | **Components**: vertex, edge, face, object mode, UV, multi. Depends on the object under the cursor. |
| Shift+RMB | **Tools** for the current component type (vertex, edge or face tools, or the Create menu over empty space) |
| Ctrl+RMB | **Convert** the selection, grow, shrink, loop, ring, shell |
| Ctrl+Shift+RMB | **Options** of the current tool: soft selection, snapping, axis, pivot |

![Components marking menu](img/marking_menu_components.png)
![Face tools](img/marking_menu_face_tools.png)

To pick an item, either:

- move toward it and release; or
- click a menu that stays open.

The list under the bottom (south) item is clicked. A **gear** next to an item is Maya's option box: the command runs with its settings panel open.

Items marked **›** open a radial sub-menu at the cursor, like Maya's sub-marking menus.

The menus also exist for curves, armatures and poses, in the UV Editor (UV components and a UV toolkit), and in the Graph Editor, Dope Sheet and node editors.

## 4. Runes: marking menus without menus

In Maya, experienced users don't wait for the menu to appear. A quick stroke of the mouse picks the item, and the menu is never drawn. RuneBox does the same.

- **Quick stroke:** press the menu's buttons, flick in a direction and release. The item in that direction runs. Only the stroke line is drawn. The status bar shows what ran, for example `Mark: Merge Vertices > Merge`.
- **Bends:** every bend in the stroke goes one level deeper. *Shift+RMB with a vertex selected, stroke up, then left* is **Merge Vertices › Merge**. *Up, then right* is **Merge To Center**.
- **Hold still:** after a short pause (200 ms by default; change it in Preferences as *Marking menu delay*), the menu appears as usual and you can finish the move with it visible.
- **Plain click:** the menu opens and stays open for clicking.

Items are placed in this order: **W, E, S, N, NW, NE, SW, SE** (left, right, down, up, then the diagonals). Sub-menus use the same order, so a stroke you learned from the visible menu works blind.

## 5. WarmBox (hold Space)

Hold Space anywhere for the WarmBox. It is Maya's hotbox, renamed.

![WarmBox](img/warmbox.png)

- **Top rows:** common menus (File, Edit, Create, Select, Modify, Display, Windows, Search, Help) and the menus of the current editor.
- **Centre row:** Recent Commands, **Blender** (cameras), **WarmBox Controls**.
- **Bottom row:** the menus of the current menu set (Mesh, Mesh Tools, Mesh Display…). It changes with F2–F6.
- **Zones:** hold Space and press LMB in empty space:
  - **N**: layouts;
  - **S**: panel type;
  - **E**: UI toggles;
  - **W**: selection masks;
  - **centre**: cameras (Top, Front, Left, Persp…).

**WarmBox Controls** switch the menu set, which is also the workspace:

| Key | Menu set | Workspace |
|---|---|---|
| F2 | Modeling | Modeling |
| F3 | Rigging | Rigging |
| F4 | Animation | Animation |
| F5 | FX | Geometry Nodes |
| F6 | Rendering | Shading |

WarmBox Controls also choose which rows are shown, the style and the transparency.

![WarmBox Controls](img/warmbox_controls.png)

## 6. Construction history and the Channel Box

With **History** on (header toggle), Extrude, Bevel, Chamfer, Merge, Reduce, Smooth and similar operations don't change the mesh at once. They add an **input node**, listed under **INPUTS** in the Channel Box.

![Channel Box with an input](img/channel_box_history.png)

- Change any value of the input, or drag it with the virtual slider (§7).
- Selecting components (a click or marquee) bakes the live input into the mesh. You then see the new edges and vertices and can work on them. Like in Maya, the input still stays in the Channel Box (clock icon) and stays editable. If you change it later, everything built on top of it is replayed.
- Moving vertices between operations is kept as a tweak.
- **Alt+Shift+D** or *Delete History* bakes everything and removes the inputs.

## 7. Dragging values in the view

**Right after a history operation**, its first value hangs on the mouse, as in Maya's In-View Editor:

| While dragging | |
|---|---|
| Move the mouse | Change the value |
| Ctrl | 10× slower |
| Shift | 10× faster |
| Ctrl+Shift | Snap to 0.1 (angles to 15°, counts to whole numbers) |
| Tab / Shift+Tab | Next / previous value of the same input |
| Mouse wheel | Segments (Bevel and similar) |
| LMB, Enter, Space | OK |
| RMB, Esc | Back to the start value (the input stays) |

**Any time:** click a channel name in the Channel Box (Shift or Ctrl+click for several), then **MMB-drag** in the viewport. This is the virtual slider, with the same Ctrl and Shift.

**With Move, Rotate or Scale active**, MMB-drag anywhere drives the tool. Ctrl+MMB moves along normals, rotates around local X, or scales on local Y and Z.

## 8. Maya editors

*WarmBox > Windows* lists editors by their Maya names. Click a name to open the editor in the current panel. Click the window icon to open it in a window of its own.

| Maya | Blender |
|---|---|
| Hypershade | Shader Editor |
| Graph Editor / Dope Sheet / Time Editor | Graph Editor / Dope Sheet / NLA |
| Attribute Editor | Properties |
| Node Editor / Bifrost | Geometry Nodes |
| Render View | Image Editor |
| Script Editor | Text Editor / Python Console |
| Content Browser | Asset Browser |
| Component Editor | Spreadsheet |

## 9. Your own marking menu items

*Preferences > Add-ons > RuneBox > Edit My Marking Menus* opens `runebox_user.py` in your Blender config folder. It contains examples. You can put any Blender operator or menu into any direction (W, E, S, N, NW, NE, SW, SE) or into the S list of each marking menu. The file is only read, never executed, and it survives updates.

## 10. Hotkey reference

| Keys | Action |
|---|---|
| 1 / 2 / 3, PgUp / PgDn | Smooth preview off / cage / smooth, level |
| 4 / 5 / 6 / 7 | Wireframe / shaded / textured / lit |
| Hold X / C / V | Snap to grid / edge / vertex |
| Hold J | Step snap |
| Hold D, Insert | Edit the pivot |
| = / - | Manipulator size |
| Shift+drag manipulator | Extrude (edit mode) |
| Ctrl+Shift+drag manipulator, Ctrl+Shift+MMB | Slide edge / vertex |
| Ctrl+E | Extrude |
| Ctrl+Shift+X / Ctrl+Shift+Q | Multi-Cut (Knife) / Quad Draw (Poly Build) |
| Delete | Delete (edges and vertices are dissolved) |
| Ctrl+D / Shift+D | Duplicate / duplicate and move |
| Ctrl+G / P / Shift+P | Group / parent / unparent |
| Ctrl+H / Shift+H / Alt+H | Hide / show / hide unselected |
| Ctrl+1 | Isolate select |
| Z / Shift+Z / Ctrl+Y | Undo / redo |
| G | Repeat last |
| Y | Adjust last operation (Blender's F9) |
| Alt+B | Cycle background |
| Shift+M / Ctrl+Shift+M | Panel header / toolbar |
| S, Shift+W / E / R | Set key: all / translate / rotate / scale |
| Alt+V / Alt+Shift+V | Play / go to the first frame |
| Alt+. / Alt+, | Next / previous frame |
| . / , | Next / previous key |
| K + drag | Scrub time in the view |
| Sculpt: B / M + drag | Brush size / strength |

## 11. Differences from Maya

- **F2–F6** are menu sets here. Blender's F3 search is in *WarmBox > Search*, and F9 *Adjust Last Operation* is on **Y**.
- **Ctrl+MMB** with Move, Rotate or Scale active is the Maya action, not Blender's zoom.
- Blender's own sub-menus (for example *Normals*) are lists, not radial menus. In a rune they follow the same W, E, S, N… order.
- Numeric fields keep Blender's behaviour: drag them, Ctrl snaps, Shift is precise.
- Maya's smooth mesh proxy keys (` and ~) and **H+LMB** are not mapped. H hides in Blender.

---

RuneBox is not affiliated with, endorsed by or sponsored by Autodesk, Inc. Autodesk and Maya are registered trademarks of Autodesk, Inc. and/or its subsidiaries and/or affiliates in the USA and/or other countries.
