# RuneBox: metadata lives in blender_manifest.toml (Blender extension)

import math
import time
import bpy
import bmesh
import gpu
from gpu_extras.batch import batch_for_shader
from bpy_extras.view3d_utils import location_3d_to_region_2d
from mathutils import Vector
from bpy.types import Operator, Menu, AddonPreferences
from bpy.props import EnumProperty, IntProperty, BoolProperty, IntVectorProperty, StringProperty, FloatProperty

SMOOTH_MOD = "Smooth Preview"
OLD_SMOOTH_MODS = ("MayaSmooth",)
_snap_backup = {}
addon_keymaps = []


# --------------------------------------------------------------------------
# helpers
# --------------------------------------------------------------------------
def _mesh_objects(context):
    if context.mode == 'EDIT_MESH':
        return [o for o in context.objects_in_mode if o.type == 'MESH']
    return [o for o in context.selected_objects if o.type == 'MESH']


def _menu(layout, name, text=None):
    if hasattr(bpy.types, name):
        if text:
            layout.menu(name, text=text)
        else:
            layout.menu(name)


# --------------------------------------------------------------------------
# operators
# --------------------------------------------------------------------------
class RUNEBOX_OT_component_mode(Operator):
    """Switch to Object / Vertex / Edge / Face mode (F8 / F9 / F10 / F11)"""
    bl_idname = "runebox.component_mode"
    bl_label = "Component Mode"
    bl_options = {'REGISTER', 'UNDO'}

    mode: EnumProperty(items=[
        ('OBJECT', "Object", ""), ('VERT', "Vertex", ""),
        ('EDGE', "Edge", ""), ('FACE', "Face", ""),
        ('MULTI', "Multi", ""), ('TOGGLE', "Toggle", ""),
    ])
    target: StringProperty(options={'SKIP_SAVE'})   # object under the cursor (rune menu)

    def execute(self, context):
        tgt = bpy.data.objects.get(self.target) if self.target else None
        if tgt is not None and context.mode == 'OBJECT' and tgt.visible_get():
            if not tgt.select_get():   # Maya: the hovered object goes to component mode
                for o in context.selected_objects:
                    o.select_set(False)
                tgt.select_set(True)
            context.view_layer.objects.active = tgt
        obj = context.active_object
        if obj is None:
            return {'CANCELLED'}
        mode = self.mode
        if mode == 'TOGGLE':
            mode = 'OBJECT' if context.mode != 'OBJECT' else 'COMPONENT'
        if mode == 'OBJECT':
            if context.mode != 'OBJECT':
                bpy.ops.object.mode_set(mode='OBJECT')
            return {'FINISHED'}
        if obj.type not in {'MESH', 'CURVE', 'SURFACE', 'LATTICE', 'ARMATURE', 'META', 'FONT', 'GREASEPENCIL'}:
            return {'CANCELLED'}
        if not context.mode.startswith('EDIT'):
            bpy.ops.object.mode_set(mode='EDIT')
        if obj.type == 'MESH' and mode != 'COMPONENT':
            ts = context.tool_settings
            if mode == 'MULTI':
                ts.mesh_select_mode = (True, True, True)
            else:
                bpy.ops.mesh.select_mode(type=mode, use_expand=False, use_extend=False)
        return {'FINISHED'}


class RUNEBOX_OT_convert_selection(Operator):
    """Convert component selection (Ctrl+F9 / F10 / F11)"""
    bl_idname = "runebox.convert_selection"
    bl_label = "Convert Selection"
    bl_options = {'REGISTER', 'UNDO'}

    to: EnumProperty(items=[('VERT', "Vertices", ""), ('EDGE', "Edges", ""), ('FACE', "Faces", "")])

    def execute(self, context):
        import bmesh
        if context.mode != 'EDIT_MESH':
            bpy.ops.object.mode_set(mode='EDIT')
        v, e, f = context.tool_settings.mesh_select_mode
        src = 'FACE' if f else 'EDGE' if e else 'VERT'
        # Maya: every component that touches the selection (edge -> its 2 verts, vert -> all its faces)
        picked = {}
        for ob in context.objects_in_mode_unique_data:
            if ob.type != 'MESH':
                continue
            bm = bmesh.from_edit_mesh(ob.data)
            sel = [x for x in (bm.faces if src == 'FACE' else bm.edges if src == 'EDGE' else bm.verts) if x.select]
            if src == self.to:
                continue
            if self.to == 'VERT':
                out = {vv.index for x in sel for vv in x.verts}
            elif self.to == 'EDGE':
                out = {ee.index for x in sel for ee in (x.edges if src == 'FACE' else x.link_edges)}
            else:
                out = {ff.index for x in sel for ff in x.link_faces}
            picked[ob.name] = out
        bpy.ops.mesh.select_mode(type=self.to)
        for ob in context.objects_in_mode_unique_data:
            if ob.name not in picked:
                continue
            bm = bmesh.from_edit_mesh(ob.data)
            for seq in (bm.verts, bm.edges, bm.faces):
                for x in seq:
                    x.select = False
            seq = bm.verts if self.to == 'VERT' else bm.edges if self.to == 'EDGE' else bm.faces
            seq.ensure_lookup_table()
            for i in picked[ob.name]:
                seq[i].select = True
            bm.select_flush_mode()
            bmesh.update_edit_mesh(ob.data, loop_triangles=False, destructive=False)
        return {'FINISHED'}


class RUNEBOX_OT_smooth_preview(Operator):
    """Smooth mesh preview: 1 = off, 2 = cage + smooth, 3 = smooth; PgUp/PgDn = level"""
    bl_idname = "runebox.smooth_preview"
    bl_label = "Smooth Mesh Preview"
    bl_options = {'REGISTER', 'UNDO'}

    level: IntProperty(default=3, min=0, max=3)
    step: IntProperty(default=0, min=-1, max=1)

    def execute(self, context):
        objs = _mesh_objects(context)
        if not objs:
            self.report({'WARNING'}, "Select a mesh")
            return {'CANCELLED'}
        for obj in objs:
            mod = obj.modifiers.get(SMOOTH_MOD) or next(
                (obj.modifiers.get(n) for n in OLD_SMOOTH_MODS if obj.modifiers.get(n)), None)
            if self.step:
                if mod:
                    mod.levels = max(0, min(6, mod.levels + self.step))
                continue
            if self.level == 1:
                if mod:
                    obj.modifiers.remove(mod)
                obj.show_wire = False
                continue
            if mod is None:
                mod = obj.modifiers.new(SMOOTH_MOD, 'SUBSURF')
                mod.levels = 2
                mod.render_levels = 2
            mod.show_viewport = True
            mod.show_in_editmode = True
            mod.show_on_cage = (self.level == 3)
            obj.show_wire = (self.level == 2)
            if hasattr(mod, "use_limit_surface"):
                mod.use_limit_surface = True
        return {'FINISHED'}


class RUNEBOX_OT_display(Operator):
    """4 wireframe, 5 shaded, 6 textured, 7 lit"""
    bl_idname = "runebox.display"
    bl_label = "Viewport Display"

    mode: EnumProperty(items=[('4', "Wireframe", ""), ('5', "Shaded", ""),
                              ('6', "Textured", ""), ('7', "Lit", "")])

    def execute(self, context):
        sh = context.space_data.shading
        if self.mode == '4':
            sh.type = 'WIREFRAME'
        elif self.mode == '5':
            sh.type = 'SOLID'
            sh.color_type = 'MATERIAL'
        elif self.mode == '6':
            sh.type = 'SOLID'
            sh.color_type = 'TEXTURE'
        else:
            sh.type = 'MATERIAL'
        return {'FINISHED'}


class RUNEBOX_OT_delete(Operator):
    """Delete objects or components (edges/verts dissolve, faces delete)"""
    bl_idname = "runebox.delete"
    bl_label = "Delete"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        if context.mode == 'OBJECT':
            bpy.ops.object.delete(use_global=False, confirm=False)
        elif context.mode == 'EDIT_MESH':
            v, e, f = context.tool_settings.mesh_select_mode
            if f:
                bpy.ops.runebox.history_op(kind='DELETE_FACE')
            elif e:
                bpy.ops.mesh.dissolve_edges(use_verts=True)
            else:
                bpy.ops.mesh.dissolve_verts()
        else:
            try:
                bpy.ops.wm.call_menu(name="VIEW3D_MT_edit_mesh_delete")
            except Exception:
                return {'CANCELLED'}
        return {'FINISHED'}


class RUNEBOX_OT_group(Operator):
    """Group selected objects under a new empty (Ctrl+G)"""
    bl_idname = "runebox.group"
    bl_label = "Group"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        sel = list(context.selected_objects)
        if not sel:
            return {'CANCELLED'}
        grp = bpy.data.objects.new("group1", None)
        grp.empty_display_size = 0.5
        context.collection.objects.link(grp)
        for o in sel:
            mw = o.matrix_world.copy()
            o.parent = grp
            o.matrix_world = mw
        for o in sel:
            o.select_set(False)
        grp.select_set(True)
        context.view_layer.objects.active = grp
        return {'FINISHED'}


class RUNEBOX_OT_separate(Operator):
    """Separate mesh into loose parts (Mesh > Separate)"""
    bl_idname = "runebox.separate"
    bl_label = "Separate"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        was = context.mode
        if was != 'EDIT_MESH':
            bpy.ops.object.mode_set(mode='EDIT')
            bpy.ops.mesh.select_all(action='SELECT')
        bpy.ops.mesh.separate(type='LOOSE')
        if was == 'OBJECT':
            bpy.ops.object.mode_set(mode='OBJECT')
        return {'FINISHED'}


class RUNEBOX_OT_hold(Operator):
    """Hold-key modifiers: X grid / C edge / V vertex snap, D pivot edit"""
    bl_idname = "runebox.hold"
    bl_label = "Hold Key"

    what: EnumProperty(items=[('GRID', "Grid", ""), ('EDGE', "Edge", ""),
                              ('VERTEX', "Vertex", ""), ('PIVOT', "Pivot", ""),
                              ('STEP', "Step snap (J)", "")])
    state: EnumProperty(items=[('PRESS', "Press", ""), ('RELEASE', "Release", "")])

    def execute(self, context):
        ts = context.tool_settings
        if self.what == 'PIVOT':
            if hasattr(ts, "use_transform_data_origin"):
                ts.use_transform_data_origin = (self.state == 'PRESS')
            return {'FINISHED'}
        attr = "snap_elements_base" if hasattr(ts, "snap_elements_base") else "snap_elements"
        if self.state == 'PRESS':
            if self.what not in _snap_backup:
                _snap_backup[self.what] = (ts.use_snap, set(getattr(ts, attr)))
            elem = {'GRID': 'INCREMENT', 'EDGE': 'EDGE', 'VERTEX': 'VERTEX', 'STEP': 'INCREMENT'}[self.what]
            try:
                setattr(ts, attr, {elem})
            except TypeError:
                setattr(ts, attr, {'INCREMENT'})
            if self.what == 'GRID' and hasattr(ts, "use_snap_grid_absolute"):
                ts.use_snap_grid_absolute = True
            ts.use_snap = True
        else:
            prev = _snap_backup.pop(self.what, None)
            if prev:
                ts.use_snap = prev[0]
                try:
                    setattr(ts, attr, prev[1])
                except TypeError:
                    pass
        return {'FINISHED'}


class RUNEBOX_OT_insert_pivot(Operator):
    """Toggle pivot edit mode (Insert)"""
    bl_idname = "runebox.insert_pivot"
    bl_label = "Toggle Pivot Edit"

    def execute(self, context):
        ts = context.tool_settings
        if hasattr(ts, "use_transform_data_origin"):
            ts.use_transform_data_origin = not ts.use_transform_data_origin
            self.report({'INFO'}, "Pivot edit " + ("ON" if ts.use_transform_data_origin else "OFF"))
        return {'FINISHED'}


class RUNEBOX_OT_soft_select(Operator):
    """B: toggle soft selection. Hold B + LMB/MMB drag: change the falloff radius"""
    bl_idname = "runebox.soft_select"
    bl_label = "Soft Select"

    def _set(self, context, on):
        ts = context.tool_settings
        if context.mode == 'OBJECT':
            ts.use_proportional_edit_objects = on
        else:
            ts.use_proportional_edit = on

    def execute(self, context):
        ts = context.tool_settings
        cur = ts.use_proportional_edit_objects if context.mode == 'OBJECT' else ts.use_proportional_edit
        self._set(context, not cur)
        return {'FINISHED'}

    def invoke(self, context, event):
        # from a menu button (not the B key) it is a plain toggle
        if context.area is None or context.area.type != 'VIEW_3D' or event.type != 'B':
            return self.execute(context)
        self.dragged = self.held = False
        self.last_x = event.mouse_x
        self.center = Vector((event.mouse_region_x, event.mouse_region_y))
        self._handle = bpy.types.SpaceView3D.draw_handler_add(self._draw, (context,), 'WINDOW', 'POST_PIXEL')
        context.window_manager.modal_handler_add(self)
        return {'RUNNING_MODAL'}

    def _finish(self, context):
        bpy.types.SpaceView3D.draw_handler_remove(self._handle, 'WINDOW')
        if context.area:
            context.area.header_text_set(None)
            context.area.tag_redraw()

    def modal(self, context, event):
        ts = context.tool_settings
        if event.type == 'B':
            if event.value != 'RELEASE':
                return {'RUNNING_MODAL'}               # key repeat
            if not self.dragged:
                self.execute(context)                  # tap = toggle
            self._finish(context)
            return {'FINISHED'}
        if event.type in {'LEFTMOUSE', 'MIDDLEMOUSE'}:
            self.held = event.value == 'PRESS'
            if self.held:
                self.dragged = True
                self.last_x = event.mouse_x
                self.center = Vector((event.mouse_region_x, event.mouse_region_y))
                self._set(context, True)
                self.absolute = event.type == 'MIDDLEMOUSE'      # Maya: B+MMB starts from 0
                if self.absolute:
                    self.start_x = event.mouse_x
            return {'RUNNING_MODAL'}
        if event.type == 'MOUSEMOVE' and self.held:
            if getattr(self, "absolute", False):
                ts.proportional_size = max(1e-3, (event.mouse_x - self.start_x) * 0.01)
            else:
                ts.proportional_size = max(1e-4, ts.proportional_size * math.exp((event.mouse_x - self.last_x) * 0.01))
            self.last_x = event.mouse_x
            context.area.header_text_set(f"Soft Select falloff radius: {ts.proportional_size:.3g}")
            context.area.tag_redraw()
            return {'RUNNING_MODAL'}
        if event.type == 'MOUSEMOVE':
            return {'PASS_THROUGH'}
        if event.value == 'PRESS':                     # B release got lost (focus change): bail out
            self._finish(context)
            return {'CANCELLED', 'PASS_THROUGH'}
        return {'RUNNING_MODAL'}

    def _draw(self, context):
        if not self.held or context.region_data is None:
            return
        # radius in pixels: project a falloff-sized step at the active object's depth
        rv3d, region = context.region_data, context.region
        obj = context.active_object
        origin = obj.matrix_world.translation if obj else context.scene.cursor.location
        right = rv3d.view_rotation @ Vector((1.0, 0.0, 0.0))
        a = location_3d_to_region_2d(region, rv3d, origin)
        b = location_3d_to_region_2d(region, rv3d, origin + right * context.tool_settings.proportional_size)
        if a is None or b is None:
            return
        r = (b - a).length
        pts = [self.center + Vector((math.cos(t), math.sin(t))) * r
               for t in (i * math.tau / 64 for i in range(65))]
        sh = gpu.shader.from_builtin('UNIFORM_COLOR')
        batch = batch_for_shader(sh, 'LINE_STRIP', {"pos": [tuple(p) for p in pts]})
        sh.uniform_float("color", (1.0, 0.6, 0.1, 1.0))
        batch.draw(sh)


TW_PICK_PX = 25          # pick radius around the cursor, pixels
TW_PASS = {'MIDDLEMOUSE', 'WHEELUPMOUSE', 'WHEELDOWNMOUSE', 'TRACKPADPAN', 'TRACKPADZOOM',
           'MOUSEROTATE', 'LEFT_SHIFT', 'RIGHT_SHIFT', 'LEFT_CTRL', 'RIGHT_CTRL',
           'LEFT_ALT', 'RIGHT_ALT', 'OSKEY', 'TIMER', 'INBETWEEN_MOUSEMOVE'}


def _dist_seg(p, a, b):
    ab = b - a
    t = 0.0 if ab.length_squared == 0 else max(0.0, min(1.0, (p - a).dot(ab) / ab.length_squared))
    return (a + ab * t - p).length


def _target_weld(bm, src, tgt, edges):
    """Weld vertex (or edge) index `src` onto `tgt`; the target keeps its position."""
    bm.verts.ensure_lookup_table()
    bm.edges.ensure_lookup_table()
    if edges:
        s, t = list(bm.edges[src].verts), list(bm.edges[tgt].verts)
        shared = set(s) & set(t)
        if shared:      # neighbour edges: only the free ends meet
            tmap = {next(v for v in s if v not in shared): next(v for v in t if v not in shared)}
        else:
            a, b = s
            c, d = t
            if (a.co - c.co).length + (b.co - d.co).length > (a.co - d.co).length + (b.co - c.co).length:
                c, d = d, c
            tmap = {a: c, b: d}
    else:
        tmap = {bm.verts[src]: bm.verts[tgt]}
    bmesh.ops.weld_verts(bm, targetmap=tmap)
    bm.verts.index_update()
    bm.edges.index_update()


class RUNEBOX_OT_target_weld(Operator):
    """Weld to Target: drag a vertex (edge in edge mode) onto another one and it welds there.
    Stays active for more welds; RMB / Esc / any key exits"""
    bl_idname = "runebox.target_weld"
    bl_label = "Weld to Target"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        return context.mode == 'EDIT_MESH' and context.edit_object is not None

    def execute(self, context):
        # non-interactive call (F3, scripts): weld the selection onto the last selected vertex
        try:
            return bpy.ops.mesh.merge(type='LAST')
        except TypeError:
            self.report({'WARNING'}, "Select source vertex, then Shift-click the target vertex")
            return {'CANCELLED'}

    def invoke(self, context, event):
        if context.area is None or context.area.type != 'VIEW_3D':
            return self.execute(context)
        ts = context.tool_settings
        self.obj = context.edit_object
        self.edges = ts.mesh_select_mode[1] and not ts.mesh_select_mode[0]
        self.src = self.hover = None
        self.mouse = Vector((event.mouse_region_x, event.mouse_region_y))
        self._proj_key = None
        self._area = context.area.as_pointer()
        self._handle = bpy.types.SpaceView3D.draw_handler_add(self._draw, (), 'WINDOW', 'POST_PIXEL')
        context.workspace.status_text_set(
            f"Weld to Target: drag a{'n edge' if self.edges else ' vertex'} onto the target   |   RMB / Esc: exit")
        context.window_manager.modal_handler_add(self)
        return {'RUNNING_MODAL'}

    # -- picking ----------------------------------------------------------
    def _project(self, context, bm):
        rv3d = context.region_data
        key = (tuple(tuple(r) for r in rv3d.perspective_matrix), context.region.width,
               context.region.height, len(bm.verts))
        if key != self._proj_key:
            # shortcut: no occlusion test, back verts are pickable; add a depth check if it bites
            mw, region = self.obj.matrix_world, context.region
            self._proj = [None if v.hide else location_3d_to_region_2d(region, rv3d, mw @ v.co)
                          for v in bm.verts]
            self._proj_key = key
        return self._proj

    def _pick(self, context, exclude=None):
        bm = bmesh.from_edit_mesh(self.obj.data)
        bm.verts.ensure_lookup_table()
        p = self._project(context, bm)
        m, best, best_d = self.mouse, None, TW_PICK_PX
        if self.edges:
            for e in bm.edges:
                a, b = p[e.verts[0].index], p[e.verts[1].index]
                if e.hide or e.index == exclude or a is None or b is None:
                    continue
                d = _dist_seg(m, a, b)
                if d < best_d:
                    best, best_d = e.index, d
        else:
            for i, c in enumerate(p):
                if c is None or i == exclude:
                    continue
                d = (c - m).length
                if d < best_d:
                    best, best_d = i, d
        return best

    # -- modal ------------------------------------------------------------
    def modal(self, context, event):
        if context.mode != 'EDIT_MESH' or context.edit_object != self.obj or context.area is None:
            return self._finish(context)
        context.area.tag_redraw()
        if event.type in TW_PASS or event.type.startswith(('NDOF', 'NUMPAD')) \
                or (event.alt and event.type in {'LEFTMOUSE', 'RIGHTMOUSE'}):
            return {'PASS_THROUGH'}                    # Alt+mouse / MMB / wheel: navigate
        if event.type == 'MOUSEMOVE':
            self.mouse = Vector((event.mouse_region_x, event.mouse_region_y))
            self.hover = self._pick(context, exclude=self.src)
            return {'RUNNING_MODAL'}
        if event.type == 'LEFTMOUSE':
            if event.value == 'PRESS':
                self.src, self.hover = self._pick(context), None
            elif event.value == 'RELEASE' and self.src is not None:
                tgt = self._pick(context, exclude=self.src)
                if tgt is not None:
                    _target_weld(bmesh.from_edit_mesh(self.obj.data), self.src, tgt, self.edges)
                    bmesh.update_edit_mesh(self.obj.data)
                    self._proj_key = None
                    bpy.ops.ed.undo_push(message="Weld to Target")
                self.src = self.hover = None
            return {'RUNNING_MODAL'}
        if event.type in {'RIGHTMOUSE', 'ESC', 'RET'}:
            return self._finish(context)
        if event.value == 'PRESS':                     # any other key (W, Ctrl+Z, Tab...) exits and runs
            self._finish(context)
            return {'CANCELLED', 'PASS_THROUGH'}
        return {'RUNNING_MODAL'}

    def _finish(self, context):
        if self._handle is not None:
            bpy.types.SpaceView3D.draw_handler_remove(self._handle, 'WINDOW')
            self._handle = None
        context.workspace.status_text_set(None)
        if context.area:
            context.area.tag_redraw()
        return {'CANCELLED'}       # every weld already pushed its own undo step

    # -- drawing ----------------------------------------------------------
    def _draw(self):
        ctx = bpy.context
        if ctx.area is None or ctx.area.as_pointer() != self._area:
            return
        try:
            bm = bmesh.from_edit_mesh(self.obj.data)
            bm.verts.ensure_lookup_table()
            bm.edges.ensure_lookup_table()
            p = self._project(ctx, bm)

            def segs(i):
                if i is None:
                    return []
                if self.edges:
                    a, b = (p[v.index] for v in bm.edges[i].verts)
                    return [] if a is None or b is None else [a, b]
                c = p[i]
                if c is None:
                    return []
                q = [c + Vector(o) for o in ((-6, -6), (6, -6), (6, 6), (-6, 6))]
                return [q[0], q[1], q[1], q[2], q[2], q[3], q[3], q[0]]

            lines = [(segs(self.src), (1.0, 0.45, 0.0, 1.0)), (segs(self.hover), (1.0, 1.0, 0.0, 1.0))]
            src = segs(self.src)
            if src:
                start = sum(src, Vector((0, 0))) / len(src)
                end = self.mouse
                hov = segs(self.hover)
                if hov:
                    end = sum(hov, Vector((0, 0))) / len(hov)
                lines.append(([start, end], (1.0, 1.0, 1.0, 1.0)))
        except (ReferenceError, IndexError, ValueError, AttributeError):
            return
        sh = gpu.shader.from_builtin('UNIFORM_COLOR')
        gpu.state.line_width_set(3.0)
        for pts, col in lines:
            if pts:
                batch = batch_for_shader(sh, 'LINES', {"pos": [tuple(v) for v in pts]})
                sh.uniform_float("color", col)
                batch.draw(sh)
        gpu.state.line_width_set(1.0)


_last_toggle = [0.0, (0, 0)]     # time, region position of the last Shift+PRESS toggle


def _consume(res):
    # view3d.select returns PASS_THROUGH; passing that on lets Blender's own Shift+click toggle again
    return {'FINISHED'} if 'FINISHED' in res else {'CANCELLED'}


def _sel_key(obj, el):
    return None if el is None else (obj.name, type(el).__name__, el.index)


def _bake_if_live(context):
    if context.mode == 'EDIT_MESH' and any(_live_history(o) for o in context.objects_in_mode):
        _commit_in_mode(context)


def _commit_in_mode(context):
    objs = [o for o in context.objects_in_mode if _live_history(o)]
    bpy.ops.object.mode_set(mode='OBJECT')
    for o in objs:
        _commit(o)
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.mesh.select_all(action='DESELECT')


class RUNEBOX_OT_select_toggle(Operator):
    """Shift+click: toggles the clicked object / component.
    (Blender's Shift+click first only makes an already selected item active.)"""
    bl_idname = "runebox.select_toggle"
    bl_label = "Toggle Select"
    bl_options = {'REGISTER', 'UNDO'}

    location: IntVectorProperty(size=2, options={'SKIP_SAVE'})

    def invoke(self, context, event):
        # Bound to Shift+PRESS (tool keymaps, W/E/R) and Shift+CLICK (Q / select box).
        # A press that already toggled must not toggle again on its click.
        pos = (event.mouse_region_x, event.mouse_region_y)
        t, p = _last_toggle
        if event.value == 'CLICK' and time.time() - t < 1.0 and abs(pos[0] - p[0]) + abs(pos[1] - p[1]) < 8:
            _last_toggle[0] = 0.0
            return {'FINISHED'}         # consume the click: Blender's own Shift+click must not run
        _last_toggle[:] = [time.time(), pos] if event.value == 'PRESS' else [0.0, (0, 0)]
        self.location = pos
        return self.execute(context)

    def execute(self, context):
        loc = tuple(self.location)
        _bake_if_live(context)
        if context.mode == 'EDIT_MESH':
            # shortcut: O(mesh) scan per click to know what was selected before; fine below ~1M elements
            before, act0 = set(), None
            for o in context.objects_in_mode:
                bm = bmesh.from_edit_mesh(o.data)
                for seq in (bm.verts, bm.edges, bm.faces):
                    seq.index_update()
                    before.update(_sel_key(o, e) for e in seq if e.select)
                if o == context.edit_object:
                    act0 = _sel_key(o, bm.select_history.active)
            res = bpy.ops.view3d.select(toggle=True, location=loc)
            obj = context.edit_object
            bm = bmesh.from_edit_mesh(obj.data)
            el = bm.select_history.active
            k = _sel_key(obj, el)
            if el is not None and el.select and k in before and k != act0:
                el.select_set(False)
                bm.select_history.discard(el)
                bm.select_flush_mode()
                bmesh.update_edit_mesh(obj.data)
            return _consume(res)
        vl = context.view_layer
        before = {o.name for o in context.selected_objects}
        act0 = vl.objects.active
        res = bpy.ops.view3d.select(toggle=True, location=loc)
        act = vl.objects.active
        if act is not None and act != act0 and act.name in before and act.select_get():
            act.select_set(False)
            vl.objects.active = act0
        return _consume(res)


class RUNEBOX_OT_gizmo_extrude(Operator):
    """Shift+drag the Move / Rotate / Scale manipulator in edit mode extrudes, then drags the new geometry"""
    bl_idname = "runebox.gizmo_extrude"
    bl_label = "Shift-drag Extrude"

    TOOLS = {"builtin.move", "builtin.rotate", "builtin.scale", "builtin.transform"}

    def invoke(self, context, event):
        # shortcut: the generic gizmo keymap also serves the navigation gizmo; skip its corner
        r, s = context.region, context.preferences.system.ui_scale
        if r and event.mouse_region_x > r.width - 140 * s and event.mouse_region_y > r.height - 260 * s:
            return {'PASS_THROUGH'}
        return self.execute(context)

    def execute(self, context):
        if context.mode != 'EDIT_MESH' or context.area is None or context.area.type != 'VIEW_3D':
            return {'PASS_THROUGH'}
        try:
            tool = context.workspace.tools.from_space_view3d_mode(context.mode).idname
        except (AttributeError, RuntimeError, TypeError):
            return {'PASS_THROUGH'}
        v, e, f = context.tool_settings.mesh_select_mode
        if tool not in self.TOOLS or (v and not e and not f):   # Maya: faces / edges only
            return {'PASS_THROUGH'}
        if not any(o.data.total_edge_sel for o in context.objects_in_mode if o.type == 'MESH'):
            return {'PASS_THROUGH'}
        bpy.ops.mesh.extrude_region()
        bpy.ops.ed.undo_push(message="Extrude")
        return {'PASS_THROUGH'}     # the gizmo keymap item below now drags the extruded part


class RUNEBOX_OT_slide(Operator):
    """Ctrl+Shift+drag the manipulator, or Ctrl+Shift+MMB-drag anywhere, slides components along their edges"""
    bl_idname = "runebox.slide"
    bl_label = "Slide Components"

    def invoke(self, context, event):
        if context.mode != 'EDIT_MESH':
            return {'PASS_THROUGH'}
        r, s = context.region, context.preferences.system.ui_scale
        if r and event.mouse_region_x > r.width - 140 * s and event.mouse_region_y > r.height - 260 * s:
            return {'PASS_THROUGH'}                      # navigation gizmo corner
        v, e, f = context.tool_settings.mesh_select_mode
        if v and not e and not f:
            bpy.ops.transform.vert_slide('INVOKE_DEFAULT', release_confirm=True)
        else:
            bpy.ops.transform.edge_slide('INVOKE_DEFAULT', release_confirm=True)
        return {'FINISHED'}


class RUNEBOX_OT_ctrl_mmb(Operator):
    """Ctrl+MMB-drag in component mode. Move: along normals, Rotate: local X, Scale: local Y and Z"""
    bl_idname = "runebox.ctrl_mmb"
    bl_label = "Ctrl+MMB Transform"

    def invoke(self, context, event):
        if context.mode != 'EDIT_MESH':
            return {'PASS_THROUGH'}
        try:
            tool = context.workspace.tools.from_space_view3d_mode(context.mode).idname
        except (AttributeError, RuntimeError, TypeError):
            return {'PASS_THROUGH'}
        if tool == "builtin.move":
            bpy.ops.transform.shrink_fatten('INVOKE_DEFAULT', release_confirm=True)
        elif tool == "builtin.rotate":
            bpy.ops.transform.rotate('INVOKE_DEFAULT', release_confirm=True, orient_type='LOCAL',
                                     constraint_axis=(True, False, False))
        elif tool == "builtin.scale":
            bpy.ops.transform.resize('INVOKE_DEFAULT', release_confirm=True, orient_type='LOCAL',
                                     constraint_axis=(False, True, True))
        else:
            return {'PASS_THROUGH'}
        return {'FINISHED'}


class RUNEBOX_OT_multi_component(Operator):
    """F7 / Ctrl+Tab: multi-component mode (vertices, edges and faces at once)"""
    bl_idname = "runebox.multi_component"
    bl_label = "Multi-Component"

    def execute(self, context):
        if context.mode != 'EDIT_MESH':
            if context.active_object is None or context.active_object.type != 'MESH':
                return {'CANCELLED'}
            bpy.ops.object.mode_set(mode='EDIT')
        context.tool_settings.mesh_select_mode = (True, True, True)
        return {'FINISHED'}


