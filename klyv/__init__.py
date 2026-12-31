# SPDX-License-Identifier: GPL-3.0-or-later
"""Klyv: dela upp 3D-modeller i utskrivbara delar med kopplingar."""

bl_info = {
    "name": "Klyv",
    "author": "Jonas",
    "version": (1, 5, 0),
    "blender": (5, 3, 0),
    "location": "3D-vyn > Sidopanel (N) > Klyv",
    "description": "Dela 3D-modeller i utskrivbara delar med passande kopplingar",
    "category": "Mesh",
}

import colorsys
import math
import os

import bpy
import gpu
import numpy as np
from bpy.props import (BoolProperty, EnumProperty, FloatProperty,
                       IntProperty, PointerProperty, StringProperty)
from bpy_extras import view3d_utils
from gpu_extras.batch import batch_for_shader
from mathutils import Matrix, Vector

from . import auto, bust, core, figure, loop

KINDS = [
    ("PEG", "Tapp", "Tapp på ena delen och hål i den andra"),
    ("DOWEL", "Lös tapp", "Hål i båda delarna och en separat tapp att skriva ut"),
    ("MAGNET", "Magnet", "Cylindriska fickor för magneter i båda delarna"),
    ("BALL", "Kulled", "Kula och skål, för leder som ska gå att röra"),
    ("NONE", "Ingen", "Släta snittytor att limma"),
]
BEDS = {
    "BAMBU": ("Bambu A1 / P1 / X1 (256³)", (256, 256, 256)),
    "A1MINI": ("Bambu A1 mini (180³)", (180, 180, 180)),
    "MK4": ("Prusa MK4 (250×210×220)", (250, 210, 220)),
    "ENDER": ("Ender 3 (220×220×250)", (220, 220, 250)),
}


DONATE_URL = "https://www.paypal.com/donate/?hosted_button_id=F3PD9DGKTQ7RC"


# ----------------------------------------------------------------- properties

def set_bed(self, _ctx):
    if self.preset in BEDS:
        self.bed = BEDS[self.preset][1]


def set_explode(self, _ctx):
    src = self.source
    if src is None:
        return
    for o in part_objects(src, pins=True):
        o.location = Vector(o["klyv_home"]) + Vector(o["klyv_dir"]) * self.explode


ROLES = {"head": "Huvud", "arm1": "Arm 1", "arm2": "Arm 2", "leg1": "Ben 1", "leg2": "Ben 2"}


# the parts of a bust: name, and the end of the model that shows which part it is
BUST = {"neck": ("Hals", "Huvud", 1), "pin": ("Stift", "Sockel", -1)}


def set_figure(self, ctx):
    """The sliders move the cuts straight away, but only cuts that Klyv has placed itself."""
    if self.source and ctx.mode == 'OBJECT' and any(
            o.get("klyv_role") and not o.hide_get() for o in cut_objects(ctx, self.source)):
        try:
            place_figure(ctx)
        except core.KlyvError:
            pass


class KlyvScene(bpy.types.PropertyGroup):
    source: PointerProperty(type=bpy.types.Object, name="Modell",
                            poll=lambda self, o: o.type == 'MESH' and not is_ours(o))
    unit: EnumProperty(name="Enhet", default="1", items=[
        ("1", "1 enhet = 1 mm", "Vanligast för importerade STL-filer"),
        ("10", "1 enhet = 1 cm", ""),
        ("1000", "1 enhet = 1 m", "Blenders standard"),
        ("HEIGHT", "Ange färdig höjd", "Skala utskriften till en viss höjd. Bra för AI-genererade modeller utan riktig storlek")])
    height: FloatProperty(name="Färdig höjd (mm)", default=150, min=5, max=5000, precision=0,
                          description="Hur hög hela modellen ska bli utskriven. Kopplingar och STL-filer följer måttet")
    preset: EnumProperty(name="Skrivare", default="BAMBU", update=set_bed,
                         items=[(k, v[0], "") for k, v in BEDS.items()] + [("CUSTOM", "Egen storlek", "")])
    bed: bpy.props.FloatVectorProperty(name="Volym (mm)", size=3, default=(256, 256, 256), min=10, precision=0)
    margin: FloatProperty(name="Marginal (mm)", default=5, min=0, max=50, precision=1,
                          description="Lämnas fri runt varje del när modellen delas efter skrivarvolymen")
    use_head: BoolProperty(name="Huvud", default=True, update=set_figure)
    use_arms: BoolProperty(name="Armar", default=True, update=set_figure)
    use_legs: BoolProperty(name="Ben", default=True, update=set_figure)
    arm_pos: FloatProperty(name="Arm", default=20, min=0, max=90, precision=0, subtype='PERCENTAGE',
                           update=set_figure, description="0 = vid axeln, 50 = ungefär armbågen, 90 = vid handen")
    leg_pos: FloatProperty(name="Ben", default=15, min=0, max=90, precision=0, subtype='PERCENTAGE',
                           update=set_figure, description="0 = vid höften, 50 = ungefär knät, 90 = vid foten")
    parts: IntProperty(name="Antal delar", default=6, min=2, max=40,
                       description="Så många delar föreslås som mest")
    kind: EnumProperty(name="Koppling", items=KINDS, default="PEG")
    shape: EnumProperty(name="Form", default="HEX", items=[
        ("ROUND", "Rund", ""), ("SQUARE", "Fyrkant", "Hindrar vridning"), ("HEX", "Sexkant", "Hindrar vridning")])
    count: IntProperty(name="Antal per skarv", default=0, min=0, max=8, description="0 = välj automatiskt")
    auto_size: BoolProperty(name="Automatisk storlek", default=True)
    diameter: FloatProperty(name="Diameter (mm)", default=6, min=.5, max=200, precision=2)
    length: FloatProperty(name="Djup (mm)", default=8, min=.5, max=200, precision=2)
    clearance: FloatProperty(name="Glapp (mm)", default=.15, min=0, max=2, precision=2, step=1,
                             description="Luft runt kopplingen. Cirka 0,15–0,25 för FDM och 0,05–0,1 för resin")
    magnet_d: FloatProperty(name="Magnetdiameter (mm)", default=5, min=.5, max=100, precision=2)
    magnet_h: FloatProperty(name="Magnethöjd (mm)", default=2, min=.2, max=50, precision=2)
    step: FloatProperty(name="Steg (mm)", default=5, min=.1, max=500, precision=1)
    explode: FloatProperty(name="Dra isär", default=0, min=0, max=2, subtype='FACTOR', update=set_explode)
    folder: StringProperty(name="Mapp", subtype='DIR_PATH', default="//")
    report: StringProperty()


class KlyvObject(bpy.types.PropertyGroup):
    cut: EnumProperty(items=[("NO", "", ""), ("PLANE", "", ""), ("RIBBON", "", ""), ("LASSO", "", ""), ("LOOP", "", "")], default="NO")
    source: PointerProperty(type=bpy.types.Object)
    part_of: PointerProperty(type=bpy.types.Object)
    local: BoolProperty(name="Bara innanför skivan", default=True,
                        description="Klyv bara de tvärsnitt som ryms helt i skivan. Av: planet går genom hela modellen")
    lasso: EnumProperty(name="Lassots djup", default="FRONT", items=[
        ("FRONT", "Det främre", "Ta det som ligger främst och lämna det som ligger fritt bakom"),
        ("THROUGH", "Allt inringat", "Klyv rakt igenom allt som syns i lassot"),
        ("DEPTH", "Till visst djup", "Ta ut en plugg ur ytan, till exempel ett öga eller ett emblem")])
    depth: FloatProperty(name="Djup (mm)", default=5, min=.2, max=1000, precision=1,
                         description="Mätt från den punkt i lassot som ligger närmast betraktaren")
    flip: BoolProperty(name="Byt sida på tappen", default=False)
    connector: EnumProperty(name="Koppling", default="SAME",
                            items=[("SAME", "Som standard", "")] + KINDS)


