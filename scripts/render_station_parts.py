"""Offline build of the orthographic components for TH-EVI Executive.

Run with Python + bpy 5.1.2 from the project root. Blender is not required
by the web server. All components share one camera and a common ground datum.
"""
from math import atan, asin, cos, pi, sin
from pathlib import Path
import sys

import bpy
from mathutils import Vector

ROOT = Path(__file__).resolve().parents[1] / "th_evi" / "static" / "station"
ROOT.mkdir(parents=True, exist_ok=True)
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.render.engine = "CYCLES"
scene.cycles.samples = 12
scene.cycles.use_denoising = True
scene.cycles.max_bounces = 3
scene.render.film_transparent = True
scene.render.image_settings.file_format = "PNG"
scene.render.image_settings.color_mode = "RGBA"
scene.view_settings.view_transform = "AgX"
scene.view_settings.look = "AgX - Medium High Contrast"
scene.world = bpy.data.worlds.new("Studio")
scene.world.color = (.50, .57, .69)
elev = asin(.55)
angle = atan(58 / (420 * sin(elev)))
ppm = 420 / (2.7 * cos(angle))
bpy.ops.object.camera_add(rotation=(pi/2-elev, 0, -angle))
camera = scene.camera = bpy.context.object
camera.data.type = 'ORTHO'
camera.data.clip_end = 200
camera.location = camera.rotation_euler.to_matrix() @ Vector((0, 0, 60))


def light(xyz, watts, diameter, tint):
    bpy.ops.object.light_add(type="AREA", location=xyz)
    obj = bpy.context.object
    obj.rotation_euler = (-Vector(xyz)).to_track_quat('-Z', 'Y').to_euler()
    obj.data.energy = watts
    obj.data.color = tint
    obj.data.shape = 'DISK'
    obj.data.size = diameter


light((-4, -5, 10), 1100, 4.5, (1, .95, .89))
light((4, 4, 7), 950, 5, (.83, .9, 1))
light((6, -5, 3), 300, 4, (.85, .92, 1))


def paint(name, rgb, metal=0, rough=.5, grain=False):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    tree = mat.node_tree
    shader = tree.nodes.get("Principled BSDF")
    color = tuple((v/255)**2.2 for v in bytes.fromhex(rgb)) + (1,)
    shader.inputs["Base Color"].default_value = color
    shader.inputs["Metallic"].default_value = metal
    shader.inputs["Roughness"].default_value = rough
    if grain:
        noise = tree.nodes.new("ShaderNodeTexNoise")
        noise.inputs["Scale"].default_value = 145
        bump = tree.nodes.new("ShaderNodeBump")
        bump.inputs["Strength"].default_value = .36
        bump.inputs["Distance"].default_value = .028
        tree.links.new(noise.outputs["Fac"], bump.inputs["Height"])
        tree.links.new(bump.outputs["Normal"], shader.inputs["Normal"])
    return mat


white = paint("Porcelain", "f6f9fc", .19, .28)
line = paint("Markings", "ffffff")
teal = paint("EV green", "007f72", 0, .74, True)
black = paint("Rubber", "101726")
glass = paint("Display", "102638", .38, .16)
blue = paint("Enamel", "073a59", .3, .3)
silver = paint("Steel", "99a9b3", .68, .27)
gray = paint("Fins", "617583", .45, .36)
concrete = paint("Concrete", "b2babd", 0, .81, True)
basalt = paint("Base", "56616c", .1, .75, True)
orange = paint("Amber", "ff751e", .18, .32)
yellow = paint("Safety", "ffc300", .07, .4)
red = paint("Fire box", "e11225", .2, .32)
deepred = paint("Interior", "7b1216", .12)
cyan = paint("Status", "05f5cd", .05)
brown = paint("Ceramic", "622d1d", .18, .22)


def finish(obj, mat, bevel=0):
    obj.data.materials.append(mat)
    if bevel:
        mod = obj.modifiers.new('Fillets', 'BEVEL')
        mod.width, mod.segments, mod.harden_normals = bevel, 3, True
        obj.modifiers.new("Normals", "WEIGHTED_NORMAL")
    return obj


def block(x,y,z,w,d,h,mat,bevel=0):
    bpy.ops.mesh.primitive_cube_add(size=1,location=(x,y,z))
    obj = bpy.context.object
    for v in obj.data.vertices:
        v.co.x *= w
        v.co.y *= d
        v.co.z *= h
    return finish(obj, mat, bevel)


def cyl(x,y,z,r,h,mat):
    bpy.ops.mesh.primitive_cylinder_add(vertices=32,radius=r,depth=h,location=(x,y,z))
    return finish(bpy.context.object, mat, min(.009, h/5))


def cord(points, thickness, mat=black):
    data = bpy.data.curves.new("Cable", "CURVE")
    data.dimensions = "3D"
    data.bevel_depth = thickness
    data.bevel_resolution = 3
    s = data.splines.new("BEZIER")
    s.bezier_points.add(len(points)-1)
    for b, pos in zip(s.bezier_points, points):
        b.co = pos
        b.handle_left_type = b.handle_right_type = "AUTO"
    obj = bpy.data.objects.new("Cable", data)
    scene.collection.objects.link(obj)
    finish(obj, mat)