class RUNEBOX_OT_time_scrub(Operator):
    """hold K and drag (LMB or MMB) in a view to scrub time"""
    bl_idname = "runebox.time_scrub"
    bl_label = "Scrub Time"

    def invoke(self, context, event):
        self.drag = False
        context.window_manager.modal_handler_add(self)
        return {'RUNNING_MODAL'}

    def modal(self, context, event):
        sc = context.scene
        if event.type == 'K' and event.value == 'RELEASE':
            if context.area:
                context.area.header_text_set(None)
            return {'FINISHED'}
        if event.type in {'LEFTMOUSE', 'MIDDLEMOUSE'}:
            self.drag = event.value == 'PRESS'
            self.x0, self.f0 = event.mouse_x, sc.frame_current
            return {'RUNNING_MODAL'}
        if event.type == 'MOUSEMOVE' and self.drag:
            sc.frame_set(int(self.f0 + (event.mouse_x - self.x0) / 8))
            if context.area:
                context.area.header_text_set(f"Frame {sc.frame_current}")
            return {'RUNNING_MODAL'}
        return {'RUNNING_MODAL'} if event.type in {'K', 'MOUSEMOVE'} else {'PASS_THROUGH'}


_VIEW_HIST = {}      # area pointer -> [list of views, index]


def _view_state(r3d):
    return (tuple(r3d.view_location), tuple(r3d.view_rotation), r3d.view_distance, r3d.view_perspective)


_WS_SEEN = {}


def _fix_mode(win):
    """After a workspace switch: if Blender could not enter the workspace's mode (Pose Mode with a mesh
    active), it leaves the old one (Sculpt, Paint, Edit). Go to Object Mode instead."""
    try:
        obj = win.view_layer.objects.active
        want = win.workspace.object_mode
        if obj is None or obj.mode in {want, 'OBJECT'} or (want == 'EDIT' and obj.mode == 'EDIT'):
            return
        with bpy.context.temp_override(window=win):
            bpy.ops.object.mode_set(mode='OBJECT')
    except (RuntimeError, AttributeError, ReferenceError):
        pass


def _view_watch():
    """[ and ]: record each settled camera view of every 3D view; fix the mode after a workspace switch."""
    try:
        maya_ws = _ws_get(MAYA_WS)
        for win in bpy.context.window_manager.windows:
            key = win.as_pointer()
            if _WS_SEEN.get(key) != win.workspace.name:
                if key in _WS_SEEN:
                    _fix_mode(win)
                _WS_SEEN[key] = win.workspace.name
            if maya_ws is not None and win.workspace == maya_ws and not maya_ws.get("maya_flow"):
                _style_modeling(win)          # first time this file shows Modeling: RuneBox layout
            for a in win.screen.areas:
                if a.type != 'VIEW_3D':
                    continue
                st = _view_state(a.spaces.active.region_3d)
                h = _VIEW_HIST.setdefault(a.as_pointer(), [[st], 0, st])
                if st != h[2]:
                    h[2] = st                                  # still moving: wait one tick
                elif st != h[0][h[1]]:
                    del h[0][h[1] + 1:]
                    h[0].append(st)
                    h[0] = h[0][-50:]
                    h[1] = len(h[0]) - 1
    except (AttributeError, ReferenceError):
        pass
    return 0.3


class RUNEBOX_OT_view_history(Operator):
    """[ / ]: undo / redo camera view changes"""
    bl_idname = "runebox.view_history"
    bl_label = "Undo / Redo View"

    step: IntProperty(default=-1)

    def execute(self, context):
        a = context.area
        h = _VIEW_HIST.get(a.as_pointer()) if a else None
        if not h or not 0 <= h[1] + self.step < len(h[0]):
            return {'CANCELLED'}
        h[1] += self.step
        loc, rot, dist, persp = h[0][h[1]]
        r3d = context.space_data.region_3d
        r3d.view_location, r3d.view_rotation, r3d.view_distance, r3d.view_perspective = loc, rot, dist, persp
        h[2] = h[0][h[1]]
        return {'FINISHED'}


class RUNEBOX_OT_reset_transform(Operator):
    """Reset Transformations: zero translate/rotate, scale 1"""
    bl_idname = "runebox.reset_transform"
    bl_label = "Reset Transformations"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        bpy.ops.object.location_clear()
        bpy.ops.object.rotation_clear()
        bpy.ops.object.scale_clear()
        return {'FINISHED'}


class RUNEBOX_OT_dolly(Operator):
    """Alt+RMB dolly: horizontal and vertical drag both zoom (right / down = in)"""
    bl_idname = "runebox.dolly"
    bl_label = "Dolly"

    @classmethod
    def poll(cls, context):
        return context.region_data is not None

    def invoke(self, context, event):
        rv3d = context.region_data
        if rv3d.view_perspective == 'CAMERA':      # camera view: Blender zooms the frame instead
            return bpy.ops.view3d.zoom('INVOKE_DEFAULT')
        self.rv3d = rv3d
        self.last = (event.mouse_x, event.mouse_y)
        context.window_manager.modal_handler_add(self)
        return {'RUNNING_MODAL'}

    def modal(self, context, event):
        if event.type in {'MOUSEMOVE', 'INBETWEEN_MOUSEMOVE'}:
            dx, dy = event.mouse_x - self.last[0], event.mouse_y - self.last[1]
            self.last = (event.mouse_x, event.mouse_y)
            k = -0.005 if getattr(_prefs(), "dolly_invert", False) else 0.005
            self.rv3d.view_distance = max(1e-4, self.rv3d.view_distance * math.exp(-(dx - dy) * k))
            context.area.tag_redraw()
        elif (event.type == 'RIGHTMOUSE' and event.value == 'RELEASE') or event.type == 'ESC':
            return {'FINISHED'}
        return {'RUNNING_MODAL'}


class RUNEBOX_OT_dolly_2d(Operator):
    """Alt+RMB zoom in UV / node (Shader Editor) editors: horizontal and vertical drag both zoom"""
    bl_idname = "runebox.dolly_2d"
    bl_label = "Dolly 2D"

    @classmethod
    def poll(cls, context):
        return context.area is not None and context.region is not None

    def invoke(self, context, event):
        self.last = (event.mouse_x, event.mouse_y)
        context.window_manager.modal_handler_add(self)
        return {'RUNNING_MODAL'}

    def modal(self, context, event):
        if event.type in {'MOUSEMOVE', 'INBETWEEN_MOUSEMOVE'}:
            dx, dy = event.mouse_x - self.last[0], event.mouse_y - self.last[1]
            self.last = (event.mouse_x, event.mouse_y)
            sign = -1 if getattr(_prefs(), "dolly_invert", False) else 1
            d = (dx - dy) * sign
            # zoom_in trims `fac` of the view from each side: fac = (1 - 1/f) / 2
            fac = lambda f: (1.0 - 1.0 / f) / 2.0
            if context.area.type == 'IMAGE_EDITOR':
                if d:
                    bpy.ops.image.view_zoom(factor=math.exp(d * 0.005))
            elif context.area.type in {'GRAPH_EDITOR', 'DOPESHEET_EDITOR'}:
                # Maya Graph Editor: horizontal drag zooms time, vertical zooms values
                bpy.ops.view2d.zoom_in(zoomfacx=fac(math.exp(dx * sign * 0.005)),
                                       zoomfacy=fac(math.exp(-dy * sign * 0.005)))
            elif d:
                f = fac(math.exp(d * 0.005))
                bpy.ops.view2d.zoom_in(zoomfacx=f, zoomfacy=f)
        elif (event.type == 'RIGHTMOUSE' and event.value == 'RELEASE') or event.type == 'ESC':
            return {'FINISHED'}
        return {'RUNNING_MODAL'}


MAYA_BG = [(0.0, 0.0, 0.0), (0.24, 0.24, 0.24), (0.63, 0.63, 0.63)]


class RUNEBOX_OT_background(Operator):
    """Alt+B: cycle viewport background (gradient, black, dark grey, light grey)"""
    bl_idname = "runebox.background"
    bl_label = "Cycle Background"

    def execute(self, context):
        sh = context.space_data.shading
        if sh.background_type != 'VIEWPORT':
            sh.background_type = 'VIEWPORT'
            sh.background_color = MAYA_BG[0]
            return {'FINISHED'}
        cur = tuple(sh.background_color)
        i = next((i for i, c in enumerate(MAYA_BG) if all(abs(a - b) < 1e-3 for a, b in zip(cur, c))), -1)
        if i == len(MAYA_BG) - 1:
            sh.background_type = 'THEME'
        else:
            sh.background_color = MAYA_BG[i + 1]
        return {'FINISHED'}


def _focus_channel_box(window, area, tries=10):
    """Open the 'Channels' sidebar tab; a freshly shown sidebar has no tabs until it draws, so retry."""
    try:
        ui = next(r for r in area.regions if r.type == 'UI')
        with bpy.context.temp_override(window=window, area=area, region=ui):
            ui.active_panel_category = "Channels"
        return None
    except (TypeError, AttributeError, ReferenceError, StopIteration):
        pass
    if tries:
        bpy.app.timers.register(lambda: _focus_channel_box(window, area, tries - 1), first_interval=0.1)
    return None


class RUNEBOX_OT_channel_box(Operator):
    """Show / hide the Channels (right sidebar, 'Channels' tab) (Ctrl+A)"""
    bl_idname = "runebox.channel_box"
    bl_label = "Channels"

    def execute(self, context):
        sd = context.space_data
        if sd is None or not hasattr(sd, "show_region_ui"):
            return {'CANCELLED'}
        region = next((r for r in context.area.regions if r.type == 'UI'), None)
        on_tab = region is not None and getattr(region, "active_panel_category", "") == "Channels"
        if sd.show_region_ui and on_tab:
            sd.show_region_ui = False
            return {'FINISHED'}
        sd.show_region_ui = True
        _focus_channel_box(context.window, context.area)
        return {'FINISHED'}


ZONE_MENUS = {
    'N': ("RUNEBOX_MT_zone_north", "Layouts"),
    'S': ("RUNEBOX_MT_zone_south", "Panel Type"),
    'E': ("RUNEBOX_MT_zone_east", "UI Toggles"),
    'W': ("RUNEBOX_MT_zone_west", "Selection Masks"),
    'C': ("RUNEBOX_MT_zone_center", "Views"),
}


def _zone_at(dx, dy, radius):
    if (dx * dx + dy * dy) ** 0.5 < radius:
        return 'C'
    if abs(dy) >= abs(dx):
        return 'N' if dy > 0 else 'S'
    return 'E' if dx > 0 else 'W'


MENU_SETS = [('MODELING', "Modeling", "F2"), ('RIGGING', "Rigging", "F3"),
             ('ANIMATION', "Animation", "F4"), ('FX', "FX", "F5"), ('RENDERING', "Rendering", "F6")]


# Maya menu sets are Blender workspaces: F2-F6 and WarmBox Controls switch both
SET_WS = {'MODELING': "Modeling", 'RIGGING': "Rigging", 'ANIMATION': "Animation",
          'FX': "Geometry Nodes", 'RENDERING': "Shading"}


def _ws_get(name):
    """Workspace by its English name, also when Blender created it translated (e.g. 'Моделювання')."""
    # remembered from an earlier lookup (survives a UI language change)
    ws = next((w for w in bpy.data.workspaces if w.get("runebox_name") == name), None)
    if ws is None:
        tr = bpy.app.translations
        ctx = getattr(tr.contexts, "id_workspace", "WorkSpace")
        # the translated factory tab wins over an English-named copy older versions created
        for n in (tr.pgettext_data(name, ctx), tr.pgettext_iface(name, ctx), name):
            ws = bpy.data.workspaces.get(n)
            if ws is not None:
                try:
                    ws["runebox_name"] = name
                except (AttributeError, TypeError):     # read-only data (e.g. while drawing)
                    pass
                break
    return ws


def _menu_set(context):
    ws = getattr(context, "workspace", None)
    for key, name in SET_WS.items():
        if ws is not None and ws == _ws_get(name):
            return key
    return getattr(context.window_manager, "maya_menu_set", 'MODELING')


def _ensure_ws(window, name):
    """Switch the window to a workspace, creating it (from Animation / Layout) when the file has none."""
    ws = _ws_get(name)
    if ws is None:
        base = _ws_get("Animation") or _ws_get("Layout") or window.workspace
        before = set(bpy.data.workspaces)
        with bpy.context.temp_override(window=window, workspace=base):
            bpy.ops.workspace.duplicate()
        ws = next(w for w in bpy.data.workspaces if w not in before)
        ws.name = name
        ws["runebox_name"] = name
    window.workspace = ws
    return ws


class RUNEBOX_OT_menu_set(Operator):
    """Menu set = workspace: F2 Modeling, F3 Rigging, F4 Animation, F5 FX (Geometry Nodes), F6 Rendering (Shading)"""
    bl_idname = "runebox.menu_set"
    bl_label = "Menu Set"

    set: EnumProperty(items=[(k, n, "") for k, n, _f in MENU_SETS])

    def execute(self, context):
        context.window_manager.maya_menu_set = self.set
        if self.set == 'MODELING' and _style_modeling(context.window):
            return {'FINISHED'}
        try:
            _ensure_ws(context.window, SET_WS[self.set])
            _fix_mode(context.window)
            _WS_SEEN[context.window.as_pointer()] = context.window.workspace.name
        except Exception as ex:
            self.report({'WARNING'}, f"Workspace: {ex}")
        return {'FINISHED'}


class RUNEBOX_MT_menu_sets(Menu):
    bl_idname = "RUNEBOX_MT_menu_sets"
    bl_label = "Menu Sets"

    def draw(self, context):
        for k, n, f in MENU_SETS:
            self.layout.operator("runebox.menu_set", text=f"{n}   ({f})",
                                 icon='CHECKBOX_HLT' if _menu_set(context) == k else 'BLANK1').set = k


def _menuset_items(context, M, O, menu_set=None):
    """Menus of a menu set (default: the current one) for the current mode."""
    s, mode = menu_set or _menu_set(context), context.mode
    if s == 'RIGGING':
        if mode == 'POSE':
            return [M("Pose", "VIEW3D_MT_pose"), M("Constrain", "VIEW3D_MT_pose_constraints"),
                    M("Key", "VIEW3D_MT_object_animation"), O("Set Key (S)", "anim.keyframe_insert_by_name", type="LocRotScale")]
        if mode == 'EDIT_ARMATURE':
            return [M("Skeleton", "VIEW3D_MT_edit_armature"), M("Parent", "VIEW3D_MT_edit_armature_parent"),
                    M("Roll", "VIEW3D_MT_edit_armature_roll"), M("Names", "VIEW3D_MT_edit_armature_names")]
        if mode == 'PAINT_WEIGHT':
            return [M("Weights", "VIEW3D_MT_paint_weight")]
        return [M("Skeleton", "RUNEBOX_MT_set_skeleton"), M("Skin", "RUNEBOX_MT_set_skin"),
                M("Deform", "OBJECT_MT_modifier_add_deform"), M("Constrain", "VIEW3D_MT_object_constraints"),
                M("Control", "RUNEBOX_MT_set_control"), O("Paint Weights", "object.mode_set", mode='WEIGHT_PAINT')]
    if s == 'ANIMATION':
        return [M("Key", "RUNEBOX_MT_set_key"), M("Playback", "RUNEBOX_MT_set_playback"),
                M("Visualize", "RUNEBOX_MT_set_visualize"), M("Deform", "OBJECT_MT_modifier_add_deform"),
                M("Constrain", "VIEW3D_MT_object_constraints"), M("Track", "VIEW3D_MT_object_track"),
                O("Graph Editor", "runebox.open_editor", ui_type='FCURVES', new_window=True),
                O("Dope Sheet", "runebox.open_editor", ui_type='DOPESHEET', new_window=True)]
    if s == 'FX':
        return [M("Particles", "RUNEBOX_MT_set_particles"), M("Fluids", "RUNEBOX_MT_set_fluids"),
                M("Cloth", "RUNEBOX_MT_set_cloth"), M("Hair", "RUNEBOX_MT_set_hair"),
                M("Fields/Solvers", "RUNEBOX_MT_set_fields"), M("Effects", "VIEW3D_MT_object_quick_effects"),
                M("Geometry Nodes", "RUNEBOX_MT_set_bifrost")]
    if s == 'RENDERING':
        return [M("Lighting/Shading", "RUNEBOX_MT_set_lighting"), M("Texturing", "RUNEBOX_MT_set_texturing"),
                M("Render", "TOPBAR_MT_render"), O("Shader Editor", "runebox.open_editor", ui_type='ShaderNodeTree', new_window=True),
                O("Material View (6)", "runebox.display", mode='6'), O("Rendered (7)", "runebox.display", mode='7'),
                O("Viewport Render", "render.render", use_viewport=True)]
    if mode == 'EDIT_MESH':
        return [M("Select", "VIEW3D_MT_select_edit_mesh"), M("Create", "VIEW3D_MT_mesh_add"),
                M("Mesh", "VIEW3D_MT_edit_mesh"), M("Vertex", "VIEW3D_MT_edit_mesh_vertices"),
                M("Edge", "VIEW3D_MT_edit_mesh_edges"), M("Face", "VIEW3D_MT_edit_mesh_faces"),
                M("UV", "VIEW3D_MT_uv_map"), M("Normals", "VIEW3D_MT_edit_mesh_normals")]
    return [M("Select", "VIEW3D_MT_select_object"), M("Create", "VIEW3D_MT_add"),
            M("Modify", "VIEW3D_MT_object"), M("Deform", "OBJECT_MT_modifier_add"),
            M("Freeze", "VIEW3D_MT_object_apply"), M("Snap", "VIEW3D_MT_snap"),
            M("Parent", "VIEW3D_MT_object_parent")]




def _modeling_items(context, M, O):
    """The Modeling menu set row; Edit Mesh follows the component mode."""
    edit = context.mode == 'EDIT_MESH'
    items = [M("Mesh", "RUNEBOX_MT_hb_mesh")]
    if edit:
        v, e, f = context.tool_settings.mesh_select_mode
        comp = ("VIEW3D_MT_edit_mesh_vertices" if v and not e and not f else
                "VIEW3D_MT_edit_mesh_edges" if e and not v and not f else
                "VIEW3D_MT_edit_mesh_faces" if f and not v and not e else "VIEW3D_MT_edit_mesh")
        items.append(M("Edit Mesh", comp))
    items += [M("Mesh Tools", "RUNEBOX_MT_hb_mesh_tools"), M("Mesh Display", "RUNEBOX_MT_hb_mesh_display"),
              M("Curves", "VIEW3D_MT_curve_add"), M("Surfaces", "VIEW3D_MT_surface_add"),
              M("Deform", "OBJECT_MT_modifier_add_deform")]
    items.append(M("UV", "VIEW3D_MT_uv_map") if edit else O("UV", "runebox.workspace", name="UV Editing"))
    items.append(M("Generate", "OBJECT_MT_modifier_add_generate"))
    return items


PANE_MENUS = {
    'IMAGE_EDITOR': [("View", "IMAGE_MT_view"), ("Select", "IMAGE_MT_select"), ("UV", "IMAGE_MT_uvs"),
                     ("Image", "IMAGE_MT_image")],
    'GRAPH_EDITOR': [("View", "GRAPH_MT_view"), ("Select", "GRAPH_MT_select"), ("Marker", "GRAPH_MT_marker"),
                     ("Curves", "GRAPH_MT_channel"), ("Keys", "GRAPH_MT_key"), ("Snap", "GRAPH_MT_key_snap")],
    'DOPESHEET_EDITOR': [("View", "DOPESHEET_MT_view"), ("Select", "DOPESHEET_MT_select"),
                         ("Marker", "DOPESHEET_MT_marker"), ("Channel", "DOPESHEET_MT_channel"),
                         ("Keys", "DOPESHEET_MT_key")],
    'NLA_EDITOR': [("View", "NLA_MT_view"), ("Select", "NLA_MT_select"), ("Marker", "NLA_MT_marker"),
                   ("Add", "NLA_MT_add")],
    'NODE_EDITOR': [("View", "NODE_MT_view"), ("Select", "NODE_MT_select"), ("Create", "NODE_MT_add"),
                    ("Node", "NODE_MT_node")],
    'SEQUENCE_EDITOR': [("View", "SEQUENCER_MT_view"), ("Select", "SEQUENCER_MT_select"),
                        ("Add", "SEQUENCER_MT_add"), ("Strip", "SEQUENCER_MT_strip")],
    'OUTLINER': [("Edit", "OUTLINER_MT_edit_datablocks"), ("Collection", "OUTLINER_MT_collection"),
                 ("Object", "OUTLINER_MT_object")],
    'TEXT_EDITOR': [("Text", "TEXT_MT_text"), ("Edit", "TEXT_MT_edit"), ("Select", "TEXT_MT_select"),
                    ("Format", "TEXT_MT_format"), ("Templates", "TEXT_MT_templates")],
}


def centre_row(area, PIE):
    return [("Recent Commands", 'OP', ("screen.repeat_history", {})),
            PIE("Blender", "RUNEBOX_MT_zone_center") if area == 'VIEW_3D' else None,
            PIE("WarmBox Controls", "RUNEBOX_MT_hotbox_controls")]


def _hotbox_rows(context):
    """WarmBox: (rows above, centre row, rows below); item = (label, kind, payload)."""
    M = lambda label, name: (label, 'MENU', name)
    O = lambda label, op, **kw: (label, 'OP', (op, kw))
    PT = lambda label, name: (label, 'PANEL', name)
    PIE = lambda label, name: (label, 'PIE', name)
    prefs = _prefs()
    area = context.area.type if context.area else 'VIEW_3D'
    mode = context.mode
    edit = mode == 'EDIT_MESH'
    sel = {'EDIT_MESH': "VIEW3D_MT_select_edit_mesh", 'POSE': "VIEW3D_MT_select_pose",
           'EDIT_ARMATURE': "VIEW3D_MT_select_edit_armature", 'EDIT_CURVE': "VIEW3D_MT_select_edit_curve"}
    if area == 'VIEW_3D':
        common = [M("File", "TOPBAR_MT_file"), M("Edit", "TOPBAR_MT_edit"),
                  M("Create", "VIEW3D_MT_mesh_add" if edit else "VIEW3D_MT_add"),
                  M("Select", sel.get(mode, "VIEW3D_MT_select_object")),
                  M("Modify", "VIEW3D_MT_transform" if edit else "VIEW3D_MT_transform_object"),
                  M("Display", "VIEW3D_MT_edit_mesh_showhide" if edit else "VIEW3D_MT_object_showhide"),
                  M("Windows", "RUNEBOX_MT_editors"), O("Search", "wm.search_menu"), M("Help", "TOPBAR_MT_help")]
        pane = [M("View", "VIEW3D_MT_view"), PT("Shading", "VIEW3D_PT_shading"),
                PT("Show", "VIEW3D_PT_overlay"), M("Panels", "VIEW3D_MT_view_cameras")]
    else:
        common = [M("File", "TOPBAR_MT_file"), M("Edit", "TOPBAR_MT_edit"), M("Windows", "RUNEBOX_MT_editors"),
                  O("Search", "wm.search_menu"), M("Help", "TOPBAR_MT_help")]
        pane = [M(label, name) for label, name in PANE_MENUS.get(area, ())]
    above = []
    if prefs.hb_common:
        above.append(common)
    if prefs.hb_pane and pane:
        above.append(pane)
    centre = centre_row(area, PIE)
    if prefs.hb_style != 'ALL':           # Maya WarmBox Style: zones only / center zone only
        return [], centre, []
    below = []
    if area == 'VIEW_3D':
        if prefs.hb_current:              # one layout is active: its menus are the bottom row
            key = _menu_set(context)
            below.append(_modeling_items(context, M, O) if key == 'MODELING' else _menuset_items(context, M, O, key))
        if prefs.hb_quick and mode in {'OBJECT', 'EDIT_MESH'}:
            below.append([O("1", "runebox.smooth_preview", level=1), O("2", "runebox.smooth_preview", level=2),
                          O("3", "runebox.smooth_preview", level=3), O("4 Wire", "runebox.display", mode='4'),
                          O("5 Shaded", "runebox.display", mode='5'), O("6 Tex", "runebox.display", mode='6'),
                          O("7 Lit", "runebox.display", mode='7'),
                          O("History", "wm.context_toggle", data_path="scene.maya_construction_history")])
    ok = lambda it: it[1] not in {'MENU', 'PANEL', 'PIE'} or hasattr(bpy.types, it[2])
    return ([[i for i in r if ok(i)] for r in above], centre,
            [[i for i in r if ok(i)] for r in below if r])


def _layout_hotbox(op, context):
    import blf
    s = context.preferences.system.ui_scale
    op.font_size = int(13 * s)
    blf.size(0, op.font_size)
    h = 22 * s
    gap = 4 * s
    pad = 10 * s
    above, centre, below = _hotbox_rows(context)
    op.items = []
    op.half_w = 0
    width = lambda it: blf.dimensions(0, it[0])[0] + 2 * pad

    def place(row, y):
        widths = [width(it) for it in row]
        total = sum(widths) + gap * (len(row) - 1)
        x = op.cx - total / 2
        op.half_w = max(op.half_w, total / 2)
        for it, w in zip(row, widths):
            op.items.append((x, y, x + w, y + h, it))
            x += w + gap

    # centre row: Recent Commands | centre | WarmBox Controls, around the zone circle
    left, mid, right = centre
    half = max(op.radius, width(mid) / 2 if mid else 0)
    y = op.cy - h / 2
    if mid:
        op.items.append((op.cx - width(mid) / 2, y, op.cx + width(mid) / 2, y + h, mid))
    op.items.append((op.cx - half - gap * 3 - width(left), y, op.cx - half - gap * 3, y + h, left))
    op.items.append((op.cx + half + gap * 3, y, op.cx + half + gap * 3 + width(right), y + h, right))
    op.side = half + gap * 3 + max(width(left), width(right)) + 60 * s   # E / W zone labels go past the row

    base = op.radius * 1.3
    for i, row in enumerate(reversed(above)):      # last row nearest to center
        place(row, op.cy + base + i * (h + gap))
    op.top = op.cy + base + len(above) * (h + gap)
    for i, row in enumerate(below):
        place(row, op.cy - base - h - i * (h + gap))
    op.bottom = op.cy - base - len(below) * (h + gap)


def _item_at(op, x, y):
    for x0, y0, x1, y1, it in op.items:
        if x0 <= x <= x1 and y0 <= y <= y1:
            return it
    return None


def _draw_hotbox(op):
    import math
    import blf
    import gpu
    from gpu_extras.batch import batch_for_shader
    cx, cy, r = op.cx, op.cy, op.radius
    shader = gpu.shader.from_builtin('UNIFORM_COLOR')
    gpu.state.blend_set('ALPHA')
    hover = _item_at(op, op.mx, op.my)

    # menu row backgrounds
    for x0, y0, x1, y1, it in op.items:
        verts = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
        b = batch_for_shader(shader, 'TRIS', {"pos": verts}, indices=((0, 1, 2), (0, 2, 3)))
        col = (0.95, 0.6, 0.15, 0.9) if it is hover else (0.12, 0.12, 0.12, _prefs().hb_alpha)
        shader.uniform_float("color", col)
        b.draw(shader)

    if op.zones:
        d, far = r * 0.7071, r * 8
        diag = [(cx + d, cy + d), (cx + far, cy + far), (cx - d, cy + d), (cx - far, cy + far),
                (cx + d, cy - d), (cx + far, cy - far), (cx - d, cy - d), (cx - far, cy - far)]
        b = batch_for_shader(shader, 'LINES', {"pos": diag})
        shader.uniform_float("color", (1, 1, 1, 0.18))
        b.draw(shader)
    gpu.state.blend_set('NONE')

    blf.size(0, op.font_size)
    for x0, y0, x1, y1, it in op.items:
        w, hh = blf.dimensions(0, it[0])
        blf.position(0, (x0 + x1) / 2 - w / 2, (y0 + y1) / 2 - hh / 2, 0)
        blf.color(0, 0.05, 0.05, 0.05, 1.0) if it is hover else blf.color(0, 0.92, 0.92, 0.92, 1.0)
        blf.draw(0, it[0])

    if op.zones:
        cur = None if hover else _zone_at(op.mx - cx, op.my - cy, r)
        side = getattr(op, "side", r * 2.6)
        pos = {'N': (cx, op.top + 18 * op.scale), 'S': (cx, op.bottom - 22 * op.scale),
               'E': (cx + side, cy), 'W': (cx - side, cy)}
        for z, (x, y) in pos.items():
            if _prefs().hb_style == 'CENTER':
                break
            txt = ZONE_MENUS[z][1]
            w, hh = blf.dimensions(0, txt)
            blf.position(0, x - w / 2, y - hh / 2, 0)
            if z == cur:
                blf.color(0, 1.0, 0.75, 0.2, 1.0)
            else:
                blf.color(0, 0.85, 0.85, 0.85, 0.75)
            blf.draw(0, txt)


class RUNEBOX_OT_space(Operator):
    """Tap Space: maximize panel. Hold Space: WarmBox (menu rows + 5 rune-menu zones)"""
    bl_idname = "runebox.space_hotbox"
    bl_label = "WarmBox"

    def invoke(self, context, event):
        self._t0 = time.time()
        self._shown = False
        self._handle = None
        self._space_cls = type(context.space_data)
        self.zones = context.area is not None and context.area.type == 'VIEW_3D'
        self.cx, self.cy = event.mouse_region_x, event.mouse_region_y
        self.mx, self.my = self.cx, self.cy
        self.scale = context.preferences.system.ui_scale
        self.radius = 45 * self.scale
        self.items = []
        self._timer = context.window_manager.event_timer_add(0.02, window=context.window)
        context.window_manager.modal_handler_add(self)
        return {'RUNNING_MODAL'}

    def _stop(self, context):
        context.window_manager.event_timer_remove(self._timer)
        if self._handle is not None:
            self._space_cls.draw_handler_remove(self._handle, 'WINDOW')
            self._handle = None
        if context.area:
            context.area.tag_redraw()

    def _show(self, context):
        self._shown = True
        _layout_hotbox(self, context)
        try:
            self._handle = self._space_cls.draw_handler_add(_draw_hotbox, (self,), 'WINDOW', 'POST_PIXEL')
        except Exception:
            self._handle = None
        if context.area:
            context.area.tag_redraw()

    @staticmethod
    def _run(item):
        label, kind, payload = item
        if kind == 'MENU':
            bpy.ops.wm.call_menu(name=payload)
        elif kind == 'PANEL':
            bpy.ops.wm.call_panel(name=payload, keep_open=True)
        elif kind == 'PIE':
            bpy.ops.runebox.rune_menu('INVOKE_DEFAULT', kind='MENU', menu=payload)
        else:
            opid, kw = payload
            mod, fn = opid.split(".")
            try:
                getattr(getattr(bpy.ops, mod), fn)('INVOKE_DEFAULT', **kw)
            except RuntimeError as ex:
                print("WarmBox:", ex)

    def modal(self, context, event):
        hold = _prefs().hotbox_delay / 1000.0
        if event.type == 'TIMER':
            if not self._shown and time.time() - self._t0 >= hold:
                self._show(context)
            return {'PASS_THROUGH'}
        if event.type == 'MOUSEMOVE':
            self.mx, self.my = event.mouse_region_x, event.mouse_region_y
            if self._handle is not None:
                context.area.tag_redraw()
            return {'RUNNING_MODAL'}
        if event.type == 'SPACE':
            if event.value != 'RELEASE':
                return {'RUNNING_MODAL'}
            self._stop(context)
            if not self._shown:
                try:
                    bpy.ops.screen.screen_full_area()
                except RuntimeError:
                    pass
            return {'FINISHED'}
        if event.type in {'LEFTMOUSE', 'MIDDLEMOUSE', 'RIGHTMOUSE'} and event.value == 'PRESS':
            if not self._shown:
                self._show(context)
            x, y = event.mouse_region_x, event.mouse_region_y
            item = _item_at(self, x, y)
            zone = _zone_at(x - self.cx, y - self.cy, self.radius)
            if item is None and (not self.zones or (_prefs().hb_style == 'CENTER' and zone != 'C')):
                return {'RUNNING_MODAL'}
            self._stop(context)
            if item is not None:
                self._run(item)
            else:
                bpy.ops.runebox.rune_menu('INVOKE_DEFAULT', kind='MENU', menu=ZONE_MENUS[zone][0])
            return {'FINISHED'}
        if event.type == 'ESC':
            self._stop(context)
            return {'CANCELLED'}
        if self._shown and event.type in {'LEFTMOUSE', 'MIDDLEMOUSE', 'RIGHTMOUSE'}:
            return {'RUNNING_MODAL'}
        return {'PASS_THROUGH'}