# -------------------------------------------------------------------- helpers

def is_ours(o):
    return o.klyv.cut != "NO" or o.klyv.part_of is not None


def cut_objects(ctx, src):
    return sorted((o for o in ctx.scene.objects if o.klyv.cut != "NO" and o.klyv.source == src),
                  key=lambda o: o.name)


def part_objects(src, pins=False):
    return sorted((o for o in bpy.data.objects if o.klyv.part_of == src and (pins or not o.get("klyv_pin"))),
                  key=lambda o: o.name)


def world_bounds(o):
    p = np.array([(o.matrix_world @ Vector(c))[:] for c in o.bound_box])
    return p.min(0), p.max(0)


def scale_mm(ctx):
    """Printed millimetres per scene unit."""
    p = ctx.scene.klyv
    if p.unit != "HEIGHT":
        return float(p.unit)
    if p.source is None:
        return 1.0
    lo, hi = world_bounds(p.source)
    return p.height / max(float(hi[2] - lo[2]), 1e-9)


def too_small(ctx):
    lo, hi = world_bounds(ctx.scene.klyv.source)
    return float((hi - lo).max()) * scale_mm(ctx) < 10


def fix_scale(ctx):
    """Models without a real size are often one unit tall; that cannot be meant as 1 mm."""
    if too_small(ctx):
        ctx.scene.klyv.unit = "HEIGHT"
        return [f"Modellen var under 1 cm stor. Färdig höjd sattes till {ctx.scene.klyv.height:.0f} mm, ändra under Modell"]
    return []


def collection(ctx, name):
    c = bpy.data.collections.get(name) or bpy.data.collections.new(name)
    if name not in ctx.scene.collection.children:
        ctx.scene.collection.children.link(c)
    return c


def cut_material():
    m = bpy.data.materials.get("Klyv snitt") or bpy.data.materials.new("Klyv snitt")
    m.diffuse_color = (1.0, .32, .05, .35)
    return m


def new_cut(ctx, src, kind, mesh, matrix, local=True):
    o = bpy.data.objects.new("Lasso" if kind == "LASSO" else "Snitt", mesh)
    mesh.materials.append(cut_material())
    collection(ctx, "Klyv snitt").objects.link(o)
    o.matrix_world = matrix
    o.klyv.cut, o.klyv.source, o.klyv.local = kind, src, local
    o.show_in_front, o.show_wire, o.hide_render = True, True, True
    return o


def new_plane(ctx, src, co, no, radius, local):
    """The preview disc has radius 1 before scaling, which is also the cutting limit."""
    if local:
        ring = [(math.cos(a * math.pi / 24), math.sin(a * math.pi / 24), 0) for a in range(48)]
    else:
        ring = [(-1, -1, 0), (1, -1, 0), (1, 1, 0), (-1, 1, 0)]
    me = bpy.data.meshes.new("Snitt")
    me.from_pydata(ring, [], [tuple(range(len(ring)))])
    return new_cut(ctx, src, "PLANE", me, disc_matrix(co, no, radius), local)


def disc_matrix(co, no, radius):
    u, w, n = core.basis(Vector(no))
    return Matrix.Translation(co) @ Matrix((u, w, n)).transposed().to_4x4() @ Matrix.Scale(radius, 4)


def untouched(o):
    """True while a cut still sits where Klyv put it."""
    m = o.get("klyv_mat")
    now = [x for r in o.matrix_world for x in r]
    size = max(abs(x) for x in now) or 1
    return m is not None and all(abs(a - b) < 1e-4 * size for a, b in zip(m, now))


def remember(ctx, objs):
    """Note where Klyv put the cuts, so that cuts moved by hand can be told apart."""
    ctx.view_layer.update()
    for o in objs:
        o["klyv_mat"] = [x for r in o.matrix_world for x in r]


def remove_placed(ctx):
    """Remove the cuts that Klyv has placed and nobody has moved."""
    for o in cut_objects(ctx, ctx.scene.klyv.source):
        if (o.get("klyv_auto") or o.get("klyv_role")) and not o.get("klyv_own") and untouched(o):
            bpy.data.objects.remove(o)


def place_figure(ctx):
    """Put one cut on each wanted body part. Returns the names of those not found."""
    p = ctx.scene.klyv
    ctx.view_layer.update()
    body, limbs = figure.analyse(p.source, ctx.evaluated_depsgraph_get())
    have = {o["klyv_role"]: o for o in cut_objects(ctx, p.source) if o.get("klyv_role")}
    missing = []
    for role, name in ROLES.items():
        want = {"h": p.use_head, "a": p.use_arms, "l": p.use_legs}[role[0]]
        o = have.get(role)
        if o and (o.get("klyv_own") or not untouched(o)):
            continue                          # moved by hand: leave it alone
        pos = {"h": 0, "a": p.arm_pos, "l": p.leg_pos}[role[0]] / 100
        cut = figure.place(body, limbs[role], pos) if want and role in limbs else None
        if cut is None:
            if o:
                bpy.data.objects.remove(o)
            if want:
                missing.append(name.lower())
            continue
        if o is None:
            o = new_plane(ctx, p.source, *cut, True)
            o.name = name
            o["klyv_role"] = role
        else:
            o.matrix_world = disc_matrix(*cut)
        ctx.view_layer.update()
        o["klyv_mat"] = [x for r in o.matrix_world for x in r]
        tip = Vector(body.v[limbs[role]["tip"]])
        o["klyv_tip"], o["klyv_pos"] = tip[:], pos
        o["klyv_body"] = 1 if (cut[0] - tip).dot(cut[1]) > 0 else -1
    return missing


def select_only(ctx, objs):
    for o in ctx.selected_objects:
        o.select_set(False)
    for o in objs:
        o.select_set(True)
    if objs:
        ctx.view_layer.objects.active = objs[0]


def read_cut(o):
    k = o.klyv
    c = dict(name=o.name, kind=k.cut, flip=k.flip, connector="" if k.connector == "SAME" else k.connector)
    m = o.matrix_world
    if k.cut == "PLANE":
        no = m.to_3x3().inverted_safe().transposed() @ Vector((0, 0, 1))
        c.update(co=m.translation.copy(), no=no.normalized(), local=None)
        if k.local:
            flat = m.copy()               # a flat disc: give the depth axis a usable length
            flat.col[2] = (*no.normalized(), 0)
            c["local"] = flat.inverted_safe()
    elif k.cut == "LOOP":
        c.update(verts=np.array([(m @ x.co)[:] for x in o.data.vertices]), n=o["klyv_loop"],
                 tris=np.array([f.vertices[:] for f in o.data.polygons]))
    else:
        v = [m @ x.co for x in o.data.vertices]
        c.update(near=v[0::2], far=v[1::2], mode=k.lasso, depth=k.depth / scale_mm(bpy.context))
    return c


def settings(ctx):
    p, f = ctx.scene.klyv, 1 / scale_mm(ctx)
    s = core.Settings()
    s.kind, s.shape, s.count, s.auto_size, s.mm = p.kind, p.shape, p.count, p.auto_size, f
    for a in ("diameter", "length", "clearance", "magnet_d", "magnet_h"):
        setattr(s, a, getattr(p, a) * f)
    return s


def over_canvas(area, region, ev):
    def hit(r):
        return r.x <= ev.mouse_x < r.x + r.width and r.y <= ev.mouse_y < r.y + r.height
    return hit(region) and not any(hit(r) for r in area.regions
                                   if r.type in {'UI', 'HEADER', 'TOOLS', 'TOOL_HEADER'} and r.width > 1)


