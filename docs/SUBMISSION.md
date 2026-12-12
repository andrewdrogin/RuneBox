# Submitting RuneBox to extensions.blender.org

Everything for the upload is ready: the zip, the texts and the images. Read the [Terms of Service](https://extensions.blender.org/terms-of-service/) and the [Add-on Guidelines](https://developer.blender.org/docs/handbook/extensions/addon_guidelines/) once before you start.

## Before you upload

- [ ] The friends-and-colleagues test round is over, and its fixes are released.
- [ ] The newest zip is on [Releases](https://github.com/andrewdrogin/RuneBox/releases), and its version matches `blender_manifest.toml`.
- [ ] `blender --command extension validate runebox` reports no errors.
- [ ] The README, the manual and the images match that version.

## Steps

1. Sign in at https://extensions.blender.org with your Blender ID.
2. Click **Upload Extension** and choose the zip, for example `runebox-1.1.0.zip`. Name, tagline, version, license, tags, website and permissions are read from the zip.
3. Add the icon, the featured image and the previews (see *Images* below), and paste the description.
4. Submit for review. The extension waits in the [Approval Queue](https://extensions.blender.org/approval-queue/) until a moderator replies. Answer moderators on the extension's page.
5. After approval, set the **support URL** to https://github.com/andrewdrogin/RuneBox/issues.
6. **Updates:** upload each new zip as a new version on the same page.

## Read from the zip (check them)

| Field | Value |
|---|---|
| Name | RuneBox |
| Tagline | Gesture menus, WarmBox and history for Maya users |
| Tags | User Interface, Modeling, 3D View, UV |
| License | GPL-3.0-or-later |
| Website | https://github.com/andrewdrogin/RuneBox |
| Blender | 5.0 and newer |
| Permissions | Files: your own rune menu file in the extension user folder |

## Images

What the platform does with images, based on a live extension page:

- The icon is a 256×256 PNG.
- The featured image and the previews are shown as 16:9: 1920×1080 on the page and 640×360 in the gallery.
- The icon and the featured image are required for review.
- An image already uploaded anywhere on the platform can't be uploaded again.

The author made every image here from Blender screenshots and releases them as CC0 (ToS 1.2). None of them contain Blender, Autodesk or Maya logos (ToS 2.2, 2.4).

| Slot | File |
|---|---|
| Icon | [store/icon_256.png](store/icon_256.png) |
| Featured image | [store/featured_1920x1080.png](store/featured_1920x1080.png) |
| Preview 1 | [store/preview_1_rune_menus.png](store/preview_1_rune_menus.png) |
| Preview 2 | [store/preview_2_face_tools.png](store/preview_2_face_tools.png) |
| Preview 3 | [store/preview_3_history.png](store/preview_3_history.png) |
| Preview 4 | [store/preview_4_warmbox.png](store/preview_4_warmbox.png) |
| Preview 5 | [store/preview_5_controls.png](store/preview_5_controls.png) |
| Preview 6 | [store/preview_6_layout.png](store/preview_6_layout.png) |
| Video | [store/runebox_demo.mp4](store/runebox_demo.mp4) (37 s, 1920×1080), if the form accepts video. If it doesn't, link the video in the description. |

## Description (paste as Markdown)

```markdown
RuneBox gives people coming to Blender from Autodesk® Maya® software a familiar way to model: radial menus you fire with quick mouse strokes, a Space-hold menu box, construction history and the hotkeys your hands already know.

### Features
- **Rune menus** on RMB, Shift+RMB, Ctrl+RMB and Ctrl+Shift+RMB: components, tools, convert and tool options. Each depends on what is under the cursor (object, vertex, edge, face, UV, curve, bone). Also in the Graph Editor, Dope Sheet and node editors.
- **Runes:** a quick RMB stroke runs the item without drawing the menu. Each bend in the stroke goes one sub-menu deeper. Hold the mouse still and the menu appears.
- **WarmBox:** hold Space for menu rows, five zones and cameras. The bottom row follows the current workspace.
- **Menu sets = workspaces:** F2 Modeling, F3 Rigging, F4 Animation, F5 FX (Geometry Nodes), F6 Rendering (Shading).
- **Construction history:** Extrude, Bevel, Chamfer, Merge and more become editable inputs in a Channels panel. They stay editable after you select other components.
- **In-view drag:** after an operation its first value follows the mouse. Ctrl is slow, Shift is fast, Ctrl+Shift snaps, Tab goes to the next value.
- **Hotkeys:** QWER, F8–F11 component modes, 1/2/3 smooth preview, 4–7 display, Alt+mouse navigation, X/C/V snapping, D pivot, B soft selection, [ ] view undo, Shift+drag extrude, Ctrl+Shift+drag slide, K time scrub.
- **Editors** from the WarmBox, opened in place or in a new window.
- **Option boxes** (a gear opens the settings of a command) and your own rune-menu items in a text file.

### What RuneBox changes in Blender
So there are no surprises:
- **Keymap:** many keys get a Maya-style meaning in the 3D View, UV Editor and 2D editors. For example:
  - F2–F6 are menu sets (Blender's F3 search is in the WarmBox);
  - F9 is vertex mode (Adjust Last Operation moves to Y);
  - Space opens the WarmBox (play is Alt+V);
  - RMB opens rune menus;
  - Ctrl+MMB with Move/Rotate/Scale moves, rotates or scales instead of zooming.

  Disabling RuneBox restores Blender's keys.
- **Modeling workspace:** the first time a file shows the Modeling workspace, it gets a RuneBox layout (Outliner left, Channels right, Timeline below). This happens once per file. Other workspaces are left alone.
- **Rigging workspace:** created from Animation the first time you press F3, if it doesn't exist.
- **Workspace modes:** if the active object can't enter a workspace's mode (Pose Mode with a mesh), it goes to Object Mode instead of staying in Sculpt, Paint or Edit Mode.
- **Orbit around selection:** switched on while RuneBox is enabled (you can turn it off in RuneBox's preferences). Your own setting comes back when you disable RuneBox.
- **3D View header:** a menu-set menu, a History toggle and Channels / layout buttons.
- **Files:** only your own rune-menu file, in the extension's user folder.
- No internet access. The *Report a Bug / Manual (web)* buttons open your browser.

Demo video: https://github.com/andrewdrogin/RuneBox/blob/main/docs/store/runebox_demo.mp4
Manual: https://github.com/andrewdrogin/RuneBox/blob/main/docs/MANUAL.md
Bugs and requests: https://github.com/andrewdrogin/RuneBox/issues

RuneBox is not affiliated with, endorsed by or sponsored by Autodesk, Inc. Autodesk and Maya are registered trademarks of Autodesk, Inc. and/or its subsidiaries and/or affiliates in the USA and/or other countries. Maya is named only to describe who the add-on is for.
```

## Note for moderators (if the form asks)

> RuneBox is an independent GPL add-on written in pure Python, with no dependencies and no network access.
> - Keymaps go into the add-on keyconfig and are removed on disable.
> - The only user preference it touches is Orbit Around Selection. It is restored on disable.
> - The Modeling layout is applied once per file. The description lists every change.

## Possible review questions, with answers

| Question | Answer |
|---|---|
| Why does it change so many keys? | Making the keys work the way they do in Maya is the whole point of the add-on, and the description lists the changes. Disabling the add-on restores Blender's keys. |
| Trademarks? | "Maya" appears only to say who the add-on is for, and there's a disclaimer. The interface uses Blender's own names; no Autodesk names, logos or assets are used. |
| Is the marking-menu / hotbox concept patented? | The US patents for both, and their continuations, expired by 2021 (5,689,667; 5,926,178; 6,618,063; 8,832,597; 6,414,700; 6,915,492; 7,555,726; 8,234,587; 8,522,159). Source: Google Patents. |
| Does it write files? | Only the user's own menu file, in `extension_path_user`. |
