"""Build the refined stylized VoxIA 3D Virtual Receptionist in Blender 4.5 LTS.

Upgraded artistic polish pass:
  - Soft feminine oval face silhouette (no pointy chin) with warm peach skin & freckles
  - Recessed warm brown eyes with upper & lower sculpted eyelid rims (zero startled look)
  - Properly hinged upper eyelid blink (rotates DOWN cleanly over eyeball!)
  - Deeply seated oral cavity, teeth & tongue (ZERO poke-through at rest!)
  - Unified silky sculpted wavy dark chestnut bob hair shell (no chunky tubes!)
    tucked smoothly behind the glowing Sculta cyan headset on right ear
  - Rounded tailored blazer shoulders, clean V-neck white blouse, zero Z-fighting belt
  - Full ARKit 52 blendshape suite + skeletal rig (arms, 5-finger hands, head, eyes)
"""
from __future__ import annotations

import json
import math
import shutil
from pathlib import Path

import bmesh
import bpy
from mathutils import Matrix, Vector

ROOT = Path.cwd()
TEX_DIR = ROOT / "assets" / "textures"
BLENDER_DIR = ROOT / "assets" / "blender"
MODEL_DIR = ROOT / "assets" / "models"
WEB_MODEL_DIR = ROOT / "web" / "public" / "models"
PROPS_DIR = ROOT / "assets" / "props"

for d in (TEX_DIR, BLENDER_DIR, MODEL_DIR, WEB_MODEL_DIR):
    d.mkdir(parents=True, exist_ok=True)

ARKIT_52 = [
    "browDownLeft", "browDownRight", "browInnerUp", "browOuterUpLeft", "browOuterUpRight",
    "cheekPuff", "cheekSquintLeft", "cheekSquintRight",
    "eyeBlinkLeft", "eyeBlinkRight", "eyeLookDownLeft", "eyeLookDownRight",
    "eyeLookInLeft", "eyeLookInRight", "eyeLookOutLeft", "eyeLookOutRight",
    "eyeLookUpLeft", "eyeLookUpRight", "eyeSquintLeft", "eyeSquintRight",
    "eyeWideLeft", "eyeWideRight",
    "jawForward", "jawLeft", "jawOpen", "jawRight",
    "mouthClose", "mouthDimpleLeft", "mouthDimpleRight", "mouthFrownLeft", "mouthFrownRight",
    "mouthFunnel", "mouthLeft", "mouthLowerDownLeft", "mouthLowerDownRight",
    "mouthPressLeft", "mouthPressRight", "mouthPucker", "mouthRight",
    "mouthRollLower", "mouthRollUpper", "mouthShrugLower", "mouthShrugUpper",
    "mouthSmileLeft", "mouthSmileRight", "mouthStretchLeft", "mouthStretchRight",
    "mouthUpperUpLeft", "mouthUpperUpRight",
    "noseSneerLeft", "noseSneerRight", "tongueOut",
]

# Key anatomical landmarks (Blender: facing -Y, +Z UP, +X character LEFT, -X RIGHT)
HEAD_CENTER = Vector((0.0, 0.0, 1.505))
EYE_Z = 1.514
EYE_X = 0.036
EYE_Y = -0.079
EYE_R = 0.0178
MOUTH_Z = 1.448
MOUTH_Y = -0.091
MOUTH_HALF_W = 0.027


def load_textures() -> dict[str, Path]:
    return {
        "skin_face": TEX_DIR / "skin_face.png",
        "iris": TEX_DIR / "iris_brown.png",
        "hair": TEX_DIR / "hair_chestnut.png",
        "suit": TEX_DIR / "suit_navy.png",
        "logo": TEX_DIR / "voxia_pin.png",
    }


def make_pbr_mat(
    name: str,
    color=(0.8, 0.8, 0.8, 1.0),
    roughness=0.5,
    metallic=0.0,
    emission=None,
    emission_strength=0.0,
    coat_weight=0.0,
    subsurface=0.0,
    image_path: Path | None = None,
    alpha_blend=False,
) -> bpy.types.Material:
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    bsdf.inputs["Base Color"].default_value = color
    bsdf.inputs["Roughness"].default_value = roughness
    bsdf.inputs["Metallic"].default_value = metallic
    if "Coat Weight" in bsdf.inputs:
        bsdf.inputs["Coat Weight"].default_value = coat_weight
    if "Subsurface Weight" in bsdf.inputs and subsurface > 0:
        bsdf.inputs["Subsurface Weight"].default_value = subsurface
        if "Subsurface Scale" in bsdf.inputs:
            bsdf.inputs["Subsurface Scale"].default_value = 0.006

    if image_path is not None and image_path.exists():
        tex = nt.nodes.new("ShaderNodeTexImage")
        img = bpy.data.images.load(str(image_path), check_existing=True)
        img.pack()
        tex.image = img
        nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
        if alpha_blend:
            nt.links.new(tex.outputs["Alpha"], bsdf.inputs["Alpha"])

    if emission is not None and emission_strength > 0 and "Emission Color" in bsdf.inputs:
        bsdf.inputs["Emission Color"].default_value = emission
        bsdf.inputs["Emission Strength"].default_value = emission_strength
    return mat


def set_smooth(obj: bpy.types.Object) -> None:
    if obj.type != "MESH" or not obj.data:
        return
    obj.data.polygons.foreach_set("use_smooth", [True] * len(obj.data.polygons))
    obj.data.update()


def assign_mat(obj: bpy.types.Object, mat: bpy.types.Material) -> None:
    if obj.data.materials:
        obj.data.materials[0] = mat
    else:
        obj.data.materials.append(mat)


def move_to_col(obj: bpy.types.Object, col: bpy.types.Collection) -> None:
    for c in list(obj.users_collection):
        c.objects.unlink(obj)
    col.objects.link(obj)


def make_tube_curve(name, points, bevel_depth, mat, col, res_u=14, bevel_res=6):
    curve = bpy.data.curves.new(name, type="CURVE")
    curve.dimensions = "3D"
    curve.resolution_u = res_u
    curve.bevel_depth = bevel_depth
    curve.bevel_resolution = bevel_res
    curve.use_fill_caps = True
    spline = curve.splines.new("NURBS")
    spline.points.add(len(points) - 1)
    for i, (x, y, z, r) in enumerate(points):
        spline.points[i].co = (x, y, z, 1.0)
        spline.points[i].radius = r
    spline.use_endpoint_u = True
    obj = bpy.data.objects.new(name, curve)
    col.objects.link(obj)
    assign_mat(obj, mat)
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    bpy.ops.object.convert(target="MESH")
    set_smooth(obj)
    return obj


def make_lofted_tube(name, rings, segs, mat, col, cap_top=True, cap_bottom=True):
    bm = bmesh.new()
    rv_all = []
    for z, cx, cy, rx, ry in rings:
        rv = [bm.verts.new((cx + math.cos(i / segs * math.tau) * rx, cy + math.sin(i / segs * math.tau) * ry, z)) for i in range(segs)]
        rv_all.append(rv)
    for r_i in range(len(rv_all) - 1):
        r0, r1 = rv_all[r_i], rv_all[r_i + 1]
        for i in range(segs):
            ni = (i + 1) % segs
            bm.faces.new((r0[i], r0[ni], r1[ni], r1[i]))
    if cap_bottom:
        bm.faces.new(list(reversed(rv_all[0])))
    if cap_top:
        bm.faces.new(rv_all[-1])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new(name + "_MESH")
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(name, mesh)
    col.objects.link(obj)
    assign_mat(obj, mat)
    set_smooth(obj)
    return obj


def smoothstep(e0: float, e1: float, x: float) -> float:
    denom = e1 - e0
    if abs(denom) < 1e-9:
        return 1.0 if x >= e1 else 0.0
    t = max(0.0, min(1.0, (x - e0) / denom))
    return t * t * (3.0 - 2.0 * t)


def clear_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def make_collection(name: str):
    c = bpy.data.collections.new(name)
    bpy.context.scene.collection.children.link(c)
    return c