class Base:
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, ctx):
        s = ctx.scene.klyv.source
        return s is not None and s.name in ctx.scene.objects and ctx.mode == 'OBJECT'


# ------------------------------------------------------------- making the cuts

class KLYV_OT_use_active(bpy.types.Operator):
    bl_idname = "klyv.use_active"
    bl_label = "Använd markerat objekt"
    bl_description = "Välj det aktiva objektet som modell att klyva"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, ctx):
        o = ctx.active_object
        return o is not None and o.type == 'MESH' and not is_ours(o)

    def execute(self, ctx):
        ctx.scene.klyv.source = ctx.active_object
        ctx.view_layer.update()
        ctx.scene.klyv.report = "\n".join(fix_scale(ctx))
        return {'FINISHED'}


class KLYV_OT_figure(Base, bpy.types.Operator):
    bl_idname = "klyv.figure"
    bl_label = "Hitta huvud, armar och ben"
    bl_description = "Lägg ett snitt på varje kroppsdel. Figuren ska stå upprätt. Snitt du har flyttat själv ligger kvar"

    def execute(self, ctx):
        p = ctx.scene.klyv
        if part_objects(p.source):
            restore(ctx, p.source)
        note = fix_scale(ctx)
        try:
            missing = place_figure(ctx)
        except core.KlyvError as ex:
            self.report({'ERROR'}, str(ex))
            return {'CANCELLED'}
        for o in cut_objects(ctx, p.source):
            if o.get("klyv_auto") and untouched(o):
                bpy.data.objects.remove(o)
        if missing:
            note.append("Hittade inte " + ", ".join(missing) + ". Använd Klicka ut snitt där")
        p.report = "\n".join(note)
        self.report({'WARNING' if missing else 'INFO'}, note[-1] if note else "Snitten är utplacerade")
        return {'FINISHED'}


class KLYV_OT_bust(Base, bpy.types.Operator):
    bl_idname = "klyv.bust"
    bl_label = "Hitta hals och stift"
    bl_description = "För byster: ett snitt vid halsen och ett där stiftet från sockeln möter kroppen. Bysten ska stå upprätt"

    def execute(self, ctx):
        p = ctx.scene.klyv
        if part_objects(p.source):
            restore(ctx, p.source)
        note = fix_scale(ctx)
        ctx.view_layer.update()
        dg = ctx.evaluated_depsgraph_get()
        try:
            body = figure.measure(p.source, dg)
            bm, _notes = core.load(p.source, dg)
        except core.KlyvError as ex:
            self.report({'ERROR'}, str(ex))
            return {'CANCELLED'}
        me = core.bm_to_mesh(bm)
        bm.free()
        found = bust.find(body, core.bvh_of(me))
        bpy.data.meshes.remove(me)
        missing = [name.lower() for k, (name, _part, _way) in BUST.items() if k not in found]
        if missing:
            note.append("Hittade inte " + ", ".join(missing) + ". Använd Klicka ut snitt där")
        p.report = "\n".join(note)
        if found:
            remove_placed(ctx)
        objs = []
        for k, cut in found.items():
            name, part, way = BUST[k]
            o = new_plane(ctx, p.source, *cut, True)
            o.name = name
            o["klyv_auto"], o["klyv_part"], o["klyv_body"] = True, part, -way
            o["klyv_tip"] = Vector(body.v[int((body.v[:, 2] * way).argmax())])[:]
            objs.append(o)
        remember(ctx, objs)
        select_only(ctx, objs[:1])
        self.report({'WARNING' if missing else 'INFO'}, note[-1] if note else "Snitten är utplacerade")
        return {'FINISHED'} if found else {'CANCELLED'}


class KLYV_OT_click(Base, bpy.types.Operator):
    bl_idname = "klyv.click"
    bl_label = "Klicka ut snitt"
    bl_description = "Klicka på modellen, så läggs ett snitt runt den just där"

    def invoke(self, ctx, _event):
        if ctx.area is None or ctx.area.type != 'VIEW_3D':
            return {'CANCELLED'}
        self.area = ctx.area
        self.region = next(r for r in ctx.area.regions if r.type == 'WINDOW')
        ctx.window.cursor_modal_set('CROSSHAIR')
        ctx.area.header_text_set("Klicka på modellen där den ska delas. Esc avbryter")
        ctx.window_manager.modal_handler_add(self)
        return {'RUNNING_MODAL'}

    def modal(self, ctx, ev):
        press = ev.type == 'LEFTMOUSE' and ev.value == 'PRESS'
        if not press and ev.type not in {'ESC', 'RIGHTMOUSE'}:
            return {'PASS_THROUGH'}
        ctx.window.cursor_modal_restore()
        self.area.header_text_set(None)
        if not press:
            return {'CANCELLED'}
        if not over_canvas(self.area, self.region, ev):
            return {'CANCELLED', 'PASS_THROUGH'}
        xy = (ev.mouse_x - self.region.x, ev.mouse_y - self.region.y)
        rv3d = self.area.spaces.active.region_3d
        src = ctx.scene.klyv.source
        inv = src.matrix_world.inverted_safe()
        o = view3d_utils.region_2d_to_origin_3d(self.region, rv3d, xy)
        d = view3d_utils.region_2d_to_vector_3d(self.region, rv3d, xy)
        hit, co, _no, _i = src.ray_cast(inv @ o, (inv.to_3x3() @ d).normalized(),
                                        depsgraph=ctx.evaluated_depsgraph_get())
        if not hit:
            self.report({'WARNING'}, "Klicket träffade inte modellen")
            return {'CANCELLED'}
        try:
            body = figure.measure(src, ctx.evaluated_depsgraph_get())
        except core.KlyvError as ex:
            self.report({'ERROR'}, str(ex))
            return {'CANCELLED'}
        cut = figure.cut_at(body, src.matrix_world @ co, d)
        if cut is None:
            self.report({'WARNING'}, "Hittade inget rent snitt där, klicka en bit bort")
            return {'CANCELLED'}
        select_only(ctx, [new_plane(ctx, src, *cut, True)])
        return {'FINISHED'}


class KLYV_OT_suggest(Base, bpy.types.Operator):
    bl_idname = "klyv.suggest"
    bl_label = "Hitta naturliga skarvar"
    bl_description = "Föreslå snitt där modellen smalnar av. Fungerar för alla sorters modeller. Snitt du har flyttat själv ligger kvar"

    def execute(self, ctx):
        p = ctx.scene.klyv
        if part_objects(p.source):
            restore(ctx, p.source)
        p.report = "\n".join(fix_scale(ctx))
        ctx.view_layer.update()
        ctx.window_manager.progress_begin(0, 1)
        try:
            found = auto.suggest(p.source, ctx.evaluated_depsgraph_get(), p.parts)
        except core.KlyvError as ex:
            self.report({'ERROR'}, str(ex))
            return {'CANCELLED'}
        finally:
            ctx.window_manager.progress_end()
        if not found:
            self.report({'WARNING'}, "Hittade inga tydliga skarvar. Lägg snitten själv eller dela efter skrivarvolymen")
            return {'CANCELLED'}
        remove_placed(ctx)
        objs = [new_plane(ctx, p.source, c["co"], c["no"], c["radius"], True) for c in found]
        for o, c in zip(objs, found):
            o["klyv_auto"], o["klyv_body"] = True, c["body"]
        remember(ctx, objs)
        select_only(ctx, objs[:1])
        self.report({'INFO'}, f"{len(objs)} snitt föreslagna")
        return {'FINISHED'}