class RUNEBOX_OT_toggle_panes(Operator):
    """Show or hide every pane's menu bar or toolbar in this window (WarmBox Controls > Window)"""
    bl_idname = "runebox.toggle_panes"
    bl_label = "Toggle Pane Bars"

    what: EnumProperty(items=[('HEADER', "Menu Bars", ""), ('TOOLBAR', "Toolbars", "")])

    def execute(self, context):
        attrs = ("show_region_header", "show_region_tool_header") if self.what == 'HEADER' else ("show_region_toolbar",)
        spaces = [a.spaces.active for a in context.screen.areas if hasattr(a.spaces.active, attrs[0])]
        if spaces:
            show = not getattr(spaces[0], attrs[0])
            for sp in spaces:
                for at in attrs:
                    if hasattr(sp, at):
                        setattr(sp, at, show)
        return {'FINISHED'}


class RUNEBOX_MT_hotbox_controls(Menu):
    """WarmBox Controls: switch workspace (menu set) and choose what the WarmBox shows (remembered)"""
    bl_idname = "RUNEBOX_MT_hotbox_controls"
    bl_label = "WarmBox Controls"

    def draw(self, context):
        prefs = _prefs()
        cur = _menu_set(context)
        wsname = context.workspace.name
        pie = self.layout.menu_pie()

        def label(key):
            n, f = next((n, f) for k, n, f in MENU_SETS if k == key)
            return (n if n == SET_WS[key] else f"{n} ({SET_WS[key]})") + f"   {f}"

        def ms(key, layout=pie):
            layout.operator("runebox.menu_set", text=label(key), depress=cur == key).set = key

        def ws(name):
            pie.operator("runebox.workspace", text=name, depress=wsname == name).name = name

        ms('RENDERING')                                   # W
        ms('ANIMATION')                                   # E
        col = pie.column()                                # S
        ms('FX', col)
        box = col.box().column(align=True)
        rows = box.column(align=True)
        rows.enabled = not prefs.hb_locked
        rows.prop(prefs, "hb_current", text="Show Layout Menus (bottom row)")
        rows.prop(prefs, "hb_common", text="Show Common Menus")
        rows.prop(prefs, "hb_pane", text="Show Pane Specific Menus")
        rows.prop(prefs, "hb_quick", text="Show Quick Buttons")
        rows.prop(prefs, "hb_style", text="")
        rows.prop(prefs, "hb_alpha", text="Transparency", slider=True)
        rows.separator()
        rows.label(text="Window")
        rows.operator("runebox.toggle_panes", text="Show / Hide Pane Menubars").what = 'HEADER'
        rows.operator("runebox.toggle_panes", text="Show / Hide Pane Toolbars").what = 'TOOLBAR'
        rows.prop(context.screen, "show_statusbar", text="Show Status Line")
        box.prop(prefs, "hb_locked", text="Lock WarmBox Controls", icon='LOCKED' if prefs.hb_locked else 'UNLOCKED')
        ms('MODELING')                                    # N
        ws("UV Editing")                                  # NW
        ms('RIGGING')                                     # NE
        ws("Sculpting")                                   # SW
        ws("Layout")                                      # SE


# Maya menu-set menus Blender has no single menu for: label -> items
# item: ("op.idname", "Label", {props}) | ("MENU_MT_name", "Label") | None (separator)
SET_MENUS = {
    "RUNEBOX_MT_set_skeleton": ("Skeleton", [
        ("object.armature_add", "Create Joints"), ("object.mode_set", "Edit Joints", {"mode": 'EDIT'}),
        ("object.mode_set", "Pose", {"mode": 'POSE'}), None,
        ("armature.extrude_move", "Insert Joint (extrude)"), ("armature.subdivide", "Split Joint"),
        ("armature.symmetrize", "Mirror Joints"), ("armature.calculate_roll", "Orient Joint"),
        ("VIEW3D_MT_edit_armature_parent", "Connect / Disconnect"), None,
        ("pose.ik_add", "Create IK Handle"), ("VIEW3D_MT_pose_ik", "IK")]),
    "RUNEBOX_MT_set_skin": ("Skin", [
        ("object.parent_set", "Bind Skin (automatic weights)", {"type": 'ARMATURE_AUTO'}),
        ("object.parent_set", "Bind Skin (envelopes)", {"type": 'ARMATURE_ENVELOPE'}),
        ("object.parent_set", "Bind Skin (empty groups)", {"type": 'ARMATURE_NAME'}),
        ("object.parent_clear", "Unbind Skin", {"type": 'CLEAR'}), None,
        ("object.mode_set", "Paint Skin Weights", {"mode": 'WEIGHT_PAINT'}),
        ("object.vertex_group_normalize_all", "Normalize Weights"),
        ("object.vertex_group_mirror", "Mirror Skin Weights"),
        ("object.data_transfer", "Copy Skin Weights", {"data_type": 'VGROUP_WEIGHTS'})]),
    "RUNEBOX_MT_set_control": ("Control", [
        ("object.empty_add", "Locator", {"type": 'PLAIN_AXES'}), ("object.empty_add", "Control Circle", {"type": 'CIRCLE'}),
        ("object.empty_add", "Control Cube", {"type": 'CUBE'}), None,
        ("VIEW3D_MT_object_constraints", "Constraints"), ("screen.drivers_editor_show", "Driver Editor")]),
    "RUNEBOX_MT_set_key": ("Key", [
        ("anim.keyframe_insert_by_name", "Set Key (S)", {"type": "LocRotScale"}),
        ("anim.keyframe_insert_by_name", "Key Translate (Shift+W)", {"type": "Location"}),
        ("anim.keyframe_insert_by_name", "Key Rotate (Shift+E)", {"type": "Rotation"}),
        ("anim.keyframe_insert_by_name", "Key Scale (Shift+R)", {"type": "Scaling"}), None,
        ("anim.keyframe_delete_v3d", "Delete Key"), ("anim.keyframe_clear_v3d", "Clear Keys"),
        ("anim.keying_set_active_set", "Set Keying Set"), ("nla.bake", "Bake Simulation"),
        ("VIEW3D_MT_object_animation", "More")]),
    "RUNEBOX_MT_set_playback": ("Playback", [
        ("screen.animation_play", "Play (Alt+V)"), ("screen.animation_play", "Play Backwards", {"reverse": True}),
        ("screen.animation_cancel", "Stop"), None,
        ("screen.frame_jump", "Go to Start", {"end": False}), ("screen.frame_jump", "Go to End", {"end": True}),
        ("screen.keyframe_jump", "Next Key (.)", {"next": True}), ("screen.keyframe_jump", "Previous Key (,)", {"next": False}),
        ("screen.marker_jump", "Next Marker", {"next": True})]),
    "RUNEBOX_MT_set_visualize": ("Visualize", [
        ("object.paths_calculate", "Create Motion Trail"), ("object.paths_clear", "Delete Motion Trail")]),
    "RUNEBOX_MT_set_particles": ("Particles", [
        ("object.particle_system_add", "Create Emitter"), ("object.quick_fur", "Quick Fur"),
        ("object.quick_explode", "Quick Explode"), ("ptcache.bake_all", "Bake Particles", {"bake": True}),
        ("ptcache.free_bake_all", "Free Bake")]),
    "RUNEBOX_MT_set_fluids": ("Fluids", [
        ("object.quick_smoke", "Quick Smoke / Fire"), ("object.quick_liquid", "Quick Liquid"),
        ("object.modifier_add", "Fluid Modifier", {"type": 'FLUID'})]),
    "RUNEBOX_MT_set_cloth": ("Cloth", [
        ("object.modifier_add", "Create Cloth", {"type": 'CLOTH'}),
        ("object.modifier_add", "Create Passive Collider", {"type": 'COLLISION'}),
        ("object.modifier_add", "Soft Body", {"type": 'SOFT_BODY'})]),
    "RUNEBOX_MT_set_hair": ("Hair", [
        ("object.curves_empty_hair_add", "Create Hair (curves)"), ("object.quick_fur", "Quick Fur"),
        ("object.mode_set", "Groom (sculpt curves)", {"mode": 'SCULPT_CURVES'})]),
    "RUNEBOX_MT_set_fields": ("Fields/Solvers", [
        ("object.effector_add", "Wind", {"type": 'WIND'}), ("object.effector_add", "Turbulence", {"type": 'TURBULENCE'}),
        ("object.effector_add", "Vortex", {"type": 'VORTEX'}), ("object.effector_add", "Drag", {"type": 'DRAG'}),
        ("object.effector_add", "Force (Radial)", {"type": 'FORCE'}), None,
        ("rigidbody.object_add", "Create Active Rigid Body", {"type": 'ACTIVE'}),
        ("rigidbody.object_add", "Create Passive Rigid Body", {"type": 'PASSIVE'}),
        ("rigidbody.world_add", "Rigid Body Solver")]),
    "RUNEBOX_MT_set_bifrost": ("Geometry Nodes", [
        ("object.modifier_add", "Add Geometry Nodes", {"type": 'NODES'}),
        ("runebox.workspace", "Geometry Nodes Workspace", {"name": "Geometry Nodes"})]),
    "RUNEBOX_MT_set_lighting": ("Lighting/Shading", [
        ("VIEW3D_MT_light_add", "Create Light"), ("object.camera_add", "Create Camera"), None,
        ("runebox.assign_material", "Assign New Material", {"name": ""}), ("RUNEBOX_MT_assign_existing", "Assign Existing Material"),
        ("object.material_slot_copy", "Copy Material to Selected"),
        ("object.light_linking_receiver_collection_new", "Light Linking")]),
    "RUNEBOX_MT_set_texturing": ("Texturing", [
        ("runebox.workspace", "UV Editor", {"name": "UV Editing"}), ("runebox.workspace", "3D Paint", {"name": "Texture Paint"}),
        ("object.bake_image", "Bake Textures"), ("VIEW3D_MT_uv_map", "UV Mapping")]),
}


def _draw_items(layout, items):
    for it in items:
        if it is None:
            layout.separator()
        elif "_MT_" in it[0]:
            if hasattr(bpy.types, it[0]):
                layout.menu(it[0], text=it[1])
        else:
            mod, fn = it[0].split(".")
            if not hasattr(getattr(bpy.ops, mod), fn):
                continue
            op = layout.operator(it[0], text=it[1])
            for k, v in (it[2] if len(it) > 2 else {}).items():
                setattr(op, k, v)


def _make_set_menu(idname, label, items):
    return type(idname, (Menu,), {"bl_idname": idname, "bl_label": label,
                                  "draw": lambda self, context: _draw_items(self.layout, items)})


SET_MENU_CLASSES = [_make_set_menu(k, lab, it) for k, (lab, it) in SET_MENUS.items()]


class RUNEBOX_MT_hb_mesh(Menu):
    """Modeling > Mesh"""
    bl_idname = "RUNEBOX_MT_hb_mesh"
    bl_label = "Mesh"

    def draw(self, context):
        lay = self.layout
        edit = context.mode == 'EDIT_MESH'
        lay.operator("object.modifier_add", text="Booleans", icon='MOD_BOOLEAN').type = 'BOOLEAN'
        lay.operator("object.join", text="Combine")
        lay.operator("runebox.separate", text="Separate")
        lay.separator()
        lay.operator("runebox.history_op", text="Smooth").kind = 'SMOOTH_FACES'
        lay.operator("runebox.history_op", text="Mirror").kind = 'MIRROR'
        lay.operator("object.modifier_add", text="Reduce").type = 'DECIMATE'
        lay.separator()
        if edit:
            lay.operator("mesh.fill_holes", text="Fill Hole").sides = 0
            lay.operator("mesh.quads_convert_to_tris", text="Triangulate")
            lay.operator("mesh.tris_convert_to_quads", text="Quadrangulate")
            lay.menu("VIEW3D_MT_edit_mesh_clean", text="Cleanup")
        else:
            _er(lay, "Fill Hole", op="mesh.fill_holes", mode='EDGE', select_all=True)
            _er(lay, "Triangulate", op="mesh.quads_convert_to_tris", mode='FACE', select_all=True)
            _er(lay, "Quadrangulate", op="mesh.tris_convert_to_quads", mode='FACE', select_all=True)
            _er(lay, "Cleanup (Merge by Distance)", op="mesh.remove_doubles", mode='VERT', select_all=True)
        lay.separator()
        lay.operator("runebox.delete_history", text="Delete History")


class RUNEBOX_MT_hb_mesh_tools(Menu):
    """Modeling > Mesh Tools"""
    bl_idname = "RUNEBOX_MT_hb_mesh_tools"
    bl_label = "Mesh Tools"

    def draw(self, context):
        lay = self.layout
        _er(lay, "Append to Polygon", tool="builtin.poly_build")
        lay.operator("runebox.create_polygon", text="Create Polygon")
        _er(lay, "Insert Edge Loop", op="mesh.loopcut_slide", mode='EDGE')
        _er(lay, "Knife", op="mesh.knife_tool")
        _er(lay, "Offset Edge Loop", op="mesh.offset_edge_loops_slide", mode='EDGE')
        _er(lay, "Poly Build", tool="builtin.poly_build")
        _er(lay, "Slide Edge", op="transform.edge_slide", mode='EDGE')
        _er(lay, "Weld to Target", op="runebox.target_weld", mode='VERT')
        _er(lay, "Crease", op="transform.edge_crease", mode='EDGE')
        lay.operator("object.mode_set", text="Sculpting Tools").mode = 'SCULPT'


class RUNEBOX_MT_hb_mesh_display(Menu):
    """Modeling > Mesh Display"""
    bl_idname = "RUNEBOX_MT_hb_mesh_display"
    bl_label = "Mesh Display"

    def draw(self, context):
        lay = self.layout
        lay.menu("RUNEBOX_MT_soften_harden", text="Soften / Harden")
        if context.mode == 'EDIT_MESH':
            lay.menu("VIEW3D_MT_edit_mesh_normals", text="Normals")
        lay.separator()
        sd = context.space_data
        if sd is not None and sd.type == 'VIEW_3D':
            lay.prop(sd.overlay, "show_face_orientation", text="Face Orientation (Normals)")
            lay.prop(sd.shading, "show_backface_culling", text="Backface Culling")
        lay.separator()
        lay.operator("runebox.smooth_preview", text="Smooth Preview Off (1)").level = 1
        lay.operator("runebox.smooth_preview", text="Smooth Preview Cage (2)").level = 2
        lay.operator("runebox.smooth_preview", text="Smooth Preview (3)").level = 3


class RUNEBOX_OT_workspace(Operator):
    """Switch workspace (panel layout)"""
    bl_idname = "runebox.workspace"
    bl_label = "Workspace"

    name: bpy.props.StringProperty()

    def execute(self, context):
        ws = _ws_get(self.name)
        if ws is None:
            self.report({'WARNING'}, f"No workspace '{self.name}'")
            return {'CANCELLED'}
        context.window.workspace = ws
        return {'FINISHED'}


class RUNEBOX_OT_repeat_last(Operator):
    """Repeat the last command (Maya G). With nothing to repeat, nothing happens"""
    bl_idname = "runebox.repeat_last"
    bl_label = "Repeat Last"

    def execute(self, context):
        try:
            bpy.ops.screen.repeat_last()
        except RuntimeError:
            pass
        return {'FINISHED'}       # never pass G on to Blender's Move


class RUNEBOX_OT_tool_key(Operator):
    """Tap: set tool. Hold + LMB: tool rune menu (Q/W/E/R)"""
    bl_idname = "runebox.tool_key"
    bl_label = "Tool Key"

    tool: EnumProperty(items=[('Q', "Q", ""), ('W', "W", ""), ('E', "E", ""), ('R', "R", "")])

    TOOLS = {'Q': "builtin.select_box", 'W': "builtin.move",
             'E': "builtin.rotate", 'R': "builtin.scale"}

    def invoke(self, context, event):
        try:
            bpy.ops.wm.tool_set_by_id(name=self.TOOLS[self.tool])
        except RuntimeError:
            pass
        context.window_manager.modal_handler_add(self)
        return {'RUNNING_MODAL'}

    def modal(self, context, event):
        if event.type == self.tool:
            return {'FINISHED'} if event.value == 'RELEASE' else {'RUNNING_MODAL'}
        if event.type == 'LEFTMOUSE' and event.value == 'PRESS':
            bpy.ops.wm.call_menu_pie(name="RUNEBOX_MT_tool_" + self.tool.lower())
            return {'FINISHED'}
        if event.value == 'PRESS' and event.type not in {
                'MOUSEMOVE', 'INBETWEEN_MOUSEMOVE', 'TIMER', 'LEFT_SHIFT', 'RIGHT_SHIFT',
                'LEFT_CTRL', 'RIGHT_CTRL', 'LEFT_ALT', 'RIGHT_ALT'}:
            return {'FINISHED', 'PASS_THROUGH'}
        return {'PASS_THROUGH'}


# --------------------------------------------------------------------------
# WarmBox
# --------------------------------------------------------------------------
class RUNEBOX_MT_hotbox(Menu):
    bl_idname = "RUNEBOX_MT_hotbox"
    bl_label = "WarmBox"

    def draw(self, context):
        layout = self.layout
        mode = context.mode
        area = context.area.type if context.area else 'VIEW_3D'

        row = layout.row()
        for name, text in (("TOPBAR_MT_file", "File"), ("TOPBAR_MT_edit", "Edit"),
                           ("TOPBAR_MT_render", "Render"), ("TOPBAR_MT_window", "Windows"),
                           ("TOPBAR_MT_help", "Help")):
            _menu(row, name, text)

        layout.separator()
        row = layout.row()
        if area == 'VIEW_3D':
            _menu(row, "VIEW3D_MT_view", "View")
            if mode == 'EDIT_MESH':
                _menu(row, "VIEW3D_MT_select_edit_mesh", "Select")
                _menu(row, "VIEW3D_MT_mesh_add", "Create")
                _menu(row, "VIEW3D_MT_edit_mesh", "Mesh")
                _menu(row, "VIEW3D_MT_edit_mesh_vertices", "Vertex")
                _menu(row, "VIEW3D_MT_edit_mesh_edges", "Edge")
                _menu(row, "VIEW3D_MT_edit_mesh_faces", "Face")
                _menu(row, "VIEW3D_MT_uv_map", "UV")
            else:
                _menu(row, "VIEW3D_MT_select_object", "Select")
                _menu(row, "VIEW3D_MT_add", "Create")
                _menu(row, "VIEW3D_MT_object", "Modify")
                _menu(row, "OBJECT_MT_modifier_add", "Deform / Modifiers")
                _menu(row, "VIEW3D_MT_object_apply", "Freeze")
                _menu(row, "VIEW3D_MT_snap", "Snap")
        elif area == 'IMAGE_EDITOR':
            for name, text in (("IMAGE_MT_view", "View"), ("IMAGE_MT_select", "Select"),
                               ("IMAGE_MT_uvs", "UV")):
                _menu(row, name, text)

        if area == 'VIEW_3D':
            layout.separator()
            row = layout.row(align=True)
            for lvl, txt in ((1, "1 Base"), (2, "2 Cage"), (3, "3 Smooth")):
                row.operator("runebox.smooth_preview", text=txt).level = lvl
            row.separator()
            for m, txt in (('4', "4 Wire"), ('5', "5 Shaded"), ('6', "6 Textured"), ('7', "7 Lit")):
                row.operator("runebox.display", text=txt).mode = m
            row = layout.row(align=True)
            for m, txt in (('OBJECT', "F8 Object"), ('VERT', "F9 Vertex"),
                           ('EDGE', "F10 Edge"), ('FACE', "F11 Face")):
                row.operator("runebox.component_mode", text=txt).mode = m
            row = layout.row(align=True)
            row.operator("screen.screen_full_area", text="Maximize").use_hide_panels = False
            row.operator("screen.screen_full_area", text="Hide all UI").use_hide_panels = True
            row.operator("runebox.channel_box", text="Channels (Ctrl+A)")
            row.operator("runebox.setup_layout", text="Outliner + Channels")
            row.prop(context.scene, "maya_construction_history", text="History")
            row.operator("wm.context_toggle", text="Toolbar (T)").data_path = "space_data.show_region_toolbar"
            row = layout.row(align=True)
            row.prop(context.tool_settings, "use_mesh_automerge", text="Auto Merge")
            if context.active_object is not None and context.active_object.type == 'MESH':
                row.prop(context.active_object, "use_mesh_mirror_x", text="Symmetry X", toggle=True)


# --------------------------------------------------------------------------
# rune menus (pies), laid out as Maya's contextual rune menus.
# Blender slot order: W, E, S, N, NW, NE, SW, SE. Maya puts an extra list under
# the S item; Blender gives a column slot no flick direction, so runebox.rune_menu
# watches the RMB release and runs the S item itself (see _MM["south"]).
# --------------------------------------------------------------------------
_MM = {"target": "", "south": None}
_RUNE_LAST = [[], ""]          # last mark: directions, item path (for tests / feedback)


# --------------------------------------------------------------------------
# user rune menu file (Maya's *UserMM.mel idea): your own items on top of the
# defaults, in a file outside the add-on, so updates never overwrite it
# --------------------------------------------------------------------------
SLOTS = ("W", "E", "S", "N", "NW", "NE", "SW", "SE")
USER_MM_FILE = "runebox_user.py"
OLD_USER_MM_FILE = "maya_flow_user.py"      # name before the RuneBox rename
_user_cache = {"mtime": None, "data": {}}

USER_MM_TEMPLATE = """# RuneBox: your own rune menu items. This file is not overwritten by add-on updates.
# Saved changes apply the next time a menu opens.
#
# Menus:  EMPTY (RMB over empty space)   COMPONENTS (RMB over an object)
#         CREATE (Shift+RMB over empty)  OBJECT (Shift+RMB over an object)
#         VERTEX / EDGE / FACE (Shift+RMB in component mode)
#         CONVERT (Ctrl+RMB)  OPTIONS (Ctrl+Shift+RMB)
#         UV_TOOLS / UV_COMPONENTS (UV editor Shift+RMB / RMB)
#         VIEWS (WarmBox centre: cameras)
#         CURVE / BONES / POSE (Shift+RMB in curve edit / joint edit / pose mode)
#         CURVE_COMPONENTS / ARMATURE_COMPONENTS / OTHER_COMPONENTS (RMB over a curve / skeleton / other)
#         GRAPH / DOPESHEET / NODE (RMB in the Graph Editor / Dope Sheet / node editors)
# Keys:   N NE E SE S SW W NW = replace that radial item ("S" keeps the list under it)
#         "list" = items added at the top of the list under S
#         None   = remove the item in that direction
# Item:   ("operator.idname", "Label")  or  ("operator.idname", "Label", {"property": value})
#         a menu or panel works too: ("VIEW3D_MT_snap", "Snap")
# The idname of any Blender command: hover its button with Python tooltips on
# (Preferences > Interface > Python Tooltips), or right-click it > Copy Python Command.
#
# Examples (remove the # to use):
# FACE = {
#     "SW": ("mesh.delete", "Delete Face", {"type": 'FACE'}),
#     "list": [("mesh.solidify", "Solidify")],
# }
# EDGE = {
#     "NE": ("mesh.edge_rotate", "Spin Edge"),
# }
# CREATE = {
#     "list": [("mesh.primitive_monkey_add", "Monkey")],
# }
"""


def _user_mm_path():
    """The user's own rune menu file, in the extension's user folder (kept across updates)."""
    import os, shutil
    try:
        path = os.path.join(bpy.utils.extension_path_user(__package__, create=True), USER_MM_FILE)
    except (ValueError, AttributeError):          # run as a legacy add-on
        path = bpy.utils.user_resource('CONFIG', path=USER_MM_FILE)
    if not os.path.exists(path):
        for old in (USER_MM_FILE, OLD_USER_MM_FILE):   # earlier versions kept it in config/
            old = bpy.utils.user_resource('CONFIG', path=old)
            if os.path.exists(old) and old != path:
                shutil.copyfile(old, path)
                break
    return path


def _user_menus():
    """Reads the user file (literals only, nothing in it is executed); cached by mtime."""
    import os, ast
    path = _user_mm_path()
    try:
        mtime = os.path.getmtime(path)
    except OSError:
        _user_cache.update(mtime=None, data={})
        return {}
    if mtime != _user_cache["mtime"]:
        data = {}
        try:
            tree = ast.parse(open(path, encoding="utf-8").read())
            for node in tree.body:
                if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
                    value = ast.literal_eval(node.value)
                    if isinstance(value, dict):
                        data[node.targets[0].id] = value
        except Exception as ex:
            print(f"RuneBox: {path}: {ex}")
        _user_cache.update(mtime=mtime, data=data)
    return _user_cache["data"]


def _draw_user_item(layout, item):
    """Draws ("idname", "Label"[, {props}]). Returns (idname, props) when it is an operator."""
    if item is None:
        layout.separator()
        return None
    try:
        idname, label = item[0], item[1]
        if idname.startswith("maya."):          # files written for 1.0.0
            idname = "runebox." + idname[5:]
        if idname == "runebox.marking_menu":
            idname = "runebox.rune_menu"
        props = item[2] if len(item) > 2 else {}
        if "_MT_" in idname:
            layout.menu(idname, text=label, icon='RIGHTARROW_THIN')
            return None
        if "_PT_" in idname:
            layout.popover(idname, text=label)
            return None
        mod, name = idname.split(".")
        getattr(getattr(bpy.ops, mod), name).get_rna_type()   # raises for an unknown operator
        op = layout.operator(idname, text=label)
        for k, v in props.items():
            setattr(op, k, v)
        return (idname, dict(props))
    except Exception as ex:
        layout.label(text=f"? {item!r:.40}", icon='ERROR')
        print("RuneBox: bad user rune menu item", item, ex)
        return None


class _Absorb:
    """Stands in for a replaced item, so `pie.operator(...).prop = x` still works."""
    def __setattr__(self, k, v):
        pass


class _UserPie:
    """Pie layout proxy: counts the radial slots and swaps in the user's items."""
    _COUNTED = {"operator", "menu", "separator", "popover", "prop", "prop_menu_enum"}

    def __init__(self, pie, key):
        self.pie, self.i = pie, 0
        self.user = _user_menus().get(key, {})

    def next_slot(self):
        name = SLOTS[self.i] if self.i < len(SLOTS) else ""
        self.i += 1
        return name

    def __getattr__(self, attr):
        fn = getattr(self.pie, attr)
        if attr not in self._COUNTED:
            return fn

        def call(*args, **kw):
            slot = self.next_slot()
            if slot not in self.user:
                return fn(*args, **kw)
            _draw_user_item(self.pie, self.user[slot])
            return _Absorb()
        return call


def _south(pie, idname, text, icon='NONE', **props):
    """S slot: the S item with its list under it. Returns the list column."""
    user = {}
    if isinstance(pie, _UserPie):
        user = pie.user
        pie.next_slot()                       # W, E were drawn; this is S
        pie = pie.pie
    col = pie.column()
    if "S" in user:
        _MM["south"] = _draw_user_item(col, user["S"])
    else:
        op = col.operator(idname, text=text, icon=icon)
        for k, v in props.items():
            setattr(op, k, v)
        _MM["south"] = (idname, props)
    box = col.box().column(align=True)
    for item in user.get("list", ()):
        _draw_user_item(box, item)
    if user.get("list"):
        box.separator()
    return _OptCol(box)


OB_SKIP = {"transform", "wm", "view3d", "screen", "runebox", "maya", "object.mode_set"}


def _has_options(idname):
    mod, fn = idname.split(".")
    if mod in OB_SKIP or idname in OB_SKIP:
        return False
    try:
        o = getattr(getattr(bpy.ops, mod), fn)
        props = [p for p in o.get_rna_type().properties if p.identifier != "rna_type" and not p.is_hidden]
        return 'REGISTER' in o.bl_options and bool(props)
    except Exception:
        return False


class _OptOp:
    """Operator button that mirrors its properties into the option box next to it."""
    def __init__(self, op, box):
        object.__setattr__(self, "_op", op)
        object.__setattr__(self, "_box", box)
        object.__setattr__(self, "_props", {})

    def __setattr__(self, k, v):
        setattr(self._op, k, v)
        self._props[k] = v
        self._box.props = repr(self._props)

    def __getattr__(self, k):
        return getattr(self._op, k)


class _OptCol:
    """Rune-menu list: a command with settings gets an option box (gear) next to it."""
    def __init__(self, layout):
        self._l = layout

    def operator(self, idname, text="", icon='NONE', **kw):
        if not _has_options(idname):
            return self._l.operator(idname, text=text, icon=icon, **kw)
        row = self._l.row(align=True)
        op = row.operator(idname, text=text, icon=icon, **kw)
        box = row.operator("runebox.option_box", text="", icon='PREFERENCES')
        box.op = idname
        return _OptOp(op, box)

    def __getattr__(self, k):
        return getattr(self._l, k)


class RUNEBOX_OT_option_box(Operator):
    """Option box: run the command and open its settings (Adjust Last Operation) right away"""
    bl_idname = "runebox.option_box"
    bl_label = "Option Box"

    op: StringProperty()
    props: StringProperty(default="{}")

    def execute(self, context):
        import ast
        mod, fn = self.op.split(".")
        try:
            getattr(getattr(bpy.ops, mod), fn)('EXEC_DEFAULT', **ast.literal_eval(self.props))
        except Exception as ex:
            self.report({'WARNING'}, str(ex))
            return {'CANCELLED'}
        win, area, region = context.window, context.area, context.region

        def redo():
            try:
                with bpy.context.temp_override(window=win, area=area, region=region):
                    bpy.ops.screen.redo_last('INVOKE_DEFAULT')
            except Exception:
                pass
        bpy.app.timers.register(redo, first_interval=0.05)
        return {'FINISHED'}


def _er(layout, text, op="", tool="", mode="", select_all=False, icon='NONE'):
    """Edit-mode tool called from object mode (object Shift+RMB menu)."""
    o = layout.operator("runebox.edit_run", text=text, icon=icon)
    o.op, o.tool, o.mode, o.select_all = op, tool, mode, select_all
    return o


def _tool(layout, text, idname, icon='NONE'):
    layout.operator("wm.tool_set_by_id", text=text, icon=icon).name = idname


def _hit_object(context, event):
    """Object under the mouse (menus depend on it), or None."""
    region, rv3d = context.region, context.region_data
    if region is None or rv3d is None:
        return None
    from bpy_extras.view3d_utils import region_2d_to_origin_3d, region_2d_to_vector_3d
    co = (event.mouse_region_x, event.mouse_region_y)
    origin = region_2d_to_origin_3d(region, rv3d, co)
    direction = region_2d_to_vector_3d(region, rv3d, co)
    hit, _loc, _n, _i, obj, _m = context.scene.ray_cast(context.evaluated_depsgraph_get(), origin, direction)
    return obj.original if hit and obj is not None else None


def _op_state(wm, win):
    """What has run so far: last registered operator and running modal operators (ours excluded)."""
    last = wm.operators[-1].as_pointer() if len(wm.operators) else 0
    modal = [o.as_pointer() for o in win.modal_operators if o.bl_idname != "RUNEBOX_OT_rune_menu"]
    return last, modal


# --------------------------------------------------------------------------
# Runes: a fast stroke runs the rune-menu item without drawing the menu.
# Each bend of the stroke goes one sub-menu deeper (Maya rune-menu "marks").
# --------------------------------------------------------------------------
class _RecProps:
    """Stands in for OperatorProperties while a menu is recorded."""
    def __init__(self):
        object.__setattr__(self, "d", {})

    def __setattr__(self, k, v):
        self.d[k] = v

    def __getattr__(self, k):
        return self.d.get(k)


