from __future__ import annotations
from pathlib import Path

def _safe(s):
    return ''.join(c if c.isalnum() or c=='_' else '_' for c in str(s))

def _cube(name, x, y, z, sx, sy, sz, kind, label=""):
    # Warehouse X/Y ground plane + Z height -> OpenUSD Y-up (X,Z,Y).
    x, y, z, sx, sy, sz = x, z, y, sx, sz, sy
    return f'''    def Cube "{_safe(name)}" {{\n        double size = 1\n        double3 xformOp:scale = ({sx}, {sy}, {sz})\n        double3 xformOp:translate = ({x}, {y}, {z})\n        uniform token[] xformOpOrder = ["xformOp:translate", "xformOp:scale"]\n        custom string wh:kind = "{kind}"\n        custom string wh:label = "{label}"\n    }}\n'''

def export_usda(layout, output_path, warehouse="PA2"):
    p=Path(output_path); p.parent.mkdir(parents=True,exist_ok=True)
    lines=['#usda 1.0','(','    defaultPrim = "Warehouse"','    metersPerUnit = 0.3048','    upAxis = "Y"',')','',f'def Xform "Warehouse" {{',f'    custom string wh:id = "{warehouse}"',f'    custom string wh:fidelity = "{layout.get("fidelity","UNKNOWN")}"']
    b=layout.get('bounds') or {'min_x':0,'max_x':920,'min_y':0,'max_y':690}
    cx=(b['min_x']+b['max_x'])/2; cy=(b['min_y']+b['max_y'])/2
    lines.append(_cube('Floor',cx,cy,-0.5,b['max_x']-b['min_x'],b['max_y']-b['min_y'],1,'floor','PA2 Floor').rstrip())
    for z in layout.get('zones',[]):
        x=(z['min_x']+z['max_x'])/2;y=(z['min_y']+z['max_y'])/2
        lines.append(_cube('Zone_'+z['zone'],x,y,0.1,z['max_x']-z['min_x'],z['max_y']-z['min_y'],0.2,'zone',z['zone']).rstrip())
    for r in layout.get('rack_blocks',[]):
        dx=abs(r['x2']-r['x1']);dy=abs(r['y2']-r['y1']);
        x=(r['x1']+r['x2'])/2 + (-4 if r.get('side')=='L' else 4); y=(r['y1']+r['y2'])/2
        sx=max(3,dx+3); sy=max(3,dy if dy else 6)
        if r.get('orientation')=='vertical': sx=3; sy=max(6,dy)
        lines.append(_cube(r['id'],x,y,5,sx,sy,10,'rack',f"{r.get('zone','')}/{r.get('aisle','')}").rstrip())
    for s in layout.get('service_areas',[]):
        lines.append(_cube(s['node_id'],s['x'],s['y'],0.5,s.get('width',40),s.get('height',30),1,s.get('kind','service'),s.get('name','')).rstrip())
    lines.append('    def Scope "Actors" {}')
    lines.append('    def Scope "Routes" {}')
    lines.append('}')
    p.write_text('\n'.join(lines)+'\n',encoding='utf-8')
    return p