class KLYV_OT_grid(Base, bpy.types.Operator):
    bl_idname = "klyv.grid"
    bl_label = "Dela efter skrivarvolym"
    bl_description = "Lägg raka snitt så att varje del ryms i skrivaren"

    def execute(self, ctx):
        p = ctx.scene.klyv
        fix_scale(ctx)
        lo, hi = world_bounds(p.source)
        made = []
        for ax in range(3):
            bed = max(p.bed[ax] - 2 * p.margin, 1) / scale_mm(ctx)
            size = hi[ax] - lo[ax]
            n = math.ceil(size / bed - 1e-6)
            if n > 1 and p.kind in {"PEG", "BALL"}:   # leave room for the pegs that stick out
                reach = (20 if p.auto_size else p.length) / scale_mm(ctx)
                n = math.ceil(size / max(bed - reach, bed * .5))
            if n > 60:
                self.report({'ERROR'}, "Det skulle bli för många snitt. Stämmer enheten?")
                return {'CANCELLED'}
            for i in range(1, n):
                co = (lo + hi) / 2
                co[ax] = lo[ax] + size * i / n
                no = Vector((0, 0, 0))
                no[ax] = 1
                o = new_plane(ctx, p.source, co, no, float(np.delete(hi - lo, ax).max()) * .6, False)
                o["klyv_auto"] = True
                made.append(o)
        remember(ctx, made)
        n_cuts = len(made)
        self.report({'INFO'}, f"{n_cuts} snitt tillagda" if n_cuts else "Modellen ryms redan i skrivaren")
        return {'FINISHED'}


class KLYV_OT_add_plane(Base, bpy.types.Operator):
    bl_idname = "klyv.add_plane"
    bl_label = "Lägg till plan"
    bl_description = "Lägg ett snittplan mitt i modellen, att flytta och vrida som vanligt"
    axis: EnumProperty(name="Riktning", items=[("0", "X", ""), ("1", "Y", ""), ("2", "Z", "")], default="2")

    def execute(self, ctx):
        src = ctx.scene.klyv.source
        lo, hi = world_bounds(src)
        no = Vector((0, 0, 0))
        no[int(self.axis)] = 1
        o = new_plane(ctx, src, (lo + hi) / 2, no,
                      float(np.delete(hi - lo, int(self.axis)).max()) * .6, False)
        select_only(ctx, [o])
        return {'FINISHED'}


class KLYV_OT_from_selection(bpy.types.Operator):
    bl_idname = "klyv.from_selection"
    bl_label = "Snitt från markerad slinga"
    bl_description = "Redigeringsläge: lägg en snittskiva genom de markerade punkterna, till exempel en kantslinga"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, ctx):
        return ctx.mode == 'EDIT_MESH'

    def execute(self, ctx):
        import bmesh
        src = ctx.active_object
        bm = bmesh.from_edit_mesh(src.data)
        p = np.array([(src.matrix_world @ v.co)[:] for v in bm.verts if v.select])
        if len(p) < 3:
            self.report({'ERROR'}, "Markera minst tre punkter")
            return {'CANCELLED'}
        c = p.mean(0)
        _u, sv, vt = np.linalg.svd(p - c, full_matrices=False)
        if sv[1] < sv[0] * 1e-4:
            self.report({'ERROR'}, "Punkterna ligger på en rät linje")
            return {'CANCELLED'}
        bpy.ops.object.mode_set(mode='OBJECT')
        ctx.scene.klyv.source = src
        r = float(np.linalg.norm(p - c, axis=1).max()) * 1.15
        select_only(ctx, [new_plane(ctx, src, c, vt[2], r, True)])
        return {'FINISHED'}


def stroke_points(pts):
    """Even spacing and light smoothing of a hand drawn line, in pixels."""
    p = np.array(pts, float)
    keep = np.concatenate([[True], np.linalg.norm(np.diff(p, axis=0), axis=1) > .5])
    p = p[keep]
    if len(p) < 2:
        return p
    s = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))])
    n = int(min(90, max(3, s[-1] / 7)))
    q = np.stack([np.interp(np.linspace(0, s[-1], n), s, p[:, k]) for k in (0, 1)], 1)
    for _ in range(4):
        q[1:-1] = q[1:-1] * .5 + (q[:-2] + q[2:]) * .25
    return q


def lasso_points(pts):
    """Closed outline in pixels: evenly spaced, smoothed and without crossings."""
    p = np.array(pts, float)
    p = p[np.concatenate([[True], np.linalg.norm(np.diff(p, axis=0), axis=1) > .5])]
    if len(p) < 4:
        return p[:0]
    p = core.simple_loop(p)
    p = np.vstack([p, p[:1]])
    s = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))])
    if s[-1] < 25:
        return p[:0]
    n = int(min(140, max(8, s[-1] / 7)))
    at = np.linspace(0, s[-1], n, endpoint=False)
    q = np.stack([np.interp(at, s, p[:, k]) for k in (0, 1)], 1)
    for _ in range(3):
        q = q * .5 + (np.roll(q, 1, 0) + np.roll(q, -1, 0)) * .25
    return core.simple_loop(q)


def cut_from_stroke(ctx, region, rv3d, pts, mode):
    """Turn a line drawn in the viewport into a cut through the model."""
    src = ctx.scene.klyv.source
    view = (rv3d.view_rotation @ Vector((0, 0, -1))).normalized()
    lo, hi = world_bounds(src)
    mid = Vector((lo + hi) / 2)
    diag = float(np.linalg.norm(hi - lo))

    def ray(p):
        return (view3d_utils.region_2d_to_origin_3d(region, rv3d, p),
                view3d_utils.region_2d_to_vector_3d(region, rv3d, p).normalized())

    def at(p, depth):      # the point under the pixel at a given depth along the view
        o, d = ray(p)
        return o + d * ((depth - o.dot(view)) / d.dot(view))
    zm = mid.dot(view)
    if mode == "LINE":
        a, b = at(pts[0], zm), at(pts[-1], zm)
        if (b - a).length < diag * 1e-4:
            return None
        depth = ray((Vector(pts[0]) + Vector(pts[-1])) / 2)[1]
        no = (b - a).cross(depth).normalized()
        return new_plane(ctx, src, mid - no * (mid - a).dot(no), no, diag * .5, False)
    lasso = mode == "LASSO"
    q = lasso_points(pts) if lasso else stroke_points(pts)
    if len(q) < 3:
        return None
    near = zm - diag * .6
    if rv3d.is_perspective:
        eye = rv3d.view_matrix.inverted().translation.dot(view)
        near = max(near, eye + diag * .01)
    vs = []
    for p in q.tolist():
        vs += [at(p, near), at(p, zm + diag * .6)]
    me = bpy.data.meshes.new("Lasso" if lasso else "Söm")
    n = len(q)
    me.from_pydata([v - mid for v in vs], [],
                   [(2*i, 2*((i+1) % n), 2*((i+1) % n)+1, 2*i+1) for i in range(n if lasso else n - 1)])
    if lasso:
        bpy.data.meshes.remove(core.lasso_solid(vs[0::2], vs[1::2])[0])
        o = new_cut(ctx, src, "LASSO", me, Matrix.Translation(mid), False)
        o.show_wire = False
        return o
    core.ribbon_solid(vs[0::2], vs[1::2], diag)      # raises if the line crosses itself
    return new_cut(ctx, src, "RIBBON", me, Matrix.Translation(mid), False)