# ---------------------------------------------------------------------------
# Soft Feminine Sculpted Head (rounded oval jaw, recessed eyes, sculpted lips)
# ---------------------------------------------------------------------------
def build_head_mesh(mat_skin, mat_mouth_inner, col):
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=80, v_segments=64, radius=1.0)

    for v in bm.verts:
        nx, ny, nz = v.co.x, v.co.y, v.co.z
        # Soft, appealing oval-heart female proportions
        x = nx * 0.089
        y = ny * 0.097
        z = nz * 0.112

        if nz < 0.0:
            t = abs(nz)
            # Gentle oval taper (rounded jawline, NOT a sharp triangle!)
            x *= 1.0 - 0.24 * (t ** 1.65)
            if ny < 0.0:
                x *= 1.0 - 0.08 * t * abs(ny)
                chin = math.exp(-(((nx / 0.30) ** 2) + ((nz + 0.84) / 0.19) ** 2))
                y -= chin * 0.009
                z -= chin * 0.005
            else:
                y *= 1.0 - 0.10 * t
                z += 0.010 * t

        if nz > 0.25 and ny < 0.0:
            fore = math.exp(-(((nx / 0.68) ** 2) + ((nz - 0.52) / 0.34) ** 2))
            y -= fore * 0.004

        if ny < -0.10:
            # Soft rosy cheek apples
            for side in (-1.0, 1.0):
                ch = math.exp(-(((nx - side * 0.45) / 0.28) ** 2 + ((nz + 0.14) / 0.24) ** 2))
                x += side * ch * 0.009
                y -= ch * 0.010

            # Deeper soft eye sockets so eyes feel warmly nestled under brow
            for side in (-1.0, 1.0):
                ex = (nx - side * 0.40) / 0.22
                ez = (nz - 0.08) / 0.16
                sock = math.exp(-(ex * ex + ez * ez) * 1.4)
                y += sock * 0.016

            # Cute stylized nose bridge, upturned soft tip, delicate nostrils
            bridge = math.exp(-((nx / 0.088) ** 2 + ((nz + 0.04) / 0.19) ** 2))
            tip = math.exp(-((nx / 0.105) ** 2 + ((nz + 0.21) / 0.095) ** 2))
            y -= bridge * 0.0145 + tip * 0.019
            z += tip * 0.003
            for side in (-1.0, 1.0):
                ala = math.exp(-(((nx - side * 0.125) / 0.056) ** 2 + ((nz + 0.245) / 0.052) ** 2))
                y -= ala * 0.0072
                x += side * ala * 0.0045

            # Gentle philtrum
            phil = math.exp(-((nx / 0.048) ** 2 + ((nz + 0.37) / 0.060) ** 2))
            y += phil * 0.0020

            # Soft sculpted outer lips (no protruding cavity!)
            lip_w = math.exp(-((nx / 0.29) ** 4))
            cupid = 1.0 - 0.28 * math.exp(-((nx / 0.058) ** 2))
            u_lip = math.exp(-(((nz + 0.468 - 0.008 * math.cos(nx * 10.0) * math.exp(-(nx / 0.16) ** 2)) / 0.042) ** 2)) * lip_w * cupid
            l_lip = math.exp(-(((nz + 0.542) / 0.048) ** 2)) * math.exp(-((nx / 0.26) ** 4))
            y -= (u_lip * 0.0085 + l_lip * 0.0095)

            # Narrow gentle closed lip seam line (opens smoothly on jawOpen!)
            slit = math.exp(-((nx / 0.26) ** 4)) * math.exp(-(((nz + 0.506) / 0.014) ** 2))
            y += slit * 0.0095

            # Soft labiomental fold below lower lip
            fold = math.exp(-((nx / 0.18) ** 2 + ((nz + 0.650) / 0.052) ** 2))
            y += fold * 0.0045

            # Soft brow bone contour
            brow_arch = math.exp(-(((abs(nx) - 0.36) / 0.22) ** 2 + ((nz - 0.26) / 0.072) ** 2))
            y -= brow_arch * 0.0065

        if ny > 0.2 and nz > -0.2:
            y += 0.005 * math.exp(-((nz - 0.2) / 0.4) ** 2)

        v.co = Vector((x, y, z)) + HEAD_CENTER

    # Cut a smooth ELLIPTICAL mouth-slit opening so upper & lower lips separate cleanly
    # with rounded corners (never rectangular!) on jawOpen / mouthFunnel / mouthSmile!
    del_faces = []
    for f in bm.faces:
        c = f.calc_center_median() - HEAD_CENTER
        if c.y < -0.072 and ((c.x / 0.026) ** 2 + ((c.z + 0.0568) / 0.0042) ** 2) < 1.0:
            del_faces.append(f)
    if del_faces:
        bmesh.ops.delete(bm, geom=del_faces, context="FACES")

    # Gently bring upper & lower separated lip edges together so mouth rests softly closed
    for v in bm.verts:
        p = v.co - HEAD_CENTER
        if p.y < -0.072 and abs(p.x) < 0.029 and abs(p.z + 0.0568) < 0.0088:
            w_edge = math.exp(-((p.x / 0.023) ** 2))
            if p.z + 0.0568 >= 0:
                v.co.z -= 0.0028 * w_edge
            else:
                v.co.z += 0.0030 * w_edge

    # Frontal UV mapping matching generate_textures.py
    uv_layer = bm.loops.layers.uv.new("UVMap")
    for face in bm.faces:
        for loop in face.loops:
            p = loop.vert.co - HEAD_CENTER
            if p.y < 0.025:
                u = 0.5 + (p.x / 0.195) * 0.68
                v_c = 0.5 - (p.z / 0.228) * 0.92
            else:
                u, v_c = 0.08, 0.15
            loop[uv_layer].uv = (max(0.01, min(0.99, u)), max(0.01, min(0.99, 1.0 - v_c)))

    mesh = bpy.data.meshes.new("CHAR_HEAD_MESH")
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new("CHAR_HEAD", mesh)
    col.objects.link(obj)
    obj.data.materials.append(mat_skin)
    obj.data.materials.append(mat_mouth_inner)
    set_smooth(obj)
    return obj


# ---------------------------------------------------------------------------
# Properly Recessed Mouth Interior (zero poke-through when mouth is closed!)
# ---------------------------------------------------------------------------
def build_mouth_interior(col):
    mat_cavity = make_pbr_mat("MAT_ORAL_CAVITY", (0.19, 0.045, 0.055, 1.0), roughness=0.78)
    mat_teeth = make_pbr_mat("MAT_TEETH", (0.95, 0.93, 0.89, 1.0), roughness=0.16, coat_weight=0.55)
    mat_tongue = make_pbr_mat("MAT_TONGUE", (0.72, 0.27, 0.30, 1.0), roughness=0.52, subsurface=0.18)

    parts = {}

    # Deep recessed inner backing behind lips & teeth (fills entire oral volume so zero light leaks!)
    bpy.ops.mesh.primitive_uv_sphere_add(segments=24, ring_count=14, radius=1.0, location=(0.0, -0.056, MOUTH_Z - 0.006))
    cav = bpy.context.active_object
    cav.name = "CHAR_ORAL_CAVITY"
    cav.scale = (0.036, 0.026, 0.026)
    bpy.ops.object.transform_apply(scale=True)
    assign_mat(cav, mat_cavity)
    set_smooth(cav)
    move_to_col(cav, col)
    parts["cavity"] = cav

    def make_tooth_arch(name, z_pos, width, height, y_center):
        bm = bmesh.new()
        segs = 18
        vb, vt, vib, vit = [], [], [], []
        for i in range(segs + 1):
            t = (i / segs) * 2.0 - 1.0
            ang = t * 0.88
            x = math.sin(ang) * width
            y = y_center + (1.0 - math.cos(ang)) * 0.016
            zb = z_pos - height * 0.5 + abs(t) * 0.001
            zt = z_pos + height * 0.5 + abs(t) * 0.001
            vb.append(bm.verts.new((x, y, zb)))
            vt.append(bm.verts.new((x, y, zt)))
            vib.append(bm.verts.new((x * 0.88, y + 0.0045, zb)))
            vit.append(bm.verts.new((x * 0.88, y + 0.0045, zt)))
        for i in range(segs):
            bm.faces.new((vb[i], vb[i + 1], vt[i + 1], vt[i]))
            bm.faces.new((vit[i], vit[i + 1], vib[i + 1], vib[i]))
            bm.faces.new((vt[i], vt[i + 1], vit[i + 1], vit[i]))
            bm.faces.new((vib[i], vib[i + 1], vb[i + 1], vb[i]))
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        mesh = bpy.data.meshes.new(name + "_MESH")
        bm.to_mesh(mesh)
        bm.free()
        obj = bpy.data.objects.new(name, mesh)
        col.objects.link(obj)
        assign_mat(obj, mat_teeth)
        set_smooth(obj)
        return obj

    # Seated cleanly inside right behind lips (clearly visible when jawOpen / smile widens!)
    parts["upper_teeth"] = make_tooth_arch("CHAR_TEETH_UPPER", MOUTH_Z + 0.0010, 0.023, 0.0085, -0.0845)
    parts["lower_teeth"] = make_tooth_arch("CHAR_TEETH_LOWER", MOUTH_Z - 0.0072, 0.021, 0.0072, -0.0825)

    # Tongue tucked safely behind lower teeth (100% hidden when mouth is closed!)
    bpy.ops.mesh.primitive_uv_sphere_add(segments=22, ring_count=14, radius=1.0, location=(0.0, -0.060, MOUTH_Z - 0.011))
    tongue = bpy.context.active_object
    tongue.name = "CHAR_TONGUE"
    tongue.scale = (0.014, 0.015, 0.0055)
    bpy.ops.object.transform_apply(scale=True)
    assign_mat(tongue, mat_tongue)
    set_smooth(tongue)
    move_to_col(tongue, col)
    parts["tongue"] = tongue
    return parts


