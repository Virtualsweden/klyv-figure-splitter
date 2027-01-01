"""One package, the language of Blender. Needs the whole program: blender -b -P tests/t_lang.py"""
import os, sys; HERE = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [os.environ.get('KLYV_SRC', os.path.dirname(HERE)), HERE]
import bpy, klyv, busts; from klyv.lang import SV
T = bpy.app.translations; bad = 0
def check(what, ok, *info):
    global bad; bad += not ok; print('##', 'OK ' if ok else 'FEL', what, *info)
def run(l):
    o, _ = busts.make(busts.plain); set_lang(l); C = bpy.context; bpy.ops.klyv.use_active(); bpy.ops.klyv.bust(); c = [x.name for x in klyv.cut_objects(C, o)]
    bpy.ops.klyv.cut(); return c + [x.name for x in klyv.part_objects(o)]
def set_lang(l):
    v = bpy.context.preferences.view; v.language = l; v.use_translate_interface = v.use_translate_tooltips = True
klyv.register()
for l, names in (('sv_SE', ['Hals', 'Stift', 'plain huvud', 'plain kropp', 'plain sockel']), ('en_US', ['Neck', 'Pin', 'plain base', 'plain body', 'plain head']), ('de_DE', ['Neck', 'Pin', 'plain base', 'plain body', 'plain head'])):
    got = run(l); check(l, got == names, got)
    R = [('Operator' if '_OT_' in c.__name__ else '*', c.bl_label) for c in klyv.CLASSES if hasattr(c, 'bl_label')]
    P = [(p.translation_context, x) for c in (klyv.KlyvScene, klyv.KlyvObject) for p in c.bl_rna.properties if p.identifier in c.__annotations__
         for x in [p.name] + ([i.name for i in p.enum_items] if p.type == 'ENUM' else []) if x]
    D = [('*', p.description) for c in (klyv.KlyvScene, klyv.KlyvObject) for p in c.bl_rna.properties if p.description in SV] + [('*', c.bl_description) for c in klyv.CLASSES if getattr(c, 'bl_description', '')]
    B = [('Operator', x) for x in ('Suggest cuts', 'Click', 'Around', 'Remove all', 'Outward', 'Inward', 'Straight line', 'Free seam', 'Help keep Klyv free')]
    for ctx, x in R + P + D + B:
        want = SV.get(x, x) if l == 'sv_SE' else x; g = (T.pgettext_tip if (ctx, x) in D else T.pgettext_iface)(x, ctx)
        if l != 'de_DE' and g != want: check(f'{l} {ctx}', False, repr(x), '->', repr(g), 'not', repr(want))
set_lang('sv_SE'); bpy.context.preferences.view.use_translate_interface = False; check('translation off', klyv.lang.t('Neck') == 'Neck')
klyv.unregister(); klyv.register(); print('fel', bad); sys.stdout.flush(); os._exit(bool(bad))