class _RecLayout:
    """Fake UILayout: records what a menu draws, in order (pie slots = W E S N NW NE SW SE)."""
    def __init__(self):
        self.items, self.pie = [], False

    def operator(self, idname, text="", icon='NONE', **kw):
        p = _RecProps()
        self.items.append(('op', idname, p.d, text or idname))
        return p

    def menu(self, menu, text="", **kw):
        self.items.append(('menu', menu, None, text or menu))

    def prop(self, data, prop, text="", **kw):
        self.items.append(('prop', (data, prop), None, text or prop))

    def separator(self, **kw):
        self.items.append(None)

    def separator_spacer(self, **kw):
        pass

    def menu_pie(self):
        self.pie = True
        return self

    def _child(self, *a, **kw):
        c = _RecLayout()
        self.items.append(('group', c, None, ""))
        return c
    column = row = box = split = grid_flow = column_flow = _child

    def __getattr__(self, k):                 # label, popover, templates ...: an empty slot
        if k.startswith("__"):
            raise AttributeError(k)

        def f(*a, **kw):
            self.items.append(None)
            return _RecLayout()
        return f


def _record_menu(menu_id, context):
    cls = getattr(bpy.types, menu_id, None)
    rec = _RecLayout()
    if cls is None:
        return rec
    ns = {}
    for k in reversed(cls.__mro__):
        if k is object or k.__module__.lstrip("_").startswith("bpy"):
            continue
        ns.update({n: v for n, v in vars(k).items() if not n.startswith("__")})
    proxy = type("_RecMenu", (), ns)()
    proxy.layout = rec
    saved = dict(_MM)
    try:
        ns["draw"](proxy, context)
    except Exception as ex:
        print("RuneBox: rune could not read", menu_id, ex)
    _MM.update(saved)
    return rec


def _primary(item):
    """The command of a slot (the S slot is a column: its first command)."""
    while item and item[0] == 'group':
        item = next((x for x in item[1].items if x and x[0] in {'op', 'menu', 'group', 'prop'}), None)
    return item


def _sub_menu(item):
    if item and item[0] == 'menu':
        return item[1]
    if item and item[0] == 'op' and item[1] in {"wm.call_menu_pie", "wm.call_menu"}:
        return item[2].get("name")
    return None


def _rdp(pts, eps):
    if len(pts) < 3:
        return pts
    (ax, ay), (bx, by) = pts[0], pts[-1]
    L = math.hypot(bx - ax, by - ay) or 1e-9
    i, d = max(((i, abs((bx - ax) * (ay - y) - (ax - x) * (by - ay)) / L)
                for i, (x, y) in enumerate(pts[1:-1], 1)), key=lambda t: t[1])
    if d < eps:
        return [pts[0], pts[-1]]
    return _rdp(pts[:i + 1], eps)[:-1] + _rdp(pts[i:], eps)


DIR8 = ("E", "NE", "N", "NW", "W", "SW", "S", "SE")


def _rune_dirs(pts, scale):
    """Stroke -> list of 8-way directions, one per straight part (bends start a new part)."""
    out = []
    simple = _rdp(pts, 14 * scale)
    for (ax, ay), (bx, by) in zip(simple, simple[1:]):
        if math.hypot(bx - ax, by - ay) < 18 * scale:
            continue
        d = DIR8[round(math.degrees(math.atan2(by - ay, bx - ax)) / 45) % 8]
        if not out or out[-1] != d:
            out.append(d)
    return out


def _rune_pick(menu_id, dirs, context):
    """Walk the menus along the stroke -> (item, path text) or (None, why)."""
    path, item = [], None
    for n, d in enumerate(dirs):
        rec = _record_menu(menu_id, context)
        items = rec.items if rec.pie else [x for x in rec.items if x]
        i = SLOTS.index(d)
        item = _primary(items[i]) if i < len(items) else None
        if item is None:
            return None, " > ".join(path + [f"({d}: empty)"])
        path.append(item[3])
        sub = _sub_menu(item)
        if n + 1 < len(dirs):
            if sub is None:
                break                        # extra bends after a command: ignore them
            menu_id = sub
    return item, " > ".join(path)


def _rune_run(item, ctx):
    win, area, region = ctx

    def run():
        try:
            with bpy.context.temp_override(window=win, area=area, region=region):
                if item[0] == 'op':
                    mod, name = item[1].split(".")
                    getattr(getattr(bpy.ops, mod), name)('INVOKE_DEFAULT', **item[2])
                elif item[0] == 'menu':
                    bpy.ops.wm.call_menu('INVOKE_DEFAULT', name=item[1])
                elif item[0] == 'prop':
                    data, prop = item[1]
                    if isinstance(getattr(data, prop), bool):
                        setattr(data, prop, not getattr(data, prop))
        except Exception as ex:
            print("RuneBox: rune item failed:", ex)
    bpy.app.timers.register(run, first_interval=0.01)


class RUNEBOX_OT_rune_menu(Operator):
    """Contextual rune menu: RMB components, Shift tools, Ctrl convert, Ctrl+Shift tool options"""
    bl_idname = "runebox.rune_menu"
    bl_label = "Rune Menu"

    kind: EnumProperty(items=[('COMPONENTS', "Components", ""), ('TOOLS', "Tools", ""),
                              ('CONVERT', "Convert", ""), ('OPTIONS', "Tool Options", ""),
                              ('MENU', "Menu", "")])
    menu: StringProperty()
    direct: BoolProperty(options={'SKIP_SAVE', 'HIDDEN'})   # menu shown at once (after the hold)
    button: StringProperty(options={'SKIP_SAVE', 'HIDDEN'})  # the held mouse button whose release ends the menu

    def invoke(self, context, event):
        hit = _hit_object(context, event) if context.area.type == 'VIEW_3D' else None
        _MM["target"] = hit.name if hit else ""
        _MM["south"] = None
        if self.kind == 'MENU':
            menu = self.menu
        elif self.kind == 'COMPONENTS':
            obj = hit or (context.active_object if context.mode != 'OBJECT' else None)
            kind = obj.type if obj else None
            menu = ("RUNEBOX_MT_mm_empty" if obj is None else
                    "RUNEBOX_MT_mm_components" if kind == 'MESH' else
                    "RUNEBOX_MT_mm_curve_components" if kind in {'CURVE', 'SURFACE'} else
                    "RUNEBOX_MT_mm_armature_components" if kind == 'ARMATURE' else "RUNEBOX_MT_mm_other_components")
        else:
            menu = {'TOOLS': "RUNEBOX_MT_mm_tools", 'CONVERT': "RUNEBOX_MT_mm_convert",
                    'OPTIONS': "RUNEBOX_MT_mm_options"}[self.kind]
        self.menu_id = menu
        # WarmBox zones open the menu with LMB or MMB too; wait for that button, not always RMB
        if not self.button:
            self.button = event.type if event.type in {'LEFTMOUSE', 'MIDDLEMOUSE'} else 'RIGHTMOUSE'
        self.start = (event.mouse_x, event.mouse_y)
        self.mouse = self.start
        self.pts = [self.start]
        self.t0 = time.time()
        self.ctx = (context.window, context.area, context.region)
        # Maya: the menu shows only if the button is held still; a quick stroke is a "mark" (rune)
        wm = context.window_manager
        self.timer = None
        if self.direct:
            self.state = 'PIE'
            bpy.ops.wm.call_menu_pie('INVOKE_DEFAULT', name=menu)   # before our handler: we see events first
        else:
            self.state = 'WAIT'
            self.timer = wm.event_timer_add(0.02, window=context.window)
        # Maya draws a line from the menu centre to the cursor (the whole mark for runes)
        self.space = type(context.space_data)
        self.handle = self.space.draw_handler_add(self._draw, (), 'WINDOW', 'POST_PIXEL')
        wm.modal_handler_add(self)
        return {'RUNNING_MODAL'}

    def _open_pie(self, context):
        """Hand over to a fresh rune menu that opens the pie (its handler must sit above the pie's)."""
        bpy.ops.runebox.rune_menu('INVOKE_DEFAULT', kind='MENU', menu=self.menu_id, direct=True, button=self.button)
        return self._finish({'FINISHED', 'PASS_THROUGH'})

    def _draw(self):
        region = bpy.context.region
        if region != self.ctx[2]:
            return
        ox, oy = region.x, region.y
        pts = self.pts if self.state == 'RUNE' else [self.start, self.mouse]
        shader = gpu.shader.from_builtin('UNIFORM_COLOR')
        gpu.state.blend_set('ALPHA')
        gpu.state.line_width_set(2.0)
        shader.uniform_float("color", (0.85, 0.85, 0.85, 0.9))
        batch_for_shader(shader, 'LINE_STRIP', {"pos": [(x - ox, y - oy) for x, y in pts]}).draw(shader)
        gpu.state.line_width_set(1.0)
        gpu.state.blend_set('NONE')

    def _finish(self, result):
        if self.timer is not None:
            bpy.context.window_manager.event_timer_remove(self.timer)
            self.timer = None
        if self.handle is not None:
            self.space.draw_handler_remove(self.handle, 'WINDOW')
            self.handle = None
            self.ctx[2].tag_redraw()
        return result

    def modal(self, context, event):
        scale = context.preferences.system.ui_scale
        if self.state == 'WAIT':
            if event.type == 'TIMER':
                still = math.hypot(self.mouse[0] - self.start[0], self.mouse[1] - self.start[1]) < 8 * scale
                if still and time.time() - self.t0 > _prefs().rune_delay / 1000.0:
                    return self._open_pie(context)
                return {'PASS_THROUGH'}
            if event.type == 'MOUSEMOVE':
                self.mouse = (event.mouse_x, event.mouse_y)
                self.pts.append(self.mouse)
                if math.hypot(self.mouse[0] - self.start[0], self.mouse[1] - self.start[1]) >= 8 * scale:
                    self.state = 'RUNE'
                self.ctx[2].tag_redraw()
                return {'RUNNING_MODAL'}
            if event.type == self.button and event.value == 'RELEASE':
                return self._open_pie(context)        # a plain click: the menu stays open for clicking
            if event.type == 'ESC':
                return self._finish({'CANCELLED'})
            return {'PASS_THROUGH'} if event.type == 'TIMER' else {'RUNNING_MODAL'}
        if self.state == 'RUNE':
            if event.type == 'MOUSEMOVE':
                self.mouse = (event.mouse_x, event.mouse_y)
                self.pts.append(self.mouse)
                self.ctx[2].tag_redraw()
                return {'RUNNING_MODAL'}
            if event.type == self.button and event.value == 'RELEASE':
                self.pts.append((event.mouse_x, event.mouse_y))
                dirs = _rune_dirs(self.pts, scale)
                try:
                    item, path = _rune_pick(self.menu_id, dirs, context) if dirs else (None, "")
                except Exception as ex:                  # never leave the stroke drawn on screen
                    print("RuneBox: rune failed:", ex)
                    item, path = None, ""
                _RUNE_LAST[:] = [dirs, path]
                if item is not None:
                    self.report({'INFO'}, f"Mark: {path}")
                    _rune_run(item, self.ctx)
                return self._finish({'FINISHED'})
            if event.type == 'ESC':
                return self._finish({'CANCELLED'})
            return {'PASS_THROUGH'} if event.type == 'TIMER' else {'RUNNING_MODAL'}
        if event.type == 'TIMER':
            return {'PASS_THROUGH'}
        if event.type == 'MOUSEMOVE':
            self.mouse = (event.mouse_x, event.mouse_y)
            self.ctx[2].tag_redraw()
            return {'PASS_THROUGH'}
        if event.type == self.button and event.value == 'RELEASE':
            dx, dy = event.mouse_x - self.start[0], event.mouse_y - self.start[1]
            dist = math.hypot(dx, dy)
            view = context.preferences.view
            scale = context.preferences.system.ui_scale
            ang = math.degrees(math.atan2(dy, dx))
            # a short flick into the S sector; from the S button on, the pie handles the release itself
            if (_MM["south"] and -112.5 < ang < -67.5
                    and view.pie_menu_threshold * scale < dist < view.pie_menu_radius * scale):
                south, ctx = _MM["south"], self.ctx
                before = _op_state(context.window_manager, context.window)

                def run():
                    win, area, region = ctx
                    if _op_state(bpy.context.window_manager, win) != before:
                        return      # the pie ran its S button itself (it shifts to fit the screen)
                    try:
                        with bpy.context.temp_override(window=win, area=area, region=region):
                            mod, name = south[0].split(".")
                            getattr(getattr(bpy.ops, mod), name)('INVOKE_DEFAULT', **south[1])
                    except Exception as ex:
                        print("RuneBox: rune menu S item failed:", ex)
                bpy.app.timers.register(run, first_interval=0.02)
                # pass the release on: with no item in that direction the pie closes itself
                return self._finish({'FINISHED', 'PASS_THROUGH'})
            return self._finish({'FINISHED', 'PASS_THROUGH'})
        if event.type in {'ESC', 'LEFTMOUSE'}:
            return self._finish({'FINISHED', 'PASS_THROUGH'})
        return {'PASS_THROUGH'}


class RUNEBOX_OT_edit_run(Operator):
    """Enter component mode and start a tool or command (they run straight from object mode)"""
    bl_idname = "runebox.edit_run"
    bl_label = "Run in Component Mode"
    bl_options = {'REGISTER', 'UNDO'}

    op: StringProperty()
    tool: StringProperty()
    mode: StringProperty()
    select_all: BoolProperty()

    def invoke(self, context, event):
        obj = context.active_object
        if obj is None or obj.type != 'MESH':
            self.report({'WARNING'}, "Select a mesh")
            return {'CANCELLED'}
        if context.mode != 'EDIT_MESH':
            bpy.ops.object.mode_set(mode='EDIT')
        if self.mode:
            bpy.ops.mesh.select_mode(type=self.mode)
        if self.select_all:
            bpy.ops.mesh.select_all(action='SELECT')
        if self.tool:
            bpy.ops.wm.tool_set_by_id(name=self.tool)
        if self.op:
            mod, name = self.op.split(".")
            return getattr(getattr(bpy.ops, mod), name)('INVOKE_DEFAULT')
        return {'FINISHED'}


class RUNEBOX_OT_create_polygon(Operator):
    """Create Polygon Tool: new empty mesh, Ctrl+click to place points (Poly Build)"""
    bl_idname = "runebox.create_polygon"
    bl_label = "Create Polygon Tool"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        if context.mode != 'OBJECT':
            bpy.ops.object.mode_set(mode='OBJECT')
        me = bpy.data.meshes.new("Mesh")
        obj = bpy.data.objects.new("Mesh", me)
        context.collection.objects.link(obj)
        obj.location = context.scene.cursor.location
        for o in context.selected_objects:
            o.select_set(False)
        obj.select_set(True)
        context.view_layer.objects.active = obj
        bpy.ops.object.mode_set(mode='EDIT')
        bpy.ops.wm.tool_set_by_id(name="builtin.poly_build")
        self.report({'INFO'}, "Ctrl+LMB places points")
        return {'FINISHED'}


class RUNEBOX_OT_assign_material(Operator):
    """Assign a material (empty name = Assign New Material) to the selected objects or faces"""
    bl_idname = "runebox.assign_material"
    bl_label = "Assign Material"
    bl_options = {'REGISTER', 'UNDO'}

    name: StringProperty()

    def execute(self, context):
        mat = bpy.data.materials.get(self.name) if self.name else None
        if mat is None:
            mat = bpy.data.materials.new("lambert")
        if context.mode == 'EDIT_MESH':
            for obj in context.objects_in_mode_unique_data:
                mats = obj.data.materials
                idx = next((i for i, m in enumerate(mats) if m == mat), None)
                if idx is None:
                    mats.append(mat)
                    idx = len(mats) - 1
                bm = bmesh.from_edit_mesh(obj.data)
                for f in bm.faces:
                    if f.select:
                        f.material_index = idx
                bmesh.update_edit_mesh(obj.data)
            return {'FINISHED'}
        objs = [o for o in context.selected_objects if o.type == 'MESH']
        if not objs and _MM["target"] in bpy.data.objects:
            objs = [bpy.data.objects[_MM["target"]]]
        if not objs:
            self.report({'WARNING'}, "Select a mesh")
            return {'CANCELLED'}
        for obj in objs:
            obj.data.materials.clear()
            obj.data.materials.append(mat)
            obj.data.polygons.foreach_set("material_index", [0] * len(obj.data.polygons))
            obj.data.update()
        return {'FINISHED'}


class RUNEBOX_OT_user_menus(Operator):
    """Open your own rune menu file (created with examples the first time)"""
    bl_idname = "runebox.user_menus"
    bl_label = "Edit My Rune Menus"

    def execute(self, context):
        import os
        path = _user_mm_path()
        if not os.path.exists(path):
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8") as f:
                f.write(USER_MM_TEMPLATE)
        text = next((t for t in bpy.data.texts if t.filepath and os.path.samefile(bpy.path.abspath(t.filepath), path)), None)
        if text is None:
            text = bpy.data.texts.load(path)
        bpy.ops.wm.window_new()
        win = context.window_manager.windows[-1]
        area = win.screen.areas[0]
        area.type = 'TEXT_EDITOR'
        area.spaces.active.text = text
        self.report({'INFO'}, f"{path}: Alt+S saves, the menus pick it up")
        return {'FINISHED'}


class RUNEBOX_MT_assign_existing(Menu):
    bl_idname = "RUNEBOX_MT_assign_existing"
    bl_label = "Assign Existing Material"

    def draw(self, context):
        for m in bpy.data.materials:
            self.layout.operator("runebox.assign_material", text=m.name, icon='MATERIAL').name = m.name
        if not bpy.data.materials:
            self.layout.label(text="No materials")


class RUNEBOX_MT_merge_verts(Menu):
    bl_idname = "RUNEBOX_MT_merge_verts"
    bl_label = "Merge Vertices"

    def draw(self, context):
        lay = self.layout
        lay.operator("runebox.history_op", text="Merge").kind = 'MERGE'
        lay.operator("mesh.merge", text="Merge To Center").type = 'CENTER'
        lay.operator("mesh.merge", text="Merge At Last").type = 'LAST'
        lay.operator("runebox.target_weld", text="Weld to Target")


class RUNEBOX_MT_merge_edges(Menu):
    bl_idname = "RUNEBOX_MT_merge_edges"
    bl_label = "Merge/Collapse Edges"

    def draw(self, context):
        lay = self.layout
        lay.operator("runebox.history_op", text="Merge").kind = 'MERGE'
        lay.operator("mesh.merge", text="Collapse").type = 'COLLAPSE'
        lay.operator("mesh.merge", text="Merge To Center").type = 'CENTER'
        lay.operator("runebox.target_weld", text="Weld to Target")


class RUNEBOX_MT_spin_edge(Menu):
    bl_idname = "RUNEBOX_MT_spin_edge"
    bl_label = "Flip/Spin Edge"

    def draw(self, context):
        self.layout.operator("mesh.edge_rotate", text="Spin Edge Forward").use_ccw = False
        self.layout.operator("mesh.edge_rotate", text="Spin Edge Backward").use_ccw = True


class RUNEBOX_MT_soften_harden(Menu):
    bl_idname = "RUNEBOX_MT_soften_harden"
    bl_label = "Soften/Harden Edges"

    def draw(self, context):
        lay = self.layout
        if context.mode == 'EDIT_MESH':
            lay.operator("mesh.mark_sharp", text="Soften Edge").clear = True
            lay.operator("mesh.mark_sharp", text="Harden Edge").clear = False
            lay.operator("mesh.faces_shade_smooth", text="Soften Faces")
            lay.operator("mesh.faces_shade_flat", text="Harden Faces")
        else:
            lay.operator("object.shade_smooth", text="Soften Edge")
            lay.operator("object.shade_flat", text="Harden Edge")
            lay.operator("object.shade_smooth_by_angle", text="Set Normal Angle")


def _make_sub_pie(src):
    """Radial copy of a small list menu: its items go W, E, S, N, NW, NE, SW, SE (same as a rune bend)."""
    def draw(self, context):
        pie = self.layout.menu_pie()
        for it in (x for x in _record_menu(src.bl_idname, context).items if x):
            it = _primary(it)
            if it is None:
                continue
            if it[0] == 'op':
                op = pie.operator(it[1], text=it[3])
                for k, v in it[2].items():
                    setattr(op, k, v)
            elif it[0] == 'menu':
                pie.menu(it[1], text=it[3])
    name = "RUNEBOX_MT_pie_" + src.bl_idname[8:]
    return type(name, (Menu,), {"bl_idname": name, "bl_label": src.bl_label, "draw": draw})


SUB_PIE_CLASSES = [_make_sub_pie(c) for c in (RUNEBOX_MT_merge_verts, RUNEBOX_MT_merge_edges,
                                              RUNEBOX_MT_spin_edge, RUNEBOX_MT_soften_harden)]


def _sub(pie, menu, text):
    """Pie item that opens a radial sub-menu at the cursor (sub-menu)."""
    pie.operator("wm.call_menu_pie", text=text, icon='RIGHTARROW_THIN').name = "RUNEBOX_MT_pie_" + menu[8:]


class RUNEBOX_MT_mm_empty(Menu):
    """RMB over empty space: Select All (S)"""
    bl_idname = "RUNEBOX_MT_mm_empty"
    bl_label = "Rune Menu"

    def draw(self, context):
        pie = _UserPie(self.layout.menu_pie(), "EMPTY")
        edit = context.mode == 'EDIT_MESH'
        sel = "mesh.select_all" if edit else "object.select_all"
        pie.separator()
        pie.separator()
        pie.operator(sel, text="Select All").action = 'SELECT'
        # Maya's N item is Complete Tool; Blender tools confirm themselves, so N clears the selection
        pie.operator(sel, text="Deselect All").action = 'DESELECT'
        pie.separator()
        if context.mode != 'OBJECT':
            pie.operator("runebox.component_mode", text="Object Mode", icon='OBJECT_DATAMODE').mode = 'OBJECT'
        else:
            pie.separator()
        pie.separator()
        pie.operator(sel, text="Invert Selection").action = 'INVERT'


class RUNEBOX_MT_mm_components(Menu):
    """RMB over an object: W Vertex, N Edge, S Face, E UV, NE Object Mode, SW Vertex Face, SE Multi"""
    bl_idname = "RUNEBOX_MT_mm_components"
    bl_label = "Components"

    def draw(self, context):
        pie = _UserPie(self.layout.menu_pie(), "COMPONENTS")
        t = _MM["target"]

        def mode_op(layout, text, mode, icon='NONE'):
            o = layout.operator("runebox.component_mode", text=text, icon=icon)
            o.mode, o.target = mode, t

        mode_op(pie, "Vertex", 'VERT', 'VERTEXSEL')
        pie.operator("runebox.workspace", text="UV", icon='UV').name = "UV Editing"
        col = _south(pie, "runebox.component_mode", "Face", 'FACESEL', mode='FACE', target=t)
        mode_op(pie, "Edge", 'EDGE', 'EDGESEL')
        pie.separator()
        mode_op(pie, "Object Mode", 'OBJECT', 'OBJECT_DATAMODE')
        # Blender has no vertex-face mode; nearest equivalent is split-normal editing
        pie.operator("wm.call_menu", text="Vertex Face (Normals)").name = "VIEW3D_MT_edit_mesh_normals"
        mode_op(pie, "Multi", 'MULTI')
        # south list
        edit = context.mode == 'EDIT_MESH'
        sel = "mesh.select_all" if edit else "object.select_all"
        col.label(text=t or "selection", icon='OBJECT_DATA')
        col.operator(sel, text="Select All").action = 'SELECT'
        col.operator(sel, text="Deselect All").action = 'DESELECT'
        if not edit:
            col.operator("object.select_grouped", text="Select Hierarchy").type = 'CHILDREN_RECURSIVE'
        col.operator(sel, text="Invert Selection").action = 'INVERT'
        if edit:
            col.menu("VIEW3D_MT_edit_mesh_select_similar", text="Select Similar")
        else:
            col.operator("object.select_grouped", text="Select Similar").type = 'TYPE'
        col.separator()
        col.operator("runebox.channel_box", text="Inputs (Channels)")
        col.separator()
        col.operator("runebox.assign_material", text="Assign New Material").name = ""
        col.menu("RUNEBOX_MT_assign_existing", text="Assign Existing Material")


class RUNEBOX_MT_mm_tools(Menu):
    """Shift+RMB: contextual tools menu (empty space / object / vertex / edge / face)"""
    bl_idname = "RUNEBOX_MT_mm_tools"
    bl_label = "Tools"

    def draw(self, context):
        pie = self.layout.menu_pie()
        if context.mode == 'OBJECT' and not _MM["target"]:
            self.draw_create(_UserPie(pie, "CREATE"))
        elif context.mode in {'EDIT_CURVE', 'EDIT_SURFACE'}:
            self.draw_curve(_UserPie(pie, "CURVE"))
        elif context.mode == 'EDIT_ARMATURE':
            self.draw_bones(_UserPie(pie, "BONES"))
        elif context.mode == 'POSE':
            self.draw_pose(_UserPie(pie, "POSE"))
        elif context.mode == 'EDIT_MESH':
            v, e, f = context.tool_settings.mesh_select_mode
            if v and not e and not f:
                self.draw_vertex(_UserPie(pie, "VERTEX"))
            elif f and not v and not e:
                self.draw_face(_UserPie(pie, "FACE"))
            else:
                self.draw_edge(_UserPie(pie, "EDGE"))
        else:
            self.draw_object(_UserPie(pie, "OBJECT"))

    @staticmethod
    def draw_curve(pie):
        pie.operator("curve.extrude_move", text="Extrude")
        pie.operator("curve.subdivide", text="Insert Knot (subdivide)")
        col = _south(pie, "curve.delete", "Delete CVs", type='VERT')
        _tool(pie, "Pencil Curve Tool", "builtin.draw")
        pie.operator("transform.tilt", text="Twist (tilt)")
        pie.operator("curve.vertex_add", text="Add Points Tool")
        pie.menu("VIEW3D_MT_edit_curve_ctrlpoints", text="Handles", icon='RIGHTARROW_THIN')
        op = pie.operator("transform.transform", text="Radius")
        op.mode = 'CURVE_SHRINKFATTEN'
        col.operator("curve.make_segment", text="Attach Curves (make segment)")
        col.operator("curve.separate", text="Detach Curves")
        col.operator("curve.cyclic_toggle", text="Open/Close")
        col.operator("curve.switch_direction", text="Reverse Direction")
        col.operator("curve.smooth", text="Smooth")
        col.operator("curve.spline_type_set", text="Rebuild (spline type)")
        col.operator("curve.handle_type_set", text="Handle Type")

    @staticmethod
    def draw_bones(pie):
        pie.operator("armature.extrude_move", text="Extrude Joint")
        pie.operator("armature.subdivide", text="Insert Joint")
        col = _south(pie, "armature.delete", "Delete Joint")
        op = pie.operator("transform.transform", text="Roll")
        op.mode = 'BONE_ROLL'
        pie.operator("armature.switch_direction", text="Reroot (switch direction)")
        pie.operator("armature.calculate_roll", text="Orient Joint")
        pie.menu("VIEW3D_MT_edit_armature_names", text="Names", icon='RIGHTARROW_THIN')
        pie.menu("VIEW3D_MT_edit_armature_parent", text="Parent", icon='RIGHTARROW_THIN')
        col.operator("armature.duplicate_move", text="Duplicate")
        col.operator("armature.symmetrize", text="Mirror Joints")
        col.operator("armature.fill", text="Connect Joints (fill)")
        col.operator("armature.separate", text="Separate")
        col.operator("object.mode_set", text="Pose Mode").mode = 'POSE'

    @staticmethod
    def draw_pose(pie):
        pie.operator("anim.keyframe_insert_by_name", text="Set Key").type = "LocRotScale"
        pie.operator("pose.transforms_clear", text="Go to Bind Pose (clear)")
        col = _south(pie, "pose.copy", "Copy Pose")
        pie.menu("VIEW3D_MT_pose_constraints", text="Constrain", icon='RIGHTARROW_THIN')
        pie.operator("pose.ik_add", text="Create IK Handle")
        pie.menu("VIEW3D_MT_pose_propagate", text="Propagate", icon='RIGHTARROW_THIN')
        pie.operator("pose.select_mirror", text="Select Mirror")
        pie.operator("pose.armature_apply", text="Set Bind Pose (apply as rest)")
        col.operator("pose.paste", text="Paste Pose").flipped = False
        col.operator("pose.paste", text="Paste Mirrored").flipped = True
        col.operator("pose.select_hierarchy", text="Select Parent").direction = 'PARENT'
        col.operator("pose.select_hierarchy", text="Select Child").direction = 'CHILD'
        col.operator("object.mode_set", text="Edit Joints").mode = 'EDIT'

    @staticmethod
    def draw_create(pie):
        pie.operator("mesh.primitive_cylinder_add", text="Cylinder", icon='MESH_CYLINDER')
        pie.operator("mesh.primitive_uv_sphere_add", text="Sphere", icon='MESH_UVSPHERE')
        col = _south(pie, "mesh.primitive_cube_add", "Cube", 'MESH_CUBE')
        pie.operator("runebox.create_polygon", text="Create Polygon Tool", icon='MESH_DATA')
        pie.operator("mesh.primitive_plane_add", text="Plane", icon='MESH_PLANE')
        pie.operator("mesh.primitive_circle_add", text="Disc", icon='MESH_CIRCLE').fill_type = 'NGON'
        pie.operator("mesh.primitive_cone_add", text="Cone", icon='MESH_CONE')
        pie.operator("mesh.primitive_torus_add", text="Torus", icon='MESH_TORUS')
        col.operator("mesh.primitive_ico_sphere_add", text="Platonic Solid", icon='MESH_ICOSPHERE').subdivisions = 1
        col.operator("mesh.primitive_cone_add", text="Pyramid", icon='MESH_CONE').vertices = 4
        col.operator("mesh.primitive_cylinder_add", text="Prism", icon='MESH_CYLINDER').vertices = 3
        col.operator("mesh.primitive_grid_add", text="Grid", icon='MESH_GRID')
        col.operator("object.text_add", text="Type", icon='OUTLINER_OB_FONT')
        col.separator()
        col.operator("object.empty_add", text="Locator", icon='EMPTY_AXIS')
        col.operator("object.camera_add", text="Camera", icon='CAMERA_DATA')
        col.operator("object.light_add", text="Light", icon='LIGHT').type = 'POINT'

    @staticmethod
    def draw_object(pie):
        _er(pie, "Knife", op="mesh.knife_tool", icon='SCULPTMODE_HLT')
        _er(pie, "Append to Polygon Tool", tool="builtin.poly_build")
        col = _south(pie, "runebox.edit_run", "Extrude", 'FACESEL', op="runebox.extrude", mode='FACE', select_all=True)
        _er(pie, "Weld to Target Tool", op="runebox.target_weld", mode='VERT')
        pie.operator("object.mode_set", text="Sculpt Tool", icon='SCULPTMODE_HLT').mode = 'SCULPT'
        _er(pie, "Fill Holes", op="mesh.fill_holes", mode='EDGE', select_all=True)
        _er(pie, "Insert Edge Loop Tool", op="mesh.loopcut_slide", mode='EDGE')
        _sub(pie, "RUNEBOX_MT_soften_harden", "Soften/Harden Edges")
        _er(col, "Offset Edge Loop Tool", op="mesh.offset_edge_loops_slide", mode='EDGE')
        col.operator("runebox.history_op", text="Smooth").kind = 'SMOOTH_FACES'
        col.operator("runebox.history_op", text="Mirror").kind = 'MIRROR'
        _er(col, "Triangulate", op="mesh.quads_convert_to_tris", mode='FACE', select_all=True)
        _er(col, "Quadrangulate", op="mesh.tris_convert_to_quads", mode='FACE', select_all=True)
        col.separator()
        col.operator("runebox.separate", text="Separate")
        col.operator("object.join", text="Combine")
        col.operator("object.modifier_add", text="Booleans").type = 'BOOLEAN'
        col.separator()
        col.operator("object.modifier_add", text="Reduce").type = 'DECIMATE'
        _er(col, "Cleanup (Merge by Distance)", op="mesh.remove_doubles", mode='VERT', select_all=True)
        _er(col, "Poly Build Tool", tool="builtin.poly_build")
        col.separator()
        col.operator("runebox.delete_history", text="Delete History")
        col.operator("object.origin_set", text="Center Pivot").type = 'ORIGIN_GEOMETRY'
        op = col.operator("object.transform_apply", text="Freeze Transformations")
        op.location = op.rotation = op.scale = True
        col.operator("runebox.reset_transform", text="Reset Transformations")
        col.operator("runebox.history_op", text="Thicken").kind = 'SOLIDIFY'
        col.operator("object.duplicate_move_linked", text="Duplicate Instance")
        col.operator("runebox.group", text="Group")
        col.operator("object.parent_clear", text="Unparent").type = 'CLEAR_KEEP_TRANSFORM'
        col.operator("view3d.snap_selected_to_active", text="Match Translation")
        col.operator("object.align", text="Align Objects")

    @staticmethod
    def draw_vertex(pie):
        pie.operator("mesh.knife_tool", text="Knife", icon='SCULPTMODE_HLT')
        pie.operator("runebox.history_op", text="Chamfer Vertex").kind = 'CHAMFER'
        col = _south(pie, "mesh.extrude_vertices_move", "Extrude Vertex", 'VERTEXSEL')
        _sub(pie, "RUNEBOX_MT_merge_verts", "Merge Vertices")
        _tool(pie, "Paint Select Vertices", "builtin.select_circle")
        pie.operator("runebox.history_op", text="Average Vertices").kind = 'AVERAGE'
        pie.operator("mesh.dissolve_verts", text="Delete Vertex")
        pie.menu("VIEW3D_MT_edit_mesh_normals", text="Vertex Normals", icon='RIGHTARROW_THIN')
        col.operator("transform.vert_crease", text="Crease Tool")
        col.operator("mesh.vert_connect_path", text="Connect Components")
        col.operator("mesh.edge_split", text="Detach Components").type = 'VERT'
        col.operator("transform.translate", text="Transform Component")
        col.operator("mesh.knife_tool", text="Connect Tool")
        col.separator()
        col.operator("runebox.target_weld", text="Weld to Target Tool")
        col.operator("transform.vert_slide", text="Slide Vertex")
        col.operator("mesh.vertices_smooth", text="Smooth Vertices")
        _tool(col, "Poly Build Tool", "builtin.poly_build")

    @staticmethod
    def draw_edge(pie):
        pie.operator("mesh.knife_tool", text="Knife", icon='SCULPTMODE_HLT')
        pie.operator("runebox.bevel", text="Bevel Edge", icon='MOD_BEVEL')
        col = _south(pie, "runebox.extrude", "Extrude Edge", 'EDGESEL')
        _sub(pie, "RUNEBOX_MT_merge_edges", "Merge/Collapse Edges")
        _tool(pie, "Paint Select Edges", "builtin.select_circle")
        _sub(pie, "RUNEBOX_MT_spin_edge", "Flip/Spin Edge")
        pie.operator("mesh.dissolve_edges", text="Delete Edge")
        _sub(pie, "RUNEBOX_MT_soften_harden", "Soften/Harden Edges")
        col.operator("transform.edge_crease", text="Crease Tool")
        col.operator("mesh.offset_edge_loops_slide", text="Offset Edge Loop Tool")
        col.operator("mesh.loopcut_slide", text="Insert Edge Loop Tool")
        col.operator("transform.edge_slide", text="Slide Edge Tool")
        col.operator("mesh.subdivide", text="Add Divisions To Edge")
        col.operator("mesh.bridge_edge_loops", text="Bridge")
        col.operator("mesh.fill_holes", text="Fill Hole").sides = 0
        col.separator()
        col.operator("mesh.subdivide", text="Connect Components").number_cuts = 1
        col.operator("mesh.edge_split", text="Detach Components").type = 'EDGE'
        col.operator("transform.translate", text="Transform Component")
        col.operator("mesh.knife_tool", text="Connect Tool")
        col.separator()
        col.operator("runebox.target_weld", text="Weld to Target Tool")
        col.operator("mesh.mark_seam", text="Cut UV Edges").clear = False
        col.operator("mesh.mark_seam", text="Sew UV Edges").clear = True
        _tool(col, "Poly Build Tool", "builtin.poly_build")

    @staticmethod
    def draw_face(pie):
        pie.operator("mesh.knife_tool", text="Knife", icon='SCULPTMODE_HLT')
        pie.operator("runebox.bevel", text="Bevel Face", icon='MOD_BEVEL')
        col = _south(pie, "runebox.extrude", "Extrude Face", 'FACESEL')
        pie.operator("mesh.merge", text="Merge Faces To Center").type = 'CENTER'
        _tool(pie, "Paint Select Faces", "builtin.select_circle")
        pie.operator("mesh.poke", text="Poke Face")
        pie.operator("mesh.spin", text="Wedge Face")
        pie.menu("VIEW3D_MT_edit_mesh_normals", text="Face Normals", icon='RIGHTARROW_THIN')
        col.operator("runebox.history_op", text="Smooth Faces").kind = 'SMOOTH_FACES'
        col.operator("runebox.history_op", text="Add Divisions To Faces").kind = 'SUBDIVIDE'
        col.operator("mesh.inset", text="Inset Faces")
        col.operator("mesh.split", text="Detach Components")
        col.operator("runebox.history_op", text="Triangulate Faces").kind = 'TRIANGULATE'
        col.operator("mesh.tris_convert_to_quads", text="Quadrangulate Faces")
        col.operator("runebox.history_op", text="Reduce Faces").kind = 'REDUCE'
        col.operator("mesh.bridge_edge_loops", text="Bridge Faces")
        col.separator()
        col.operator("runebox.history_op", text="Mirror").kind = 'MIRROR'
        col.operator("runebox.history_op", text="Extract Faces").kind = 'EXTRACT'
        col.operator("mesh.duplicate_move", text="Duplicate Face")
        col.operator("runebox.history_op", text="Delete Faces").kind = 'DELETE_FACE'
        col.operator("transform.translate", text="Transform Component")
        col.operator("mesh.knife_tool", text="Connect Tool")
        col.operator("runebox.target_weld", text="Weld to Target Tool")
        col.separator()
        col.operator("mesh.faces_shade_smooth", text="Soften")
        col.operator("mesh.faces_shade_flat", text="Harden")
        col.menu("VIEW3D_MT_uv_map", text="Mapping")
        _tool(col, "Poly Build Tool", "builtin.poly_build")