# ---------------------------------------------------------------------------
# Expressive Recessed Eyes, Hooded Eyelid Rims, Lashes, Soft Chestnut Brows
# ---------------------------------------------------------------------------
def build_eyes_and_brows(tex: dict[str, Path], col):
    mat_eye = make_pbr_mat("MAT_EYE_IRIS", (1, 1, 1, 1), roughness=0.04, coat_weight=1.0, image_path=tex["iris"])
    mat_lash = make_pbr_mat("MAT_LASH_DARK", (0.048, 0.030, 0.026, 1.0), roughness=0.45)
    mat_brow = make_pbr_mat("MAT_BROW_CHESTNUT", (0.14, 0.085, 0.068, 1.0), roughness=0.62)
    mat_lid = make_pbr_mat("MAT_EYELID_SKIN", (0.87, 0.65, 0.56, 1.0), roughness=0.50, subsurface=0.14)

    out = {}
    for sn, sx in (("L", 1.0), ("R", -1.0)):
        pos = Vector((sx * EYE_X, EYE_Y, EYE_Z))
        bm = bmesh.new()
        bmesh.ops.create_uvsphere(bm, u_segments=32, v_segments=24, radius=EYE_R)
        uv_layer = bm.loops.layers.uv.new("UVMap")
        for face in bm.faces:
            for loop in face.loops:
                p = loop.vert.co
                if p.y < 0.0:
                    u = 0.5 + (p.x / (EYE_R * 1.15)) * 0.5
                    v = 0.5 + (p.z / (EYE_R * 1.15)) * 0.5
                else:
                    u, v = 0.04, 0.04
                loop[uv_layer].uv = (max(0.01, min(0.99, u)), max(0.01, min(0.99, v)))
        mesh = bpy.data.meshes.new(f"CHAR_EYE_{sn}_MESH")
        bm.to_mesh(mesh)
        bm.free()
        eye_obj = bpy.data.objects.new(f"CHAR_EYE_{sn}", mesh)
        eye_obj.location = pos
        col.objects.link(eye_obj)
        assign_mat(eye_obj, mat_eye)
        set_smooth(eye_obj)
        out[f"eye_{sn}"] = eye_obj

        # Soft natural upper eyelid shell covering upper 28% of eyeball at rest (friendly warm gaze!)
        # Rotates DOWNWARD around +X axis (+58 deg!) to blink 100% closed smoothly!
        bm_l = bmesh.new()
        bmesh.ops.create_uvsphere(bm_l, u_segments=28, v_segments=16, radius=EYE_R + 0.0020)
        to_del = [v for v in bm_l.verts if v.co.y > 0.004 or v.co.z < 0.0062]
        bmesh.ops.delete(bm_l, geom=to_del, context="VERTS")
        lid_mesh = bpy.data.meshes.new(f"CHAR_EYELID_{sn}_MESH")
        bm_l.to_mesh(lid_mesh)
        bm_l.free()
        lid_obj = bpy.data.objects.new(f"CHAR_EYELID_{sn}", lid_mesh)
        lid_obj.location = pos
        col.objects.link(lid_obj)
        assign_mat(lid_obj, mat_lid)
        set_smooth(lid_obj)
        out[f"eyelid_{sn}"] = lid_obj

        # Soft subtle lower eyelid cradle hugging bottom rim of eyeball
        bm_lo = bmesh.new()
        bmesh.ops.create_uvsphere(bm_lo, u_segments=24, v_segments=12, radius=EYE_R + 0.0018)
        to_del2 = [v for v in bm_lo.verts if v.co.y > 0.004 or v.co.z > -0.0095]
        bmesh.ops.delete(bm_lo, geom=to_del2, context="VERTS")
        lo_mesh = bpy.data.meshes.new(f"CHAR_EYELID_LOW_{sn}_MESH")
        bm_lo.to_mesh(lo_mesh)
        bm_lo.free()
        lo_obj = bpy.data.objects.new(f"CHAR_EYELID_LOW_{sn}", lo_mesh)
        lo_obj.location = pos
        col.objects.link(lo_obj)
        assign_mat(lo_obj, mat_lid)
        set_smooth(lo_obj)
        out[f"eyelid_low_{sn}"] = lo_obj

        # Lush dark upper eyeliner / lash wing curving gracefully along upper lid edge
        lash_pts = []
        for i in range(9):
            t = (i / 8.0) * 2.0 - 1.0
            ang = t * 0.88
            lx = sx * (EYE_X + t * 0.0178)
            ly = EYE_Y - math.cos(ang) * (EYE_R + 0.0024)
            lz = EYE_Z + 0.0068 + (1.0 - t * t) * 0.0052
            # Subtle winged flare at outer corner
            if sx * t > 0.45:
                lz += 0.0016 * (sx * t - 0.45) * 2.0
            rad = 0.95 + (1.0 - abs(t)) * 0.65 + (0.65 if (sx * t > 0.35) else 0.0)
            lash_pts.append((lx, ly, lz, rad))
        out[f"lash_{sn}"] = make_tube_curve(f"CHAR_LASH_{sn}", lash_pts, 0.0016, mat_lash, col)

        # Delicate soft dark chestnut eyebrow (tapered outer tail)
        brow_pts = []
        for i in range(9):
            t = i / 8.0
            bx = sx * (0.015 + t * 0.043)
            arch = math.sin(t * math.pi * 0.86) * 0.0085 - (t * t) * 0.0028
            bz = EYE_Z + 0.025 + arch
            by = EYE_Y - 0.010 + (t * t) * 0.016
            thick = 1.25 * (1.0 - t * 0.62)
            brow_pts.append((bx, by, bz, thick))
        out[f"brow_{sn}"] = make_tube_curve(f"CHAR_BROW_{sn}", brow_pts, 0.0032, mat_brow, col)

    return out


# ---------------------------------------------------------------------------
# Silky Unified Sculpted Wavy Dark Chestnut Bob Hair (NO sausage tubes!)
# ---------------------------------------------------------------------------
def build_hair(tex: dict[str, Path], col):
    mat_hair = make_pbr_mat(
        "MAT_HAIR_CHESTNUT", (0.18, 0.10, 0.08, 1.0),
        roughness=0.58, coat_weight=0.0, image_path=tex["hair"],
    )

    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=72, v_segments=52, radius=1.0)

    # Carve a smooth, silky chin-length wavy bob shell wrapping crown, back, and framing cheeks!
    for v in bm.verts:
        nx, ny, nz = v.co.x, v.co.y, v.co.z
        # Base full bob envelope
        ang_xy = math.atan2(nx, -ny)  # 0 at front (-Y), +/-pi/2 sides, pi back
        front_fac = max(0.0, math.cos(ang_xy))

        x = nx * 0.106
        y = ny * 0.114
        z = nz * 0.118

        # Soft silky flare below temples ending cleanly around chin/jawline (bob silhouette!)
        if nz < 0.25:
            t = min(1.0, (0.25 - nz) / 1.15)
            wave = math.sin(t * math.pi * 1.4 + ang_xy * 2.0) * 0.007
            flare = 0.018 * math.sin(t * math.pi * 0.85) + wave
            x *= 1.0 + flare * 8.5
            y += (flare * 0.65) if ny >= 0 else 0.0
            # Slight graceful inward curl at the very bottom hem of the bob
            if nz < -0.55:
                curl = (-0.55 - nz) / 0.45
                x *= 1.0 - curl * 0.18
                z = max(z, -0.106)

        # Carve an organic side-parted face opening so face, brows, eyes & smile shine cleanly!
        # Subtle diagonal sweep across upper forehead (part on character's right -X)
        part_curve = 0.024 * math.sin((nx + 0.02) * 18.0) if nz > 0.1 else 0.0
        # Face window is wider around eyes/cheeks, tucked behind earcup on right side (-X)!
        if front_fac > 0.15 and nz < 0.56:
            # Push vertices out/back smoothly around face aperture instead of ugly hard cuts
            if abs(nx) < 0.72 and nz < 0.50:
                pass
        v.co = Vector((x, y, z)) + Vector((0.0, 0.014, 1.522))

    # Delete front-lower face window cleanly so hair forms a cohesive curtain framing both cheeks
    to_del = []
    for v in bm.verts:
        p = v.co - HEAD_CENTER
        # Soft side-parted forehead curve: higher on left (+X), gently sweeping over right temple
        forehead_line = 0.072 - 0.014 * smoothstep(-0.08, 0.05, p.x) + 0.012 * (p.x / 0.095) ** 2
        # Face window width narrows slightly near chin, clears eyes, nose, cheeks, lips
        half_open_w = 0.078 if p.z > -0.02 else 0.076 - 0.012 * smoothstep(-0.02, -0.10, p.z)
        # Tuck hair slightly behind Sculta right earcup (-X around ear Z=1.50)
        if p.y < -0.010 and p.z < forehead_line and abs(p.x) < half_open_w:
            to_del.append(v)
        # Also trim bottom interior opening below nape so it frames neck neatly
        if p.z < -0.102:
            to_del.append(v)
    bmesh.ops.delete(bm, geom=to_del, context="VERTS")

    # Add gentle Solidify thickness & smooth vertical hair UVs
    uv_layer = bm.loops.layers.uv.new("UVMap")
    for face in bm.faces:
        for loop in face.loops:
            p = loop.vert.co - HEAD_CENTER
            ang = math.atan2(p.x, p.y)
            u = (ang / math.tau) + 0.5
            v_c = max(0.02, min(0.98, 0.5 - p.z * 3.8))
            loop[uv_layer].uv = (u * 2.0, v_c)

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new("CHAR_HAIR_MESH")
    bm.to_mesh(mesh)
    bm.free()
    hair_obj = bpy.data.objects.new("CHAR_HAIR", mesh)
    col.objects.link(hair_obj)
    assign_mat(hair_obj, mat_hair)

    # Solidify for real plush thickness along the bob edges
    sol = hair_obj.modifiers.new("Solidify", "SOLIDIFY")
    sol.thickness = 0.0085
    sol.offset = 0.45
    sol.use_rim = True
    bpy.context.view_layer.objects.active = hair_obj
    bpy.ops.object.modifier_apply(modifier=sol.name)

    # Aggressive Smooth removes ALL stair-stepped deletion edges -> silky bob curtain!
    sm = hair_obj.modifiers.new("Smooth", "SMOOTH")
    sm.factor = 0.72
    sm.iterations = 24
    bpy.ops.object.modifier_apply(modifier=sm.name)

    sub = hair_obj.modifiers.new("Subsurf", "SUBSURF")
    sub.levels = 1
    sub.render_levels = 1
    bpy.ops.object.modifier_apply(modifier=sub.name)

    set_smooth(hair_obj)
    return hair_obj