class KLYV_OT_draw(Base, bpy.types.Operator):
    bl_idname = "klyv.draw"
    bl_label = "Rita snitt"
    bl_description = "Dra med vänster musknapp tvärs över modellen. Esc avbryter"
    mode: EnumProperty(items=[("LINE", "Rak linje", "Ett rakt snitt längs linjen"),
                              ("FREE", "Fri söm", "Ett böjt snitt längs strecket"),
                              ("LASSO", "Lasso", "Ringa in det som ska bli en egen del")],
                       default="LINE", options={'SKIP_SAVE'})

    @classmethod
    def description(cls, _ctx, p):
        return {"LINE": "Dra en rak linje tvärs över modellen", "FREE": "Rita en böjd söm tvärs över modellen",
                "LASSO": "Ringa in det som ska bli en egen del"}[p.mode] + ". Esc avbryter"

    def invoke(self, ctx, _event):
        if ctx.area is None or ctx.area.type != 'VIEW_3D':
            return {'CANCELLED'}
        self.pts, self.down = [], False
        self.area = ctx.area
        self.region = next(r for r in ctx.area.regions if r.type == 'WINDOW')
        self.rv3d = ctx.area.spaces.active.region_3d
        self.handle = bpy.types.SpaceView3D.draw_handler_add(self.paint, (), 'WINDOW', 'POST_PIXEL')
        ctx.window.cursor_modal_set('CROSSHAIR')
        ctx.area.header_text_set(("Ringa in delen" if self.mode == "LASSO" else "Dra tvärs över modellen")
                                 + ". Esc avbryter")
        ctx.window_manager.modal_handler_add(self)
        return {'RUNNING_MODAL'}

    def paint(self):
        if len(self.pts) < 2:
            return
        p = [self.pts[0], self.pts[-1]] if self.mode == "LINE" else self.pts
        if self.mode == "LASSO":
            p = p + p[:1]
        sh = gpu.shader.from_builtin('POLYLINE_UNIFORM_COLOR')
        sh.bind()
        sh.uniform_float("viewportSize", gpu.state.viewport_get()[2:])
        sh.uniform_float("lineWidth", 3)
        sh.uniform_float("color", (1, .35, .05, 1))
        batch_for_shader(sh, 'LINE_STRIP', {"pos": [(x, y, 0) for x, y in p]}).draw(sh)

    def finish(self, ctx):
        bpy.types.SpaceView3D.draw_handler_remove(self.handle, 'WINDOW')
        ctx.window.cursor_modal_restore()
        self.area.header_text_set(None)
        self.area.tag_redraw()

    def modal(self, ctx, ev):
        self.area.tag_redraw()
        xy = (ev.mouse_x - self.region.x, ev.mouse_y - self.region.y)
        if ev.type in {'ESC', 'RIGHTMOUSE'}:
            self.finish(ctx)
            return {'CANCELLED'}
        if ev.type == 'LEFTMOUSE' and ev.value == 'PRESS' and not over_canvas(self.area, self.region, ev):
            self.finish(ctx)             # clicked a button instead of the model
            return {'CANCELLED', 'PASS_THROUGH'}
        if ev.type == 'LEFTMOUSE' and ev.value == 'PRESS':
            self.down, self.pts = True, [xy]
        elif ev.type in {'MOUSEMOVE', 'INBETWEEN_MOUSEMOVE'} and self.down:
            self.pts.append(xy)
        elif ev.type == 'LEFTMOUSE' and ev.value == 'RELEASE' and self.down:
            self.pts.append(xy)
            self.finish(ctx)
            try:
                o = cut_from_stroke(ctx, self.region, self.rv3d, self.pts, self.mode)
            except core.KlyvError as ex:
                self.report({'ERROR'}, str(ex))
                return {'CANCELLED'}
            if o is None:
                self.report({'WARNING'}, "Strecket var för kort")
                return {'CANCELLED'}
            select_only(ctx, [o])
            return {'FINISHED'}
        elif not self.down:
            return {'PASS_THROUGH'}      # orbit and zoom before drawing
        return {'RUNNING_MODAL'}


def cut_from_loop(ctx, pts):
    """Turn (point, normal) pairs drawn on the surface into a cut all the way around."""
    src = ctx.scene.klyv.source
    lo, hi = world_bounds(src)
    line = loop.trace(loop.surface(src, ctx.evaluated_depsgraph_get()), pts, float(np.linalg.norm(hi - lo)))
    if line is None:
        return None
    v, t = loop.skin(line)
    mid = Vector(line.mean(0))
    me = bpy.data.meshes.new("Linje")
    me.from_pydata((v - np.array(mid)).tolist(), [], t.tolist())
    o = new_cut(ctx, src, "LOOP", me, Matrix.Translation(mid), False)
    o.name = "Linje"
    o.show_wire = False
    o["klyv_loop"] = len(line)
    return o


class KLYV_OT_around(Base, bpy.types.Operator):
    bl_idname = "klyv.around"
    bl_label = "Rita runt"
    bl_description = ("Rita ett snitt på ytan, hela vägen runt. Dra eller klicka, vrid vyn med mittknappen "
                      "och fortsätt. Sluta vid startpunkten eller tryck Enter")
    NAVIGATE = ('MIDDLEMOUSE', 'WHEEL', 'NUMPAD', 'TRACKPAD', 'MOUSEROTATE', 'MOUSESMARTZOOM', 'NDOF', 'TIMER')

    def invoke(self, ctx, _event):
        if ctx.area is None or ctx.area.type != 'VIEW_3D':
            return {'CANCELLED'}
        self.strokes, self.down = [], False
        self.area = ctx.area
        self.region = next(r for r in ctx.area.regions if r.type == 'WINDOW')
        self.rv3d = ctx.area.spaces.active.region_3d
        lo, hi = world_bounds(ctx.scene.klyv.source)
        self.size = float(np.linalg.norm(hi - lo))
        self.handle = bpy.types.SpaceView3D.draw_handler_add(self.paint, (), 'WINDOW', 'POST_VIEW')
        ctx.window.cursor_modal_set('CROSSHAIR')
        ctx.area.header_text_set("Dra eller klicka på ytan. Vrid med mittknappen och fortsätt. "
                                 "Startpunkten eller Enter: klar. Backsteg: ångra. Esc avbryter")
        ctx.window_manager.modal_handler_add(self)
        return {'RUNNING_MODAL'}

    def points(self):
        return [p for s in self.strokes for p in s]

    def paint(self):
        pts = [p + n * self.size * 2e-3 for p, n in self.points()]
        if not pts:
            return
        view = gpu.state.viewport_get()[2:]
        gpu.state.blend_set('ALPHA')
        for test, alpha in (('NONE', .3), ('LESS_EQUAL', 1)):      # faint where the model hides it
            gpu.state.depth_test_set(test)
            if len(pts) > 1:
                sh = gpu.shader.from_builtin('POLYLINE_UNIFORM_COLOR')
                sh.bind()
                sh.uniform_float("viewportSize", view)
                sh.uniform_float("lineWidth", 3)
                sh.uniform_float("color", (1, .35, .05, alpha))
                batch_for_shader(sh, 'LINE_STRIP', {"pos": pts}).draw(sh)
            sh = gpu.shader.from_builtin('UNIFORM_COLOR')
            sh.bind()
            for dots, wide, color in (([s[0][0] + s[0][1] * self.size * 2e-3 for s in self.strokes], 7, (1, .35, .05, alpha)),
                                      (pts[:1], 13, (1, 1, 1, alpha))):
                gpu.state.point_size_set(wide)
                sh.uniform_float("color", color)
                batch_for_shader(sh, 'POINTS', {"pos": dots}).draw(sh)
        gpu.state.depth_test_set('NONE')
        gpu.state.blend_set('NONE')

    def hit(self, ctx, xy):
        """Point and outward normal on the model under the mouse, in world space."""
        src = ctx.scene.klyv.source
        inv = src.matrix_world.inverted_safe()
        o = view3d_utils.region_2d_to_origin_3d(self.region, self.rv3d, xy)
        d = view3d_utils.region_2d_to_vector_3d(self.region, self.rv3d, xy)
        ok, co, no, _i = src.ray_cast(inv @ o, (inv.to_3x3() @ d).normalized(), depsgraph=ctx.evaluated_depsgraph_get())
        if not ok:
            return None
        no = (inv.to_3x3().transposed() @ no).normalized()
        return src.matrix_world @ co, no if no.dot(d) < 0 else -no

    def at_start(self, h, xy):
        """True on the first point, once the line has been somewhere else."""
        pts = self.points()
        if len(pts) < 3 or max((p - pts[0][0]).length for p, _n in pts) < self.size * .02:
            return False
        s = view3d_utils.location_3d_to_region_2d(self.region, self.rv3d, pts[0][0])
        near = 14 * bpy.context.preferences.system.ui_scale
        return s is not None and (s - Vector(xy)).length < near and (h[0] - pts[0][0]).length < self.size * .06

    def finish(self, ctx):
        bpy.types.SpaceView3D.draw_handler_remove(self.handle, 'WINDOW')
        ctx.window.cursor_modal_restore()
        self.area.header_text_set(None)
        self.area.tag_redraw()

    def close(self, ctx):
        self.finish(ctx)
        try:
            o = cut_from_loop(ctx, self.points()) if self.strokes else None
        except core.KlyvError as ex:
            self.report({'ERROR'}, str(ex))
            return {'CANCELLED'}
        if o is None:
            self.report({'WARNING'}, "Rita minst tre punkter runt modellen")
            return {'CANCELLED'}
        select_only(ctx, [o])
        return {'FINISHED'}

    def modal(self, ctx, ev):
        self.area.tag_redraw()
        xy = (ev.mouse_x - self.region.x, ev.mouse_y - self.region.y)
        if ev.type in {'ESC', 'RIGHTMOUSE'}:
            self.finish(ctx)
            return {'CANCELLED'}
        if ev.type in {'RET', 'NUMPAD_ENTER'} and ev.value == 'PRESS':
            return self.close(ctx)
        if ev.value == 'PRESS' and (ev.type == 'BACK_SPACE' or ev.type == 'Z' and (ev.ctrl or ev.oskey)):
            if self.strokes and not self.down:
                self.strokes.pop()
            return {'RUNNING_MODAL'}
        if self.down:
            if ev.type in {'MOUSEMOVE', 'INBETWEEN_MOUSEMOVE'}:
                h, s = self.hit(ctx, xy), self.strokes[-1]
                if h and (h[0] - s[-1][0]).length > self.size * 2e-3:
                    s.append(h)
            elif ev.type == 'LEFTMOUSE' and ev.value == 'RELEASE':
                self.down = False
                h = self.hit(ctx, xy)
                if h and len(self.strokes[-1]) > 1 and self.at_start(h, xy):
                    return self.close(ctx)
            return {'RUNNING_MODAL'}
        if ev.type == 'LEFTMOUSE' and not ev.alt:    # Alt and drag turns the view without a middle button
            if ev.value != 'PRESS' and ev.value != 'DOUBLE_CLICK':
                return {'PASS_THROUGH'}
            h = self.hit(ctx, xy) if over_canvas(self.area, self.region, ev) else None
            if h is None:                         # leave the axis ball in the corner usable
                u = bpy.context.preferences.system.ui_scale
                side = sum(r.width for r in self.area.regions if r.type == 'UI' and r.width > 1)
                corner = self.region.width - side - xy[0] < 130 * u and self.region.height - xy[1] < 330 * u
                return {'PASS_THROUGH'} if corner else {'RUNNING_MODAL'}
            if self.at_start(h, xy):
                return self.close(ctx)
            self.strokes.append([h])
            self.down = True
            return {'RUNNING_MODAL'}
        if ev.type == 'LEFTMOUSE' or ev.type.startswith(self.NAVIGATE) or 'MOUSEMOVE' in ev.type:
            return {'PASS_THROUGH'}
        return {'RUNNING_MODAL'}                  # no other shortcuts while drawing