class RUNEBOX_MT_mm_options(Menu):
    """Ctrl+Shift+RMB: options of the current tool"""
    bl_idname = "RUNEBOX_MT_mm_options"
    bl_label = "Tool Options"

    def draw(self, context):
        pie = _UserPie(self.layout.menu_pie(), "OPTIONS")
        tool = context.workspace.tools.from_space_view3d_mode(context.mode, create=False)
        name = tool.idname.split(".")[-1].replace("_", " ").title() if tool else "Tool"
        pie.operator("screen.redo_last", text="Adjust Last Operation")
        pie.operator("screen.repeat_last", text="Repeat Last")
        pie.popover("VIEW3D_PT_transform_orientations", text="Axis Orientation")
        op = pie.operator("wm.call_panel", text=f"{name} Settings", icon='TOOL_SETTINGS')
        op.name, op.keep_open = "VIEW3D_PT_tools_active", True
        pie.popover("VIEW3D_PT_proportional_edit", text="Soft Selection")
        pie.popover("VIEW3D_PT_snapping", text="Snapping")
        pie.prop_menu_enum(context.tool_settings, "transform_pivot_point", text="Pivot")
        if context.mode == 'EDIT_MESH':
            pie.prop(context.tool_settings, "use_mesh_automerge", text="Auto Merge")
        else:
            pie.separator()


class RUNEBOX_MT_mm_curve_components(Menu):
    """RMB over a curve / surface: N Control Vertex, W Hull, E hide handles, NE Object Mode"""
    bl_idname = "RUNEBOX_MT_mm_curve_components"
    bl_label = "Curve Components"

    def draw(self, context):
        pie = _UserPie(self.layout.menu_pie(), "CURVE_COMPONENTS")
        t = _MM["target"]
        h = "space_data.overlay.display_handle"
        _set_enum(pie, h, 'ALL', "Hull (all handles)")
        _set_enum(pie, h, 'NONE', "Edit Point (no handles)")
        col = _south(pie, "curve.select_all", "Select All", action='SELECT')
        o = pie.operator("runebox.component_mode", text="Control Vertex")
        o.mode, o.target = 'VERT', t
        pie.operator("curve.select_less", text="Shrink")
        o = pie.operator("runebox.component_mode", text="Object Mode")
        o.mode, o.target = 'OBJECT', t
        _set_enum(pie, h, 'SELECTED', "Selected Handles")
        pie.operator("curve.select_all", text="Invert").action = 'INVERT'
        col.operator("curve.select_linked", text="Select Curve (linked)")
        col.operator("curve.select_more", text="Grow")
        col.operator("curve.select_row", text="Select CV Row (surface)")
        col.operator("curve.select_nth", text="Select Every Nth")
        col.operator("curve.de_select_first", text="Select First")
        col.operator("curve.de_select_last", text="Select Last")


class RUNEBOX_MT_mm_armature_components(Menu):
    """RMB over a skeleton: N Joint (edit), E Pose, NE Object Mode"""
    bl_idname = "RUNEBOX_MT_mm_armature_components"
    bl_label = "Joint"

    def draw(self, context):
        pie = _UserPie(self.layout.menu_pie(), "ARMATURE_COMPONENTS")
        t = _MM["target"]
        p = "pose" if context.mode == 'POSE' else "armature"
        pie.operator(p + ".select_hierarchy", text="Select Parent").direction = 'PARENT'
        pie.operator("object.mode_set", text="Pose").mode = 'POSE'
        col = _south(pie, p + ".select_all", "Select All", action='SELECT')
        o = pie.operator("runebox.component_mode", text="Joint (Edit)")
        o.mode, o.target = 'VERT', t
        pie.operator(p + ".select_hierarchy", text="Select Child").direction = 'CHILD'
        o = pie.operator("runebox.component_mode", text="Object Mode")
        o.mode, o.target = 'OBJECT', t
        pie.operator(p + ".select_mirror", text="Select Mirror")
        pie.operator(p + ".select_all", text="Invert").action = 'INVERT'
        col.operator(p + ".select_linked", text="Select Linked")
        col.operator("object.mode_set", text="Paint Weights").mode = 'WEIGHT_PAINT'


class RUNEBOX_MT_mm_other_components(Menu):
    """RMB over a lattice, text, metaball...: N edit points, NE Object Mode"""
    bl_idname = "RUNEBOX_MT_mm_other_components"
    bl_label = "Components"

    def draw(self, context):
        pie = _UserPie(self.layout.menu_pie(), "OTHER_COMPONENTS")
        t = _MM["target"]
        pie.separator()
        pie.separator()
        pie.separator()
        o = pie.operator("runebox.component_mode", text="Edit Points")
        o.mode, o.target = 'VERT', t
        pie.separator()
        o = pie.operator("runebox.component_mode", text="Object Mode")
        o.mode, o.target = 'OBJECT', t


class RUNEBOX_MT_mm_graph(Menu):
    """Graph Editor RMB: tangents W Linear, E Spline, N Stepped, S keys"""
    bl_idname = "RUNEBOX_MT_mm_graph"
    bl_label = "Graph Editor"

    def draw(self, context):
        pie = _UserPie(self.layout.menu_pie(), "GRAPH")
        pie.operator("graph.interpolation_type", text="Linear").type = 'LINEAR'
        pie.operator("graph.handle_type", text="Spline (auto clamped)").type = 'AUTO_CLAMPED'
        col = _south(pie, "graph.keyframe_insert", "Insert Key")
        pie.operator("graph.interpolation_type", text="Stepped").type = 'CONSTANT'
        pie.operator("graph.interpolation_type", text="Bezier").type = 'BEZIER'
        pie.operator("graph.handle_type", text="Free / Break Tangents").type = 'FREE'
        pie.operator("graph.view_all", text="Frame All")
        pie.operator("graph.view_selected", text="Frame Selected")
        col.operator("graph.delete", text="Delete Keys")
        col.operator("graph.copy", text="Copy")
        col.operator("graph.paste", text="Paste")
        col.operator("graph.duplicate_move", text="Duplicate")
        col.operator("graph.handle_type", text="Unify Tangents").type = 'ALIGNED'
        col.operator("graph.euler_filter", text="Euler Filter")
        col.operator("graph.clean", text="Simplify Curve (clean)")
        col.operator("graph.smooth", text="Smooth")
        col.operator("graph.bake_keys", text="Bake Channel")
        col.menu("GRAPH_MT_key_snap", text="Snap")


class RUNEBOX_MT_mm_dopesheet(Menu):
    """Dope Sheet / Timeline RMB: W Linear, E Spline, N Stepped, S keys"""
    bl_idname = "RUNEBOX_MT_mm_dopesheet"
    bl_label = "Dope Sheet"

    def draw(self, context):
        pie = _UserPie(self.layout.menu_pie(), "DOPESHEET")
        pie.operator("action.interpolation_type", text="Linear").type = 'LINEAR'
        pie.operator("action.interpolation_type", text="Spline (Bezier)").type = 'BEZIER'
        col = _south(pie, "action.keyframe_insert", "Insert Key")
        pie.operator("action.interpolation_type", text="Stepped").type = 'CONSTANT'
        pie.operator("action.keyframe_type", text="Key").type = 'KEYFRAME'
        pie.operator("action.keyframe_type", text="Breakdown").type = 'BREAKDOWN'
        pie.operator("action.view_all", text="Frame All")
        pie.operator("action.view_selected", text="Frame Selected")
        col.operator("action.delete", text="Delete Keys")
        col.operator("action.copy", text="Copy")
        col.operator("action.paste", text="Paste")
        col.operator("action.duplicate_move", text="Duplicate")
        col.operator("action.clean", text="Clean")
        col.operator("action.snap", text="Snap to Frames").type = 'NEAREST_FRAME'
        col.operator("action.mirror", text="Mirror (current frame)").type = 'CFRA'


class RUNEBOX_MT_mm_node(Menu):
    """Node editor RMB (Shader Editor): W Create, E Group, S Delete, N Frame All"""
    bl_idname = "RUNEBOX_MT_mm_node"
    bl_label = "Nodes"

    def draw(self, context):
        pie = _UserPie(self.layout.menu_pie(), "NODE")
        pie.menu("NODE_MT_add", text="Create Node", icon='RIGHTARROW_THIN')
        pie.operator("node.group_make", text="Group")
        col = _south(pie, "node.delete", "Delete")
        pie.operator("node.view_all", text="Frame All")
        pie.operator("node.select_linked_from", text="Select Input Nodes")
        pie.operator("node.select_linked_to", text="Select Output Nodes")
        pie.operator("node.group_edit", text="Edit Group").exit = False
        pie.operator("node.view_selected", text="Frame Selected")
        col.operator("node.delete_reconnect", text="Delete (keep links)")
        col.operator("node.duplicate_move", text="Duplicate")
        col.operator("node.mute_toggle", text="Mute")
        col.operator("node.hide_toggle", text="Collapse")
        col.operator("node.join", text="Join in Frame")
        col.operator("node.group_ungroup", text="Ungroup")
        col.operator("node.link_make", text="Connect Selected").replace = False


class RUNEBOX_MT_mm_uv_tools(Menu):
    """UV editor Shift+RMB: UV menu for the current UV component (UV / edge / face / shell)"""
    bl_idname = "RUNEBOX_MT_mm_uv_tools"
    bl_label = "UV Tools"

    def draw(self, context):
        pie = _UserPie(self.layout.menu_pie(), "UV_TOOLS")
        ts = context.tool_settings
        if ts.use_uv_select_sync:
            v, e, f = ts.mesh_select_mode
            mode = 'VERTEX' if v and not e and not f else 'EDGE' if e and not f else 'FACE'
        else:
            mode = ts.uv_select_mode
        if mode == 'VERTEX':
            pie.operator("uv.weld", text="Merge UVs")
            pie.operator("uv.stitch", text="Sew (stitch)")
            col = _south(pie, "uv.align", "Align UVs", axis='ALIGN_AUTO')
            pie.operator("uv.snap_selected", text="Snap to Pixels").target = 'PIXELS'
            pie.operator("uv.unwrap", text="Unfold")
            pie.operator("uv.align", text="Straighten").axis = 'ALIGN_S'
            pie.operator("uv.pin", text="Pin UVs").clear = False
            pie.operator("uv.pin", text="Unpin UVs").clear = True
        elif mode == 'EDGE':
            pie.operator("uv.mark_seam", text="Cut UVs").clear = False
            pie.operator("uv.stitch", text="Sew UVs")
            col = _south(pie, "uv.weld", "Merge UVs")
            pie.operator("uv.mark_seam", text="Clear Cut").clear = True
            pie.operator("uv.unwrap", text="Unfold")
            pie.operator("uv.align", text="Straighten").axis = 'ALIGN_AUTO'
            pie.operator("uv.pack_islands", text="Layout")
            pie.operator("uv.seams_from_islands", text="Cuts from Shells")
        else:
            pie.operator("uv.unwrap", text="Unfold")
            pie.operator("uv.pack_islands", text="Layout")
            col = _south(pie, "uv.average_islands_scale", "Normalize / Texel Density")
            pie.menu("IMAGE_MT_uvs_unwrap", text="Mapping", icon='RIGHTARROW_THIN')
            pie.operator("uv.align_rotation", text="Orient Shells")
            pie.operator("uv.minimize_stretch", text="Optimize")
            pie.operator("uv.select_split", text="Create UV Shell")
            pie.operator("uv.reset", text="Unitize")
        col.operator("uv.average_islands_scale", text="Normalize / Texel Density")
        col.operator("uv.minimize_stretch", text="Optimize")
        col.operator("uv.pack_islands", text="Layout")
        col.operator("uv.seams_from_islands", text="Seams from Shells")
        col.menu("IMAGE_MT_uvs_unwrap", text="Mapping")


class RUNEBOX_MT_mm_uv_components(Menu):
    """UV editor RMB: same directions as the 3D menu (W UV, N Edge, S Face, E Shell)"""
    bl_idname = "RUNEBOX_MT_mm_uv_components"
    bl_label = "UV Components"

    def draw(self, context):
        pie = _UserPie(self.layout.menu_pie(), "UV_COMPONENTS")
        p = "tool_settings.uv_select_mode"
        _set_enum(pie, p, 'VERTEX', "UV", 'UV_VERTEXSEL')
        _set_enum(pie, p, 'ISLAND', "UV Shell", 'UV_ISLANDSEL')
        _set_enum(pie, p, 'FACE', "UV Face", 'UV_FACESEL')
        _set_enum(pie, p, 'EDGE', "UV Edge", 'UV_EDGESEL')
        pie.operator("uv.select_less", text="Shrink")
        pie.operator("uv.select_more", text="Grow")
        pie.operator("uv.select_linked", text="Select Shell")
        pie.operator("uv.select_all", text="Invert").action = 'INVERT'


class RUNEBOX_MT_mm_convert(Menu):
    """Ctrl+RMB: W To Vertices, N To Edges, S To Faces, E To UVs, NW Shrink, NE Grow, SW Ring, SE Loop"""
    bl_idname = "RUNEBOX_MT_mm_convert"
    bl_label = "Convert Selection"

    def draw(self, context):
        pie = _UserPie(self.layout.menu_pie(), "CONVERT")
        if context.mode == 'EDIT_MESH':
            pie.operator("runebox.convert_selection", text="To Vertices").to = 'VERT'
            pie.operator("runebox.workspace", text="To UVs", icon='UV').name = "UV Editing"
            col = _south(pie, "runebox.convert_selection", "To Faces", to='FACE')
            pie.operator("runebox.convert_selection", text="To Edges").to = 'EDGE'
            pie.operator("mesh.select_less", text="Shrink Selection")
            pie.operator("mesh.select_more", text="Grow Selection")
            if "select_edge_loop_multi" in dir(bpy.ops.mesh):   # Blender 5.x split loop_multi_select
                pie.operator("mesh.select_edge_ring_multi", text="To Edge Ring")
                pie.operator("mesh.select_edge_loop_multi", text="To Edge Loop")
            else:
                pie.operator("mesh.loop_multi_select", text="To Edge Ring").ring = True
                pie.operator("mesh.loop_multi_select", text="To Edge Loop").ring = False
            col.operator("mesh.shortest_path_select", text="To Face Path")
            col.operator("mesh.select_linked", text="To Shell")
            col.operator("mesh.region_to_loop", text="To Shell Border / Selection Boundary")
            col.operator("mesh.select_non_manifold", text="Select Border Edges")
            col.menu("VIEW3D_MT_edit_mesh_select_similar", text="Selection Constraints (Similar)")
        else:
            # object mode: convert the whole object to its components, as Maya does
            _er(pie, "To Vertices", mode='VERT', select_all=True)
            pie.operator("runebox.workspace", text="To UVs", icon='UV').name = "UV Editing"
            col = _south(pie, "runebox.edit_run", "To Faces", mode='FACE', select_all=True)
            _er(pie, "To Edges", mode='EDGE', select_all=True)
            pie.operator("object.select_grouped", text="Select Parent").type = 'PARENT'
            pie.operator("object.select_grouped", text="Select Children").type = 'CHILDREN_RECURSIVE'
            pie.operator("object.select_grouped", text="Same Type").type = 'TYPE'
            pie.operator("object.select_linked", text="Same Material").type = 'MATERIAL'
            col.operator("object.select_all", text="Invert").action = 'INVERT'
            col.operator("object.select_all", text="Select All").action = 'SELECT'
            col.operator("object.hide_view_set", text="Hide").unselected = False
            col.operator("object.hide_view_clear", text="Show All")


# --------------------------------------------------------------------------
# WarmBox zone rune menus (Maya defaults: N layouts, S panel type,
# E UI toggles, W selection masks, C views)
# --------------------------------------------------------------------------
def _toggle(pie, path, text, ctx_obj=None):
    """Context toggle only if the property exists, else keep the pie slot."""
    obj = bpy.context
    try:
        for part in path.split("."):
            obj = getattr(obj, part)
        ok = True
    except AttributeError:
        ok = False
    if ok:
        pie.operator("wm.context_toggle", text=text).data_path = path
    else:
        pie.separator()


def _set_enum(pie, path, value, text, icon='NONE'):
    op = pie.operator("wm.context_set_enum", text=text, icon=icon)
    op.data_path = path
    op.value = value


class RUNEBOX_MT_zone_north(Menu):
    bl_idname = "RUNEBOX_MT_zone_north"
    bl_label = "Layouts"

    def draw(self, context):
        pie = self.layout.menu_pie()
        for name in ("Modeling", "Shading", "UV Editing", "Layout",
                     "Sculpting", "Animation", "Texture Paint", "Rendering"):
            if name in bpy.data.workspaces:
                pie.operator("runebox.workspace", text=name).name = name
            else:
                pie.separator()
        col = pie.column(align=True).box().column(align=True)
        col.operator("runebox.maya_workspace", text="RuneBox Modeling Layout", icon='WORKSPACE')
        col.operator("runebox.setup_layout", text="RuneBox Layout (Outliner + Channels)")
        col.operator("screen.region_quadview", text="Four View")
        col.operator("screen.screen_full_area", text="Single View (maximize)")
        col.operator("screen.area_split", text="Split Vertical").direction = 'VERTICAL'
        col.operator("screen.area_split", text="Split Horizontal").direction = 'HORIZONTAL'


MAYA_EDITORS = [   # Maya name, Blender area ui_type, icon
    ("Shader Editor", 'ShaderNodeTree', 'NODE_MATERIAL'),
    ("Graph Editor", 'FCURVES', 'GRAPH'),
    ("Dope Sheet", 'DOPESHEET', 'ACTION'),
    ("Nonlinear Animation", 'NLA_EDITOR', 'NLA'),
    ("Outliner", 'OUTLINER', 'OUTLINER'),
    ("Properties", 'PROPERTIES', 'PROPERTIES'),
    ("UV Editor", 'UV', 'UV'),
    ("Geometry Nodes", 'GeometryNodeTree', 'NODETREE'),
    ("Image Editor", 'IMAGE_EDITOR', 'IMAGE'),
    ("Text Editor", 'TEXT_EDITOR', 'TEXT'),
    ("Python Console", 'CONSOLE', 'CONSOLE'),
    ("Asset Browser", 'ASSETS', 'ASSET_MANAGER'),
    ("Spreadsheet", 'SPREADSHEET', 'SPREADSHEET'),
    ("Compositor", 'CompositorNodeTree', 'NODE_COMPOSITING'),
    ("Drivers", 'DRIVERS', 'DRIVER'),
    ("Info", 'INFO', 'INFO'),
]


class RUNEBOX_OT_open_editor(Operator):
    """Open an editor: in this panel, or in its own window"""
    bl_idname = "runebox.open_editor"
    bl_label = "Open Editor"

    ui_type: StringProperty()
    new_window: BoolProperty()

    def execute(self, context):
        try:
            if self.new_window:
                bpy.ops.wm.window_new()
                win = context.window_manager.windows[-1]
                area = max(win.screen.areas, key=lambda a: a.width * a.height)
            else:
                area = context.area
            area.ui_type = self.ui_type
        except Exception as ex:
            self.report({'WARNING'}, f"Editor: {ex}")
            return {'CANCELLED'}
        return {'FINISHED'}


class RUNEBOX_MT_editors(Menu):
    """Editors: click = this panel, window icon = own window"""
    bl_idname = "RUNEBOX_MT_editors"
    bl_label = "Editors"

    def draw(self, context):
        for label, ui, icon in MAYA_EDITORS:
            row = self.layout.row(align=True)
            op = row.operator("runebox.open_editor", text=label, icon=icon)
            op.ui_type, op.new_window = ui, False
            op = row.operator("runebox.open_editor", text="", icon='WINDOW')
            op.ui_type, op.new_window = ui, True
        self.layout.separator()
        self.layout.menu("TOPBAR_MT_window", text="Blender Window")


class RUNEBOX_MT_zone_south(Menu):
    bl_idname = "RUNEBOX_MT_zone_south"
    bl_label = "Panel Type"

    def draw(self, context):
        pie = self.layout.menu_pie()
        p = "area.ui_type"
        _set_enum(pie, p, 'OUTLINER', "Outliner", 'OUTLINER')
        _set_enum(pie, p, 'PROPERTIES', "Properties", 'PROPERTIES')
        _set_enum(pie, p, 'FCURVES', "Graph Editor", 'GRAPH')
        _set_enum(pie, p, 'VIEW_3D', "3D View", 'VIEW3D')
        _set_enum(pie, p, 'UV', "UV Editor", 'UV')
        _set_enum(pie, p, 'ShaderNodeTree', "Shader Editor", 'NODE_MATERIAL')
        col = pie.column()
        _set_enum(col, p, 'DOPESHEET', "Dope Sheet", 'ACTION')
        col.box().menu_contents("RUNEBOX_MT_editors")
        _set_enum(pie, p, 'GeometryNodeTree', "Node Editor", 'NODETREE')


class RUNEBOX_MT_zone_east(Menu):
    bl_idname = "RUNEBOX_MT_zone_east"
    bl_label = "UI Toggles"

    def draw(self, context):
        pie = self.layout.menu_pie()
        _toggle(pie, "space_data.show_region_toolbar", "Tool Box")
        _toggle(pie, "space_data.show_region_ui", "Channels / Attributes")
        _toggle(pie, "space_data.overlay.show_stats", "Heads Up Display")
        _toggle(pie, "space_data.show_region_header", "Panel Menu Bar")
        _toggle(pie, "space_data.overlay.show_wireframes", "Wireframe on Shaded")
        _toggle(pie, "space_data.shading.show_xray", "X-Ray")
        _toggle(pie, "space_data.overlay.show_floor", "Grid")
        col = pie.column(align=True).box().column(align=True)
        col.operator("wm.context_toggle", text="All Overlays").data_path = "space_data.overlay.show_overlays"
        col.operator("wm.context_toggle", text="Manipulators").data_path = "space_data.show_gizmo"
        col.operator("wm.context_toggle", text="Backface Culling").data_path = "space_data.shading.show_backface_culling"
        col.operator("wm.context_toggle", text="Face Orientation").data_path = "space_data.overlay.show_face_orientation"
        col.operator("screen.screen_full_area", text="Hide All UI").use_hide_panels = True


class RUNEBOX_MT_zone_west(Menu):
    bl_idname = "RUNEBOX_MT_zone_west"
    bl_label = "Selection Masks"

    def draw(self, context):
        pie = self.layout.menu_pie()
        if context.mode == 'EDIT_MESH':
            pie.operator("runebox.component_mode", text="Vertex", icon='VERTEXSEL').mode = 'VERT'
            pie.operator("runebox.component_mode", text="Face", icon='FACESEL').mode = 'FACE'
            pie.operator("runebox.component_mode", text="Object", icon='OBJECT_DATAMODE').mode = 'OBJECT'
            pie.operator("runebox.component_mode", text="Edge", icon='EDGESEL').mode = 'EDGE'
            pie.operator("runebox.component_mode", text="Multi").mode = 'MULTI'
            _toggle(pie, "space_data.shading.show_xray", "Select Through (X-Ray)")
            _toggle(pie, "tool_settings.use_mesh_automerge", "Auto Merge")
            _toggle(pie, "space_data.overlay.show_occlude_wire", "Hidden Wire")
            return
        sd = "space_data.show_object_select_"
        _toggle(pie, sd + "mesh", "Polygons")
        _toggle(pie, sd + "curve", "Curves")
        _toggle(pie, sd + "camera", "Cameras")
        _toggle(pie, sd + "empty", "Locators")
        _toggle(pie, sd + "light", "Lights")
        _toggle(pie, sd + "armature", "Joints")
        _toggle(pie, sd + "surf", "NURBS Surfaces")
        _toggle(pie, sd + "lattice", "Deformers (Lattice)")


class RUNEBOX_MT_zone_center(Menu):
    """WarmBox centre: quick camera switch (Top / Bottom / Left / Right / Front / Back / Perspective / Camera)"""
    bl_idname = "RUNEBOX_MT_zone_center"
    bl_label = "Views"

    def draw(self, context):
        pie = _UserPie(self.layout.menu_pie(), "VIEWS")
        pie.operator("view3d.view_axis", text="Left").type = 'LEFT'
        pie.operator("view3d.view_axis", text="Right").type = 'RIGHT'
        col = _south(pie, "view3d.view_axis", "Bottom", type='BOTTOM')
        pie.operator("view3d.view_axis", text="Top").type = 'TOP'
        pie.operator("view3d.view_axis", text="Front").type = 'FRONT'
        op = pie.operator("wm.context_set_enum", text="Perspective")
        op.data_path, op.value = "space_data.region_3d.view_perspective", 'PERSP'
        pie.operator("view3d.view_axis", text="Back").type = 'BACK'
        pie.operator("view3d.view_camera", text="Camera")
        col.operator("view3d.view_persportho", text="Persp / Ortho")
        col.operator("screen.region_quadview", text="Four View")
        col.operator("view3d.localview", text="Isolate Select")
        col.operator("view3d.view_all", text="Frame All").center = False
        col.operator("view3d.view_selected", text="Frame Selected")