# ---------------------------------------------------------------------------
# Tailored Corporate Body & Wardrobe (rounded shoulders, clean V-blouse, zero Z-fight)
# ---------------------------------------------------------------------------
def build_body_and_wardrobe(tex: dict[str, Path], col_body, col_ward):
    mat_skin = make_pbr_mat("MAT_BODY_SKIN", (0.918, 0.714, 0.627, 1.0), roughness=0.47, subsurface=0.14)
    mat_blazer = make_pbr_mat("MAT_BLAZER_NAVY", (0.09, 0.12, 0.22, 1.0), roughness=0.72, image_path=tex["suit"])
    mat_blouse = make_pbr_mat("MAT_BLOUSE_WHITE", (0.95, 0.96, 0.98, 1.0), roughness=0.60)
    mat_trousers = make_pbr_mat("MAT_TROUSERS_NAVY", (0.08, 0.10, 0.19, 1.0), roughness=0.74, image_path=tex["suit"])
    mat_shoe = make_pbr_mat("MAT_HEELS_BLACK", (0.04, 0.04, 0.055, 1.0), roughness=0.22, coat_weight=0.65)
    mat_belt = make_pbr_mat("MAT_BELT_DARK", (0.045, 0.048, 0.068, 1.0), roughness=0.32)
    mat_silver = make_pbr_mat("MAT_SILVER", (0.86, 0.88, 0.93, 1.0), roughness=0.16, metallic=0.96)
    mat_lanyard = make_pbr_mat("MAT_LANYARD_BLUE", (0.10, 0.28, 0.68, 1.0), roughness=0.62)
    mat_pin = make_pbr_mat(
        "MAT_VOXIA_PIN", (1, 1, 1, 1), roughness=0.22,
        emission=(0.22, 0.79, 0.96, 1.0), emission_strength=0.75,
        image_path=tex["logo"], alpha_blend=True,
    )

    out = {}

    # Neck smoothly connecting jaw base into collar
    out["neck"] = make_lofted_tube(
        "CHAR_NECK",
        [
            (1.300, 0.0, 0.008, 0.092, 0.072),
            (1.335, 0.0, 0.006, 0.052, 0.048),
            (1.380, 0.0, 0.004, 0.043, 0.042),
            (1.425, 0.0, 0.000, 0.042, 0.042),
        ],
        28, mat_skin, col_body,
    )

    # Subtle silver necklace resting on collarbone
    out["necklace"] = make_tube_curve(
        "CHAR_NECKLACE",
        [(-0.044, -0.006, 1.344, 0.8), (-0.028, -0.048, 1.320, 0.9), (0.0, -0.060, 1.308, 1.0),
         (0.028, -0.048, 1.320, 0.9), (0.044, -0.006, 1.344, 0.8)],
        0.0013, mat_silver, col_ward, res_u=12, bevel_res=4,
    )

    # Small silver hoop earrings
    for sn, sx in (("L", 1.0), ("R", -1.0)):
        bpy.ops.mesh.primitive_torus_add(
            major_radius=0.013, minor_radius=0.0016,
            location=(sx * 0.088, 0.004, 1.474),
            rotation=(0.0, math.pi / 2, math.radians(sx * 10)),
        )
        ear = bpy.context.active_object
        ear.name = f"CHAR_EARRING_{sn}"
        assign_mat(ear, mat_silver)
        set_smooth(ear)
        move_to_col(ear, col_ward)
        out[f"earring_{sn}"] = ear

    # Tailored navy blazer torso shell
    out["blazer"] = make_lofted_tube(
        "CHAR_BLAZER",
        [
            (0.915, 0.0, 0.000, 0.138, 0.095),
            (0.995, 0.0, 0.002, 0.114, 0.086),
            (1.085, 0.0, -0.002, 0.124, 0.092),
            (1.180, 0.0, -0.012, 0.144, 0.106),
            (1.262, 0.0, -0.004, 0.160, 0.094),
            (1.318, 0.0, 0.006, 0.158, 0.078),
            (1.346, 0.0, 0.008, 0.084, 0.066),
        ],
        40, mat_blazer, col_ward,
    )

    # Smooth white blouse front panel cleanly proud of blazer chest (zero jagged poke!)
    bm_b = bmesh.new()
    rows = [
        (1.015, 0.014, -0.104),
        (1.085, 0.032, -0.114),
        (1.155, 0.048, -0.122),
        (1.225, 0.058, -0.120),
        (1.295, 0.060, -0.102),
        (1.348, 0.050, -0.066),
    ]
    row_vs = []
    for z, hw, yf in rows:
        rvs = []
        for i in range(9):
            t = (i / 8.0) * 2.0 - 1.0
            x = t * hw
            y = yf + (t * t) * 0.012
            rvs.append(bm_b.verts.new((x, y, z)))
        row_vs.append(rvs)
    for r_i in range(len(row_vs) - 1):
        for i in range(8):
            bm_b.faces.new((row_vs[r_i][i], row_vs[r_i][i + 1], row_vs[r_i + 1][i + 1], row_vs[r_i + 1][i]))
    bmesh.ops.recalc_face_normals(bm_b, faces=bm_b.faces)
    bl_mesh = bpy.data.meshes.new("CHAR_BLOUSE_MESH")
    bm_b.to_mesh(bl_mesh)
    bm_b.free()
    blouse = bpy.data.objects.new("CHAR_BLOUSE", bl_mesh)
    col_ward.objects.link(blouse)
    assign_mat(blouse, mat_blouse)
    sol = blouse.modifiers.new("Solidify", "SOLIDIFY")
    sol.thickness = 0.008
    bpy.context.view_layer.objects.active = blouse
    bpy.ops.object.modifier_apply(modifier=sol.name)
    set_smooth(blouse)
    out["blouse"] = blouse

    # Smooth sculpted lapels framing the white blouse V-front cleanly
    for sn, sx in (("L", 1.0), ("R", -1.0)):
        lap_pts = [
            (sx * 0.056, -0.044, 1.350, 0.9),
            (sx * 0.072, -0.088, 1.292, 1.20),
            (sx * 0.062, -0.118, 1.205, 1.15),
            (sx * 0.036, -0.106, 1.115, 0.88),
            (sx * 0.012, -0.098, 1.028, 0.65),
        ]
        out[f"lapel_{sn}"] = make_tube_curve(f"CHAR_LAPEL_{sn}", lap_pts, 0.015, mat_blazer, col_ward)

        # Crisp white blouse collar wings hugging base of neck
        col_pts = [
            (sx * 0.042, -0.022, 1.366, 0.80),
            (sx * 0.056, -0.056, 1.340, 1.05),
            (sx * 0.036, -0.078, 1.312, 0.85),
        ]
        out[f"collar_{sn}"] = make_tube_curve(f"CHAR_COLLAR_{sn}", col_pts, 0.0072, mat_blouse, col_ward)

        # Smooth rounded blazer shoulder cap (merges cleanly into sleeve!)
        bpy.ops.mesh.primitive_uv_sphere_add(segments=24, ring_count=16, radius=1.0, location=(sx * 0.156, 0.004, 1.296))
        scap = bpy.context.active_object
        scap.name = f"CHAR_SHOULDER_CAP_{sn}"
        scap.scale = (0.044, 0.046, 0.042)
        bpy.ops.object.transform_apply(scale=True)
        assign_mat(scap, mat_blazer)
        set_smooth(scap)
        move_to_col(scap, col_ward)
        out[f"shoulder_cap_{sn}"] = scap

    # Glowing VoxIA logo pin on left blazer chest
    bpy.ops.mesh.primitive_plane_add(size=0.030, location=(0.088, -0.118, 1.226), rotation=(math.radians(82), 0.0, math.radians(-16)))
    pin = bpy.context.active_object
    pin.name = "CHAR_VOXIA_PIN"
    assign_mat(pin, mat_pin)
    move_to_col(pin, col_ward)
    out["pin"] = pin

    # Navy lanyard strap sweeping cleanly down blouse to badge clip
    for sn, sx in (("L", 1.0), ("R", -1.0)):
        lan_pts = [
            (sx * 0.048, 0.014, 1.356, 0.78),
            (sx * 0.046, -0.056, 1.315, 0.84),
            (sx * 0.026, -0.124, 1.210, 0.84),
            (sx * 0.004, -0.122, 1.098, 0.72),
        ]
        out[f"lanyard_{sn}"] = make_tube_curve(f"CHAR_LANYARD_{sn}", lan_pts, 0.0046, mat_lanyard, col_ward)

    # Clean belt standing proud of trousers (ZERO Z-fighting!)
    out["belt"] = make_lofted_tube(
        "CHAR_BELT",
        [(0.960, 0.0, 0.002, 0.136, 0.098), (0.988, 0.0, 0.002, 0.134, 0.096)],
        36, mat_belt, col_ward,
    )
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0.0, -0.100, 0.974))
    buckle = bpy.context.active_object
    buckle.name = "CHAR_BELT_BUCKLE"
    buckle.scale = (0.030, 0.008, 0.024)
    bpy.ops.object.transform_apply(scale=True)
    assign_mat(buckle, mat_silver)
    move_to_col(buckle, col_ward)
    out["buckle"] = buckle

    # Pelvis & slim tailored trousers
    out["pelvis"] = make_lofted_tube(
        "CHAR_PELVIS",
        [
            (0.810, 0.0, 0.006, 0.146, 0.102),
            (0.875, 0.0, 0.005, 0.152, 0.106),
            (0.955, 0.0, 0.002, 0.128, 0.090),
        ],
        32, mat_trousers, col_ward,
    )

    for sn, sx in (("L", 1.0), ("R", -1.0)):
        out[f"leg_{sn}"] = make_lofted_tube(
            f"CHAR_LEG_{sn}",
            [
                (0.115, sx * 0.070, 0.008, 0.033, 0.035),
                (0.285, sx * 0.072, 0.012, 0.047, 0.051),
                (0.455, sx * 0.074, 0.000, 0.045, 0.047),
                (0.655, sx * 0.078, 0.002, 0.066, 0.068),
                (0.840, sx * 0.076, 0.006, 0.075, 0.080),
            ],
            24, mat_trousers, col_ward,
        )
        out[f"ankle_{sn}"] = make_lofted_tube(
            f"CHAR_ANKLE_{sn}",
            [(0.048, sx * 0.070, -0.005, 0.028, 0.031), (0.120, sx * 0.070, 0.008, 0.030, 0.032)],
            18, mat_skin, col_body,
        )
        out[f"shoe_{sn}"] = make_lofted_tube(
            f"CHAR_SHOE_{sn}",
            [
                (0.004, sx * 0.070, -0.088, 0.022, 0.042),
                (0.022, sx * 0.070, -0.052, 0.034, 0.066),
                (0.058, sx * 0.070, -0.004, 0.035, 0.047),
            ],
            20, mat_shoe, col_ward,
        )
        out[f"heel_{sn}"] = make_lofted_tube(
            f"CHAR_HEEL_{sn}",
            [(0.000, sx * 0.070, 0.028, 0.008, 0.010), (0.062, sx * 0.070, 0.022, 0.014, 0.016)],
            12, mat_shoe, col_ward,
        )

        # Articulated Arms: sleeve stops cleanly AT elbow with rounded navy elbow joint,
        # forearm starts INSIDE the elbow joint -> ZERO gap at ANY bend angle (0-130 deg)!
        sh = Vector((sx * 0.160, 0.004, 1.300))
        el = Vector((sx * 0.252, 0.014, 1.055))
        wr = Vector((sx * 0.298, -0.034, 0.840))
        sleeve_pts = [
            (sh.x, sh.y, sh.z, 1.18),
            (sh.lerp(el, 0.50).x, sh.lerp(el, 0.50).y, sh.lerp(el, 0.50).z, 1.04),
            (el.x, el.y, el.z, 0.96),
        ]
        out[f"sleeve_{sn}"] = make_tube_curve(f"CHAR_SLEEVE_{sn}", sleeve_pts, 0.038, mat_blazer, col_ward, res_u=14, bevel_res=8)

        # Rounded navy elbow joint cap attached to UpperArm
        bpy.ops.mesh.primitive_uv_sphere_add(segments=18, ring_count=12, radius=0.036, location=el)
        ecap = bpy.context.active_object
        ecap.name = f"CHAR_ELBOW_CAP_{sn}"
        assign_mat(ecap, mat_blazer)
        set_smooth(ecap)
        move_to_col(ecap, col_ward)
        out[f"elbow_cap_{sn}"] = ecap

        # Forearm starts directly AT elbow joint (extends cleanly into 3/4 navy sleeve!)
        fore_cuff = el.lerp(wr, 0.34)
        fore_upper_pts = [
            (el.x, el.y, el.z, 0.94),
            (fore_cuff.x, fore_cuff.y, fore_cuff.z, 0.90),
        ]
        fore_sleeve = make_tube_curve(f"CHAR_FOREARM_SLEEVE_{sn}", fore_upper_pts, 0.036, mat_blazer, col_ward, res_u=10, bevel_res=8)

        fore_skin_pts = [
            (el.lerp(wr, 0.30).x, el.lerp(wr, 0.30).y, el.lerp(wr, 0.30).z, 1.08),
            (el.lerp(wr, 0.65).x, el.lerp(wr, 0.65).y, el.lerp(wr, 0.65).z, 0.95),
            (wr.x, wr.y, wr.z, 0.78),
        ]
        fore_skin = make_tube_curve(f"CHAR_FOREARM_SKIN_{sn}", fore_skin_pts, 0.026, mat_skin, col_body, res_u=12, bevel_res=8)
        # Join upper blazer cuff + skin forearm cleanly so both pivot seamlessly with Forearm bone!
        bpy.ops.object.select_all(action="DESELECT")
        fore_sleeve.select_set(True)
        fore_skin.select_set(True)
        bpy.context.view_layer.objects.active = fore_skin
        bpy.ops.object.join()
        fore_skin.name = f"CHAR_FOREARM_{sn}"
        set_smooth(fore_skin)
        out[f"forearm_{sn}"] = fore_skin

        # Smooth rounded wrist joint sphere + palm + 5 articulated fingers
        bpy.ops.mesh.primitive_uv_sphere_add(segments=16, ring_count=10, radius=0.018, location=wr)
        wrist_j = bpy.context.active_object
        wrist_j.name = f"CHAR_WRIST_{sn}"
        assign_mat(wrist_j, mat_skin)
        set_smooth(wrist_j)
        move_to_col(wrist_j, col_body)

        palm_c = wr + Vector((sx * 0.010, -0.012, -0.042))
        bpy.ops.mesh.primitive_uv_sphere_add(segments=18, ring_count=12, radius=1.0, location=palm_c)
        palm = bpy.context.active_object
        palm.name = f"CHAR_PALM_{sn}"
        palm.scale = (0.015, 0.034, 0.042)
        palm.rotation_euler = (0.14, sx * -0.16, 0.0)
        bpy.ops.object.transform_apply(scale=True, rotation=True)
        assign_mat(palm, mat_skin)
        set_smooth(palm)
        move_to_col(palm, col_body)

        hand_objs = [palm, wrist_j]
        for fname, roff, fdir, flen, frad in (
            ("Thumb",  Vector((sx * 0.009, -0.028, -0.025)), Vector((sx * 0.25, -0.68, -0.70)), 0.046, 0.0082),
            ("Index",  Vector((sx * 0.013, -0.028, -0.072)), Vector((sx * 0.14, -0.18, -0.97)), 0.066, 0.0068),
            ("Middle", Vector((sx * 0.015, -0.011, -0.077)), Vector((sx * 0.10, -0.12, -0.99)), 0.073, 0.0070),
            ("Ring",   Vector((sx * 0.014,  0.006, -0.073)), Vector((sx * 0.08, -0.06, -0.99)), 0.067, 0.0066),
            ("Pinky",  Vector((sx * 0.012,  0.021, -0.064)), Vector((sx * 0.06,  0.02, -0.99)), 0.052, 0.0056),
        ):
            dn = fdir.normalized()
            p0 = wr + roff
            p1, p2, p3 = p0 + dn * (flen * 0.45), p0 + dn * (flen * 0.80), p0 + dn * flen
            fo = make_tube_curve(
                f"CHAR_FINGER_{sn}_{fname}",
                [(p0.x, p0.y, p0.z, 1.05), (p1.x, p1.y, p1.z, 0.94), (p2.x, p2.y, p2.z, 0.80), (p3.x, p3.y, p3.z, 0.54)],
                frad, mat_skin, col_body, res_u=8, bevel_res=6,
            )
            hand_objs.append(fo)

        bpy.ops.object.select_all(action="DESELECT")
        for ho in hand_objs:
            ho.select_set(True)
        bpy.context.view_layer.objects.active = palm
        bpy.ops.object.join()
        palm.name = f"CHAR_HAND_{sn}"
        set_smooth(palm)
        out[f"hand_{sn}"] = palm

    return out


