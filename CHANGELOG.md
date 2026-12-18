# Changelog

## 1.1.3 — 2026-12-19

- G repeats the last command, and with nothing to repeat it does nothing (it used to start Blender's Move)

## 1.1.2 — 2026-12-19

- RuneBox keys now win over Blender's own keys in Object Mode, Edit Mode and the other modeling modes (Curve, Curves, Armature, Pose, Lattice, Metaball, Point Cloud): R is Scale, E is Rotate (not Extrude), X snaps to the grid (not Delete), Ctrl+Tab cycles components. Sculpt and paint modes keep Blender's brush keys ([#1](https://github.com/andrewdrogin/RuneBox/issues/1), thanks @Tongarich)

## 1.1.1 — 2026-12-13

- A rune menu opened from a WarmBox zone with LMB or MMB no longer stays on screen after you release the button

## 1.1.0 — 2026-12-12

- Blender's own names in the interface: Channels, Shader Editor, Properties, Poly Build, Knife, Weld to Target, UV Tools, Timeline, rune menus
- History inputs are named ExtrudeFace1, Bevel1, ChamferVertex1, MergeVertices1 and so on; files made with 1.0.0 keep working
- Operators are now `runebox.*`; items in your own menu file that use `maya.*` still work
- The Modeling layout is also applied when Blender names the workspace in your language, the first time a file shows it
- F2–F6 find translated workspaces instead of creating copies
- Workspaces whose mode the active object can't enter (Pose Mode with a mesh) switch it to Object Mode instead of leaving it in Sculpt, Paint or Edit Mode
- *Orbit around selection* is applied from RuneBox's preferences, and your own setting comes back when RuneBox is disabled

## 1.0.1 — 2026-12-12

- Follows the Blender Extensions platform rules: your own rune menu file now lives in the extension's user folder (copied over from the old place automatically)
- Buttons that open the browser say so

## 1.0.0 — 2026-12-12

First public release. Expect rough edges: please [report](https://github.com/andrewdrogin/RuneBox/issues) whatever works differently from Maya.

- Rune menus (RMB / Shift / Ctrl / Ctrl+Shift) for meshes, curves, armatures, UVs, the Graph Editor, Dope Sheet and node editors
- Runes: quick strokes run items without drawing the menu; a bend in the stroke picks a sub-menu item
- WarmBox (Space hold) with menu rows, zones and WarmBox Controls; menu sets on F2–F6 switch workspaces
- Construction history with editable inputs in the Channels, kept after selection changes
- In-view drag of the first value after an operation (Ctrl slow, Shift fast, Ctrl+Shift snap, Tab next value)
- Maya hotkeys, option boxes, Maya editor names, your own rune-menu items