# --------------------------------------------------------------------------
# Q / W / E / R + LMB tool rune menus
# --------------------------------------------------------------------------
ORIENT = "scene.transform_orientation_slots[0].type"
PIVOT = "tool_settings.transform_pivot_point"


class RUNEBOX_MT_tool_q(Menu):
    bl_idname = "RUNEBOX_MT_tool_q"
    bl_label = "Select Tool"

    def draw(self, context):
        pie = self.layout.menu_pie()
        pie.operator("wm.tool_set_by_id", text="Lasso", icon='SELECT_SET').name = "builtin.select_lasso"
        pie.operator("wm.tool_set_by_id", text="Paint Select", icon='BRUSH_DATA').name = "builtin.select_circle"
        pie.operator("runebox.soft_select", text="Soft Select")
        pie.operator("wm.tool_set_by_id", text="Marquee", icon='SELECT_SUBTRACT').name = "builtin.select_box"
        pie.operator("wm.tool_set_by_id", text="Tweak / Click", icon='RESTRICT_SELECT_OFF').name = "builtin.select"
        _toggle(pie, "space_data.shading.show_xray", "Camera-based OFF (X-Ray)")
        if context.mode == 'EDIT_MESH':
            pie.operator("mesh.select_all", text="Invert").action = 'INVERT'
            pie.operator("mesh.select_linked", text="Select Shell")
        else:
            pie.operator("object.select_all", text="Invert").action = 'INVERT'
            pie.operator("object.select_grouped", text="Select Hierarchy").type = 'CHILDREN_RECURSIVE'


def _orient_pie(layout, extra):
    pie = layout.menu_pie()
    _set_enum(pie, ORIENT, 'LOCAL', "Object")
    _set_enum(pie, ORIENT, 'GLOBAL', "World")
    _set_enum(pie, ORIENT, 'NORMAL', "Component / Normal")
    _set_enum(pie, ORIENT, 'GIMBAL', "Gimbal")
    _set_enum(pie, ORIENT, 'VIEW', "Camera / View")
    _set_enum(pie, ORIENT, 'PARENT', "Parent")
    for text, kind, value in extra:
        if kind == 'PIVOT':
            _set_enum(pie, PIVOT, value, text)
        elif kind == 'TOGGLE':
            _toggle(pie, value, text)
        else:
            pie.operator(value, text=text)


class RUNEBOX_MT_tool_w(Menu):
    bl_idname = "RUNEBOX_MT_tool_w"
    bl_label = "Move Tool"

    def draw(self, context):
        _orient_pie(self.layout, [("Edit Pivot (Insert)", 'OP', "runebox.insert_pivot"),
                                  ("Snap ON/OFF", 'TOGGLE', "tool_settings.use_snap")])


class RUNEBOX_MT_tool_e(Menu):
    bl_idname = "RUNEBOX_MT_tool_e"
    bl_label = "Rotate Tool"

    def draw(self, context):
        _orient_pie(self.layout, [("Trackball", 'OP', "transform.trackball"),
                                  ("Individual Pivots", 'PIVOT', 'INDIVIDUAL_ORIGINS')])


class RUNEBOX_MT_tool_r(Menu):
    bl_idname = "RUNEBOX_MT_tool_r"
    bl_label = "Scale Tool"

    def draw(self, context):
        _orient_pie(self.layout, [("Individual Pivots", 'PIVOT', 'INDIVIDUAL_ORIGINS'),
                                  ("Group Pivot", 'PIVOT', 'MEDIAN_POINT')])


# --------------------------------------------------------------------------
# Channels (right) + Outliner (left) layout
# --------------------------------------------------------------------------
MOD_SKIP = {
    "rna_type", "name", "type", "show_expanded", "show_viewport", "show_render",
    "show_in_editmode", "show_on_cage", "persistent_uid", "is_active",
    "is_override_data", "use_pin_to_last", "execution_time", "use_apply_on_spline",
    "is_override_data", "node_warnings", "bake_directory", "bake_target",
}


# --------------------------------------------------------------------------
# Virtual slider: select channels in the Channels, MMB-drag in the viewport
# channel key: "OBJ|attr|index"  or  "MOD|modifier name|prop"
# --------------------------------------------------------------------------
SELECTED_CHANNELS = []


def _tag_channel_box():
    for win in bpy.context.window_manager.windows:
        for area in win.screen.areas:
            if area.type == 'VIEW_3D':
                area.tag_redraw()


class RUNEBOX_OT_channel_select(Operator):
    """Select channel (Shift/Ctrl: add/toggle). Then MMB-drag in the viewport = virtual slider"""
    bl_idname = "runebox.channel_select"
    bl_label = "Select Channel"

    key: bpy.props.StringProperty()

    def invoke(self, context, event):
        if event.shift or event.ctrl:
            if self.key in SELECTED_CHANNELS:
                SELECTED_CHANNELS.remove(self.key)
            else:
                SELECTED_CHANNELS.append(self.key)
        else:
            if SELECTED_CHANNELS == [self.key]:
                SELECTED_CHANNELS.clear()
            else:
                SELECTED_CHANNELS[:] = [self.key]
        _tag_channel_box()
        return {'FINISHED'}


class RUNEBOX_OT_channel_clear(Operator):
    """Deselect all channels"""
    bl_idname = "runebox.channel_clear"
    bl_label = "Clear Channel Selection"

    def execute(self, context):
        SELECTED_CHANNELS.clear()
        _tag_channel_box()
        return {'FINISHED'}


def _channel_targets(context, key):
    """-> list of (owner, prop, index)"""
    kind, a, b = key.split("|", 2)
    out = []
    objs = list(context.selected_objects) or ([context.active_object] if context.active_object else [])
    if context.active_object and context.active_object not in objs:
        objs.append(context.active_object)
    for obj in objs:
        if kind == 'OBJ':
            out.append((obj, a, int(b)))
        else:
            mod = obj.modifiers.get(a)
            if mod is not None:
                if b.startswith('@'):           # Blender 5.x geometry-nodes input
                    out.append((getattr(mod.properties.inputs, b[1:]), 'value', -1))
                else:
                    out.append((mod, b, -1))
    return out


def _get(owner, prop, index):
    if prop.startswith('['):
        return owner[prop[2:-2]]
    v = getattr(owner, prop)
    return v[index] if index >= 0 else v


def _set(owner, prop, index, value):
    if prop.startswith('['):
        old = owner[prop[2:-2]]
        owner[prop[2:-2]] = int(round(value)) if isinstance(old, int) else float(value)
        idd = getattr(owner, "id_data", None)
        if idd is not None:
            idd.update_tag()
        return
    rp = owner.bl_rna.properties[prop]
    if rp.type == 'INT':
        value = int(round(value))
    lo, hi = getattr(rp, "hard_min", None), getattr(rp, "hard_max", None)
    if lo is not None:
        value = max(lo, min(hi, value))
    if index >= 0:
        getattr(owner, prop)[index] = value
    else:
        setattr(owner, prop, value)


def _step(owner, prop):
    if prop.startswith('['):
        return 0.05 if isinstance(owner[prop[2:-2]], int) else 0.005
    rp = owner.bl_rna.properties[prop]
    if rp.type == 'INT':
        return 0.05                      # 20 px per integer step
    if rp.subtype in {'ANGLE', 'EULER', 'QUATERNION', 'AXISANGLE'} or prop.startswith("rotation"):
        return 0.0087                    # ~0.5 deg per px
    return 0.005


def _hang():
    """Right after a history op: its first input follows the mouse until a click (in-view drag)."""
    try:
        bpy.ops.runebox.virtual_slider('INVOKE_DEFAULT', hang=True)
    except RuntimeError as ex:
        print("RuneBox: drag after op:", ex)


class RUNEBOX_OT_virtual_slider(Operator):
    """MMB-drag in the viewport changes the selected Channels channels (Ctrl slow, Shift fast, Ctrl+Shift snap)"""
    bl_idname = "runebox.virtual_slider"
    bl_label = "Virtual Slider"
    bl_options = {'REGISTER', 'UNDO', 'BLOCKING', 'GRAB_CURSOR'}

    MMB_TOOLS = {"builtin.move": "translate", "builtin.rotate": "rotate", "builtin.scale": "resize"}

    hang: BoolProperty(options={'SKIP_SAVE', 'HIDDEN'})   # no button held: LMB confirms, RMB / Esc resets

    def _mmb_transform(self, context):
        """with Move/Rotate/Scale active, MMB-drag anywhere drives the tool."""
        try:
            tool = context.workspace.tools.from_space_view3d_mode(context.mode).idname
        except (AttributeError, RuntimeError, TypeError):
            tool = ""
        op = self.MMB_TOOLS.get(tool)
        if op is None or (context.mode == 'OBJECT' and not context.selected_objects):
            return {'PASS_THROUGH'}
        getattr(bpy.ops.transform, op)('INVOKE_DEFAULT', release_confirm=True)
        return {'CANCELLED'}       # the transform pushes its own undo step

    def _collect(self, context):
        self.targets = []
        for key in SELECTED_CHANNELS:
            for owner, prop, index in _channel_targets(context, key):
                try:
                    v = _get(owner, prop, index)
                    if isinstance(v, bool) or not isinstance(v, (int, float)):
                        continue
                    self.targets.append((owner, prop, index, float(v), _step(owner, prop)))
                except (KeyError, AttributeError, IndexError, TypeError):
                    pass

    def invoke(self, context, event):
        if not SELECTED_CHANNELS:
            return {'CANCELLED'} if self.hang else self._mmb_transform(context)
        self._collect(context)
        if not self.targets:
            return {'CANCELLED'} if self.hang else self._mmb_transform(context)
        # Tab / Shift+Tab: the other numbers of the same modifier (Maya In-View Editor)
        self.cycle = []
        k0 = SELECTED_CHANNELS[0]
        if self.hang and k0.startswith("MOD|") and context.active_object:
            mod = context.active_object.modifiers.get(k0.split("|")[1])
            self.cycle = _mod_slide_keys(mod) if mod else []
        self.acc = 0.0
        self.snap = False
        self.last_x = event.mouse_x
        # wheel: the next integer channel of the same input (Bevel segments)
        self.wheel = None
        o0 = self.targets[0][0]
        if hasattr(o0, "bl_rna") and isinstance(o0, bpy.types.Modifier):
            for prop in ("segments", "levels", "steps", "iterations"):
                if prop in o0.bl_rna.properties:
                    self.wheel = (o0, prop)
                    break
        self._apply(context)
        context.window_manager.modal_handler_add(self)
        return {'RUNNING_MODAL'}

    def _apply(self, context):
        for owner, prop, index, start, step in self.targets:
            v = start + self.acc * step
            if self.snap:
                q = math.radians(15) if step == 0.0087 else (1.0 if step == 0.05 else 0.1)
                v = round(v / q) * q
            try:
                _set(owner, prop, index, v)
            except Exception:
                pass
        o, p, i, s, st = self.targets[0]
        txt = f"{p}{'' if i < 0 else '[' + str(i) + ']'}: {_get(o, p, i):.4g}"
        if self.wheel:
            txt += f"   {self.wheel[1]}: {getattr(*self.wheel)} (wheel)"
        if self.hang:
            txt += ("    drag: value   Ctrl: slow   Shift: fast   Ctrl+Shift: snap 0.1"
                    + ("   Tab: next input" if len(self.cycle) > 1 else "") + "   LMB: OK   RMB / Esc: reset")
        context.area.header_text_set(txt)

    def modal(self, context, event):
        if event.type == 'MOUSEMOVE':
            dx = event.mouse_x - self.last_x
            self.last_x = event.mouse_x
            self.snap = event.ctrl and event.shift
            mult = 1.0 if self.snap else 0.1 if event.ctrl else (10.0 if event.shift else 1.0)
            self.acc += dx * mult
            self._apply(context)
            return {'RUNNING_MODAL'}
        if event.type in {'LEFT_CTRL', 'RIGHT_CTRL', 'LEFT_SHIFT', 'RIGHT_SHIFT'}:
            self.snap = event.ctrl and event.shift
            self._apply(context)
            return {'RUNNING_MODAL'}
        if event.type == 'TAB' and event.value == 'PRESS' and len(self.cycle) > 1:
            cur = SELECTED_CHANNELS[0]
            i = self.cycle.index(cur) if cur in self.cycle else -1
            SELECTED_CHANNELS[:] = [self.cycle[(i + (-1 if event.shift else 1)) % len(self.cycle)]]
            self._collect(context)
            self.acc = 0.0
            _tag_channel_box()
            self._apply(context)
            return {'RUNNING_MODAL'}
        if self.wheel and event.type in {'WHEELUPMOUSE', 'WHEELDOWNMOUSE'}:
            o, prop = self.wheel
            _set(o, prop, -1, getattr(o, prop) + (1 if event.type == 'WHEELUPMOUSE' else -1))
            self._apply(context)
            return {'RUNNING_MODAL'}
        done = ((event.type == 'MIDDLEMOUSE' and event.value == 'RELEASE' and not self.hang) or
                (self.hang and event.value == 'PRESS' and event.type in {'LEFTMOUSE', 'RET', 'NUMPAD_ENTER', 'SPACE'}))
        if done:
            context.area.header_text_set(None)
            return {'FINISHED'}
        if event.type in {'ESC', 'RIGHTMOUSE'}:
            self.acc = 0.0
            self._apply(context)
            context.area.header_text_set(None)
            return {'CANCELLED'}
        return {'RUNNING_MODAL'}


# --------------------------------------------------------------------------
# Construction history: procedural extrude / bevel stored as modifiers (INPUTS)
# --------------------------------------------------------------------------
def _history_on(context):
    return getattr(context.scene, "maya_construction_history", False)


def _next_name(obj, base):
    i = 1
    while f"{base}{i}" in obj.modifiers or f"{base}{i}" in obj.data.attributes:
        i += 1
    return f"{base}{i}"


def _store_selection(obj, name, domain):
    """Store current edit-mode selection of `domain` into a boolean/float attribute."""
    bpy.ops.object.mode_set(mode='OBJECT')
    me = obj.data
    if domain == 'FACE':
        sel = [p.select for p in me.polygons]
        attr = me.attributes.new(name, 'BOOLEAN', 'FACE')
        attr.data.foreach_set("value", sel)
    else:
        sel = [1.0 if e.select else 0.0 for e in me.edges]
        attr = me.attributes.new(name, 'FLOAT', 'EDGE')
        attr.data.foreach_set("value", sel)
    bpy.ops.object.mode_set(mode='EDIT')
    return any(sel)


def _extrude_group(attr_name):
    ng = bpy.data.node_groups.new(attr_name, 'GeometryNodeTree')
    itf = ng.interface
    itf.new_socket("Geometry", in_out='INPUT', socket_type='NodeSocketGeometry')
    itf.new_socket("Geometry", in_out='OUTPUT', socket_type='NodeSocketGeometry')
    s_off = itf.new_socket("Thickness", in_out='INPUT', socket_type='NodeSocketFloat')
    s_off.default_value = 0.2
    s_ind = itf.new_socket("Keep Faces Together", in_out='INPUT', socket_type='NodeSocketBool')
    s_ind.default_value = True
    n = ng.nodes
    gi = n.new('NodeGroupInput')
    go = n.new('NodeGroupOutput')
    na = n.new('GeometryNodeInputNamedAttribute')
    na.data_type = 'BOOLEAN'
    na.inputs["Name"].default_value = attr_name
    ex = n.new('GeometryNodeExtrudeMesh')
    ex.mode = 'FACES'
    nt = n.new('FunctionNodeBooleanMath')
    nt.operation = 'NOT'
    gi.location, na.location, nt.location, ex.location, go.location = (-500, 0), (-500, -200), (-250, -250), (0, 0), (250, 0)
    L = ng.links
    L.new(gi.outputs[0], ex.inputs["Mesh"])
    L.new(na.outputs["Attribute"], ex.inputs["Selection"])
    L.new(gi.outputs[1], ex.inputs["Offset Scale"])
    L.new(gi.outputs[2], nt.inputs[0])
    L.new(nt.outputs[0], ex.inputs["Individual"])
    s_sc = itf.new_socket("Local Scale", in_out='INPUT', socket_type='NodeSocketFloat')
    s_sc.default_value = 1.0
    se = n.new('GeometryNodeScaleElements')
    se.location = (150, 0)
    go.location = (400, 0)
    L.new(ex.outputs["Mesh"], se.inputs[0])
    L.new(ex.outputs["Top"], se.inputs["Selection"])
    L.new(gi.outputs[3], se.inputs["Scale"])
    L.new(se.outputs[0], go.inputs[0])
    return ng


class RUNEBOX_OT_extrude(Operator):
    """Extrude. With Construction History ON: procedural ExtrudeFace in INPUTS"""
    bl_idname = "runebox.extrude"
    bl_label = "Extrude"
    bl_options = {'REGISTER', 'UNDO'}

    def _procedural(self, context):
        obj = context.active_object
        return (_history_on(context) and context.mode == 'EDIT_MESH' and obj is not None
                and context.tool_settings.mesh_select_mode[2])

    def invoke(self, context, event):
        if not self._procedural(context):
            return bpy.ops.view3d.edit_mesh_extrude_move_normal('INVOKE_DEFAULT')
        res = self.execute(context)
        if 'FINISHED' in res:
            _hang()
        return res

    def execute(self, context):
        obj = context.active_object
        if not self._procedural(context):
            return bpy.ops.mesh.extrude_region_shrink_fatten()
        name = _next_name(obj, "ExtrudeFace")
        if not _store_selection(obj, name, 'FACE'):
            obj.data.attributes.remove(obj.data.attributes[name])
            self.report({'WARNING'}, "Select faces")
            return {'CANCELLED'}
        mod = obj.modifiers.new(name, 'NODES')
        mod.node_group = _extrude_group(name)
        mod.show_on_cage = False
        mod.show_in_editmode = True
        ident = mod.node_group.interface.items_tree['Thickness'].identifier
        ins = getattr(getattr(mod, "properties", None), "inputs", None)
        SELECTED_CHANNELS[:] = [f"MOD|{name}|@{ident}" if ins is not None and hasattr(ins, ident)
                                else f"MOD|{name}|[\"{ident}\"]"]
        _tag_channel_box()
        self.report({'INFO'}, f"{name}: MMB-drag in viewport = Thickness")
        return {'FINISHED'}


# --------------------------------------------------------------------------
# More construction history: every op below becomes an editable INPUT
# --------------------------------------------------------------------------
HIST_BASES = {"ExtrudeFace", "Bevel", "MergeVertices", "Triangulate", "ReverseNormals", "AverageVertices", "AddDivisions", "Extract", "ChamferVertex", "Reduce", "Smooth", "Mirror", "Thicken", "DeleteFaces"}
OLD_HIST_PREFIXES = ("poly", "deleteComponent")      # names used by 1.0.x


def _is_hist(name):
    """History inputs are named <base><number> (a vertex group may add '_')."""
    core = name.rstrip("_")
    base = core.rstrip("0123456789")
    # a number is required: a user's own "Bevel" or "Mirror" modifier is not history
    return name.startswith(OLD_HIST_PREFIXES) or (base != core and base in HIST_BASES)


def _store_sel(obj, name, domain):
    """domain: FACE / EDGE / POINT -> boolean attribute. Returns True if anything selected."""
    bpy.ops.object.mode_set(mode='OBJECT')
    me = obj.data
    src = {'FACE': me.polygons, 'EDGE': me.edges, 'POINT': me.vertices}[domain]
    sel = [e.select for e in src]
    attr = me.attributes.new(name, 'BOOLEAN', domain)
    attr.data.foreach_set("value", sel)
    bpy.ops.object.mode_set(mode='EDIT')
    return any(sel)


def _store_vgroup(obj, name):
    bpy.ops.object.mode_set(mode='OBJECT')
    idx = [v.index for v in obj.data.vertices if v.select]
    if idx:
        obj.vertex_groups.new(name=name).add(idx, 1.0, 'REPLACE')
    bpy.ops.object.mode_set(mode='EDIT')
    return bool(idx)


def _sock(node, names, out=False):
    socks = node.outputs if out else node.inputs
    for n in names:
        if n in socks:
            return socks[n]
    return socks[0]


def _gn_group(name, inputs, build):
    """inputs: [(label, 'FLOAT'|'INT'|'BOOL', default, min, max)];
    build(ng, geo_socket, sel_socket, params) -> output geometry socket"""
    ng = bpy.data.node_groups.new(name, 'GeometryNodeTree')
    itf = ng.interface
    itf.new_socket("Geometry", in_out='INPUT', socket_type='NodeSocketGeometry')
    itf.new_socket("Geometry", in_out='OUTPUT', socket_type='NodeSocketGeometry')
    stype = {'FLOAT': 'NodeSocketFloat', 'INT': 'NodeSocketInt', 'BOOL': 'NodeSocketBool'}
    for label, t, default, lo, hi in inputs:
        sk = itf.new_socket(label, in_out='INPUT', socket_type=stype[t])
        sk.default_value = default
        if lo is not None:
            sk.min_value, sk.max_value = lo, hi
    gi = ng.nodes.new('NodeGroupInput')
    go = ng.nodes.new('NodeGroupOutput')
    na = ng.nodes.new('GeometryNodeInputNamedAttribute')
    na.data_type = 'BOOLEAN'
    na.inputs["Name"].default_value = name
    gi.location, na.location, go.location = (-600, 0), (-600, -250), (400, 0)
    params = {label: gi.outputs[i + 1] for i, (label, *_r) in enumerate(inputs)}
    out = build(ng, gi.outputs[0], _sock(na, ["Attribute"], out=True), params)
    ng.links.new(out, go.inputs[0])
    return ng


def _b_merge(ng, geo, sel, p):
    n = ng.nodes.new('GeometryNodeMergeByDistance')
    ng.links.new(geo, n.inputs[0]); ng.links.new(sel, _sock(n, ["Selection"]))
    ng.links.new(p["Distance"], _sock(n, ["Distance"]))
    return n.outputs[0]


def _b_tri(ng, geo, sel, p):
    n = ng.nodes.new('GeometryNodeTriangulate')
    ng.links.new(geo, n.inputs[0]); ng.links.new(sel, _sock(n, ["Selection"]))
    return n.outputs[0]


def _b_flip(ng, geo, sel, p):
    n = ng.nodes.new('GeometryNodeFlipFaces')
    ng.links.new(geo, n.inputs[0]); ng.links.new(sel, _sock(n, ["Selection"]))
    return n.outputs[0]


def _b_delete(ng, geo, sel, p):
    n = ng.nodes.new('GeometryNodeDeleteGeometry')
    n.domain = 'FACE'
    ng.links.new(geo, n.inputs[0]); ng.links.new(sel, _sock(n, ["Selection"]))
    return n.outputs[0]


def _b_average(ng, geo, sel, p):
    pos = ng.nodes.new('GeometryNodeInputPosition')
    blur = ng.nodes.new('GeometryNodeBlurAttribute')
    blur.data_type = 'FLOAT_VECTOR'
    sp = ng.nodes.new('GeometryNodeSetPosition')
    ng.links.new(pos.outputs[0], _sock(blur, ["Value"]))
    ng.links.new(p["Iterations"], _sock(blur, ["Iterations"]))
    ng.links.new(geo, sp.inputs[0]); ng.links.new(sel, _sock(sp, ["Selection"]))
    ng.links.new(_sock(blur, ["Value"], out=True), _sock(sp, ["Position"]))
    return sp.outputs[0]


def _b_subdivide(ng, geo, sel, p):
    # Add Divisions on selected faces: split off, subdivide, join back, merge seams
    sep = ng.nodes.new('GeometryNodeSeparateGeometry')
    sep.domain = 'FACE'
    sub = ng.nodes.new('GeometryNodeSubdivideMesh')
    join = ng.nodes.new('GeometryNodeJoinGeometry')
    mrg = ng.nodes.new('GeometryNodeMergeByDistance')
    L = ng.links
    L.new(geo, sep.inputs[0]); L.new(sel, _sock(sep, ["Selection"]))
    L.new(sep.outputs[0], sub.inputs[0]); L.new(p["Divisions"], _sock(sub, ["Level"]))
    L.new(sub.outputs[0], join.inputs[0]); L.new(sep.outputs[1], join.inputs[0])
    L.new(join.outputs[0], mrg.inputs[0])
    return mrg.outputs[0]


def _b_extract(ng, geo, sel, p):
    # Extract: detach selected faces and offset them along normals
    sep = ng.nodes.new('GeometryNodeSeparateGeometry')
    sep.domain = 'FACE'
    sp = ng.nodes.new('GeometryNodeSetPosition')
    nrm = ng.nodes.new('GeometryNodeInputNormal')
    sc = ng.nodes.new('ShaderNodeVectorMath')
    sc.operation = 'SCALE'
    join = ng.nodes.new('GeometryNodeJoinGeometry')
    L = ng.links
    L.new(geo, sep.inputs[0]); L.new(sel, _sock(sep, ["Selection"]))
    L.new(nrm.outputs[0], sc.inputs[0]); L.new(p["Offset"], sc.inputs["Scale"])
    L.new(sep.outputs[0], sp.inputs[0]); L.new(sc.outputs[0], _sock(sp, ["Offset"]))
    L.new(sp.outputs[0], join.inputs[0]); L.new(sep.outputs[1], join.inputs[0])
    return join.outputs[0]


# kind: (base name, label, selection domain, inputs, builder, fallback op, fallback kwargs)
GN_OPS = {
    'MERGE': ("MergeVertices", "Merge", 'POINT', [("Distance", 'FLOAT', 0.001, 0.0, 100.0)],
              _b_merge, "mesh.remove_doubles", {}),
    'TRIANGULATE': ("Triangulate", "Triangulate", 'FACE', [], _b_tri,
                    "mesh.quads_convert_to_tris", {}),
    'REVERSE': ("ReverseNormals", "Reverse Normals", 'FACE', [], _b_flip, "mesh.flip_normals", {}),
    'DELETE_FACE': ("DeleteFaces", "Delete Faces", 'FACE', [], _b_delete,
                    "mesh.delete", {"type": 'FACE'}),
    'AVERAGE': ("AverageVertices", "Average Vertices", 'POINT',
                [("Iterations", 'INT', 1, 0, 100)], _b_average, "mesh.vertices_smooth", {}),
    'SUBDIVIDE': ("AddDivisions", "Add Divisions", 'FACE', [("Divisions", 'INT', 1, 0, 6)],
                  _b_subdivide, "mesh.subdivide", {}),
    'EXTRACT': ("Extract", "Extract", 'FACE', [("Offset", 'FLOAT', 0.0, -100.0, 100.0)],
                _b_extract, "mesh.split", {}),
}

# modifier-based history (vertex group or whole object)
MOD_OPS = {
    'CHAMFER': ("ChamferVertex", "Chamfer Vertex", "mesh.bevel", {"affect": 'VERTICES'}),
    'REDUCE': ("Reduce", "Reduce", "mesh.decimate", {}),
    'SMOOTH_FACES': ("Smooth", "Smooth", "object.subdivision_set", {"level": 1}),
    'MIRROR': ("Mirror", "Mirror", "object.modifier_add", {"type": 'MIRROR'}),
    'SOLIDIFY': ("Thicken", "Thicken", "object.modifier_add", {"type": 'SOLIDIFY'}),
}


def _fallback(opid, kw, invoke):
    mod, fn = opid.split(".")
    f = getattr(getattr(bpy.ops, mod), fn)
    return f('INVOKE_DEFAULT', **kw) if invoke else f(**kw)


class RUNEBOX_OT_history_op(Operator):
    """Modeling op with Construction History: becomes an editable INPUT in the Channels"""
    bl_idname = "runebox.history_op"
    bl_label = "History Op"
    bl_options = {'REGISTER', 'UNDO'}

    kind: EnumProperty(items=[(k, v[1], "") for k, v in GN_OPS.items()] +
                             [(k, v[1], "") for k, v in MOD_OPS.items()])

    def invoke(self, context, event):
        res = self._run(context, invoke=True)
        if 'FINISHED' in res and SELECTED_CHANNELS and self._made:
            _hang()
        return res

    def execute(self, context):
        return self._run(context, invoke=False)

    def _run(self, context, invoke):
        self._made = False
        obj = context.active_object
        if self.kind in GN_OPS:
            base, label, domain, inputs, build, fop, fkw = GN_OPS[self.kind]
        else:
            base, label, fop, fkw = MOD_OPS[self.kind]
        whole_object = self.kind in {'SMOOTH_FACES', 'MIRROR', 'SOLIDIFY'}
        if (not _history_on(context) or obj is None or obj.type != 'MESH'
                or (context.mode != 'EDIT_MESH' and not whole_object)):
            return _fallback(fop, fkw, invoke)
        name = _next_name(obj, base)
        while name in obj.vertex_groups:
            name = name + "_"
        first = None
        if self.kind in GN_OPS:
            if not _store_sel(obj, name, domain):
                obj.data.attributes.remove(obj.data.attributes[name])
                self.report({'WARNING'}, "Nothing selected")
                return {'CANCELLED'}
            mod = obj.modifiers.new(name, 'NODES')
            mod.node_group = _gn_group(name, inputs, build)
            if inputs:
                first = mod.node_group.interface.items_tree[inputs[0][0]].identifier
        else:
            if self.kind in {'CHAMFER', 'REDUCE'}:
                if not _store_vgroup(obj, name):
                    self.report({'WARNING'}, "Select vertices")
                    return {'CANCELLED'}
            if self.kind == 'CHAMFER':
                mod = obj.modifiers.new(name, 'BEVEL')
                mod.affect = 'VERTICES'
                mod.limit_method = 'VGROUP'
                mod.vertex_group = name
                mod.width = 0.05
                first = "width"
            elif self.kind == 'REDUCE':
                mod = obj.modifiers.new(name, 'DECIMATE')
                mod.vertex_group = name
                mod.ratio = 0.5
                first = "ratio"
            elif self.kind == 'SMOOTH_FACES':
                mod = obj.modifiers.new(name, 'SUBSURF')
                mod.levels = 1
                first = "levels"
            elif self.kind == 'MIRROR':
                mod = obj.modifiers.new(name, 'MIRROR')
                mod.use_mirror_merge = True
                first = "merge_threshold"
            else:
                mod = obj.modifiers.new(name, 'SOLIDIFY')
                mod.thickness = 0.05
                first = "thickness"
        mod.show_in_editmode = True
        mod.show_on_cage = False
        if first:
            if self.kind in GN_OPS:
                ins = getattr(getattr(mod, "properties", None), "inputs", None)
                key = f"MOD|{name}|@{first}" if ins is not None and hasattr(ins, first) \
                    else f"MOD|{name}|[\"{first}\"]"
            else:
                key = f"MOD|{name}|{first}"
            SELECTED_CHANNELS[:] = [key]
        else:
            SELECTED_CHANNELS.clear()
        _tag_channel_box()
        self._made = True
        self.report({'INFO'}, f"{name} added to INPUTS")
        return {'FINISHED'}


class RUNEBOX_OT_delete_history(Operator):
    """Delete History: bake all inputs (modifiers) into the mesh, clean history attributes"""
    bl_idname = "runebox.delete_history"
    bl_label = "Delete History"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        _bake(context, history_only=False, report=self.report)
        return {'FINISHED'}


def _live_history(obj):
    return obj is not None and obj.type == 'MESH' and any(_is_hist(m.name) for m in obj.modifiers)