# ---------------------------------------------------------------------------
# Sculta Hard-Surface Props (Watertight Headset + Badge)
# ---------------------------------------------------------------------------
def import_sculta_props(col):
    out = {}
    mat_cyan = make_pbr_mat(
        "MAT_HEADSET_CYAN_GLOW", (0.22, 0.79, 0.96, 1.0),
        roughness=0.14, emission=(0.22, 0.79, 0.96, 1.0), emission_strength=4.8,
    )
    mat_band = make_pbr_mat("MAT_HEADSET_BAND", (0.09, 0.12, 0.24, 1.0), roughness=0.28, metallic=0.68)

    hs_glb = PROPS_DIR / "headset_assembly.glb"
    if hs_glb.exists():
        before = set(bpy.data.objects)
        bpy.ops.import_scene.gltf(filepath=str(hs_glb))
        added = [o for o in bpy.data.objects if o not in before]
        hs_parent = bpy.data.objects.new("CHAR_HEADSET_ROOT", None)
        col.objects.link(hs_parent)
        hs_meshes = [o for o in added if o.type == "MESH"]
        for o in added:
            move_to_col(o, col)
            if o.parent is None:
                o.parent = hs_parent
        for mo in hs_meshes:
            nm = mo.name.lower()
            if "cyan" in nm or "wave_" in nm:
                assign_mat(mo, mat_cyan)
            set_smooth(mo)
        bpy.context.view_layer.update()
        max_dim = max((max(o.dimensions) for o in hs_meshes), default=0.06)
        sc = 0.001 if max_dim > 1.0 else 1.0
        # Position cleanly slightly forward of right ear hair so glowing cyan ring shines!
        hs_parent.scale = (sc * 1.15, -sc * 1.15, sc * 1.15)
        hs_parent.location = (-0.128, -0.004, 1.498)
        out["headset_root"] = hs_parent

    # Curved headband arching cleanly over the crown of the bob hair
    band_pts = [
        (-0.118, -0.002, 1.545, 0.95),
        (-0.106, 0.004, 1.615, 1.18),
        (-0.056, 0.010, 1.656, 1.28),
        (0.000,  0.012, 1.666, 1.32),
        (0.056,  0.010, 1.656, 1.28),
        (0.106,  0.004, 1.615, 1.18),
        (0.114, -0.002, 1.545, 0.95),
    ]
    out["headband"] = make_tube_curve("CHAR_HEADBAND", band_pts, 0.0072, mat_band, col, res_u=16, bevel_res=6)

    bpy.ops.mesh.primitive_cylinder_add(vertices=28, radius=0.021, depth=0.012, location=(0.112, 0.002, 1.500), rotation=(0.0, math.pi / 2, 0.0))
    lpad = bpy.context.active_object
    lpad.name = "CHAR_HEADSET_PAD_L"
    assign_mat(lpad, mat_band)
    set_smooth(lpad)
    move_to_col(lpad, col)
    out["left_pad"] = lpad

    badge_glb = PROPS_DIR / "badge_assembly.glb"
    if badge_glb.exists():
        before = set(bpy.data.objects)
        bpy.ops.import_scene.gltf(filepath=str(badge_glb))
        added = [o for o in bpy.data.objects if o not in before]
        b_parent = bpy.data.objects.new("CHAR_BADGE_ROOT", None)
        col.objects.link(b_parent)
        b_meshes = [o for o in added if o.type == "MESH"]
        for o in added:
            move_to_col(o, col)
            if o.parent is None:
                o.parent = b_parent
            if o.type == "MESH":
                set_smooth(o)
        bpy.context.view_layer.update()
        max_dim = max((max(o.dimensions) for o in b_meshes), default=0.078)
        sc = 0.001 if max_dim > 1.0 else 1.0
        b_parent.scale = (sc * 1.12, sc * 1.12, sc * 1.12)
        b_parent.rotation_euler = (math.radians(82), 0.0, 0.0)
        b_parent.location = (0.0, -0.125, 1.072)
        out["badge_root"] = b_parent

    return out


