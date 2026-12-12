# Submitting RuneBox to extensions.blender.org

How to upload, and what to paste into each field of the form. Rules are from the [Terms of Service](https://extensions.blender.org/terms-of-service/) and the [manual](https://docs.blender.org/manual/en/latest/advanced/extensions/getting_started.html).

## Steps

1. Sign in at https://extensions.blender.org with your Blender ID.
2. **Upload Extension**, then choose `runebox-1.0.1.zip` from [Releases](https://github.com/andrewdrogin/RuneBox/releases). Name, tagline, version, license, tags and website are read from the zip.
3. Fill in the fields below, add the images, and submit. The extension then waits in the [Approval Queue](https://extensions.blender.org/approval-queue/) until a moderator answers. Reply to moderators on the extension's page.
4. **Updates:** upload each new zip as a new version on the same page.

## Read from the zip (check them)

| Field | Value |
|---|---|
| Name | RuneBox |
| Tagline | Gesture menus, WarmBox and history for Maya users |
| Tags | User Interface, Modeling, 3D View, UV |
| License | GPL-3.0-or-later |
| Website | https://github.com/andrewdrogin/RuneBox |
| Blender | 5.0 and newer |
| Permissions | Files: your own marking menu file in the extension user folder |

## Images

All images are made by the author from Blender screenshots. They are released as CC0 (ToS 1.2) and contain no Blender, Autodesk or Maya logos (ToS 2.2, 2.4).

| Slot | File |
|---|---|
| Icon | [store/icon_256.png](store/icon_256.png) (256×256) |
| Featured image | [store/featured_1920x1080.png](store/featured_1920x1080.png) |
| Preview 1 | [store/warmbox.png](store/warmbox.png) |
| Preview 2 | [store/marking_menu_components.png](store/marking_menu_components.png) |
| Preview 3 | [store/marking_menu_face_tools.png](store/marking_menu_face_tools.png) |
| Preview 4 | [store/channel_box_history.png](store/channel_box_history.png) |
| Preview 5 | [store/warmbox_controls.png](store/warmbox_controls.png) |

Check the sizes the form asks for before uploading. A short screen recording of runes in action would make the best first preview.

## Description (paste as Markdown)

```markdown
RuneBox gives people coming to Blender from Autodesk® Maya® software a familiar way to model: gesture menus, a Space-hold menu box, construction history and the hotkeys your hands already know.

### Features
- **Marking menus** on RMB, Shift+RMB, Ctrl+RMB and Ctrl+Shift+RMB: components, tools, convert and tool options. Each depends on what is under the cursor (object, vertex, edge, face, UV, curve, bone). Also in the Graph Editor, Dope Sheet and node editors.
- **Runes:** a quick RMB stroke runs the item without drawing the menu. Each bend in the stroke goes one sub-menu deeper. Hold the mouse still and the menu appears.
- **WarmBox:** hold Space for menu rows, five zones and cameras. The bottom row follows the current workspace.
- **Menu sets = workspaces:** F2 Modeling, F3 Rigging, F4 Animation, F5 FX (Geometry Nodes), F6 Rendering (Shading).
- **Construction history:** Extrude, Bevel, Chamfer, Merge and more become editable inputs. They stay editable in a Channel Box panel after you select other components.
- **In-view drag:** after an operation its first value follows the mouse. Ctrl is slow, Shift is fast, Ctrl+Shift snaps, Tab goes to the next value.
- **Hotkeys:** QWER, F8–F11 component modes, 1/2/3 smooth preview, 4–7 display, Alt+mouse navigation, X/C/V snapping, D pivot, B soft selection, [ ] view undo, Shift+drag extrude, Ctrl+Shift+drag slide, K time scrub.
- **Editors by their Maya names** (Hypershade = Shader Editor and others), opened in place or in a new window.
- **Option boxes** (a gear opens the settings of a command) and your own marking-menu items in a text file.

### What RuneBox changes in Blender
So there are no surprises:
- **Keymap:** many keys take their Maya meaning in the 3D View, UV Editor and 2D editors. For example, F2–F6 are menu sets (Blender's F3 search is in the WarmBox), F9 is vertex mode (Adjust Last Operation moves to Y), Space opens the WarmBox (play is Alt+V), RMB opens marking menus, and Ctrl+MMB with Move/Rotate/Scale does the Maya action instead of zooming. Disabling RuneBox restores Blender's keys.
- **Modeling workspace:** in new, unsaved files the Modeling workspace gets a Maya layout (Outliner left, Channel Box right, Time Slider below). Saved files and the other workspaces are left alone.
- **Rigging workspace:** created from Animation the first time you press F3, if it doesn't exist.
- **Files:** only your own marking-menu file, in the extension's user folder.
- No internet access. The *Report a Bug / Manual (web)* buttons open your browser.

Manual: https://github.com/andrewdrogin/RuneBox/blob/main/docs/MANUAL.md
Bugs and requests: https://github.com/andrewdrogin/RuneBox/issues

RuneBox is not affiliated with, endorsed by or sponsored by Autodesk, Inc. Autodesk and Maya are registered trademarks of Autodesk, Inc. and/or its subsidiaries and/or affiliates in the USA and/or other countries. Maya names are used only to describe a familiar workflow.
```

## Note for moderators (if the form asks)

> First release of an independent GPL add-on. It is pure Python with no dependencies and no network access. Keymaps are registered in the add-on keyconfig and removed on disable. The workspace layout is applied only to unsaved new files, and the description lists this.