class KLYV_OT_pick(bpy.types.Operator):
    bl_idname = "klyv.pick"
    bl_label = "Markera"
    bl_description = "Markera objektet i 3D-vyn"
    bl_options = {'REGISTER', 'UNDO'}
    name: StringProperty()

    def execute(self, ctx):
        o = ctx.scene.objects.get(self.name)
        if o and ctx.mode == 'OBJECT':
            select_only(ctx, [o])
        return {'FINISHED'}


class KLYV_OT_slide(Base, bpy.types.Operator):
    bl_idname = "klyv.slide"
    bl_label = "Flytta längs modellen"
    bl_description = "Flytta snittet ett steg längs den del det sitter på. Skivan centreras, vrids och får rätt storlek"
    inward: BoolProperty(options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, ctx):
        o = ctx.active_object
        return super().poll(ctx) and o is not None and o.klyv.cut == "PLANE" and o.klyv.local

    def along_limb(self, ctx, o):
        """Step along a limb that has already been measured from body to tip."""
        p = ctx.scene.klyv
        if "klyv_mat" in o and not untouched(o):
            return False                     # moved freely: follow the surface from there instead
        body, limbs = figure.analyse(p.source, ctx.evaluated_depsgraph_get())
        limb = limbs.get(o["klyv_role"])
        if limb is None:
            return False
        long = limb["tr"][limb["end"]]["lv"] * scale_mm(ctx)
        pos = o["klyv_pos"] + p.step / long * (-1 if self.inward else 1)
        cut = figure.place(body, limb, pos) if 0 <= pos <= .92 else None
        if cut is None:
            return False
        o.matrix_world = disc_matrix(*cut)
        o["klyv_pos"] = pos
        o["klyv_body"] = 1 if (cut[0] - Vector(o["klyv_tip"])).dot(cut[1]) > 0 else -1
        o["klyv_own"] = True                 # the sliders leave it alone from now on
        ctx.view_layer.update()
        o["klyv_mat"] = [x for r in o.matrix_world for x in r]
        return True

    def execute(self, ctx):
        o, p = ctx.active_object, ctx.scene.klyv
        c = read_cut(o)
        body = o.get("klyv_body")
        if body is None:
            lo, hi = world_bounds(p.source)
            body = 1 if (Vector((lo + hi) / 2) - c["co"]).dot(c["no"]) > 0 else -1
        step = p.step / scale_mm(ctx) * body * (1 if self.inward else -1)
        if o.get("klyv_role") and self.along_limb(ctx, o):
            return {'FINISHED'}
        try:
            r = auto.slide(p.source, ctx.evaluated_depsgraph_get(), c["co"], c["no"],
                           max(o.matrix_world.to_scale()[:2]), step)
        except core.KlyvError as ex:
            self.report({'ERROR'}, str(ex))
            return {'CANCELLED'}
        if r is None:
            self.report({'WARNING'}, "Snittet kan inte följa modellen längre åt det hållet. Prova ett mindre steg")
            return {'CANCELLED'}
        o.matrix_world = disc_matrix(*r)
        o["klyv_body"] = body
        if "klyv_auto" in o:
            del o["klyv_auto"]            # a new search must not remove a cut placed by hand
        return {'FINISHED'}


class KLYV_OT_remove_cut(Base, bpy.types.Operator):
    bl_idname = "klyv.remove_cut"
    bl_label = "Ta bort snitt"
    bl_description = "Ta bort snittet, eller alla snitt"
    name: StringProperty()

    def execute(self, ctx):
        for o in cut_objects(ctx, ctx.scene.klyv.source):
            if not self.name or o.name == self.name:
                bpy.data.objects.remove(o)
        return {'FINISHED'}


# --------------------------------------------------------- cutting and restoring

def restore(ctx, src):
    for o in part_objects(src, pins=True):
        me = o.data
        bpy.data.objects.remove(o)
        if me.users == 0:
            bpy.data.meshes.remove(me)
    c = bpy.data.collections.get(f"Klyv {src.name}")
    if c and not c.objects:
        bpy.data.collections.remove(c)
    for o in [src] + cut_objects(ctx, src):
        o.hide_set(False)
        o.hide_viewport = False
    src.hide_render = False