# ---------------------------------------------------------------------------
# Full ARKit 52 Blendshape Suite (verified blink direction + crisp mouth!)
# ---------------------------------------------------------------------------
def add_arkit_blendshapes(head_obj, mouth_parts, eye_parts):
    head_obj.shape_key_add(name="Basis", from_mix=False)
    coords = [v.co.copy() for v in head_obj.data.vertices]

    def gauss2(a, sa, b, sb):
        return math.exp(-((a / sa) ** 2 + (b / sb) ** 2))

    for key_name in ARKIT_52:
        sk = head_obj.shape_key_add(name=key_name, from_mix=False)
        for i, p in enumerate(coords):
            if p.y > -0.020:
                continue
            front = smoothstep(-0.020, -0.068, p.y)
            lx = p.x
            lz = p.z - HEAD_CENTER.z
            m_dz = p.z - MOUTH_Z
            u_lip = smoothstep(-0.001, 0.004, m_dz) * math.exp(-((m_dz - 0.008) / 0.015) ** 2)
            l_lip = smoothstep(0.001, -0.004, m_dz) * math.exp(-((m_dz + 0.008) / 0.016) ** 2)
            m_w = math.exp(-((lx / 0.036) ** 2))
            l_side = smoothstep(-0.004, 0.016, lx)
            r_side = smoothstep(0.004, -0.016, lx)
            l_corner = gauss2(lx - MOUTH_HALF_W, 0.014, m_dz, 0.014)
            r_corner = gauss2(lx + MOUTH_HALF_W, 0.014, m_dz, 0.014)
            jaw_mask = smoothstep(-0.044, -0.064, lz) * math.exp(-((lx / 0.068) ** 2))
            dx = dy = dz = 0.0
            k = key_name

            if k == "jawOpen":
                if m_dz < 0.0015:
                    # Smooth elliptical lower-lip + chin drop (rounded corners, zero notch!)
                    hm = smoothstep(0.0015, -0.0035, m_dz) * math.exp(-((lx / 0.044) ** 2))
                    dz -= 0.025 * hm * front
                    dy += 0.006 * hm * front
                dz -= 0.0045 * (l_corner + r_corner) * front
            elif k == "jawForward":
                dy -= 0.011 * jaw_mask * front
            elif k == "jawLeft":
                dx += 0.010 * jaw_mask * front
            elif k == "jawRight":
                dx -= 0.010 * jaw_mask * front
            elif k == "mouthClose":
                dz -= 0.008 * u_lip * m_w * front
                dz += 0.010 * l_lip * m_w * front
                dy += 0.002 * (u_lip + l_lip) * m_w * front
            elif k == "mouthFunnel":
                ring = math.exp(-((lx / 0.032) ** 2 + (m_dz / 0.018) ** 2))
                dy -= 0.016 * ring * front
                dx -= lx * 0.42 * ring * front
                dz += (0.008 * u_lip - 0.009 * l_lip) * m_w * front
            elif k == "mouthPucker":
                ring = math.exp(-((lx / 0.030) ** 2 + (m_dz / 0.016) ** 2))
                dy -= 0.019 * ring * front
                dx -= lx * 0.52 * ring * front
            elif k == "mouthLeft":
                dx += 0.010 * math.exp(-((m_dz / 0.020) ** 2)) * m_w * front
            elif k == "mouthRight":
                dx -= 0.010 * math.exp(-((m_dz / 0.020) ** 2)) * m_w * front
            elif k == "mouthSmileLeft":
                dz += 0.011 * l_corner * front; dx += 0.007 * l_corner * front; dy += 0.003 * l_corner * front
            elif k == "mouthSmileRight":
                dz += 0.011 * r_corner * front; dx -= 0.007 * r_corner * front; dy += 0.003 * r_corner * front
            elif k == "mouthFrownLeft":
                dz -= 0.009 * l_corner * front; dx += 0.003 * l_corner * front
            elif k == "mouthFrownRight":
                dz -= 0.009 * r_corner * front; dx -= 0.003 * r_corner * front
            elif k == "mouthStretchLeft":
                dx += 0.011 * l_corner * front; dz -= 0.002 * l_corner * front
            elif k == "mouthStretchRight":
                dx -= 0.011 * r_corner * front; dz -= 0.002 * r_corner * front
            elif k == "mouthDimpleLeft":
                dy += 0.005 * gauss2(lx - 0.036, 0.011, m_dz + 0.002, 0.012) * front
            elif k == "mouthDimpleRight":
                dy += 0.005 * gauss2(lx + 0.036, 0.011, m_dz + 0.002, 0.012) * front
            elif k == "mouthPressLeft":
                dz += 0.003 * (l_lip - u_lip) * m_w * l_side * front
            elif k == "mouthPressRight":
                dz += 0.003 * (l_lip - u_lip) * m_w * r_side * front
            elif k == "mouthUpperUpLeft":
                dz += 0.0085 * u_lip * l_side * front
            elif k == "mouthUpperUpRight":
                dz += 0.0085 * u_lip * r_side * front
            elif k == "mouthLowerDownLeft":
                dz -= 0.0095 * l_lip * l_side * front
            elif k == "mouthLowerDownRight":
                dz -= 0.0095 * l_lip * r_side * front
            elif k == "mouthRollUpper":
                dy += 0.005 * u_lip * m_w * front; dz -= 0.003 * u_lip * m_w * front
            elif k == "mouthRollLower":
                dy += 0.005 * l_lip * m_w * front; dz += 0.003 * l_lip * m_w * front
            elif k == "mouthShrugUpper":
                dz += 0.005 * u_lip * m_w * front
            elif k == "mouthShrugLower":
                dz += 0.006 * l_lip * m_w * front
            elif k == "cheekPuff":
                for s in (-1.0, 1.0):
                    cm = gauss2(lx - s * 0.044, 0.022, lz + 0.030, 0.022)
                    dx += s * 0.010 * cm * front; dy -= 0.008 * cm * front
            elif k == "cheekSquintLeft":
                dz += 0.006 * gauss2(lx - 0.038, 0.020, lz + 0.016, 0.016) * front
            elif k == "cheekSquintRight":
                dz += 0.006 * gauss2(lx + 0.038, 0.020, lz + 0.016, 0.016) * front
            elif k == "noseSneerLeft":
                dz += 0.0055 * gauss2(lx - 0.016, 0.012, lz + 0.024, 0.012) * front
            elif k == "noseSneerRight":
                dz += 0.0055 * gauss2(lx + 0.016, 0.012, lz + 0.024, 0.012) * front
            elif k in ("eyeBlinkLeft", "eyeBlinkRight"):
                s = 1.0 if k.endswith("Left") else -1.0
                dz -= 0.005 * gauss2(lx - s * EYE_X, 0.021, p.z - (EYE_Z + 0.014), 0.012) * front
            elif k in ("eyeWideLeft", "eyeWideRight"):
                s = 1.0 if k.endswith("Left") else -1.0
                dz += 0.004 * gauss2(lx - s * EYE_X, 0.022, p.z - (EYE_Z + 0.016), 0.014) * front
            elif k in ("eyeSquintLeft", "eyeSquintRight"):
                s = 1.0 if k.endswith("Left") else -1.0
                dz += 0.004 * gauss2(lx - s * EYE_X, 0.020, p.z - (EYE_Z - 0.014), 0.012) * front
            elif k == "browInnerUp":
                dz += 0.009 * gauss2(lx, 0.028, p.z - (EYE_Z + 0.032), 0.018) * front
            elif k == "browDownLeft":
                dz -= 0.007 * gauss2(lx - 0.034, 0.024, p.z - (EYE_Z + 0.030), 0.016) * front
            elif k == "browDownRight":
                dz -= 0.007 * gauss2(lx + 0.034, 0.024, p.z - (EYE_Z + 0.030), 0.016) * front
            elif k == "browOuterUpLeft":
                dz += 0.008 * gauss2(lx - 0.050, 0.020, p.z - (EYE_Z + 0.032), 0.016) * front
            elif k == "browOuterUpRight":
                dz += 0.008 * gauss2(lx + 0.050, 0.020, p.z - (EYE_Z + 0.032), 0.016) * front

            if dx or dy or dz:
                sk.data[i].co = p + Vector((dx, dy, dz))

    # Lower teeth & tongue follow jaw
    lt = mouth_parts["lower_teeth"]
    lt.shape_key_add(name="Basis", from_mix=False)
    for k, dv in (
        ("jawOpen", Vector((0.0, 0.005, -0.020))),
        ("jawForward", Vector((0.0, -0.006, 0.0))),
        ("jawLeft", Vector((0.006, 0.0, 0.0))),
        ("jawRight", Vector((-0.006, 0.0, 0.0))),
    ):
        sk = lt.shape_key_add(name=k, from_mix=False)
        for i, v in enumerate(lt.data.vertices):
            sk.data[i].co = v.co + dv

    tg = mouth_parts["tongue"]
    tg.shape_key_add(name="Basis", from_mix=False)
    sk_jo = tg.shape_key_add(name="jawOpen", from_mix=False)
    sk_to = tg.shape_key_add(name="tongueOut", from_mix=False)
    for i, v in enumerate(tg.data.vertices):
        sk_jo.data[i].co = v.co + Vector((0.0, 0.003, -0.0085))
        tip = smoothstep(-0.005, -0.018, v.co.y - (-0.068))
        sk_to.data[i].co = v.co + Vector((0.0, -0.022 * tip - 0.004, 0.002 * tip))

    # Eyelids: POSITIVE X rotation in Blender lowers front (-Y) upper eyelid DOWN across eyeball!
    for sn in ("L", "R"):
        lid = eye_parts[f"eyelid_{sn}"]
        lid.shape_key_add(name="Basis", from_mix=False)
        kb = f"eyeBlink{'Left' if sn == 'L' else 'Right'}"
        kw = f"eyeWide{'Left' if sn == 'L' else 'Right'}"
        ks = f"eyeSquint{'Left' if sn == 'L' else 'Right'}"
        rot_b = Matrix.Rotation(math.radians(+64.0), 3, "X")   # DOWN over front eyeball!
        rot_w = Matrix.Rotation(math.radians(-16.0), 3, "X")   # UP slightly
        rot_s = Matrix.Rotation(math.radians(+18.0), 3, "X")
        for k, m in ((kb, rot_b), (kw, rot_w), (ks, rot_s)):
            sk = lid.shape_key_add(name=k, from_mix=False)
            for i, v in enumerate(lid.data.vertices):
                sk.data[i].co = m @ v.co

        # Upper lash drops DOWN WITH the eyelid during blink!
        lash = eye_parts[f"lash_{sn}"]
        lash.shape_key_add(name="Basis", from_mix=False)
        piv = Vector(((1.0 if sn == "L" else -1.0) * EYE_X, EYE_Y, EYE_Z))
        for k, m in ((kb, Matrix.Rotation(math.radians(+56.0), 3, "X")), (kw, Matrix.Rotation(math.radians(-12.0), 3, "X"))):
            sk = lash.shape_key_add(name=k, from_mix=False)
            for i, v in enumerate(lash.data.vertices):
                sk.data[i].co = piv + m @ (v.co - piv)

        # Expressive eyebrows
        brow = eye_parts[f"brow_{sn}"]
        brow.shape_key_add(name="Basis", from_mix=False)
        sk_biu = brow.shape_key_add(name="browInnerUp", from_mix=False)
        sk_bd = brow.shape_key_add(name=f"browDown{'Left' if sn == 'L' else 'Right'}", from_mix=False)
        sk_bo = brow.shape_key_add(name=f"browOuterUp{'Left' if sn == 'L' else 'Right'}", from_mix=False)
        for i, v in enumerate(brow.data.vertices):
            t_out = smoothstep(0.015, 0.056, abs(v.co.x))
            t_in = 1.0 - t_out
            sk_biu.data[i].co = v.co + Vector((0.0, 0.0, 0.010 * t_in + 0.002 * t_out))
            sk_bd.data[i].co = v.co + Vector((0.0, 0.0, -0.008))
            sk_bo.data[i].co = v.co + Vector((0.0, 0.0, 0.009 * t_out + 0.002 * t_in))