def _bake(context, history_only, report=None):
    """Apply inputs into the mesh (all modifiers, or only history ones) and clean history data."""
    if True:
        was_edit = context.mode == 'EDIT_MESH'
        if was_edit:
            bpy.ops.object.mode_set(mode='OBJECT')
        objs = [o for o in context.selected_objects if o.type == 'MESH']
        if context.active_object and context.active_object.type == 'MESH' \
                and context.active_object not in objs:
            objs.append(context.active_object)
        for obj in objs:
            if not history_only:
                _drop_chain(obj)
            groups = [m.node_group for m in obj.modifiers
                      if m.type == 'NODES' and m.node_group and _is_hist(m.name)]
            with context.temp_override(active_object=obj, object=obj, selected_objects=[obj],
                                       selected_editable_objects=[obj]):
                for mod in list(obj.modifiers):
                    if history_only and not _is_hist(mod.name):
                        continue
                    try:
                        bpy.ops.object.modifier_apply(modifier=mod.name)
                    except RuntimeError as ex:
                        if report:
                            report({'WARNING'}, f"{obj.name}/{mod.name}: {ex}")
            for a in [a.name for a in obj.data.attributes
                      if _is_hist(a.name)]:
                obj.data.attributes.remove(obj.data.attributes[a])
            for vg in [g for g in obj.vertex_groups if _is_hist(g.name)]:
                obj.vertex_groups.remove(vg)
            for ng in groups:
                if ng.users == 0:
                    bpy.data.node_groups.remove(ng)
        SELECTED_CHANNELS.clear()
        if was_edit:
            bpy.ops.object.mode_set(mode='EDIT')


# A node baked into the mesh (so its new edges / faces can be picked) is kept as a "holder":
# an unlinked object with the mesh as it was before the node and a copy of its modifiers.
# Editing a holder's input in the Channels replays it and every node after it, by component
# index like Maya's history; moves made between nodes are carried over as deltas.
HOLDER_PREFIX = "MFH|"


def _chain(obj):
    return [h for h in (bpy.data.objects.get(n) for n in obj.get("_maya_hist", [])) if h is not None]


def _copy_struct(src, dst):
    for prop in src.bl_rna.properties:
        k = prop.identifier
        if k in {"rna_type", "name", "type"}:
            continue
        try:
            if prop.type == 'POINTER' and not prop.is_readonly:
                setattr(dst, k, getattr(src, k))
            elif prop.type == 'POINTER':
                sub_s, sub_d = getattr(src, k), getattr(dst, k)
                if sub_s is not None and sub_d is not None and not isinstance(sub_s, bpy.types.ID):
                    _copy_struct(sub_s, sub_d)
            elif prop.type != 'COLLECTION' and not prop.is_readonly:
                setattr(dst, k, getattr(src, k))
        except Exception:
            pass


def _copy_mod(src, obj):
    m = obj.modifiers.new(src.name, src.type)
    if src.type == 'NODES':
        m.node_group = src.node_group
    _copy_struct(src, m)
    for k in _idkeys(src):
        try:
            m[k] = src[k]
        except Exception:
            pass
    return m


def _idkeys(st):
    try:
        return list(st.keys())
    except TypeError:          # most modifiers have no ID properties
        return []


def _mod_sig(m):
    out = []

    def walk(st, depth=0):
        for prop in st.bl_rna.properties:
            k = prop.identifier
            if k in {"rna_type", "show_expanded", "is_active", "execution_time", "node_warnings"} or k.startswith("open_"):
                continue
            try:
                v = getattr(st, k)
            except Exception:
                continue
            if prop.type == 'POINTER':
                if v is not None and not isinstance(v, bpy.types.ID) and depth < 3:
                    walk(v, depth + 1)
                else:
                    out.append((k, getattr(v, "name", None)))
            elif prop.type != 'COLLECTION':
                out.append((k, tuple(v) if hasattr(v, "__len__") and not isinstance(v, str) else v))
    walk(m)
    out += [(k, repr(m[k])) for k in _idkeys(m)]
    return tuple(out)


def _eval_holder(holder):
    """Mesh result of a holder's modifiers on its mesh (linked to the scene just for the evaluation)."""
    coll = bpy.context.scene.collection
    coll.objects.link(holder)
    try:
        dg = bpy.context.evaluated_depsgraph_get()
        dg.update()
        ev = holder.evaluated_get(dg)
        me = bpy.data.meshes.new_from_object(ev, preserve_all_data_layers=True, depsgraph=dg)
    finally:
        coll.objects.unlink(holder)
    me.use_fake_user = True
    return me


def _same_topology(a, b):
    return len(a.vertices) == len(b.vertices) and len(a.edges) == len(b.edges) and len(a.polygons) == len(b.polygons)


def _hist_vgroups(obj):
    out = {}
    for vg in obj.vertex_groups:
        if _is_hist(vg.name):
            w = {}
            for v in obj.data.vertices:
                for g in v.groups:
                    if g.group == vg.index:
                        w[v.index] = g.weight
            out[vg.name] = w
    return out


def _put_vgroups(obj, groups):
    n = len(obj.data.vertices)
    for name, w in groups.items():
        old = obj.vertex_groups.get(name)
        if old is not None:
            obj.vertex_groups.remove(old)
        vg = obj.vertex_groups.new(name=name)
        for i, wt in w.items():
            if i < n:
                vg.add([i], wt, 'REPLACE')


def _transfer_attrs(old, new, names=None):
    """Copy history attributes old -> new by element index."""
    for a in old.attributes:
        if not (_is_hist(a.name) or a.name == "maya_tweak") or (names and a.name not in names):
            continue
        if a.domain not in {'POINT', 'EDGE', 'FACE'}:
            continue
        key = "vector" if a.data_type == 'FLOAT_VECTOR' else "value"
        width = 3 if key == "vector" else 1
        vals = [0] * (len(a.data) * width)
        a.data.foreach_get(key, vals)
        size = len({'POINT': new.vertices, 'EDGE': new.edges, 'FACE': new.polygons}[a.domain])
        vals = (vals + [0] * (size * width))[:size * width]
        if a.data_type == 'BOOLEAN':
            vals = [bool(v) for v in vals]
        b = new.attributes.get(a.name) or new.attributes.new(a.name, a.data_type, a.domain)
        b.data.foreach_set(key, vals)


def _apply_tweak(me, tweak_attr="maya_tweak"):
    a = me.attributes.get(tweak_attr)
    if a is None:
        return
    d = [0.0] * (len(me.vertices) * 3)
    a.data.foreach_get("vector", d)
    co = [0.0] * len(d)
    me.vertices.foreach_get("co", co)
    me.vertices.foreach_set("co", [c + t for c, t in zip(co, d)])


def _set_tweak(me, base):
    """Store the moves made since base (same topology) as a per-point delta."""
    if not _same_topology(me, base):
        return False
    a, b = [0.0] * (len(me.vertices) * 3), [0.0] * (len(me.vertices) * 3)
    me.vertices.foreach_get("co", a)
    base.vertices.foreach_get("co", b)
    t = me.attributes.get("maya_tweak") or me.attributes.new("maya_tweak", 'FLOAT_VECTOR', 'POINT')
    t.data.foreach_set("vector", [x - y for x, y in zip(a, b)])
    return True


def _write_mesh(obj, src):
    import bmesh as _bm
    bm = _bm.new()
    bm.from_mesh(src)
    bm.to_mesh(obj.data)
    bm.free()
    for a in [a.name for a in obj.data.attributes if a.name == "maya_tweak"]:
        obj.data.attributes.remove(obj.data.attributes[a])


def _strip_hist(obj):
    for a in [a.name for a in obj.data.attributes if _is_hist(a.name)]:
        obj.data.attributes.remove(obj.data.attributes[a])
    for vg in [g for g in obj.vertex_groups if _is_hist(g.name)]:
        obj.vertex_groups.remove(vg)


def _drop_chain(obj):
    for h in _chain(obj):
        res = bpy.data.meshes.get(h.get("maya_res", ""))
        me = h.data
        bpy.data.objects.remove(h)
        for m in (me, res):
            if m is not None and m.users <= 1:
                m.use_fake_user = False
                bpy.data.meshes.remove(m)
    if "_maya_hist" in obj:
        del obj["_maya_hist"]
    _HIST_SIG.pop(obj.name, None)


def _commit(obj):
    """Object mode: bake the live history modifiers, keep them as an editable holder."""
    live = [m for m in obj.modifiers if _is_hist(m.name)]
    if not live:
        return
    chain = _chain(obj)
    pre = obj.data.copy()
    pre.use_fake_user = True
    if chain:
        last = bpy.data.meshes.get(chain[-1].get("maya_res", ""))
        if last is None or not _set_tweak(pre, last):
            _drop_chain(obj)       # topology edited outside history: older nodes can't be replayed
            chain = []
    holder = bpy.data.objects.new(HOLDER_PREFIX + obj.name + "|" + live[0].name, pre)
    holder.use_fake_user = True
    for g in obj.vertex_groups:
        holder.vertex_groups.new(name=g.name)
    _put_vgroups(holder, _hist_vgroups(obj))
    for m in live:
        _copy_mod(m, holder)
    res = _eval_holder(holder)
    holder["maya_res"] = res.name
    for m in live:
        obj.modifiers.remove(m)
    _write_mesh(obj, res)
    _strip_hist(obj)
    obj["_maya_hist"] = [h.name for h in chain] + [holder.name]
    _HIST_SIG[obj.name] = _chain_sig(obj)


def _chain_sig(obj):
    return [tuple(_mod_sig(m) for m in h.modifiers) for h in _chain(obj)]


def _replay(obj, start):
    """Object mode: re-evaluate the chain from node `start` on, then the live nodes on top."""
    chain = _chain(obj)
    old_last = bpy.data.meshes.get(chain[-1].get("maya_res", "")) if chain else None
    live_tweak = obj.data.copy()
    has_live_tweak = old_last is not None and _set_tweak(live_tweak, old_last)
    res = None
    for j in range(start, len(chain)):
        h = chain[j]
        if res is not None:                       # input of node j = new result of node j-1
            old = h.data
            groups = _hist_vgroups(h)
            new = res.copy()
            new.use_fake_user = True
            _transfer_attrs(old, new)
            _apply_tweak(new)
            h.data = new
            _put_vgroups(h, groups)
            old.use_fake_user = False
            if old.users == 0:
                bpy.data.meshes.remove(old)
        res = _eval_holder(h)
        prev = bpy.data.meshes.get(h.get("maya_res", ""))
        h["maya_res"] = res.name
        if prev is not None and prev != res:
            prev.use_fake_user = False
            if prev.users == 0:
                bpy.data.meshes.remove(prev)
    if res is None:
        bpy.data.meshes.remove(live_tweak)
        return
    final = res.copy()
    groups = _hist_vgroups(obj)
    _transfer_attrs(obj.data, final)                         # live (not yet baked) nodes keep their selection
    if has_live_tweak:
        _transfer_attrs(live_tweak, final, names={"maya_tweak"})
        _apply_tweak(final)
    _write_mesh(obj, final)
    _put_vgroups(obj, groups)
    bpy.data.meshes.remove(final)
    bpy.data.meshes.remove(live_tweak)


_HIST_SIG = {}


def _hist_watch():
    """Replay the chain when an input of a baked node changes in the Channels."""
    try:
        obj = bpy.context.view_layer.objects.active
    except (AttributeError, ReferenceError):
        return 0.25
    if obj is None or obj.type != 'MESH' or "_maya_hist" not in obj:
        return 0.25
    sig = _chain_sig(obj)
    old = _HIST_SIG.get(obj.name)
    _HIST_SIG[obj.name] = sig
    if old is None or old == sig or len(old) != len(sig):
        return 0.25
    start = next(i for i, (a, b) in enumerate(zip(old, sig)) if a != b)
    win = bpy.context.window_manager.windows[0] if bpy.context.window_manager.windows else None
    if win is None:
        return 0.25
    try:
        with bpy.context.temp_override(window=win, active_object=obj, object=obj):
            was_edit = obj.mode == 'EDIT'
            if was_edit:
                bpy.ops.object.mode_set(mode='OBJECT')
            _replay(obj, start)
            if was_edit:
                bpy.ops.object.mode_set(mode='EDIT')
            bpy.ops.ed.undo_push(message="Edit History Input")
    except Exception as ex:
        print("RuneBox: history replay failed:", ex)
    _HIST_SIG[obj.name] = _chain_sig(obj)
    return 0.25


class RUNEBOX_OT_bake_on_select(Operator):
    """Picking components after a history op: bake its inputs first, so the new edges / faces can be selected"""
    bl_idname = "runebox.bake_on_select"
    bl_label = "Bake History Before Selecting"
    bl_options = {'INTERNAL'}

    @classmethod
    def poll(cls, context):
        return context.mode == 'EDIT_MESH' and any(_live_history(o) for o in context.objects_in_mode)

    def invoke(self, context, event):
        _commit_in_mode(context)
        bpy.ops.ed.undo_push(message="Bake History")
        return {'PASS_THROUGH'}      # the click goes on to select on the baked mesh


class RUNEBOX_OT_bevel(Operator):
    """Bevel. With Construction History ON: procedural Bevel in INPUTS"""
    bl_idname = "runebox.bevel"
    bl_label = "Bevel"
    bl_options = {'REGISTER', 'UNDO'}

    def _procedural(self, context):
        ts = context.tool_settings
        return (_history_on(context) and context.mode == 'EDIT_MESH'
                and context.active_object is not None
                and not (ts.mesh_select_mode[0] and not ts.mesh_select_mode[1]))

    def invoke(self, context, event):
        if not self._procedural(context):
            return bpy.ops.mesh.bevel('INVOKE_DEFAULT')
        res = self.execute(context)
        if 'FINISHED' in res:
            _hang()
        return res

    def execute(self, context):
        obj = context.active_object
        if not self._procedural(context):
            return bpy.ops.mesh.bevel(offset=0.05, segments=2)
        name = _next_name(obj, "Bevel")
        if not _store_selection(obj, name, 'EDGE'):
            obj.data.attributes.remove(obj.data.attributes[name])
            self.report({'WARNING'}, "Select edges")
            return {'CANCELLED'}
        mod = obj.modifiers.new(name, 'BEVEL')
        mod.limit_method = 'WEIGHT'
        if hasattr(mod, "edge_weight"):
            mod.edge_weight = name
        mod.width = 0.05
        mod.segments = 2
        mod.harden_normals = False
        mod.show_in_editmode = True
        SELECTED_CHANNELS[:] = [f"MOD|{name}|width"]
        _tag_channel_box()
        self.report({'INFO'}, f"{name}: MMB-drag in viewport = Width")
        return {'FINISHED'}


def _draw_modifier_inputs(col, mod):
    if mod.type == 'NODES':
        ng = mod.node_group
        if ng is not None:
            col.prop(mod, "node_group", text="Node Group")
            ins = getattr(getattr(mod, "properties", None), "inputs", None)
            for item in ng.interface.items_tree:
                if (getattr(item, "item_type", "") != 'SOCKET' or item.in_out != 'INPUT'
                        or item.socket_type == 'NodeSocketGeometry'):
                    continue
                slide = item.socket_type in {'NodeSocketFloat', 'NodeSocketInt'}
                if ins is not None and hasattr(ins, item.identifier):
                    _mod_channel(col, mod, "@" + item.identifier, item.name, slide, owner=getattr(ins, item.identifier))
                elif item.identifier in mod.keys():
                    _mod_channel(col, mod, f'["{item.identifier}"]', item.name, slide)
        return
    for p in mod.bl_rna.properties:
        if p.identifier in MOD_SKIP or p.is_readonly or p.type == 'COLLECTION':
            continue
        try:
            _mod_channel(col, mod, p.identifier, p.name, p.type in {'FLOAT', 'INT'} and not p.is_array)
        except Exception:
            pass


def _mod_slide_keys(mod):
    """Channel keys of every draggable number of a modifier, in Channels order (In-View Editor Tab)."""
    out = []
    if mod.type == 'NODES':
        ng, ins = mod.node_group, getattr(getattr(mod, "properties", None), "inputs", None)
        for item in (ng.interface.items_tree if ng else ()):
            if (getattr(item, "item_type", "") == 'SOCKET' and item.in_out == 'INPUT'
                    and item.socket_type in {'NodeSocketFloat', 'NodeSocketInt'}):
                if ins is not None and hasattr(ins, item.identifier):
                    out.append(f"MOD|{mod.name}|@{item.identifier}")
                elif item.identifier in mod.keys():
                    out.append(f'MOD|{mod.name}|["{item.identifier}"]')
        return out
    for p in mod.bl_rna.properties:
        if (p.identifier not in MOD_SKIP and not p.is_readonly and p.type in {'FLOAT', 'INT'}
                and not p.is_array):
            out.append(f"MOD|{mod.name}|{p.identifier}")
    return out


def _mod_channel(col, mod, prop, label, slidable, owner=None):
    owner = owner or mod
    rna_prop = 'value' if prop.startswith('@') else prop
    if not slidable:
        col.prop(owner, rna_prop, text=label)
        return
    key = f"MOD|{mod.name}|{prop}"
    split = col.row(align=True).split(factor=0.45, align=True)
    split.operator("runebox.channel_select", text=label, depress=key in SELECTED_CHANNELS).key = key
    split.prop(owner, rna_prop, text="")


class RUNEBOX_PT_channel_box(bpy.types.Panel):
    """Channels: transforms, extra attributes, modifiers as INPUTS"""
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "Channels"
    bl_label = "Channels"
    bl_order = 0

    def draw(self, context):
        layout = self.layout
        obj = context.active_object
        if obj is None:
            layout.label(text="Nothing selected")
            return
        row = layout.row(align=True)
        row.prop(obj, "name", text="")
        row.prop(context.scene, "maya_construction_history", text="", icon='MODIFIER_ON')
        if SELECTED_CHANNELS:
            row.operator("runebox.channel_clear", text="", icon='X')

        col = layout.column(align=True)

        def channel(label, attr, index=-1):
            row = col.row(align=True)
            split = row.split(factor=0.45, align=True)
            key = f"OBJ|{attr}|{index}"
            split.operator("runebox.channel_select", text=label,
                           depress=key in SELECTED_CHANNELS).key = key
            if index >= 0:
                split.prop(obj, attr, index=index, text="")
            else:
                split.prop(obj, attr, text="")

        for i, ax in enumerate("XYZ"):
            channel(f"Translate {ax}", "location", i)
        if obj.rotation_mode == 'QUATERNION':
            for i, ax in enumerate("WXYZ"):
                channel(f"Rotate {ax}", "rotation_quaternion", i)
        elif obj.rotation_mode == 'AXIS_ANGLE':
            for i, ax in enumerate(("Angle", "X", "Y", "Z")):
                channel(f"Rotate {ax}", "rotation_axis_angle", i)
        else:
            for i, ax in enumerate("XYZ"):
                channel(f"Rotate {ax}", "rotation_euler", i)
        for i, ax in enumerate("XYZ"):
            channel(f"Scale {ax}", "scale", i)
        row = col.row(align=True)
        split = row.split(factor=0.45, align=True)
        split.label(text="Visibility")
        split.prop(obj, "hide_viewport", text="", invert_checkbox=True)

        extra = [k for k in obj.keys() if not k.startswith("_")]
        if extra:
            col.separator()
            for k in extra:
                try:
                    col.prop(obj, f'["{k}"]', text=k)
                except Exception:
                    pass

        if obj.data is not None:
            layout.label(text="SHAPES")
            box = layout.box()
            box.label(text=obj.data.name, icon='MESH_DATA' if obj.type == 'MESH' else 'OBJECT_DATA')
            if obj.type == 'MESH':
                me = obj.data
                box.label(text=f"Verts {len(me.vertices)}   Faces {len(me.polygons)}")

        layout.label(text="INPUTS")
        if not obj.modifiers and "_maya_hist" not in obj:
            layout.label(text="(no modifiers)", icon='INFO')
        for mod in obj.modifiers:
            box = layout.box()
            row = box.row(align=True)
            row.prop(mod, "show_expanded", text="", emboss=False,
                     icon='TRIA_DOWN' if mod.show_expanded else 'TRIA_RIGHT')
            row.prop(mod, "name", text="")
            row.prop(mod, "show_in_editmode", text="")
            row.prop(mod, "show_viewport", text="")
            row.prop(mod, "show_render", text="")
            row.operator("object.modifier_move_up", text="", icon='TRIA_UP', emboss=False).modifier = mod.name
            row.operator("object.modifier_move_down", text="", icon='TRIA_DOWN', emboss=False).modifier = mod.name
            op = row.operator("object.modifier_remove", text="", icon='X', emboss=False)
            op.modifier = mod.name
            if mod.show_expanded:
                _draw_modifier_inputs(box.column(align=True), mod)
        for h in reversed(_chain(obj)) if obj.type == 'MESH' else ():
            for mod in h.modifiers:
                box = layout.box()
                row = box.row(align=True)
                row.prop(mod, "show_expanded", text="", emboss=False,
                         icon='TRIA_DOWN' if mod.show_expanded else 'TRIA_RIGHT')
                row.label(text=mod.name, icon='RECOVER_LAST')
                if mod.show_expanded:
                    _draw_modifier_inputs(box.column(align=True), mod)
        layout.operator_menu_enum("object.modifier_add", "type", text="Add Input", icon='ADD')


MAYA_WS = "Modeling"      # Blender's Modeling workspace gets the RuneBox layout (no separate workspace)


def _style_modeling(window, force=False):
    """Give Modeling the RuneBox layout once per file (new files, F2, or the first visit of the tab).
    Returns True if it switched the window there."""
    ws = _ws_get(MAYA_WS)
    if ws is None or window is None:
        return False
    if ws.get("maya_flow") and not force:
        return False
    ws["maya_flow"] = 1
    ws.object_mode = 'OBJECT'           # Maya: switching layouts does not change the mode
    window.workspace = ws
    # area ops need the new screen to be live, so build it after the switch
    bpy.app.timers.register(lambda: _build_maya_screen(window), first_interval=0.2)
    return True


def _startup_style():
    wm = bpy.context.window_manager
    if wm is not None and wm.windows:
        try:
            _style_modeling(wm.windows[0])
        except Exception as ex:
            print("RuneBox: Modeling layout failed:", ex)
    return None


@bpy.app.handlers.persistent
def _on_load(_dummy):
    if not bpy.data.filepath:          # new files only: saved files keep their own layout
        bpy.app.timers.register(_startup_style, first_interval=0.3)


def _build_maya_screen(window):
    """Outliner left, viewport + Channels, Properties right, Timeline bottom."""
    try:
        screen = window.screen
        for a in [a for a in screen.areas if a.type == 'OUTLINER']:
            with bpy.context.temp_override(window=window, screen=screen, area=a):
                bpy.ops.screen.area_close()           # Properties takes the right column
        # timers have no window in context; region toggles crash Blender without one
        with bpy.context.temp_override(window=window, screen=screen):
            _apply_maya_layout(window)
            for a in screen.areas:
                if a.type == 'VIEW_3D':
                    a.spaces.active.overlay.show_stats = True     # Heads Up Display
            _add_time_slider(window, screen)
    except Exception as ex:
        print("RuneBox: workspace layout failed:", ex)
    return None


def _add_time_slider(window, screen):
    if any(a.type == 'DOPESHEET_EDITOR' for a in screen.areas):
        return
    v3d = max((a for a in screen.areas if a.type == 'VIEW_3D'), key=lambda a: a.width * a.height)
    region = next(r for r in v3d.regions if r.type == 'WINDOW')
    before = {a.as_pointer() for a in screen.areas}
    with bpy.context.temp_override(window=window, screen=screen, area=v3d, region=region):
        bpy.ops.screen.area_split(direction='HORIZONTAL', factor=0.1)
    new = [a for a in screen.areas if a.as_pointer() not in before]
    if new:
        pair = [v3d, new[0]]
        low = min(pair, key=lambda a: a.height)        # the thin one is the time slider
        low.ui_type = 'TIMELINE'


class RUNEBOX_OT_maya_workspace(Operator):
    """Modeling with the RuneBox layout: Outliner, Channels, Properties, Timeline"""
    bl_idname = "runebox.maya_workspace"
    bl_label = "RuneBox Modeling Layout"

    def execute(self, context):
        if not _style_modeling(context.window):
            context.window.workspace = _ws_get(MAYA_WS) or context.window.workspace
        return {'FINISHED'}


def _draw_header(self, context):
    """Status line: history toggle, Channels, Outliner layout always in sight"""
    row = self.layout.row(align=True)
    cur = _menu_set(context)
    row.menu("RUNEBOX_MT_menu_sets", text=next(n for k, n, _f in MENU_SETS if k == cur))
    row.prop(context.scene, "maya_construction_history", text="History",
             icon='MODIFIER_ON' if context.scene.maya_construction_history else 'MODIFIER_OFF')
    row.operator("runebox.channel_box", text="", icon='PROPERTIES')
    row.operator("runebox.setup_layout", text="", icon='OUTLINER')


def _apply_maya_layout(window):
    screen = window.screen
    areas = [a for a in screen.areas if a.type == 'VIEW_3D']
    if not areas:
        return
    v3d = max(areas, key=lambda a: a.width * a.height)
    region = next(r for r in v3d.regions if r.type == 'WINDOW')
    before = {a.as_pointer() for a in screen.areas}
    with bpy.context.temp_override(window=window, screen=screen, area=v3d, region=region):
        bpy.ops.screen.area_split(direction='VERTICAL', factor=0.18)
    new = [a for a in screen.areas if a.as_pointer() not in before]
    pair = [v3d] + new
    left = min(pair, key=lambda a: a.x)
    right = max(pair, key=lambda a: a.x)
    if left.width > right.width:          # split line landed on the other side
        left, right = right, left
    left.ui_type = 'OUTLINER'
    right.ui_type = 'VIEW_3D'
    right.spaces.active.show_region_ui = True
    right.spaces.active.show_region_toolbar = True
    _focus_channel_box(window, right)


class RUNEBOX_OT_setup_layout(Operator):
    """RuneBox layout: Outliner on the left, Channels (sidebar tab) on the right"""
    bl_idname = "runebox.setup_layout"
    bl_label = "RuneBox Layout (Outliner + Channels)"

    def execute(self, context):
        try:
            _apply_maya_layout(context.window)
        except Exception as ex:
            self.report({'ERROR'}, f"Layout failed: {ex}")
            return {'CANCELLED'}
        self.report({'INFO'}, "Open the 'Channels' tab in the right sidebar (N)")
        return {'FINISHED'}


# --------------------------------------------------------------------------
# preferences / cheat sheet
# --------------------------------------------------------------------------
CHEATSHEET = [
    ("Modeling workspace", "RuneBox layout (set up on install / new file): Outliner, Channels, Timeline"),
    ("F2-F6 / WarmBox Controls", "Menu set = workspace: Modeling, Rigging, Animation, FX (Geometry Nodes), Rendering (Shading)"),
    ("RMB in Graph / Dope Sheet / Nodes", "Rune menus: tangents and keys / node menu"),
    ("Quick RMB stroke (mark)", "Runs the item without drawing the menu; each bend = one sub-menu deeper"),
    ("RMB held still", "The menu appears (Preferences: Rune menu delay)"),
    ("After Extrude / Bevel / ...", "First input follows the mouse: Ctrl slow, Shift fast, Ctrl+Shift snap 0.1, Tab next input, wheel segments, LMB OK, RMB reset"),
    ("Ctrl+Shift+drag manipulator / Ctrl+Shift+MMB", "Slide edge / vertex"),
    ("Ctrl+MMB drag (W / E / R)", "Move along normals / rotate local X / scale local YZ"),
    ("[ / ]", "Undo / redo view"),
    ("F7, Ctrl+Tab", "Multi-component"),
    ("K + drag", "Scrub time"),
    ("Ctrl+Shift+X / Ctrl+Shift+Q", "Knife / Poly Build"),
    ("Ctrl+Shift+A / Ctrl+Shift+I", "Select all / invert"),
    ("B+MMB drag", "Soft Select radius from 0"),
    ("Sculpt: B / M drag", "Brush size / strength"),
    ("Shift+M / Ctrl+Shift+M", "Pane header / toolbar"),
    ("History after a click", "Picking components bakes the inputs; they stay editable in the Channels (clock icon)"),
    ("Windows (WarmBox)", "Editors: click = this panel, window icon = own window"),
    ("Gear next to a list item", "Option box: run with settings open (Adjust Last Operation)"),
    ("Shift+RMB > Weld to Target", "Drag a vertex (edge in edge mode) onto the target; RMB / Esc exits"),
    ("Space tap", "Maximize panel (any editor)"),
    ("Alt+V / Alt+Shift+V", "Play / go to the first frame"),
    ("Alt+. / Alt+,", "Next / previous frame"),
    (". / ,", "Next / previous key"),
    ("Hold Space + LMB", "WarmBox zones: N layouts, S panel type, E UI, W masks"),
    ("WarmBox centre (Blender)", "Cameras: N Top, S Bottom, W Left, E Right, NW Front, NE Persp, SW Back, SE Camera"),
    ("WarmBox Controls", "Which rows the WarmBox shows: common, pane, Modeling / Rigging / ... (remembered)"),
    ("Hold Space", "WarmBox: menu rows + 5 zones, LMB on a menu opens it"),
    ("Hold Q/W/E/R + LMB", "Tool rune menus (select modes, axis orientation, pivots)"),
    ("RMB / Shift+RMB / Ctrl+RMB", "Components / Tools / Convert rune menus: depend on what is under the cursor"),
    ("Ctrl+Shift+RMB", "Current tool options (soft selection, snapping, axis, pivot)"),
    ("Rune menu: flick + release", "Runs the item in that direction; the list under S is clicked"),
    ("Preferences > Edit My Rune Menus", "Your own items in runebox_user.py (opens in the Text Editor), kept across updates"),
    ("Alt + LMB / MMB / RMB", "Tumble / Track / Dolly"),
    ("Q W E R", "Select / Move / Rotate / Scale"),
    ("F8, F9, F10, F11", "Object, Vertex, Edge, Face (Ctrl+ = convert)"),
    ("1 2 3, PgUp/PgDn", "Smooth preview off / cage / smooth, level"),
    ("4 5 6 7", "Wireframe / Shaded / Textured / Lit"),
    ("F / A", "Frame selected / Frame all"),
    ("Hold X / C / V", "Snap grid / edge / vertex"),
    ("Hold D, Insert", "Edit pivot"),
    ("B / hold B + drag", "Soft selection on/off / falloff radius"),
    ("MMB drag (W/E/R active)", "Move / rotate / scale without grabbing the manipulator"),
    ("Ctrl+Alt+LMB drag", "Box zoom (3D, UV, Shader Editor, Graph Editor)"),
    ("Alt+MMB / Alt+RMB in 2D editors", "Track / dolly (UV, Shader Editor, Graph, Dope Sheet)"),
    ("Marquee: Shift / Ctrl / Ctrl+Shift", "Toggle / deselect / add"),
    ("Shift+click", "Toggle: a selected object / component gets deselected"),
    ("Shift+drag manipulator (edit mode)", "Extrude faces / edges and drag them (W / E / R)"),
    ("Z", "Undo"),
    ("F2 F3 F4 F5 F6", "Menu set: Modeling / Rigging / Animation / FX / Rendering (WarmBox menus)"),
    ("WarmBox: Search", "Blender's F3 search (F3 is the Rigging menu set here)"),
    ("Alt+B", "Cycle background: gradient, black, dark grey, light grey"),
    ("Outliner MMB drag / F", "Parent / reorder, show selected"),
    ("Y", "Adjust last operation (Blender's F9; F9 is Vertex mode here)"),
    ("G / Shift+Z", "Repeat last / Redo"),
    ("Ctrl+D / Shift+D", "Duplicate / Duplicate + move"),
    ("Ctrl+G / P / Shift+P", "Group / Parent / Unparent"),
    ("Ctrl+H / Shift+H", "Hide / Show"),
    ("Delete", "Delete (edges & verts dissolve)"),
    ("Ctrl+E", "Extrude (history ON: editable ExtrudeFace input)"),
    ("Click channel name, MMB-drag", "Virtual slider (Ctrl slow, Shift fast, Shift/Ctrl+click multi)"),
    ("Alt+Shift+D / Shift+RMB", "Delete History: bake all inputs into the mesh"),
    ("Ctrl+A", "Channels (sidebar N, tab 'Channels')"),
    ("WarmBox N zone / header icon", "RuneBox Layout: Outliner left + Channels right"),
    ("Header 'History' toggle", "Construction History: ops become INPUTS (edit, reorder, hide, delete)"),
    ("Ctrl+1", "Isolate select"),
    ("= / -", "Manipulator size"),
    ("Hold J", "Step snap while moving / rotating"),
    ("Arrows", "Pick-walk (Up/Down hierarchy, Left/Right components)"),
    ("S, Shift+W/E/R", "Set key: all / translate / rotate / scale"),
    ("UV editor RMB / Shift+RMB", "UV components / UV Tools (Unfold, Layout, Cut, Sew...)"),
    ("Shift+> / Shift+<", "Grow / Shrink selection"),
    ("Double-click edge", "Select edge loop"),
    ("Ctrl+LMB / Ctrl+Shift+LMB", "Deselect / Add"),
]