def part_names(meshes, cuts):
    """Name parts after the body part they hold; the rest are numbered."""
    names = {}
    tips = [(o.get("klyv_part") or ROLES[o["klyv_role"]], Vector(o["klyv_tip"]))
            for o in cuts if o.get("klyv_part") or o.get("klyv_role")]
    if tips:
        trees = [core.bvh_of(me) for me in meshes]
        for name, tip in tips:
            i = min(range(len(trees)), key=lambda k: trees[k].find_nearest(tip)[3])
            names.setdefault(i, name.lower())
        rest = [i for i in range(len(meshes)) if i not in names]
        if rest:
            names[rest[0]] = "kropp"        # the biggest of the others
    return [names.get(i, f"del {i + 1:02d}") for i in range(len(meshes))]


class KLYV_OT_cut(Base, bpy.types.Operator):
    bl_idname = "klyv.cut"
    bl_label = "Klyv"
    bl_description = "Klyv modellen vid alla snitt och lägg in kopplingarna. Originalet sparas dolt"

    @classmethod
    def poll(cls, ctx):
        return super().poll(ctx) and bool(cut_objects(ctx, ctx.scene.klyv.source))

    def execute(self, ctx):
        p = ctx.scene.klyv
        src = p.source
        restore(ctx, src)
        ctx.view_layer.update()
        size_note = fix_scale(ctx)
        cuts = [read_cut(o) for o in cut_objects(ctx, src)]
        ctx.window.cursor_set('WAIT') if ctx.window else None
        try:
            r = core.run(src, cuts, settings(ctx), ctx.evaluated_depsgraph_get())
        except core.KlyvError as ex:
            self.report({'ERROR'}, str(ex))
            return {'CANCELLED'}
        finally:
            ctx.window.cursor_set('DEFAULT') if ctx.window else None
        r["notes"] = size_note + r["notes"]
        if len(r["parts"]) < 2:
            for me in r["parts"] + r["pins"]:
                bpy.data.meshes.remove(me)
            p.report = "\n".join(r["notes"])
            self.report({'WARNING'}, "Modellen blev inte delad. " + ". ".join(r["notes"]))
            return {'FINISHED'}
        coll = collection(ctx, f"Klyv {src.name}")
        lo, hi = world_bounds(src)
        mid = (lo + hi) / 2
        objs = []
        names = part_names(r["parts"], cut_objects(ctx, src))
        for i, me in enumerate(r["parts"] + r["pins"]):
            pin = i >= len(r["parts"])
            name = f"{src.name} tapp {i - len(r['parts']) + 1:02d}" if pin else f"{src.name} {names[i]}"
            v = core.mesh_arrays(me)[0]
            home = (v.min(0) + v.max(0)) / 2
            me.transform(Matrix.Translation(-Vector(home)))
            me.name = name
            o = bpy.data.objects.new(name, me)
            coll.objects.link(o)
            o.location = home
            o.klyv.part_of = src
            o["klyv_home"], o["klyv_dir"] = list(map(float, home)), list(map(float, home - mid))
            o["klyv_ok"] = core.is_closed(me)
            if pin:
                o["klyv_pin"] = True
            o.color = (*colorsys.hsv_to_rgb((i * .618) % 1, .55, .9), 1)
            objs.append(o)
        for o in cut_objects(ctx, src):
            o.hide_set(True)
        src.hide_set(True)
        src.hide_render = True
        select_only(ctx, objs[:1])
        p.explode = p.explode
        p.report = "\n".join(r["notes"])
        self.report({'WARNING' if r["notes"] else 'INFO'},
                    f"{len(r['parts'])} delar, {len(r['connectors'])} kopplingar")
        return {'FINISHED'}


class KLYV_OT_restore(Base, bpy.types.Operator):
    bl_idname = "klyv.restore"
    bl_label = "Tillbaka till snitten"
    bl_description = "Ta bort delarna och visa originalet och snitten igen, för att justera och klyva på nytt"

    def execute(self, ctx):
        restore(ctx, ctx.scene.klyv.source)
        ctx.scene.klyv.report = ""
        return {'FINISHED'}


class KLYV_OT_colors(Base, bpy.types.Operator):
    bl_idname = "klyv.colors"
    bl_label = "Färga delarna"
    bl_description = "Växla mellan en färg per del och materialfärger i 3D-vyn"

    def execute(self, ctx):
        if ctx.space_data and ctx.space_data.type == 'VIEW_3D':
            s = ctx.space_data.shading
            s.type = 'SOLID'
            s.color_type = 'MATERIAL' if s.color_type == 'OBJECT' else 'OBJECT'
        return {'FINISHED'}


def write_stl(path, me, scale):
    v, t, _e, _u = core.mesh_arrays(me)
    p = (v[t] * scale).astype('<f4')
    n = np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0])
    n /= np.maximum(np.linalg.norm(n, axis=1), 1e-20)[:, None]
    rec = np.zeros(len(t), dtype=[("n", "<f4", 3), ("v", "<f4", (3, 3)), ("a", "<u2")])
    rec["n"], rec["v"] = n, p
    with open(path, "wb") as f:
        f.write(b"Klyv".ljust(80, b" "))
        f.write(np.uint32(len(t)).tobytes())
        f.write(rec.tobytes())


class KLYV_OT_export(Base, bpy.types.Operator):
    bl_idname = "klyv.export"
    bl_label = "Exportera STL"
    bl_description = "Spara varje del som en egen STL-fil i millimeter. Filer med samma namn skrivs över"
    bl_options = {'REGISTER'}

    @classmethod
    def poll(cls, ctx):
        return super().poll(ctx) and bool(part_objects(ctx.scene.klyv.source))

    def execute(self, ctx):
        p = ctx.scene.klyv
        if p.folder.startswith("//") and not bpy.data.is_saved:
            self.report({'ERROR'}, "Välj en mapp, eller spara Blender-filen först")
            return {'CANCELLED'}
        folder = bpy.path.abspath(p.folder)
        objs = part_objects(p.source, pins=True)
        try:
            os.makedirs(folder, exist_ok=True)
            for o in objs:
                write_stl(os.path.join(folder, bpy.path.clean_name(o.name) + ".stl"), o.data, scale_mm(ctx))
        except OSError as ex:
            self.report({'ERROR'}, f"Kunde inte spara: {ex}")
            return {'CANCELLED'}
        self.report({'INFO'}, f"{len(objs)} STL-filer sparade i {folder}")
        return {'FINISHED'}


# ---------------------------------------------------------------------- panels

class Panel:
    bl_space_type, bl_region_type, bl_category = 'VIEW_3D', 'UI', "Klyv"


class KLYV_PT_model(Panel, bpy.types.Panel):
    bl_label = "1. Modell"

    def draw(self, ctx):
        p, col = ctx.scene.klyv, self.layout.column()
        col.prop(p, "source", text="")
        col.operator("klyv.use_active", icon='EYEDROPPER')
        col.prop(p, "unit", text="")
        if p.unit == "HEIGHT":
            col.prop(p, "height")
        col.prop(p, "preset", text="")
        if p.preset == "CUSTOM":
            col.row(align=True).prop(p, "bed", text="")
        if p.source:
            lo, hi = world_bounds(p.source)
            d = (hi - lo) * scale_mm(ctx)
            fits = all(a <= b + .01 for a, b in zip(d, p.bed))
            col.label(text=" × ".join(f"{x:.0f}" for x in d) + " mm")
            if too_small(ctx):
                col.label(text="För liten. Välj Ange färdig höjd", icon='ERROR')
                return
            col.label(text="Ryms i skrivaren" if fits else "För stor för skrivaren",
                      icon='CHECKMARK' if fits else 'ERROR')