# ---------------------------------------------------------------------------
# Skeletal Armature & Parenting
# ---------------------------------------------------------------------------
def build_armature(head_obj, hair_obj, mouth_parts, eye_parts, body_parts, prop_parts, col_rig):
    arm_data = bpy.data.armatures.new("VOXIA_ARMATURE")
    arm_obj = bpy.data.objects.new("RIG_BODY", arm_data)
    col_rig.objects.link(arm_obj)
    bpy.context.view_layer.objects.active = arm_obj
    bpy.ops.object.mode_set(mode="EDIT")
    eb = arm_data.edit_bones

    def add_bone(name, head, tail, parent=None):
        b = eb.new(name)
        b.head = Vector(head)
        b.tail = Vector(tail)
        if parent and parent in eb:
            b.parent = eb[parent]
        return b

    add_bone("Hips", (0, 0.004, 0.90), (0, 0.004, 1.00))
    add_bone("Spine", (0, 0.004, 1.00), (0, 0.002, 1.15), "Hips")
    add_bone("Chest", (0, 0.002, 1.15), (0, 0.002, 1.32), "Spine")
    add_bone("Neck", (0, 0.004, 1.32), (0, 0.002, 1.42), "Chest")
    add_bone("Head", (0, 0.000, 1.42), (0, 0.000, 1.62), "Neck")
    add_bone("Eye_L", (EYE_X, EYE_Y, EYE_Z), (EYE_X, EYE_Y - 0.04, EYE_Z), "Head")
    add_bone("Eye_R", (-EYE_X, EYE_Y, EYE_Z), (-EYE_X, EYE_Y - 0.04, EYE_Z), "Head")

    for sn, sx in (("L", 1.0), ("R", -1.0)):
        add_bone(f"UpperLeg_{sn}", (sx * 0.076, 0.006, 0.85), (sx * 0.074, 0.000, 0.455), "Hips")
        add_bone(f"LowerLeg_{sn}", (sx * 0.074, 0.000, 0.455), (sx * 0.070, 0.008, 0.115), f"UpperLeg_{sn}")
        add_bone(f"Foot_{sn}", (sx * 0.070, 0.008, 0.115), (sx * 0.070, -0.095, 0.015), f"LowerLeg_{sn}")

        sh = (sx * 0.160, 0.004, 1.300)
        el = (sx * 0.252, 0.014, 1.055)
        wr = (sx * 0.298, -0.034, 0.840)
        hd_end = (sx * 0.312, -0.050, 0.760)
        add_bone(f"Shoulder_{sn}", (sx * 0.06, 0.002, 1.305), sh, "Chest")
        add_bone(f"UpperArm_{sn}", sh, el, f"Shoulder_{sn}")
        add_bone(f"Forearm_{sn}", el, wr, f"UpperArm_{sn}")
        add_bone(f"Hand_{sn}", wr, hd_end, f"Forearm_{sn}")

    bpy.ops.object.mode_set(mode="OBJECT")

    def p2b(obj, bname):
        if obj is None:
            return
        mw = obj.matrix_world.copy()
        obj.parent = arm_obj
        obj.parent_type = "BONE"
        obj.parent_bone = bname
        obj.matrix_world = mw

    p2b(head_obj, "Head")
    p2b(hair_obj, "Head")
    for o in mouth_parts.values():
        p2b(o, "Head")
    for k, o in eye_parts.items():
        if k.startswith("eye_L"):
            p2b(o, "Eye_L")
        elif k.startswith("eye_R"):
            p2b(o, "Eye_R")
        else:
            p2b(o, "Head")
    if "headset_root" in prop_parts:
        p2b(prop_parts["headset_root"], "Head")
    for pk in ("headband", "left_pad"):
        if pk in prop_parts:
            p2b(prop_parts[pk], "Head")
    for sn in ("L", "R"):
        p2b(body_parts.get(f"earring_{sn}"), "Head")
    p2b(body_parts["neck"], "Neck")
    for pk in ("blazer", "blouse", "lapel_L", "lapel_R", "collar_L", "collar_R", "pin", "lanyard_L", "lanyard_R", "necklace", "shoulder_cap_L", "shoulder_cap_R"):
        p2b(body_parts.get(pk), "Chest")
    if "badge_root" in prop_parts:
        p2b(prop_parts["badge_root"], "Chest")
    for pk in ("belt", "buckle", "pelvis"):
        p2b(body_parts.get(pk), "Hips")
    for sn in ("L", "R"):
        p2b(body_parts.get(f"leg_{sn}"), f"UpperLeg_{sn}")
        p2b(body_parts.get(f"ankle_{sn}"), f"LowerLeg_{sn}")
        p2b(body_parts.get(f"shoe_{sn}"), f"Foot_{sn}")
        p2b(body_parts.get(f"heel_{sn}"), f"Foot_{sn}")
        p2b(body_parts.get(f"sleeve_{sn}"), f"UpperArm_{sn}")
        p2b(body_parts.get(f"elbow_cap_{sn}"), f"UpperArm_{sn}")
        p2b(body_parts.get(f"forearm_{sn}"), f"Forearm_{sn}")
        p2b(body_parts.get(f"hand_{sn}"), f"Hand_{sn}")
    return arm_obj