REPO_URL = "https://github.com/andrewdrogin/RuneBox"


class MAYA_Prefs(AddonPreferences):
    bl_idname = __package__

    hotbox_delay: IntProperty(name="WarmBox hold delay (ms)", default=150, min=50, max=1000)
    rune_delay: IntProperty(name="Rune menu delay (ms)", default=200, min=0, max=1000,
                            description="Hold the mouse still this long to see the menu; "
                                        "a quicker stroke runs the item without drawing it (a mark)")
    hb_common: BoolProperty(name="Show Common Menus", default=True)
    hb_pane: BoolProperty(name="Show Pane Specific Menus", default=True)
    hb_current: BoolProperty(name="Show Layout Menus", default=True,
                             description="Bottom row: the menus of the layout (workspace) you work in")
    hb_quick: BoolProperty(name="Show Quick Buttons", default=False,
                           description="Smooth preview, display modes and History buttons under the menu rows")
    hb_locked: BoolProperty(name="Lock WarmBox Controls", default=False)
    hb_alpha: FloatProperty(name="WarmBox Transparency", default=0.82, min=0.1, max=1.0)
    hb_style: EnumProperty(name="WarmBox Style", default='ALL', items=[
        ('ALL', "Zones and Menu Rows", ""), ('ZONES', "Zones Only", ""), ('CENTER', "Center Zone Only", "")])
    orbit_selection: BoolProperty(
        name="Orbit around selection",
        default=True,
        update=lambda self, ctx: setattr(ctx.preferences.inputs, "use_rotate_around_active", self.orbit_selection),
    )


    dolly_invert: BoolProperty(name="Invert Alt+RMB dolly (right / down = out)", default=False)

    def draw(self, context):
        col = self.layout.column()
        col.operator("runebox.maya_workspace", icon='WORKSPACE')
        col.prop(self, "dolly_invert")
        col.prop(self, "hotbox_delay")
        col.prop(self, "rune_delay")
        col.prop(self, "orbit_selection")
        col.operator("runebox.setup_layout", icon='WORKSPACE')
        col.operator("runebox.user_menus", icon='TEXT')
        row = self.layout.row(align=True)        # feedback goes to GitHub
        for text, icon, url in (("Report a Bug (web)", 'ERROR', REPO_URL + "/issues/new?template=bug_report.yml"),
                                ("Request a Feature (web)", 'LIGHT', REPO_URL + "/issues/new?template=feature_request.yml"),
                                ("Questions / Ideas (web)", 'QUESTION', REPO_URL + "/discussions"),
                                ("Manual (web)", 'HELP', REPO_URL + "/blob/main/docs/MANUAL.md")):
            row.operator("wm.url_open", text=text, icon=icon).url = url
        box = self.layout.box()
        for k, v in CHEATSHEET:
            r = box.row()
            r.label(text=k)
            r.label(text=v)


def _prefs():
    addon = bpy.context.preferences.addons.get(__package__)
    if addon is None:
        class _D:
            hotbox_delay = 180
            rune_delay = 200
        return _D
    return addon.preferences


# --------------------------------------------------------------------------
# keymap
# --------------------------------------------------------------------------
def _kmi(km, idname, key, value='PRESS', shift=False, ctrl=False, alt=False, repeat=False, **props):
    kmi = km.keymap_items.new(idname, key, value, shift=shift, ctrl=ctrl, alt=alt)
    kmi.repeat = repeat
    for k, v in props.items():
        setattr(kmi.properties, k, v)
    addon_keymaps.append((km, kmi))
    return kmi


def _rmb_menus(km):
    """RMB rune menus. Also bound in the mode keymaps: their RMB context menus come before "3D View"."""
    _kmi(km, "runebox.rune_menu", 'RIGHTMOUSE', kind='COMPONENTS')
    _kmi(km, "runebox.rune_menu", 'RIGHTMOUSE', shift=True, kind='TOOLS')
    _kmi(km, "runebox.rune_menu", 'RIGHTMOUSE', ctrl=True, kind='CONVERT')
    _kmi(km, "runebox.rune_menu", 'RIGHTMOUSE', ctrl=True, shift=True, kind='OPTIONS')
    # Maya Shift+Space: maximize the pane. Here too, so a mode's own Shift+Space (asset shelf) can't win
    _kmi(km, "screen.screen_full_area", 'SPACE', shift=True)


def register_keymaps():
    kc = bpy.context.window_manager.keyconfigs.addon
    if kc is None:
        return
    register_global_keymaps(kc)
    register_editor_menus(kc)

    # ---------------- 3D View ----------------
    km = kc.keymaps.new(name="3D View", space_type='VIEW_3D')
    # navigation
    _kmi(km, "view3d.rotate", 'LEFTMOUSE', alt=True)
    _kmi(km, "view3d.move", 'MIDDLEMOUSE', alt=True)
    _kmi(km, "runebox.dolly", 'RIGHTMOUSE', alt=True)
    _kmi(km, "view3d.view_selected", 'F')
    _kmi(km, "view3d.view_selected", 'F', shift=True)
    _kmi(km, "view3d.view_all", 'A', center=False)
    # WarmBox
    _kmi(km, "runebox.space_hotbox", 'SPACE')
    _kmi(km, "screen.screen_full_area", 'SPACE', ctrl=True, use_hide_panels=True)
    # rune menus
    _rmb_menus(km)
    # tools
    for key in ('Q', 'W', 'E', 'R'):
        _kmi(km, "runebox.tool_key", key, tool=key)
    # components
    _kmi(km, "runebox.component_mode", 'F8', mode='TOGGLE')
    _kmi(km, "runebox.component_mode", 'F9', mode='VERT')
    _kmi(km, "runebox.component_mode", 'F10', mode='EDGE')
    _kmi(km, "runebox.component_mode", 'F11', mode='FACE')
    _kmi(km, "runebox.convert_selection", 'F9', ctrl=True, to='VERT')
    _kmi(km, "runebox.convert_selection", 'F10', ctrl=True, to='EDGE')
    _kmi(km, "runebox.convert_selection", 'F11', ctrl=True, to='FACE')
    # smooth preview + display
    for key, lvl in (('ONE', 1), ('TWO', 2), ('THREE', 3)):
        _kmi(km, "runebox.smooth_preview", key, level=lvl)
    _kmi(km, "runebox.smooth_preview", 'PAGE_UP', step=1)
    _kmi(km, "runebox.smooth_preview", 'PAGE_DOWN', step=-1)
    for key, m in (('FOUR', '4'), ('FIVE', '5'), ('SIX', '6'), ('SEVEN', '7')):
        _kmi(km, "runebox.display", key, mode=m)
    # hold keys
    for key, what in (('X', 'GRID'), ('C', 'EDGE'), ('V', 'VERTEX'), ('D', 'PIVOT')):
        _kmi(km, "runebox.hold", key, 'PRESS', what=what, state='PRESS')
        _kmi(km, "runebox.hold", key, 'RELEASE', what=what, state='RELEASE')
    _kmi(km, "runebox.insert_pivot", 'INSERT')
    _kmi(km, "runebox.soft_select", 'B')
    _kmi(km, "screen.redo_last", 'Y')          # Blender's F9 "Adjust Last Operation"
    _kmi(km, "runebox.virtual_slider", 'MIDDLEMOUSE')
    _kmi(km, "runebox.delete_history", 'D', alt=True, shift=True)
    # edit
    _kmi(km, "runebox.repeat_last", 'G')
    _kmi(km, "ed.redo", 'Z', shift=True)
    _kmi(km, "ed.redo", 'Y', ctrl=True)
    _kmi(km, "view3d.view_all", 'A', shift=True, center=False)
    _kmi(km, "screen.screen_full_area", 'SPACE', shift=True)
    _kmi(km, "view3d.localview", 'L', shift=True)
    _kmi(km, "runebox.delete", 'DEL')
    _kmi(km, "runebox.delete", 'BACK_SPACE')
    _kmi(km, "view3d.zoom_border", 'LEFTMOUSE', 'CLICK_DRAG', ctrl=True, alt=True, wait_for_input=False)
    _kmi(km, "ed.undo", 'Z')
    _kmi(km, "runebox.background", 'B', alt=True)
    _kmi(km, "runebox.channel_box", 'A', ctrl=True)
    _kmi(km, "view3d.localview", 'ONE', ctrl=True)        # Isolate Select
    _kmi(km, "runebox.view_history", 'LEFT_BRACKET', step=-1)
    _kmi(km, "runebox.view_history", 'RIGHT_BRACKET', step=1)
    _kmi(km, "runebox.multi_component", 'F7')
    _kmi(km, "runebox.multi_component", 'TAB', ctrl=True)
    _kmi(km, "runebox.time_scrub", 'K')
    _kmi(km, "runebox.toggle_panes", 'M', shift=True, what='HEADER')
    _kmi(km, "runebox.toggle_panes", 'M', ctrl=True, shift=True, what='TOOLBAR')
    _kmi(km, "wm.tool_set_by_id", 'X', ctrl=True, shift=True, name="builtin.knife")         # Knife
    _kmi(km, "wm.tool_set_by_id", 'Q', ctrl=True, shift=True, name="builtin.poly_build")    # Poly Build
    for key, k in (('EQUAL', 1.15), ('MINUS', 0.87)):
        # `value` is _kmi's own arg (key event), so set the op's `value` afterwards
        _kmi(km, "wm.context_scale_int", key, data_path="preferences.view.gizmo_size").properties.value = k
    _kmi(km, "runebox.hold", 'J', 'PRESS', what='STEP', state='PRESS')
    _kmi(km, "runebox.hold", 'J', 'RELEASE', what='STEP', state='RELEASE')

    # ---------------- Object mode ----------------
    km = kc.keymaps.new(name="Object Mode", space_type='EMPTY')
    _rmb_menus(km)
    _kmi(km, "object.duplicate", 'D', ctrl=True)
    _kmi(km, "object.duplicate_move", 'D', shift=True)
    _kmi(km, "object.duplicate_move_linked", 'D', ctrl=True, shift=True)
    _kmi(km, "object.hide_view_set", 'H', alt=True, unselected=True)
    _kmi(km, "runebox.group", 'G', ctrl=True)
    _kmi(km, "object.parent_set", 'P', type='OBJECT', keep_transform=True)
    _kmi(km, "object.parent_clear", 'P', shift=True, type='CLEAR_KEEP_TRANSFORM')
    _kmi(km, "object.hide_view_set", 'H', ctrl=True, unselected=False)
    _kmi(km, "object.hide_view_clear", 'H', shift=True)
    _kmi(km, "object.hide_view_clear", 'H', ctrl=True, shift=True)
    _kmi(km, "view3d.select", 'LEFTMOUSE', ctrl=True, deselect=True)
    _kmi(km, "view3d.select", 'LEFTMOUSE', ctrl=True, shift=True, extend=True)
    _kmi(km, "view3d.localview", 'ONE', ctrl=True)
    _kmi(km, "runebox.select_toggle", 'LEFTMOUSE', 'CLICK', shift=True)
    # pick-walk
    _kmi(km, "object.select_hierarchy", 'UP_ARROW', direction='PARENT')
    _kmi(km, "object.select_all", 'A', ctrl=True, shift=True, action='SELECT')
    _kmi(km, "object.select_all", 'I', ctrl=True, shift=True, action='INVERT')
    _kmi(km, "object.select_hierarchy", 'DOWN_ARROW', direction='CHILD')
    # set key: S all, Shift+W/E/R translate/rotate/scale
    _kmi(km, "anim.keyframe_insert_by_name", 'S', type="LocRotScale")
    _kmi(km, "anim.keyframe_insert_by_name", 'W', shift=True, type="Location")
    _kmi(km, "anim.keyframe_insert_by_name", 'E', shift=True, type="Rotation")
    _kmi(km, "anim.keyframe_insert_by_name", 'R', shift=True, type="Scaling")

    # ---------------- Mesh (edit mode) ----------------
    km = kc.keymaps.new(name="Mesh", space_type='EMPTY')
    _rmb_menus(km)
    for name in ("Curve", "Armature", "Pose", "Lattice"):
        _rmb_menus(kc.keymaps.new(name=name, space_type='EMPTY'))
    _kmi(km, "mesh.duplicate_move", 'D', ctrl=True)
    _kmi(km, "runebox.extrude", 'E', ctrl=True)
    _kmi(km, "mesh.select_more", 'PERIOD', shift=True)
    _kmi(km, "mesh.select_all", 'A', ctrl=True, shift=True, action='SELECT')
    _kmi(km, "mesh.select_all", 'I', ctrl=True, shift=True, action='INVERT')
    _kmi(km, "runebox.slide", 'MIDDLEMOUSE', ctrl=True, shift=True)
    _kmi(km, "runebox.time_scrub", 'K')
    _kmi(km, "runebox.ctrl_mmb", 'MIDDLEMOUSE', ctrl=True)
    _kmi(km, "mesh.select_less", 'COMMA', shift=True)
    _kmi(km, "mesh.hide", 'H', ctrl=True, unselected=False)
    _kmi(km, "mesh.reveal", 'H', shift=True)
    _kmi(km, "mesh.hide", 'H', alt=True, unselected=True)
    _kmi(km, "mesh.reveal", 'H', ctrl=True, shift=True)
    _kmi(km, "view3d.localview", 'ONE', ctrl=True)
    _kmi(km, "runebox.select_toggle", 'LEFTMOUSE', 'CLICK', shift=True)
    _kmi(km, "mesh.select_prev_item", 'LEFT_ARROW')       # pick-walk along selection history
    _kmi(km, "mesh.select_next_item", 'RIGHT_ARROW')
    _kmi(km, "runebox.hold", 'J', 'PRESS', what='STEP', state='PRESS')
    _kmi(km, "runebox.hold", 'J', 'RELEASE', what='STEP', state='RELEASE')
    _kmi(km, "mesh.loop_select", 'LEFTMOUSE', 'DOUBLE_CLICK')
    _kmi(km, "mesh.loop_select", 'LEFTMOUSE', 'DOUBLE_CLICK', shift=True, extend=True)
    _kmi(km, "view3d.select", 'LEFTMOUSE', ctrl=True, deselect=True)
    _kmi(km, "view3d.select", 'LEFTMOUSE', ctrl=True, shift=True, extend=True)

    # ---------------- UV editor ----------------
    km = kc.keymaps.new(name="Image", space_type='IMAGE_EDITOR')
    _kmi(km, "image.view_pan", 'MIDDLEMOUSE', alt=True)
    _kmi(km, "runebox.dolly_2d", 'RIGHTMOUSE', alt=True)
    _kmi(km, "image.view_zoom_border", 'LEFTMOUSE', 'CLICK_DRAG', ctrl=True, alt=True, wait_for_input=False)
    _kmi(km, "ed.undo", 'Z')
    _kmi(km, "ed.redo", 'Z', shift=True)
    _kmi(km, "image.view_selected", 'F')
    _kmi(km, "image.view_all", 'A', fit_view=True)
    _kmi(km, "runebox.space_hotbox", 'SPACE')
    for key, tool in (('Q', "builtin.select_box"), ('W', "builtin.move"),
                      ('E', "builtin.rotate"), ('R', "builtin.scale")):
        _kmi(km, "wm.tool_set_by_id", key, name=tool)
    _kmi(km, "runebox.rune_menu", 'RIGHTMOUSE', kind='MENU', menu=RUNEBOX_MT_mm_uv_components.bl_idname)
    _kmi(km, "runebox.rune_menu", 'RIGHTMOUSE', shift=True, kind='MENU', menu=RUNEBOX_MT_mm_uv_tools.bl_idname)
    # the UV Editor mode keymap has its own RMB context menu and comes before "Image"
    km = kc.keymaps.new(name="UV Editor", space_type='EMPTY')
    _kmi(km, "runebox.rune_menu", 'RIGHTMOUSE', kind='MENU', menu=RUNEBOX_MT_mm_uv_components.bl_idname)
    _kmi(km, "runebox.rune_menu", 'RIGHTMOUSE', shift=True, kind='MENU', menu=RUNEBOX_MT_mm_uv_tools.bl_idname)

    # ---------------- 2D editors (Shader Editor / Graph / Dope Sheet / timeline) ----------------
    km = kc.keymaps.new(name="View2D", space_type='EMPTY')
    _kmi(km, "view2d.pan", 'MIDDLEMOUSE', alt=True)
    _kmi(km, "runebox.dolly_2d", 'RIGHTMOUSE', alt=True)
    _kmi(km, "view2d.zoom_border", 'LEFTMOUSE', 'CLICK_DRAG', ctrl=True, alt=True, wait_for_input=False)
    for name, space, prefix in (("Node Editor", 'NODE_EDITOR', "node"),
                                ("Graph Editor", 'GRAPH_EDITOR', "graph"),
                                ("Dopesheet", 'DOPESHEET_EDITOR', "action")):
        km = kc.keymaps.new(name=name, space_type=space)
        _kmi(km, f"{prefix}.view_selected", 'F')
        _kmi(km, f"{prefix}.view_all", 'A')

    # ---------------- history: picking components bakes the inputs first (any click / drag) ----------------
    for name in ("3D View Tool: Tweak", "3D View Tool: Tweak (fallback)",
                 "3D View Tool: Select Box", "3D View Tool: Select Box (fallback)",
                 "3D View Tool: Select Circle", "3D View Tool: Select Circle (fallback)",
                 "3D View Tool: Select Lasso", "3D View Tool: Select Lasso (fallback)"):
        km = kc.keymaps.new(name=name, space_type='VIEW_3D', region_type='WINDOW', tool=True)
        for shift, ctrl in ((False, False), (True, False), (False, True), (True, True)):
            _kmi(km, "runebox.bake_on_select", 'LEFTMOUSE', 'PRESS', shift=shift, ctrl=ctrl)
    km = kc.keymaps.new(name="Mesh", space_type='EMPTY')
    for shift, ctrl in ((False, False), (True, False), (False, True), (True, True)):
        _kmi(km, "runebox.bake_on_select", 'LEFTMOUSE', 'PRESS', shift=shift, ctrl=ctrl)

    # ---------------- Shift+click toggle with W/E/R (their fallback Tweak selects on PRESS) ----------------
    for name in ("3D View Tool: Tweak", "3D View Tool: Tweak (fallback)"):
        km = kc.keymaps.new(name=name, space_type='VIEW_3D', region_type='WINDOW', tool=True)
        _kmi(km, "runebox.select_toggle", 'LEFTMOUSE', 'PRESS', shift=True)

    # ---------------- Shift+drag manipulator = extrude (Maya 2016+) ----------------
    # gizmo keymaps take any modifiers; ours runs first, extrudes, then passes the drag on
    for name in ("Generic Gizmo Maybe Drag", "Generic Gizmo Drag", "Generic Gizmo Click Drag"):
        km = kc.keymaps.new(name=name, space_type='EMPTY')
        _kmi(km, "runebox.gizmo_extrude", 'LEFTMOUSE', 'CLICK_DRAG', shift=True)
        _kmi(km, "runebox.slide", 'LEFTMOUSE', 'CLICK_DRAG', ctrl=True, shift=True)

    # ---------------- Sculpt: B = brush size, M = strength (Maya), cloned from Blender's F / Shift+F ----------------
    dk = bpy.context.window_manager.keyconfigs.default
    for kname in ("Sculpt", "Vertex Paint", "Weight Paint", "Image Paint"):
        src = dk.keymaps.get(kname) if dk else None
        if src is None:
            continue
        km = kc.keymaps.new(name=kname, space_type='EMPTY')
        for it in src.keymap_items:
            if it.idname == "wm.radial_control" and it.type == 'F' and not it.ctrl and not it.alt:
                new = _kmi(km, it.idname, 'M' if it.shift else 'B')
                for pn in it.properties.bl_rna.properties.keys():
                    if pn != "rna_type" and it.properties.is_property_set(pn):
                        try:
                            setattr(new.properties, pn, getattr(it.properties, pn))
                        except (AttributeError, TypeError):
                            pass

    # ---------------- Outliner ----------------
    km = kc.keymaps.new(name="Outliner", space_type='OUTLINER')
    _kmi(km, "outliner.item_drag_drop", 'MIDDLEMOUSE', 'CLICK_DRAG')   # Maya: MMB-drag to parent / reorder
    _kmi(km, "outliner.show_active", 'F')

    # ---------------- Marquee / lasso modifiers like Maya ----------------
    # Shift = toggle, Ctrl = deselect, Ctrl+Shift = add (Blender: Shift add, Ctrl subtract)
    for name, space, op in (
            ("3D View Tool: Select Box", 'VIEW_3D', "view3d.select_box"),
            ("3D View Tool: Select Box (fallback)", 'VIEW_3D', "view3d.select_box"),
            ("3D View Tool: Select Lasso", 'VIEW_3D', "view3d.select_lasso"),
            ("3D View Tool: Select Lasso (fallback)", 'VIEW_3D', "view3d.select_lasso"),
            ("Image Editor Tool: Uv, Select Box", 'IMAGE_EDITOR', "uv.select_box"),
            ("Image Editor Tool: Uv, Select Box (fallback)", 'IMAGE_EDITOR', "uv.select_box"),
            ("Image Editor Tool: Uv, Select Lasso", 'IMAGE_EDITOR', "uv.select_lasso"),
            ("Image Editor Tool: Uv, Select Lasso (fallback)", 'IMAGE_EDITOR', "uv.select_lasso")):
        km = kc.keymaps.new(name=name, space_type=space, region_type='WINDOW', tool=True)
        for shift, ctrl, mode in ((True, False, 'XOR'), (False, True, 'SUB'), (True, True, 'ADD')):
            kmi = _kmi(km, op, 'LEFTMOUSE', 'CLICK_DRAG', shift=shift, ctrl=ctrl)
            try:
                kmi.properties.mode = mode
            except TypeError:                          # UV ops have no XOR: keep Shift = add
                kmi.properties.mode = 'ADD'

    _mirror_to_modes(kc)


# Blender handles a mode's keymap ("Object Mode", "Mesh"...) before "3D View", so its own R (rotate),
# E (extrude), X (delete), G (move) would win over ours. Repeat our 3D View keys in those keymaps.
MODE_KEYMAPS = ("Object Mode", "Mesh", "Curve", "Curves", "Armature", "Pose", "Lattice", "Metaball", "Point Cloud")


def _mirror_to_modes(kc):
    view = kc.keymaps.get("3D View")
    sig = lambda i: (i.type, i.value, i.shift, i.ctrl, i.alt, i.oskey)
    # "Object Non-modal" works in every mode (sculpt and paint too): there take only the keys it also uses
    active = bpy.context.window_manager.keyconfigs.active
    nonmodal = active.keymaps.get("Object Non-modal") if active else None
    clash = {sig(i) for i in nonmodal.keymap_items} if nonmodal else set()
    for name in MODE_KEYMAPS + ("Object Non-modal",):
        km = kc.keymaps.new(name=name, space_type='EMPTY')
        have = {sig(i) for i in km.keymap_items}          # the mode's own RuneBox keys stay first
        for it in list(view.keymap_items):
            if sig(it) in have or (name == "Object Non-modal" and sig(it) not in clash):
                continue
            new = km.keymap_items.new(it.idname, it.type, it.value, shift=it.shift, ctrl=it.ctrl,
                                      alt=it.alt, oskey=it.oskey)
            new.repeat = it.repeat
            for pn in it.properties.bl_rna.properties.keys():
                if pn != "rna_type" and it.properties.is_property_set(pn):
                    try:
                        setattr(new.properties, pn, getattr(it.properties, pn))
                    except (AttributeError, TypeError):
                        pass
            addon_keymaps.append((km, new))


def register_editor_menus(kc):
    for name, space, menu in (("Graph Editor", 'GRAPH_EDITOR', "RUNEBOX_MT_mm_graph"),
                              ("Dopesheet", 'DOPESHEET_EDITOR', "RUNEBOX_MT_mm_dopesheet"),
                              ("Node Editor", 'NODE_EDITOR', "RUNEBOX_MT_mm_node")):
        km = kc.keymaps.new(name=name, space_type=space)
        _kmi(km, "runebox.rune_menu", 'RIGHTMOUSE', kind='MENU', menu=menu)


def register_global_keymaps(kc):
    # Maya menu sets on F2..F6 (Blender's F2 rename / F3 search / F4 file menu move to the WarmBox)
    km = kc.keymaps.new(name="Window", space_type='EMPTY')
    for (key, _n, fkey) in MENU_SETS:
        _kmi(km, "runebox.menu_set", fkey, set=key)
    # Space anywhere (overrides Blender's Play), Maya playback keys
    km = kc.keymaps.new(name="Frames", space_type='EMPTY')
    _kmi(km, "runebox.space_hotbox", 'SPACE')
    _kmi(km, "screen.animation_play", 'V', alt=True)
    _kmi(km, "screen.frame_jump", 'V', alt=True, shift=True, end=False)       # Maya: go to min frame
    _kmi(km, "screen.frame_offset", 'PERIOD', alt=True, delta=1)
    _kmi(km, "screen.frame_offset", 'COMMA', alt=True, delta=-1)
    _kmi(km, "screen.keyframe_jump", 'PERIOD', next=True)
    _kmi(km, "screen.keyframe_jump", 'COMMA', next=False)


def unregister_keymaps():
    for km, kmi in addon_keymaps:
        try:
            km.keymap_items.remove(kmi)
        except Exception:
            pass
    addon_keymaps.clear()


# --------------------------------------------------------------------------
classes = (
    RUNEBOX_OT_component_mode, RUNEBOX_OT_convert_selection, RUNEBOX_OT_smooth_preview,
    RUNEBOX_OT_display, RUNEBOX_OT_delete, RUNEBOX_OT_group, RUNEBOX_OT_separate,
    RUNEBOX_OT_hold, RUNEBOX_OT_insert_pivot, RUNEBOX_OT_soft_select, RUNEBOX_OT_space,
    RUNEBOX_OT_workspace, RUNEBOX_OT_tool_key, RUNEBOX_OT_repeat_last,
    RUNEBOX_OT_menu_set, RUNEBOX_MT_menu_sets,
    RUNEBOX_OT_select_toggle, RUNEBOX_OT_gizmo_extrude,
    RUNEBOX_OT_slide,
    RUNEBOX_OT_ctrl_mmb,
    RUNEBOX_OT_multi_component,
    RUNEBOX_OT_time_scrub,
    RUNEBOX_OT_view_history,
    RUNEBOX_OT_target_weld, RUNEBOX_OT_reset_transform, RUNEBOX_OT_dolly, RUNEBOX_OT_dolly_2d, RUNEBOX_OT_background, RUNEBOX_OT_channel_box, RUNEBOX_OT_maya_workspace,
    RUNEBOX_MT_mm_uv_tools, RUNEBOX_MT_mm_uv_components,
    RUNEBOX_MT_zone_north, RUNEBOX_MT_zone_south, RUNEBOX_MT_zone_east, RUNEBOX_MT_zone_west,
    RUNEBOX_MT_zone_center, RUNEBOX_MT_tool_q, RUNEBOX_MT_tool_w, RUNEBOX_MT_tool_e, RUNEBOX_MT_tool_r,
    RUNEBOX_OT_channel_select, RUNEBOX_OT_channel_clear, RUNEBOX_OT_virtual_slider,
    RUNEBOX_OT_extrude, RUNEBOX_OT_bevel, RUNEBOX_OT_delete_history, RUNEBOX_OT_history_op,
    RUNEBOX_PT_channel_box, RUNEBOX_OT_setup_layout,
    RUNEBOX_MT_hotbox, RUNEBOX_MT_mm_components, RUNEBOX_MT_mm_tools, RUNEBOX_MT_mm_convert,
    RUNEBOX_OT_rune_menu, RUNEBOX_OT_edit_run, RUNEBOX_OT_user_menus,
    RUNEBOX_MT_hotbox_controls, RUNEBOX_MT_hb_mesh, RUNEBOX_MT_hb_mesh_tools, RUNEBOX_MT_hb_mesh_display, RUNEBOX_OT_create_polygon, RUNEBOX_OT_assign_material,
    RUNEBOX_MT_assign_existing, RUNEBOX_MT_merge_verts, RUNEBOX_MT_merge_edges, RUNEBOX_MT_spin_edge,
    RUNEBOX_MT_soften_harden, RUNEBOX_MT_mm_empty, RUNEBOX_MT_mm_options,
    RUNEBOX_OT_toggle_panes, RUNEBOX_OT_option_box, RUNEBOX_OT_bake_on_select, RUNEBOX_OT_open_editor, RUNEBOX_MT_editors, RUNEBOX_MT_mm_curve_components, RUNEBOX_MT_mm_armature_components,
    RUNEBOX_MT_mm_other_components, RUNEBOX_MT_mm_graph, RUNEBOX_MT_mm_dopesheet, RUNEBOX_MT_mm_node,
    *SET_MENU_CLASSES,
    *SUB_PIE_CLASSES,
    MAYA_Prefs,
)


def register():
    bpy.types.Scene.maya_construction_history = BoolProperty(
        name="Construction History",
        description="Extrude/Bevel create editable ExtrudeFace/Bevel inputs instead of baked geometry",
        default=True)
    bpy.types.WindowManager.maya_menu_set = EnumProperty(
        name="Menu Set", description="Menu set: which menus the WarmBox shows (F2-F6)",
        items=[(k, n, f"{n} ({f})") for k, n, f in MENU_SETS], default='MODELING')
    for c in classes:
        bpy.utils.register_class(c)
    bpy.types.VIEW3D_HT_header.append(_draw_header)
    register_keymaps()
    bpy.app.handlers.load_post.append(_on_load)
    bpy.app.timers.register(_hist_watch, first_interval=0.5, persistent=True)
    bpy.app.timers.register(_view_watch, persistent=True)
    if not bpy.app.background:
        bpy.app.timers.register(_startup_style, first_interval=0.5)
    global _ORBIT_BEFORE
    try:
        inputs = bpy.context.preferences.inputs
        _ORBIT_BEFORE = inputs.use_rotate_around_active
        inputs.use_rotate_around_active = _prefs().orbit_selection
    except Exception:
        pass


_ORBIT_BEFORE = None      # the user's own Orbit Around Selection, given back on disable


def unregister():
    if _ORBIT_BEFORE is not None:
        try:
            bpy.context.preferences.inputs.use_rotate_around_active = _ORBIT_BEFORE
        except Exception:
            pass
    if bpy.app.timers.is_registered(_view_watch):
        bpy.app.timers.unregister(_view_watch)
    if bpy.app.timers.is_registered(_hist_watch):
        bpy.app.timers.unregister(_hist_watch)
    if _on_load in bpy.app.handlers.load_post:
        bpy.app.handlers.load_post.remove(_on_load)
    unregister_keymaps()
    bpy.types.VIEW3D_HT_header.remove(_draw_header)
    for c in reversed(classes):
        bpy.utils.unregister_class(c)
    del bpy.types.Scene.maya_construction_history
    del bpy.types.WindowManager.maya_menu_set


if __name__ == "__main__":
    register()