def face(coords, mat):
    mesh = bpy.data.meshes.new("Stencil")
    mesh.from_pydata(coords, [], [list(range(len(coords)))])
    obj = bpy.data.objects.new("Stencil", mesh)
    scene.collection.objects.link(obj)
    finish(obj, mat)


def text(body, x, y, z, height, mat, flat=False):
    bpy.ops.object.text_add(location=(x,y,z), rotation=(0 if flat else pi/2, 0, 0))
    data = bpy.context.object.data
    data.body, data.align_x, data.align_y = body, "CENTER", "CENTER"
    data.size = height
    data.offset = .008 * height
    finish(bpy.context.object, mat)


def bay():
    # The deliberate 1 cm overlap hides anti-aliasing seams between modules.
    block(0,-2.36,-.122,2.71,6.32,.24,basalt,.012)
    block(0,-2.90,.001,2.71,5.18,.008,teal)
    for side in (-1,1):
        block(1.315*side,-2.9,.009,.076,5.18,.006,line)
    block(0,-5.44,.011,2.71,.09,.006,line)
    block(0,.18,.08,2.71,1.23,.17,concrete,.015)
    block(0,-.41,.09,2.71,.095,.18,line,.01)
    for j in range(3):
        block((j-1)*.9,-.414,.09,.45,.10,.19,black,.007)
    block(0,-1.07,.085,1.86,.22,.16,black,.055)
    for i in (-1,0,1):
        block(i*.58,-1.07,.093,.32,.23,.16,yellow,.04)
    for x in (-1.19,1.19):
        cyl(x,-.13,.19,.118,.045,black)
        cyl(x,-.13,.53,.057,.69,yellow)
        for z in (.60,.78):
            cyl(x,-.13,z,.059,.073,black)
    # Lightning stencil inside an open white ring.
    for j in range(56):
        a = 2*pi*j/56
        b = 2*pi*(j+1)/56
        face([(r*cos(t), -2.87+1.26*r*sin(t), .012)
              for r,t in [(.74,a),(.74,b),(.665,b),(.665,a)]],line)
    face([(x,-2.87+y,.015) for x,y in [(.22,.71),(-.4,-.1),(-.07,-.1),(-.22,-.71),(.4,.1),(.07,.1)]], line)
    text("EV ONLY",0,-4.67,.012,.51,line,True)


def charger():
    block(0,.18,.225,1.23,.85,.12,gray,.035)
    block(0,.18,.325,1,.74,.14,black,.023)
    block(0,.18,1.35,1.02,.75,1.97,white,.074)
    block(0,.18,2.33,1.04,.77,.09,orange,.038)
    block(0,.18,2.381,1.01,.75,.04,white,.016)
    block(0,-.198,1.76,.87,.055,.98,blue,.027)
    block(0,-.231,1.80,.64,.047,.52,black,.018)
    block(0,-.257,1.8,.566,.01,.443,glass)
    for i in range(5):
        block(-.17+i*.083,-.266,1.76,.055,.012,.15,cyan if i < 4 else gray)
    block(0,-.267,1.963,.45,.012,.016,line)
    block(0,-.235,2.175,.59,.024,.036,cyan,.012)
    block(.24,-.238,1.419,.19,.035,.096,black,.009)
    block(-.286,-.235,1.417,.10,.05,.097,red,.025)
    text("DC",0,-.209,1.08,.21,blue)
    for i in range(7):
        block(0,-.2,.51+i*.046,.66,.02,.019,gray)
    for side in (-1,1):
        x = side*.514
        block(x,.15,1.066,.016,.51,1.15,gray)
        for j in range(17):
            block(x*1.017,.15,.55+j*.064,.019,.50,.036,blue)
        cord([(x,.06,2.04),(.7*side,.04,1.96),(.76*side,-.16,.59),
              (.69*side,-.35,.44),(.54*side,-.4,.55),(.43*side,-.35,1.19)], .033)
        block(.433*side,-.29,1.21,.107,.19,.259,black,.034).rotation_euler.x=-.4
        block(.436*side,-.319,1.299,.107,.14,.101,orange,.024)


def fire():
    block(0,.11,.22,.59,.53,.11,gray,.02)
    block(0,.11,.42,.14,.16,.38,red,.01)
    block(0,.11,1.04,.59,.46,1.10,red,.03)
    block(0,-.125,.985,.485,.02,.80,deepred)
    cyl(0,-.153,.915,.119,.56,red)
    cyl(0,-.153,1.207,.08,.055,red)
    cyl(0,-.153,.948,.12,.178,line)
    cyl(0,-.153,1.26,.03,.095,black)
    block(.057,-.153,1.31,.24,.045,.042,black,.01)
    cord([(0,-.166,1.27),(-.15,-.183,1.19),(-.168,-.19,.81)],.02)
    text("FIRE",0,-.131,1.483,.16,line)
    block(0,.11,1.605,.626,.494,.055,red,.016)

def porcelain(x, y, z):
    cyl(x,y,z+.14,.046,.28,black)
    for h in range(4):
        cyl(x,y,z+.05+h*.054,.089,.035,brown)