class KLYV_PT_cuts(Panel, bpy.types.Panel):
    bl_label = "2. Snitt"

    def draw(self, ctx):
        p, col = ctx.scene.klyv, self.layout.column()
        if ctx.mode == 'EDIT_MESH':
            col.operator("klyv.from_selection", icon='EDGESEL')
            return
        r = col.row()
        r.scale_y = 1.4
        r.operator("klyv.suggest", icon='VIEWZOOM')
        col.prop(p, "parts")
        col.operator("klyv.grid", icon='MESH_GRID')
        c = col.column(align=True)
        c.operator("klyv.click", icon='RESTRICT_SELECT_OFF')
        c.operator("klyv.draw", text="Lasso", icon='SELECT_SET').mode = "LASSO"
        c.operator("klyv.around", icon='CURVE_NCIRCLE')
        cuts = cut_objects(ctx, p.source) if p.source else []
        if not cuts:
            return
        box = col.box().column(align=True)
        for o in cuts:
            r = box.row(align=True)
            on = o == ctx.active_object and o.select_get()
            r.operator("klyv.pick", text=o.name, depress=on,
                       icon={"PLANE": 'MESH_CIRCLE', "RIBBON": 'IPO_EASE_IN_OUT',
                             "LASSO": 'SELECT_SET', "LOOP": 'CURVE_NCIRCLE'}[o.klyv.cut]).name = o.name
            r.operator("klyv.remove_cut", text="", icon='X').name = o.name
        box.operator("klyv.remove_cut", text="Ta bort alla", icon='TRASH').name = ""
        a = ctx.active_object
        if a in cuts:
            b = col.box().column()
            b.label(text=a.name)
            if a.klyv.cut == "PLANE":
                b.prop(a.klyv, "local")
                if a.klyv.local:
                    b.label(text="Flytta längs modellen:")
                    r = b.row(align=True)
                    r.operator("klyv.slide", text="Utåt", icon='REMOVE').inward = False
                    r.operator("klyv.slide", text="Inåt", icon='ADD').inward = True
                    b.prop(p, "step")
            if a.klyv.cut == "LASSO":
                b.prop(a.klyv, "lasso", text="")
                if a.klyv.lasso == "DEPTH":
                    b.prop(a.klyv, "depth")
            b.prop(a.klyv, "connector", text="")
            b.prop(a.klyv, "flip")


class KLYV_PT_more(Panel, bpy.types.Panel):
    bl_label = "Fler snittverktyg"
    bl_parent_id = "KLYV_PT_cuts"
    bl_options = {'DEFAULT_CLOSED'}

    @classmethod
    def poll(cls, ctx):
        return ctx.mode == 'OBJECT'

    def draw(self, ctx):
        col = self.layout.column()
        r = col.row(align=True)
        r.operator("klyv.draw", text="Rak linje", icon='IPO_LINEAR').mode = "LINE"
        r.operator("klyv.draw", text="Fri söm", icon='GREASEPENCIL').mode = "FREE"
        r = col.row(align=True)
        for i, a in enumerate("XYZ"):
            r.operator("klyv.add_plane", text=f"Plan {a}").axis = str(i)


class KLYV_PT_figure(Panel, bpy.types.Panel):
    bl_label = "Figurer och byster"
    bl_parent_id = "KLYV_PT_cuts"
    bl_options = {'DEFAULT_CLOSED'}

    @classmethod
    def poll(cls, ctx):
        return ctx.mode == 'OBJECT'

    def draw(self, ctx):
        p, col = ctx.scene.klyv, self.layout.column()
        col.operator("klyv.bust", icon='USER')
        col.separator()
        r = col.row(align=True)
        for a in ("use_head", "use_arms", "use_legs"):
            r.prop(p, a, toggle=True)
        col.operator("klyv.figure", icon='ARMATURE_DATA')
        col.label(text="Hur långt ut på kroppsdelen:")
        c = col.column(align=True)
        r = c.row(align=True)
        r.active = p.use_arms
        r.prop(p, "arm_pos", slider=True)
        r = c.row(align=True)
        r.active = p.use_legs
        r.prop(p, "leg_pos", slider=True)


class KLYV_PT_joints(Panel, bpy.types.Panel):
    bl_label = "3. Kopplingar"

    def draw(self, ctx):
        p, col = ctx.scene.klyv, self.layout.column()
        col.prop(p, "kind", text="")
        if p.kind in {"PEG", "DOWEL"}:
            col.row().prop(p, "shape", expand=True)
        if p.kind == "NONE":
            return
        if p.kind == "MAGNET":
            col.prop(p, "magnet_d")
            col.prop(p, "magnet_h")
        else:
            col.prop(p, "auto_size")
            if not p.auto_size:
                col.prop(p, "diameter")
                if p.kind != "BALL":
                    col.prop(p, "length")
        col.prop(p, "clearance")
        col.prop(p, "count")


class KLYV_PT_result(Panel, bpy.types.Panel):
    bl_label = "4. Klyv och exportera"

    def draw(self, ctx):
        p, col = ctx.scene.klyv, self.layout.column()
        parts = part_objects(p.source) if p.source else []
        r = col.row()
        r.scale_y = 1.6
        r.operator("klyv.cut", text="Klyv igen" if parts else "Klyv", icon='MOD_EDGESPLIT')
        for n in filter(None, p.report.split("\n")):
            b = col.box().column(align=True)
            b.scale_y = .8
            line = ""
            for w in n.split() + [None]:
                if w is None or len(line) + len(w) > 26:
                    b.label(text=line, icon='ERROR' if n.startswith(line.strip()) else 'BLANK1')
                    line = ""
                line += (w or "") + " "
        if not parts:
            return
        col.operator("klyv.restore", icon='LOOP_BACK')
        col.prop(p, "explode", slider=True)
        col.operator("klyv.colors", icon='COLOR')
        box, bed = col.box().column(align=True), sorted(p.bed)
        for o in parts:
            d = [x * scale_mm(ctx) for x in o.dimensions]
            fits = all(a <= b + .01 for a, b in zip(sorted(d), bed))
            ok = fits and o.get("klyv_ok")
            r = box.row(align=True)
            r.operator("klyv.pick", text=o.name.replace(p.source.name + " ", ""),
                       icon='CHECKMARK' if ok else 'ERROR').name = o.name
            r.label(text="×".join(f"{x:.0f}" for x in d) if o.get("klyv_ok") else "otät")
        col.prop(p, "folder", text="")
        col.operator("klyv.export", icon='EXPORT')


class KLYV_PT_support(Panel, bpy.types.Panel):
    bl_label = "Stöd Klyv"

    def draw(self, _ctx):
        self.layout.operator("wm.url_open", text="Håll Klyv gratis", icon='FUND').url = DONATE_URL


CLASSES = (KlyvScene, KlyvObject, KLYV_OT_use_active, KLYV_OT_figure, KLYV_OT_bust, KLYV_OT_click, KLYV_OT_suggest, KLYV_OT_grid, KLYV_OT_add_plane,
           KLYV_OT_from_selection, KLYV_OT_draw, KLYV_OT_around, KLYV_OT_pick, KLYV_OT_slide, KLYV_OT_remove_cut, KLYV_OT_cut,
           KLYV_OT_restore, KLYV_OT_colors, KLYV_OT_export,
           KLYV_PT_model, KLYV_PT_cuts, KLYV_PT_more, KLYV_PT_figure, KLYV_PT_joints, KLYV_PT_result,
           KLYV_PT_support)


def register():
    for c in CLASSES:
        bpy.utils.register_class(c)
    bpy.types.Scene.klyv = PointerProperty(type=KlyvScene)
    bpy.types.Object.klyv = PointerProperty(type=KlyvObject)


def unregister():
    del bpy.types.Object.klyv
    del bpy.types.Scene.klyv
    for c in reversed(CLASSES):
        bpy.utils.unregister_class(c)
