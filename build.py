"""Build dist/klyv.zip. Stops if a text lacks a translation in klyv/lang.py."""
import ast, os, re, sys, zipfile
os.chdir(os.path.dirname(os.path.abspath(__file__)))
CODE = ('__init__', 'core', 'auto', 'figure', 'bust', 'loop', 'ridge', 'lang')
SAME = re.compile(r'Klyv( cuts)?|[A-Z_]+|[a-z]+(_[a-z]+)+|\.0f|Diameter \(mm\)|Arm \d|Lasso|Magnet|[XYZ]|//|\W*|3D View.*|Mesh|Jonas|Bambu.*|Prusa.*|Ender.*')     # alike in every language

lang = ast.parse(open('klyv/lang.py', encoding='utf-8').read())
SV = next(ast.literal_eval(n.value) for n in lang.body if isinstance(n, ast.Assign) and n.targets[0].id == 'SV')
shown, every = set(), set()
def texts(node):
    return [n.value for n in ast.walk(node) if isinstance(n, ast.Constant) and isinstance(n.value, str)]
for f in CODE:
    tree = ast.parse(open(f'klyv/{f}.py', encoding='utf-8').read())
    if f == 'lang':
        continue
    every.update(texts(tree))
    for n in ast.walk(tree):
        if isinstance(n, ast.Assign) and getattr(n.targets[0], 'id', '') in {'bl_label', 'bl_description', 'CROSSED'}:
            shown.update(texts(n.value))
        if isinstance(n, ast.Call):
            who = getattr(n.func, 'id', getattr(n.func, 'attr', ''))
            if who in {'tr', 'header_text_set'}:
                shown.update(texts(n.args[0]))
            if who.endswith('Property') or who in {'label', 'operator', 'prop'}:
                shown.update(x for k in n.keywords if k.arg in {'name', 'description', 'text'} for x in texts(k.value) if k.arg != 'text' or isinstance(k.value, (ast.Constant, ast.IfExp)))
        if isinstance(n, ast.Tuple) and len(n.elts) == 3 and all(isinstance(e, ast.Constant) and isinstance(e.value, str) for e in n.elts):
            shown.update(e.value for e in n.elts[1:])
missing = sorted(x for x in shown if x not in SV and not SAME.fullmatch(x))
if missing:
    sys.exit('\n  '.join(['Not translated:', *missing]))
unused = [k for k in SV if k not in every]
if unused:
    print('Translations no longer used:', unused)
for en, sv in SV.items():
    if re.findall(r'\{.*?\}', en) != re.findall(r'\{.*?\}', sv):
        sys.exit(f'Different {{}} in: {en}')
os.makedirs('dist', exist_ok=True)
with zipfile.ZipFile('dist/klyv.zip', 'w', zipfile.ZIP_DEFLATED) as z:
    for f in ('blender_manifest.toml', *(c + '.py' for c in CODE)):
        z.write(f'klyv/{f}', f)
    z.write('LICENSE', 'LICENSE')
print('Built dist/klyv.zip')