def transformer(mode):
    compact = mode == "single"
    ground = mode == "ground"
    xs = [-.83] if compact else [-1.2,1.2]
    height = 5.7 if compact else 6.55
    block(0,-.33,-.05,3.43,3.16,.28,basalt,.04)
    block(0,-.33,.12,3.43,3.16,.12,concrete,.024)
    for x in xs:
        block(x,.59,height/2,.239,.233,height,concrete,.019)
        block(x,.59,.37,.51,.51,.45,concrete,.04)
        for j in range(11):
            block(x,.47,height-.24-j*.33,.048,.006,.045,gray)
        block(x,.59,height-.84,.269,.256,.162,gray)
        block(x,.59,height-.16,.269,.256,.112,gray)
    for h in (height-.89,height-.165):
        block(-.21 if compact else 0,.42,h,2.85,.132,.138,gray,.012)
    z = .35 if ground else 2.35 if compact else 2.55
    tx = .25 if compact else 0
    ty = -.47 if ground else .036
    width = 1.19 if compact else 2.04 if ground else 1.68
    depth = 1.3 if ground else .97
    tank = 1.7 if ground else 1.16 if compact else 1.42
    block(tx,ty,z-.092,width+.61,depth+.38,.184,concrete if ground else gray,.017)
    if not ground:
        for x in xs:
            block(x,.58,z-.144,.31,.32,.34,gray,.012)
            block(x,-.015,z-.162,.16,1.47,.154,gray,.014)
            block(x+.36 if x < 0 else x-.36,-.53,z-.165,.88,.163,.16,gray,.013)
            cord([(x,.53,z-1.13),(x,-.58,z-.173)],.059,gray)
        if compact:
            block(-.17,.43,z-.153,1.46,.16,.16,gray,.012)
            cord([(-.83,.58,z-1.13),(.48,.43,z-.18)],.057,gray)
    block(tx,ty,z+tank/2,width,depth,tank,silver,.05)
    for j in range(15):
        x = tx + (j-7)*width/17
        block(x,ty-depth/2,z+tank/2,.045,.39,tank-.24,gray,.016)
    for i in range(8):
        block(tx-width/2,ty+(i-3.5)*depth/9,z+tank/2,.36,.039,tank-.24,gray,.01)
    top = z+tank
    block(tx,ty,top,width+.28,depth+.23,.106,gray,.02)
    block(tx,ty-depth/2-.202,top-.38,.37,.025,.26,white)
    text("HV",tx,ty-depth/2-.225,top-.38,.143,black)
    for j in (-1,0,1):
        x = j*1.13 - (.21 if compact else 0)
        porcelain(x,.42,height-.1)
        porcelain(x,.42,height-.81)
        b = tx + j*width*.36
        porcelain(b,ty,top+.04)
        cord([(x,.42,height+.16),(x,.04,height), (x,.08,height-.6),
              (b,ty-.26,top+.55),(b,ty,top+.32)],.019)
    # Distribution enclosure and crash guards.
    px, py = (1.36,-1.08) if ground else (.72,-.77)
    w = .48 if ground else .89
    block(px,py,.29,w+.15,.68,.22,basalt,.014)
    block(px,py,1.12,w,.58,1.42,silver,.028)
    block(px,py,1.858,w+.09,.69,.086,gray,.018)
    block(px,py-.299,1.12,w-.065,.037,1.33,white,.014)
    for j in range(5):
        block(px,py-.32,.58+j*.048,w-.15,.024,.018,gray)
    face([(px+x,py-.322,1.28+y) for x,y in [(-.18,-.12),(.18,-.12),(0,.19)]],yellow)
    text("!",px,py-.324,1.274,.174,black)
    if not ground:
        for j in range(3):
            cord([(tx-.1+j*.09,ty,z-.13), (tx-.1+j*.09,ty,1.97),
                  (px-.1+j*.09,py+.36,1.72),(px-.1+j*.09,py+.3,1.4)],.029,black)
    for x in (-1.48,-.53,.53,1.48):
        cyl(x,-1.70,.57,.077,.78,yellow)
        for h in (.55,.78):
            cyl(x,-1.70,h,.079,.096,black)


def render(name, width, height, generate):
    if len(sys.argv)>1 and name not in sys.argv[1:]:
        return
    for obj in list(scene.objects):
        if obj.type not in ("LIGHT","CAMERA"):
            bpy.data.objects.remove(obj,do_unlink=True)
    generate()
    # The centre pixel of every sprite coincides with the projected world origin.
    camera.data.ortho_scale = max(width,height)/ppm
    scene.render.resolution_x = width
    scene.render.resolution_y = height
    scene.render.resolution_percentage = 100
    scene.render.filepath = str(ROOT / (name + ".png"))
    bpy.ops.render.render(write_still=True)


if __name__ == "__main__":
    render("bay", 900, 1140, bay)
    render("charger", 320, 784, charger)
    render("fire", 190, 540, fire)
    for mode in ("single", "pair", "ground"):
        render(mode, 744, 2048, lambda: transformer(mode))