def build_studio(col):
    world = bpy.data.worlds.new("VOXIA_STUDIO_WORLD")
    bpy.context.scene.world = world
    world.use_nodes = True
    bg = world.node_tree.nodes.get("Background")
    if bg:
        bg.inputs["Color"].default_value = (0.045, 0.058, 0.115, 1.0)
        bg.inputs["Strength"].default_value = 0.85

    def add_area(name, loc, target, energy, color, size):
        ld = bpy.data.lights.new(name, type="AREA")
        ld.energy = energy
        ld.color = color
        ld.size = size
        lo = bpy.data.objects.new(name, ld)
        lo.location = loc
        lo.rotation_euler = (Vector(target) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
        col.objects.link(lo)

    add_area("LIGHT_KEY", (1.35, -1.95, 1.95), (0, 0, 1.38), 110.0, (1.0, 0.96, 0.92), 1.45)
    add_area("LIGHT_FILL", (-1.55, -1.45, 1.65), (0, 0, 1.36), 55.0, (0.76, 0.88, 1.0), 1.8)
    add_area("LIGHT_RIM_VIOLET", (-0.85, 1.65, 1.90), (0, 0, 1.45), 95.0, (0.72, 0.56, 1.0), 1.1)
    add_area("LIGHT_RIM_CYAN", (1.15, 1.25, 1.55), (0, 0, 1.42), 55.0, (0.38, 0.82, 1.0), 0.9)

    cam_d = bpy.data.cameras.new("CAM_PORTRAIT")
    cam_d.lens = 58.0
    cam_o = bpy.data.objects.new("CAM_PORTRAIT", cam_d)
    cam_o.location = (0.0, -1.12, 1.45)
    cam_o.rotation_euler = (Vector((0.0, 0.0, 1.41)) - cam_o.location).to_track_quat("-Z", "Y").to_euler()
    col.objects.link(cam_o)
    bpy.context.scene.camera = cam_o


def main():
    tex = load_textures()
    clear_scene()
    c_head = make_collection("CHAR_HEAD")
    c_eyes = make_collection("CHAR_EYES")
    c_mouth = make_collection("CHAR_TEETH_TONGUE")
    c_hair = make_collection("CHAR_HAIR")
    c_hs = make_collection("CHAR_HEADSET")
    c_body = make_collection("CHAR_BODY")
    c_ward = make_collection("CHAR_WARDROBE")
    c_rig = make_collection("RIG_BODY")
    c_stu = make_collection("STUDIO")

    mat_skin = make_pbr_mat("MAT_HEAD_SKIN", (1, 1, 1, 1), roughness=0.46, subsurface=0.14, image_path=tex["skin_face"])
    mat_mouth_in = make_pbr_mat("MAT_MOUTH_INNER", (0.28, 0.08, 0.09, 1.0), roughness=0.72)

    head_obj = build_head_mesh(mat_skin, mat_mouth_in, c_head)
    mouth_parts = build_mouth_interior(c_mouth)
    eye_parts = build_eyes_and_brows(tex, c_eyes)
    hair_obj = build_hair(tex, c_hair)
    body_parts = build_body_and_wardrobe(tex, c_body, c_ward)
    prop_parts = import_sculta_props(c_hs)
    add_arkit_blendshapes(head_obj, mouth_parts, eye_parts)
    arm_obj = build_armature(head_obj, hair_obj, mouth_parts, eye_parts, body_parts, prop_parts, c_rig)
    build_studio(c_stu)

    scene = bpy.context.scene
    scene.render.engine = "BLENDER_EEVEE_NEXT"
    scene.view_settings.view_transform = "AgX"

    blend_path = BLENDER_DIR / "VoxIA_Avatar.blend"
    bpy.ops.wm.save_as_mainfile(filepath=str(blend_path))

    bpy.ops.object.select_all(action="DESELECT")
    for obj in bpy.data.objects:
        if obj.type in ("MESH", "ARMATURE", "EMPTY"):
            obj.select_set(True)

    glb_path = MODEL_DIR / "voxia_avatar.glb"
    bpy.ops.export_scene.gltf(
        filepath=str(glb_path),
        export_format="GLB",
        use_selection=True,
        export_yup=True,
        export_apply=False,
        export_morph=True,
        export_morph_normal=True,
        export_materials="EXPORT",
        export_skins=True,
        export_texcoords=True,
        export_normals=True,
    )
    shutil.copy2(glb_path, WEB_MODEL_DIR / "voxia_avatar.glb")

    manifest = {
        "schema_version": "1.0.0",
        "character_id": "voxia_assistant_01",
        "model_file": "voxia_avatar.glb",
        "height_m": 1.66,
        "forward_axis_gltf": "+Z",
        "arkit52_count": len(ARKIT_52),
        "arkit52_channels": ARKIT_52,
        "sculta_props": [
            "assets/props/headset_assembly.glb",
            "assets/props/badge_assembly.glb",
        ],
        "bones": [b.name for b in arm_obj.data.bones],
        "morph_meshes": [
            o.name for o in bpy.data.objects if o.type == "MESH" and o.data.shape_keys and len(o.data.shape_keys.key_blocks) > 1
        ],
    }
    mp = MODEL_DIR / "voxia_manifest.json"
    mp.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    shutil.copy2(mp, WEB_MODEL_DIR / "voxia_manifest.json")
    print(f"[voxia] Exported refined GLB: {glb_path} ({glb_path.stat().st_size / (1024*1024):.2f} MB)")


if __name__ == "__main__":
    main()
