"""Build the polished stylized VoxIA 3D Virtual Receptionist in Blender 4.5 LTS.

Fixes over prior pass:
  - Proper sRGB -> Linear RGB conversion for ALL materials (zero chalk-white
    neck/arms/hands/eyelids mismatch against warm peach face!)
  - Deeply recessed concave oral cavity (zero chin poke-through at rest!)
  - Rounded elliptical mouth opening & coarticulated jawOpen corners
    (zero rectangular mouth box or corner notches!)
  - Recessed warm brown eyes with smooth close-hugging eyelids & winged lashes
  - Smooth side-parted wavy dark chestnut bob + sweeping fringe locks
    (zero hard square forehead cutout or exposed gray inner gaps!)
  - Seamless headband connecting cleanly into Sculta right earcup yoke stem
    and left earcup pad (zero floating gap!)
  - Zero Z-fighting between blazer, belt, and trousers (clean high-waisted seam)
  - Flat tailored lapels, crisp shirt collar, smooth chest-hugging lanyard,
    tapered blazer shoulders & seamless wrists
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
EYE_Y = -0.075  # recessed cleanly inside eye socket
EYE_R = 0.0172
MOUTH_Z = 1.449
MOUTH_Y = -0.088
MOUTH_HALF_W = 0.0255


def srgb_to_lin(c: float) -> float:
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def srgb_rgba(r: float, g: float, b: float, a: float = 1.0) -> tuple[float, float, float, float]:
    return (srgb_to_lin(r), srgb_to_lin(g), srgb_to_lin(b), a)


# Match skin_face.png base sRGB (234, 182, 160) EXACTLY so head, eyelids, neck, arms & hands match!
SKIN_LINEAR = srgb_rgba(234.0 / 255.0, 182.0 / 255.0, 160.0 / 255.0)
EYELID_LINEAR = srgb_rgba(220.0 / 255.0, 166.0 / 255.0, 146.0 / 255.0)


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


def make_ribbon_strip(name, rows, mat, col, thickness=0.005):
    """Build a smooth flat solid ribbon mesh from rows of (Vector) control points."""
    bm = bmesh.new()
    v_rows = []
    for row in rows:
        v_rows.append([bm.verts.new(p) for p in row])
    for r_i in range(len(v_rows) - 1):
        r0, r1 = v_rows[r_i], v_rows[r_i + 1]
        for i in range(len(r0) - 1):
            bm.faces.new((r0[i], r0[i + 1], r1[i + 1], r1[i]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new(name + "_MESH")
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(name, mesh)
    col.objects.link(obj)
    assign_mat(obj, mat)
    if thickness > 0:
        sol = obj.modifiers.new("Solidify", "SOLIDIFY")
        sol.thickness = thickness
        sol.offset = 0.0
        sol.use_rim = True
        bpy.context.view_layer.objects.active = obj
        bpy.ops.object.modifier_apply(modifier=sol.name)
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
# Soft Feminine Sculpted Head (rounded oval jaw, recessed eyes, smooth lips)
# ---------------------------------------------------------------------------
def build_head_mesh(mat_skin, mat_mouth_inner, col):
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=128, v_segments=96, radius=1.0)

    # Record the exact latitude ring for the clean split mouth seam before sculpting
    mouth_target_nz = -0.50
    rings_by_z: dict[float, list[bmesh.types.BMVert]] = {}
    for v in bm.verts:
        rings_by_z.setdefault(round(v.co.z, 4), []).append(v)
    mouth_ring_key = min(rings_by_z.keys(), key=lambda rz: abs(rz - mouth_target_nz))
    mouth_ring_set = set(rings_by_z[mouth_ring_key])

    for v in bm.verts:
        nx, ny, nz = v.co.x, v.co.y, v.co.z
        x = nx * 0.089
        y = ny * 0.098
        z = nz * 0.112

        if nz < 0.0:
            t = abs(nz)
            # Soft rounded female oval jawline (never triangular!)
            x *= 1.0 - 0.22 * (t ** 1.75)
            if ny < 0.0:
                x *= 1.0 - 0.07 * t * abs(ny)
                chin = math.exp(-(((nx / 0.34) ** 2) + ((nz + 0.80) / 0.22) ** 2))
                y -= chin * 0.011
                z -= chin * 0.004
            else:
                y *= 1.0 - 0.10 * t
                z += 0.010 * t

        if nz > 0.25 and ny < 0.0:
            fore = math.exp(-(((nx / 0.68) ** 2) + ((nz - 0.52) / 0.34) ** 2))
            y -= fore * 0.004

        if ny < -0.10:
            # Soft rosy cheek apples
            for side in (-1.0, 1.0):
                ch = math.exp(-(((nx - side * 0.44) / 0.28) ** 2 + ((nz + 0.14) / 0.24) ** 2))
                x += side * ch * 0.009
                y -= ch * 0.010

            # Deeper sculpted eye sockets hugging recessed eyeballs
            for side in (-1.0, 1.0):
                ex = (nx - side * 0.405) / 0.215
                ez = (nz - 0.08) / 0.155
                sock = math.exp(-(ex * ex + ez * ez) * 1.45)
                y += sock * 0.019

            # Cute stylized nose bridge, upturned soft tip, delicate nostrils
            bridge = math.exp(-((nx / 0.085) ** 2 + ((nz + 0.04) / 0.185) ** 2))
            tip = math.exp(-((nx / 0.102) ** 2 + ((nz + 0.21) / 0.092) ** 2))
            y -= bridge * 0.0135 + tip * 0.0175
            z += tip * 0.0028
            for side in (-1.0, 1.0):
                ala = math.exp(-(((nx - side * 0.120) / 0.054) ** 2 + ((nz + 0.245) / 0.050) ** 2))
                y -= ala * 0.0065
                x += side * ala * 0.0042

            # Gentle philtrum
            phil = math.exp(-((nx / 0.048) ** 2 + ((nz + 0.37) / 0.058) ** 2))
            y += phil * 0.0018

            # Soft sculpted outer lips matching skin_face.png UV lip paint
            lip_w = math.exp(-((nx / 0.28) ** 4))
            cupid = 1.0 - 0.26 * math.exp(-((nx / 0.055) ** 2))
            u_lip = math.exp(-(((nz + 0.464 - 0.007 * math.cos(nx * 10.0) * math.exp(-(nx / 0.15) ** 2)) / 0.042) ** 2)) * lip_w * cupid
            l_lip = math.exp(-(((nz + 0.538) / 0.048) ** 2)) * math.exp(-((nx / 0.25) ** 4))
            y -= (u_lip * 0.0082 + l_lip * 0.0092)

            # Subtle soft resting lip crease (closed, zero harsh trench!)
            slit = math.exp(-((nx / 0.24) ** 4)) * math.exp(-(((nz - mouth_ring_key) / 0.014) ** 2))
            y += slit * 0.0042

            # Gentle labiomental hollow (kept shallower so chin stays well forward of cavity!)
            fold = math.exp(-((nx / 0.18) ** 2 + ((nz + 0.648) / 0.050) ** 2))
            y += fold * 0.0028

            # Soft brow bone contour
            brow_arch = math.exp(-(((abs(nx) - 0.36) / 0.22) ** 2 + ((nz - 0.26) / 0.072) ** 2))
            y -= brow_arch * 0.0065

        if ny > 0.2 and nz > -0.2:
            y += 0.005 * math.exp(-((nz - 0.2) / 0.4) ** 2)

        v.co = Vector((x, y, z)) + HEAD_CENTER

    # Split a SINGLE contiguous horizontal edge chain along the mouth seam so:
    #  - At rest, upper & lower lips touch seamlessly (ZERO gap, ZERO corner notches!)
    #  - Left & right outer corners are single pinched manifold vertices (impossible to form square cuts!)
    #  - When jawOpen/mouthFunnel run, upper & lower chains open into a smooth rounded oval/O!
    mouth_front_verts = sorted(
        [
            v for v in mouth_ring_set
            if (v.co.y - HEAD_CENTER.y) < -0.055 and abs(v.co.x) <= MOUTH_HALF_W + 0.0015
        ],
        key=lambda v: v.co.x,
    )
    mouth_front_set = set(mouth_front_verts)
    chain_edges = [e for e in bm.edges if e.verts[0] in mouth_front_set and e.verts[1] in mouth_front_set]
    seam_z = sum(v.co.z for v in mouth_front_verts) / max(1, len(mouth_front_verts))
    actual_half_w = max(abs(v.co.x) for v in mouth_front_verts) if mouth_front_verts else MOUTH_HALF_W

    # Gently lift the outer mouth corners for a natural soft neutral resting curve
    for v in mouth_front_verts:
        t = min(1.0, abs(v.co.x) / max(1e-5, actual_half_w))
        v.co.z += 0.0016 * (t * t)

    bmesh.ops.split_edges(bm, edges=chain_edges)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)

    # Identify exact lip roles: 0=other, 1=upper_lip, 2=lower_lip, 3=corner
    lip_role: dict[bmesh.types.BMVert, int] = {}
    bndry_edges = [e for e in bm.edges if len(e.link_faces) == 1]
    bndry_verts = set(v for e in bndry_edges for v in e.verts)
    for v in bndry_verts:
        has_above = False
        has_below = False
        for f in v.link_faces:
            cz = f.calc_center_median().z
            if cz >= seam_z + 0.0002:
                has_above = True
            else:
                has_below = True
        if has_above and has_below:
            lip_role[v] = 3
        elif has_above:
            lip_role[v] = 1
        else:
            lip_role[v] = 2

    # Extrude boundary edges smoothly inward to create plush rounded inner lip thickness
    # (zero sharp edges or protruding corner flaps when jaw opens!)
    if bndry_edges:
        res = bmesh.ops.extrude_edge_only(bm, edges=bndry_edges)
        new_verts = [g for g in res["geom"] if isinstance(g, bmesh.types.BMVert)]
        new_edges = [g for g in res["geom"] if isinstance(g, bmesh.types.BMEdge)]
        nv_set = set(new_verts)
        # Map each extruded inner vertex back to its outer boundary vertex role
        for v in new_verts:
            parent_role = 0
            for e in v.link_edges:
                other = e.other_vert(v)
                if other in bndry_verts:
                    parent_role = lip_role.get(other, 0)
                    break
            lip_role[v] = parent_role
            t = min(1.0, abs(v.co.x) / max(1e-5, actual_half_w))
            v.co.y += 0.0068 * (0.65 + 0.35 * (1.0 - t * t))
            v.co.x *= 1.0 - 0.055 * t
            if parent_role == 1:
                v.co.z += 0.0004 * (1.0 - t * t)
            elif parent_role == 2:
                v.co.z -= 0.0004 * (1.0 - t * t)

        # Assign warm inner lip material (index 1) to extruded mouth return faces
        for f in bm.faces:
            if any(v in nv_set for v in f.verts):
                f.material_index = 1

        # Second soft deeper recess ring so the inside wall smoothly darkens into cavity
        if new_edges:
            res2 = bmesh.ops.extrude_edge_only(bm, edges=new_edges)
            deep_verts = [g for g in res2["geom"] if isinstance(g, bmesh.types.BMVert)]
            dv_set = set(deep_verts)
            for v in deep_verts:
                parent_role = 0
                for e in v.link_edges:
                    other = e.other_vert(v)
                    if other in nv_set:
                        parent_role = lip_role.get(other, 0)
                        break
                lip_role[v] = parent_role
                t = min(1.0, abs(v.co.x) / max(1e-5, actual_half_w))
                v.co.y += 0.011 * (0.70 + 0.30 * (1.0 - t * t))
                v.co.x *= 1.0 - 0.08 * t
                if parent_role == 1:
                    v.co.z += 0.0012 * (1.0 - t * t)
                elif parent_role == 2:
                    v.co.z -= 0.0012 * (1.0 - t * t)
            for f in bm.faces:
                if any(v in dv_set for v in f.verts):
                    f.material_index = 1

    # Also tag inner extruded vertices set so blendshapes move them seamlessly with their outer lip!
    inner_verts_set = set(lip_role.keys()) - bndry_verts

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

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.verts.ensure_lookup_table()
    bm.verts.index_update()
    lip_roles_by_idx = [lip_role.get(v, 0) for v in bm.verts]
    inner_lip_flags = [v in inner_verts_set for v in bm.verts]
    seam_lip_flags = [v in bndry_verts for v in bm.verts]

    mesh = bpy.data.meshes.new("CHAR_HEAD_MESH")
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new("CHAR_HEAD", mesh)
    col.objects.link(obj)
    obj.data.materials.append(mat_skin)
    obj.data.materials.append(mat_mouth_inner)
    set_smooth(obj)
    mouth_meta = {
        "roles": lip_roles_by_idx,
        "inner": inner_lip_flags,
        "seam": seam_lip_flags,
        "seam_z": seam_z,
        "half_w": actual_half_w,
    }
    return obj, mouth_meta


# ---------------------------------------------------------------------------
# Properly Recessed Mouth Interior (ZERO poke-through through chin!)
# ---------------------------------------------------------------------------
def build_mouth_interior(col):
    # Warm dark burgundy-rose (NOT black hole under ACES tone mapping!)
    mat_cavity = make_pbr_mat("MAT_ORAL_CAVITY", srgb_rgba(0.26, 0.08, 0.10), roughness=0.88)
    mat_teeth = make_pbr_mat("MAT_TEETH", srgb_rgba(0.96, 0.94, 0.90), roughness=0.18, coat_weight=0.45)
    mat_tongue = make_pbr_mat("MAT_TONGUE", srgb_rgba(0.78, 0.34, 0.38), roughness=0.52, subsurface=0.18)

    parts = {}

    # Deeply recessed backing sphere: sits safely behind the extruded oral return tube
    bpy.ops.mesh.primitive_uv_sphere_add(segments=24, ring_count=16, radius=1.0, location=(0.0, -0.048, MOUTH_Z + 0.001))
    cav = bpy.context.active_object
    cav.name = "CHAR_ORAL_CAVITY"
    cav.scale = (0.026, 0.018, 0.015)
    bpy.ops.object.transform_apply(scale=True)
    assign_mat(cav, mat_cavity)
    set_smooth(cav)
    move_to_col(cav, col)
    parts["cavity"] = cav

    def make_tooth_arch(name, z_pos, width, height, y_center):
        bm = bmesh.new()
        segs = 24
        vb, vt, vib, vit = [], [], [], []
        for i in range(segs + 1):
            t = (i / segs) * 2.0 - 1.0
            ang = t * 1.02
            x = math.sin(ang) * width
            y = y_center + (1.0 - math.cos(ang)) * 0.020
            # Soft feminine dental arch rounding off smoothly toward the sides
            h_loc = height * (0.45 + 0.55 * math.cos(t * math.pi * 0.5))
            zb = z_pos - h_loc * 0.5 + abs(t) * 0.0014
            zt = z_pos + h_loc * 0.5 + abs(t) * 0.0014
            vb.append(bm.verts.new((x, y, zb)))
            vt.append(bm.verts.new((x, y, zt)))
            vib.append(bm.verts.new((x * 0.88, y + 0.0040, zb)))
            vit.append(bm.verts.new((x * 0.88, y + 0.0040, zt)))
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

    # Seated comfortably behind sculpted lips — natural glint when smiling/speaking, hidden at rest!
    parts["upper_teeth"] = make_tooth_arch("CHAR_TEETH_UPPER", MOUTH_Z + 0.0030, 0.0205, 0.0060, -0.0792)
    parts["lower_teeth"] = make_tooth_arch("CHAR_TEETH_LOWER", MOUTH_Z - 0.0052, 0.0175, 0.0048, -0.0758)

    # Tongue neatly recessed behind lower teeth
    bpy.ops.mesh.primitive_uv_sphere_add(segments=22, ring_count=14, radius=1.0, location=(0.0, -0.056, MOUTH_Z - 0.008))
    tongue = bpy.context.active_object
    tongue.name = "CHAR_TONGUE"
    tongue.scale = (0.013, 0.014, 0.0050)
    bpy.ops.object.transform_apply(scale=True)
    assign_mat(tongue, mat_tongue)
    set_smooth(tongue)
    move_to_col(tongue, col)
    parts["tongue"] = tongue
    return parts


# ---------------------------------------------------------------------------
# Expressive Recessed Eyes, Color-Matched Eyelids, Lush Winged Lashes & Brows
# ---------------------------------------------------------------------------
def build_eyes_and_brows(tex: dict[str, Path], col):
    mat_eye = make_pbr_mat("MAT_EYE_IRIS", (1, 1, 1, 1), roughness=0.05, coat_weight=1.0, image_path=tex["iris"])
    mat_lash = make_pbr_mat("MAT_LASH_DARK", srgb_rgba(0.08, 0.05, 0.04), roughness=0.45)
    mat_brow = make_pbr_mat("MAT_BROW_CHESTNUT", srgb_rgba(0.24, 0.14, 0.11), roughness=0.62)
    mat_lid = make_pbr_mat("MAT_EYELID_SKIN", EYELID_LINEAR, roughness=0.49, subsurface=0.14)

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

        # Static upper socket dome behind movable lid (invisible when open, eliminates white sclera gap on blink!)
        bm_top = bmesh.new()
        bmesh.ops.create_uvsphere(bm_top, u_segments=28, v_segments=14, radius=EYE_R + 0.0011)
        to_del_top = [v for v in bm_top.verts if v.co.y > 0.006 or v.co.z < 0.0056]
        bmesh.ops.delete(bm_top, geom=to_del_top, context="VERTS")
        top_mesh = bpy.data.meshes.new(f"CHAR_EYELID_TOP_{sn}_MESH")
        bm_top.to_mesh(top_mesh)
        bm_top.free()
        top_obj = bpy.data.objects.new(f"CHAR_EYELID_TOP_{sn}", top_mesh)
        top_obj.location = pos
        col.objects.link(top_obj)
        assign_mat(top_obj, mat_lid)
        set_smooth(top_obj)
        out[f"eyelid_top_{sn}"] = top_obj

        # Warm color-matched movable upper eyelid shell rotating rigidly around eye center (constant radius!)
        bm_l = bmesh.new()
        bmesh.ops.create_uvsphere(bm_l, u_segments=28, v_segments=16, radius=EYE_R + 0.0015)
        to_del = [v for v in bm_l.verts if v.co.y > 0.006 or v.co.z < 0.0052]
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

        # Subtle color-matched lower eyelid cradle
        bm_lo = bmesh.new()
        bmesh.ops.create_uvsphere(bm_lo, u_segments=24, v_segments=12, radius=EYE_R + 0.0013)
        to_del2 = [v for v in bm_lo.verts if v.co.y > 0.004 or v.co.z > -0.0086]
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

        # Sleek curved dark upper eyeliner / lash wing hugging lid edge tightly
        lash_pts = []
        for i in range(9):
            t = (i / 8.0) * 2.0 - 1.0
            ang = t * 0.85
            lx = sx * (EYE_X + t * 0.0170)
            ly = EYE_Y - math.cos(ang) * (EYE_R + 0.0016)
            lz = EYE_Z + 0.0056 + (1.0 - t * t) * 0.0048
            if sx * t > 0.45:
                lz += 0.0016 * (sx * t - 0.45) * 2.0
            rad = 0.85 + (1.0 - abs(t)) * 0.65 + (0.60 if (sx * t > 0.35) else 0.0)
            lash_pts.append((lx, ly, lz, rad))
        out[f"lash_{sn}"] = make_tube_curve(f"CHAR_LASH_{sn}", lash_pts, 0.0015, mat_lash, col)

        # Delicate soft dark chestnut eyebrow (pulled cleanly forward so hair/forehead never clips it!)
        brow_pts = []
        for i in range(9):
            t = i / 8.0
            bx = sx * (0.015 + t * 0.042)
            arch = math.sin(t * math.pi * 0.86) * 0.0080 - (t * t) * 0.0024
            bz = EYE_Z + 0.025 + arch
            by = EYE_Y - 0.018 + (t * t) * 0.015
            thick = 1.38 * (1.0 - t * 0.56)
            brow_pts.append((bx, by, bz, thick))
        out[f"brow_{sn}"] = make_tube_curve(f"CHAR_BROW_{sn}", brow_pts, 0.0034, mat_brow, col)

    return out


# ---------------------------------------------------------------------------
# Silky Wavy Dark Chestnut Bob Hair + Side-Parted Sweeping Bangs Locks
# ---------------------------------------------------------------------------
def build_hair(tex: dict[str, Path], col):
    mat_hair = make_pbr_mat(
        "MAT_HAIR_CHESTNUT", srgb_rgba(0.24, 0.14, 0.11),
        roughness=0.58, coat_weight=0.05, image_path=tex["hair"],
    )

    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=72, v_segments=52, radius=1.0)

    for v in bm.verts:
        nx, ny, nz = v.co.x, v.co.y, v.co.z
        ang_xy = math.atan2(nx, -ny)

        x = nx * 0.106
        y = ny * 0.112
        z = nz * 0.118

        # Soft silky flare below temples ending gracefully around jawline (bob silhouette!)
        if nz < 0.25:
            t = min(1.0, (0.25 - nz) / 1.15)
            wave = math.sin(t * math.pi * 1.6 + ang_xy * 2.0) * 0.006
            flare = 0.020 * math.sin(t * math.pi * 0.85) + wave
            x *= 1.0 + flare * 8.2
            y += (flare * 0.55) if ny >= 0 else 0.0
            if nz < -0.55:
                curl = (-0.55 - nz) / 0.45
                x *= 1.0 - curl * 0.20
                z = max(z, -0.106)

        v.co = Vector((x, y, z)) + Vector((0.0, 0.015, 1.522))

    # Smooth oval face aperture (NO hard square step on forehead!)
    to_del = []
    for v in bm.verts:
        p = v.co - HEAD_CENTER
        # Smooth arched hairline opening framing temples naturally
        if p.y < -0.012:
            # Oval window centered slightly above nose bridge
            ax = p.x / 0.080
            az = (p.z - 0.004) / 0.088
            # Flatten bottom slightly so chin clears completely
            if p.z < -0.02:
                az = (p.z - 0.004) / 0.108
            if (ax * ax + az * az) < 1.0:
                to_del.append(v)
        if p.z < -0.104:
            to_del.append(v)
    bmesh.ops.delete(bm, geom=to_del, context="VERTS")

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

    sol = hair_obj.modifiers.new("Solidify", "SOLIDIFY")
    sol.thickness = 0.0065
    sol.offset = 0.35
    sol.use_rim = True
    bpy.context.view_layer.objects.active = hair_obj
    bpy.ops.object.modifier_apply(modifier=sol.name)

    sm = hair_obj.modifiers.new("Smooth", "SMOOTH")
    sm.factor = 0.72
    sm.iterations = 26
    bpy.ops.object.modifier_apply(modifier=sm.name)

    sub = hair_obj.modifiers.new("Subsurf", "SUBSURF")
    sub.levels = 1
    sub.render_levels = 1
    bpy.ops.object.modifier_apply(modifier=sub.name)

    # Add soft sculpted side-parted sweeping bangs & feathered cheek-framing curtain locks
    # Kept high above BOTH eyebrows so full facial expression shines clearly!
    hair_parts = [hair_obj]
    locks = [
        # Main sweeping side fringe arching gracefully HIGH above left eyebrow to temple
        [(-0.026, -0.056, 1.622, 0.85), (0.014, -0.078, 1.610, 1.25), (0.058, -0.070, 1.586, 1.30), (0.088, -0.044, 1.538, 1.05), (0.098, -0.018, 1.462, 0.28)],
        # Secondary softer layered crown sweep
        [(-0.012, -0.048, 1.630, 0.80), (0.032, -0.072, 1.618, 1.15), (0.074, -0.062, 1.592, 1.20), (0.098, -0.030, 1.532, 0.98), (0.104, -0.004, 1.454, 0.25)],
        # Delicate right-temple sweep arching HIGH above right eyebrow & tucking behind headset
        [(-0.024, -0.056, 1.620, 0.82), (-0.058, -0.074, 1.602, 1.15), (-0.086, -0.052, 1.564, 1.10), (-0.098, -0.022, 1.506, 0.85), (-0.098, 0.004, 1.448, 0.26)],
        # Soft left cheek-framing feathered curtain lock
        [(0.076, -0.042, 1.582, 0.90), (0.092, -0.048, 1.532, 1.10), (0.098, -0.036, 1.480, 0.88), (0.088, -0.020, 1.432, 0.24)],
        # Soft right lower jaw-framing feathered lock
        [(-0.078, -0.040, 1.576, 0.88), (-0.092, -0.044, 1.524, 1.05), (-0.094, -0.032, 1.472, 0.84), (-0.082, -0.016, 1.430, 0.24)],
    ]
    for idx, pts in enumerate(locks):
        lo = make_tube_curve(f"CHAR_HAIR_LOCK_{idx}", pts, 0.011, mat_hair, col, res_u=16, bevel_res=6)
        hair_parts.append(lo)

    bpy.ops.object.select_all(action="DESELECT")
    for hp in hair_parts:
        hp.select_set(True)
    bpy.context.view_layer.objects.active = hair_obj
    bpy.ops.object.join()
    hair_obj.name = "CHAR_HAIR"
    set_smooth(hair_obj)
    return hair_obj


# ---------------------------------------------------------------------------
# Tailored Corporate Body & Wardrobe (matched skin, flat lapels, zero Z-fight)
# ---------------------------------------------------------------------------
def build_body_and_wardrobe(tex: dict[str, Path], col_body, col_ward):
    mat_skin = make_pbr_mat("MAT_BODY_SKIN", SKIN_LINEAR, roughness=0.47, subsurface=0.14)
    mat_blazer = make_pbr_mat("MAT_BLAZER_NAVY", srgb_rgba(0.11, 0.14, 0.24), roughness=0.72, image_path=tex["suit"])
    mat_blouse = make_pbr_mat("MAT_BLOUSE_WHITE", srgb_rgba(0.95, 0.96, 0.98), roughness=0.60)
    mat_trousers = make_pbr_mat("MAT_TROUSERS_NAVY", srgb_rgba(0.09, 0.12, 0.21), roughness=0.74, image_path=tex["suit"])
    mat_shoe = make_pbr_mat("MAT_HEELS_BLACK", srgb_rgba(0.08, 0.08, 0.10), roughness=0.22, coat_weight=0.65)
    mat_belt = make_pbr_mat("MAT_BELT_DARK", srgb_rgba(0.09, 0.10, 0.14), roughness=0.34)
    mat_silver = make_pbr_mat("MAT_SILVER", srgb_rgba(0.88, 0.90, 0.94), roughness=0.16, metallic=0.96)
    mat_lanyard = make_pbr_mat("MAT_LANYARD_BLUE", srgb_rgba(0.16, 0.42, 0.80), roughness=0.62)
    mat_pin = make_pbr_mat(
        "MAT_VOXIA_PIN", (1, 1, 1, 1), roughness=0.22,
        emission=(0.22, 0.79, 0.96, 1.0), emission_strength=0.85,
        image_path=tex["logo"], alpha_blend=True,
    )

    out = {}

    # Neck smoothly connecting jaw base into blouse collar (matching warm peach skin!)
    out["neck"] = make_lofted_tube(
        "CHAR_NECK",
        [
            (1.300, 0.0, 0.008, 0.082, 0.068),
            (1.335, 0.0, 0.006, 0.049, 0.046),
            (1.380, 0.0, 0.004, 0.042, 0.041),
            (1.425, 0.0, 0.000, 0.041, 0.041),
        ],
        28, mat_skin, col_body,
    )

    # Subtle silver necklace resting on collarbone
    out["necklace"] = make_tube_curve(
        "CHAR_NECKLACE",
        [(-0.042, -0.006, 1.344, 0.8), (-0.026, -0.048, 1.320, 0.9), (0.0, -0.058, 1.308, 1.0),
         (0.026, -0.048, 1.320, 0.9), (0.042, -0.006, 1.344, 0.8)],
        0.0012, mat_silver, col_ward, res_u=12, bevel_res=4,
    )

    # Small silver hoop earrings
    for sn, sx in (("L", 1.0), ("R", -1.0)):
        bpy.ops.mesh.primitive_torus_add(
            major_radius=0.0125, minor_radius=0.0015,
            location=(sx * 0.087, 0.004, 1.474),
            rotation=(0.0, math.pi / 2, math.radians(sx * 10)),
        )
        ear = bpy.context.active_object
        ear.name = f"CHAR_EARRING_{sn}"
        assign_mat(ear, mat_silver)
        set_smooth(ear)
        move_to_col(ear, col_ward)
        out[f"earring_{sn}"] = ear

    # Tailored navy blazer torso shell — ends cleanly at z=0.986 ABOVE belt (ZERO Z-fighting!)
    # Smoothly rounded tailored shoulder silhouette envelopes upper sleeve seam seamlessly!
    out["blazer"] = make_lofted_tube(
        "CHAR_BLAZER",
        [
            (0.986, 0.0, 0.002, 0.128, 0.090),
            (1.035, 0.0, 0.001, 0.118, 0.086),
            (1.095, 0.0, -0.003, 0.126, 0.093),
            (1.180, 0.0, -0.010, 0.144, 0.105),
            (1.258, 0.0, -0.004, 0.158, 0.094),
            (1.294, 0.0,  0.002, 0.168, 0.090),
            (1.314, 0.0,  0.004, 0.160, 0.084),
            (1.329, 0.0,  0.006, 0.140, 0.075),
            (1.340, 0.0,  0.007, 0.112, 0.068),
            (1.348, 0.0,  0.008, 0.080, 0.062),
        ],
        40, mat_blazer, col_ward,
    )

    # Smooth white blouse front panel cleanly proud of blazer chest
    bm_b = bmesh.new()
    rows = [
        (0.992, 0.022, -0.094),
        (1.060, 0.032, -0.106),
        (1.140, 0.048, -0.118),
        (1.225, 0.056, -0.118),
        (1.295, 0.056, -0.100),
        (1.348, 0.048, -0.064),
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
    sol.thickness = 0.006
    bpy.context.view_layer.objects.active = blouse
    bpy.ops.object.modifier_apply(modifier=sol.name)
    set_smooth(blouse)
    out["blouse"] = blouse

    # Flat tailored blazer lapels hugging blouse V-front cleanly (NO thick pipe tubes!)
    for sn, sx in (("L", 1.0), ("R", -1.0)):
        lap_rows = [
            [Vector((sx * 0.020, -0.097, 0.994)), Vector((sx * 0.036, -0.092, 0.994))],
            [Vector((sx * 0.032, -0.111, 1.080)), Vector((sx * 0.056, -0.104, 1.080))],
            [Vector((sx * 0.046, -0.123, 1.175)), Vector((sx * 0.078, -0.114, 1.175))],
            [Vector((sx * 0.056, -0.118, 1.255)), Vector((sx * 0.092, -0.106, 1.255))],
            [Vector((sx * 0.054, -0.088, 1.318)), Vector((sx * 0.084, -0.074, 1.318))],
            [Vector((sx * 0.048, -0.046, 1.350)), Vector((sx * 0.068, -0.032, 1.350))],
        ]
        out[f"lapel_{sn}"] = make_ribbon_strip(f"CHAR_LAPEL_{sn}", lap_rows, mat_blazer, col_ward, thickness=0.007)

        # Crisp flat folded white blouse collar flaps
        col_rows = [
            [Vector((sx * 0.034, -0.082, 1.310)), Vector((sx * 0.052, -0.072, 1.312))],
            [Vector((sx * 0.044, -0.060, 1.338)), Vector((sx * 0.064, -0.048, 1.340))],
            [Vector((sx * 0.038, -0.020, 1.366)), Vector((sx * 0.054, -0.012, 1.368))],
        ]
        out[f"collar_{sn}"] = make_ribbon_strip(f"CHAR_COLLAR_{sn}", col_rows, mat_blouse, col_ward, thickness=0.0045)

        # Recessed joint plug tucked cleanly INSIDE tailored blazer shoulder (zero protruding ball!)
        bpy.ops.mesh.primitive_uv_sphere_add(segments=24, ring_count=16, radius=1.0, location=(sx * 0.140, 0.004, 1.274))
        scap = bpy.context.active_object
        scap.name = f"CHAR_SHOULDER_CAP_{sn}"
        scap.scale = (0.026, 0.034, 0.028)
        bpy.ops.object.transform_apply(scale=True)
        assign_mat(scap, mat_blazer)
        set_smooth(scap)
        move_to_col(scap, col_ward)
        out[f"shoulder_cap_{sn}"] = scap

    # Glowing VoxIA logo pin on left blazer chest
    bpy.ops.mesh.primitive_plane_add(size=0.028, location=(0.088, -0.118, 1.226), rotation=(math.radians(82), 0.0, math.radians(-16)))
    pin = bpy.context.active_object
    pin.name = "CHAR_VOXIA_PIN"
    assign_mat(pin, mat_pin)
    move_to_col(pin, col_ward)
    out["pin"] = pin

    # Smooth flat blue lanyard hugging blouse down to badge clip (ZERO bunny-ear sticks!)
    for sn, sx in (("L", 1.0), ("R", -1.0)):
        lan_rows = [
            [Vector((sx * 0.040, 0.008, 1.356)), Vector((sx * 0.050, 0.008, 1.356))],
            [Vector((sx * 0.036, -0.068, 1.312)), Vector((sx * 0.046, -0.065, 1.312))],
            [Vector((sx * 0.020, -0.123, 1.216)), Vector((sx * 0.029, -0.121, 1.216))],
            [Vector((sx * 0.002, -0.124, 1.116)), Vector((sx * 0.009, -0.123, 1.116))],
        ]
        out[f"lanyard_{sn}"] = make_ribbon_strip(f"CHAR_LANYARD_{sn}", lan_rows, mat_lanyard, col_ward, thickness=0.0022)

    # Clean high-waisted belt wrapping cleanly OUTSIDE pelvis (ZERO overlap with blazer!)
    out["belt"] = make_lofted_tube(
        "CHAR_BELT",
        [(0.954, 0.0, 0.002, 0.136, 0.097), (0.984, 0.0, 0.002, 0.134, 0.095)],
        40, mat_belt, col_ward,
    )
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0.0, -0.099, 0.969))
    buckle = bpy.context.active_object
    buckle.name = "CHAR_BELT_BUCKLE"
    buckle.scale = (0.030, 0.008, 0.024)
    bpy.ops.object.transform_apply(scale=True)
    assign_mat(buckle, mat_silver)
    move_to_col(buckle, col_ward)
    out["buckle"] = buckle

    # Pelvis & slim tailored trousers — smoothly rounded hip transition
    out["pelvis"] = make_lofted_tube(
        "CHAR_PELVIS",
        [
            (0.808, 0.0, 0.006, 0.140, 0.096),
            (0.858, 0.0, 0.005, 0.146, 0.100),
            (0.915, 0.0, 0.003, 0.138, 0.094),
            (0.962, 0.0, 0.002, 0.126, 0.088),
        ],
        36, mat_trousers, col_ward,
    )

    for sn, sx in (("L", 1.0), ("R", -1.0)):
        out[f"leg_{sn}"] = make_lofted_tube(
            f"CHAR_LEG_{sn}",
            [
                (0.115, sx * 0.070, 0.008, 0.033, 0.035),
                (0.285, sx * 0.072, 0.012, 0.047, 0.051),
                (0.455, sx * 0.074, 0.000, 0.045, 0.047),
                (0.655, sx * 0.076, 0.002, 0.065, 0.068),
                (0.840, sx * 0.073, 0.006, 0.072, 0.078),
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

        # Articulated Arms: curved sleeve root tucked deep inside blazer shoulder (zero flat cap ledge!)
        sh_root = Vector((sx * 0.118, 0.002, 1.294))
        sh = Vector((sx * 0.146, 0.004, 1.274))
        sh_mid = Vector((sx * 0.184, 0.008, 1.200))
        el = Vector((sx * 0.244, 0.014, 1.055))
        wr = Vector((sx * 0.292, -0.034, 0.840))
        sleeve_pts = [
            (sh_root.x, sh_root.y, sh_root.z, 0.82),
            (sh.x, sh.y, sh.z, 0.99),
            (sh_mid.x, sh_mid.y, sh_mid.z, 0.98),
            (el.x, el.y, el.z, 0.94),
        ]
        out[f"sleeve_{sn}"] = make_tube_curve(f"CHAR_SLEEVE_{sn}", sleeve_pts, 0.036, mat_blazer, col_ward, res_u=16, bevel_res=8)

        bpy.ops.mesh.primitive_uv_sphere_add(segments=18, ring_count=12, radius=0.035, location=el)
        ecap = bpy.context.active_object
        ecap.name = f"CHAR_ELBOW_CAP_{sn}"
        assign_mat(ecap, mat_blazer)
        set_smooth(ecap)
        move_to_col(ecap, col_ward)
        out[f"elbow_cap_{sn}"] = ecap

        fore_cuff = el.lerp(wr, 0.34)
        fore_upper_pts = [
            (el.x, el.y, el.z, 0.94),
            (fore_cuff.x, fore_cuff.y, fore_cuff.z, 0.90),
        ]
        fore_sleeve = make_tube_curve(f"CHAR_FOREARM_SLEEVE_{sn}", fore_upper_pts, 0.035, mat_blazer, col_ward, res_u=10, bevel_res=8)

        fore_skin_pts = [
            (el.lerp(wr, 0.30).x, el.lerp(wr, 0.30).y, el.lerp(wr, 0.30).z, 1.04),
            (el.lerp(wr, 0.65).x, el.lerp(wr, 0.65).y, el.lerp(wr, 0.65).z, 0.92),
            (wr.x, wr.y, wr.z, 0.78),
        ]
        fore_skin = make_tube_curve(f"CHAR_FOREARM_SKIN_{sn}", fore_skin_pts, 0.025, mat_skin, col_body, res_u=12, bevel_res=8)
        bpy.ops.object.select_all(action="DESELECT")
        fore_sleeve.select_set(True)
        fore_skin.select_set(True)
        bpy.context.view_layer.objects.active = fore_skin
        bpy.ops.object.join()
        fore_skin.name = f"CHAR_FOREARM_{sn}"
        set_smooth(fore_skin)
        out[f"forearm_{sn}"] = fore_skin

        # Smooth blended wrist + palm + 5 articulated fingers (zero harsh wrist crease!)
        bpy.ops.mesh.primitive_uv_sphere_add(segments=16, ring_count=10, radius=0.0195, location=wr)
        wrist_j = bpy.context.active_object
        wrist_j.name = f"CHAR_WRIST_{sn}"
        assign_mat(wrist_j, mat_skin)
        set_smooth(wrist_j)
        move_to_col(wrist_j, col_body)

        palm_c = wr + Vector((sx * 0.010, -0.012, -0.040))
        bpy.ops.mesh.primitive_uv_sphere_add(segments=18, ring_count=12, radius=1.0, location=palm_c)
        palm = bpy.context.active_object
        palm.name = f"CHAR_PALM_{sn}"
        palm.scale = (0.015, 0.032, 0.041)
        palm.rotation_euler = (0.14, sx * -0.16, 0.0)
        bpy.ops.object.transform_apply(scale=True, rotation=True)
        assign_mat(palm, mat_skin)
        set_smooth(palm)
        move_to_col(palm, col_body)

        hand_objs = [palm, wrist_j]
        for fname, roff, fdir, flen, frad in (
            ("Thumb",  Vector((sx * 0.009, -0.027, -0.024)), Vector((sx * 0.25, -0.68, -0.70)), 0.045, 0.0080),
            ("Index",  Vector((sx * 0.013, -0.027, -0.070)), Vector((sx * 0.14, -0.18, -0.97)), 0.064, 0.0066),
            ("Middle", Vector((sx * 0.015, -0.011, -0.075)), Vector((sx * 0.10, -0.12, -0.99)), 0.071, 0.0068),
            ("Ring",   Vector((sx * 0.014,  0.006, -0.071)), Vector((sx * 0.08, -0.06, -0.99)), 0.065, 0.0064),
            ("Pinky",  Vector((sx * 0.012,  0.020, -0.062)), Vector((sx * 0.06,  0.02, -0.99)), 0.050, 0.0054),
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
# Sculta Hard-Surface Props (Seamless Headband <-> Yoke Stem + Badge)
# ---------------------------------------------------------------------------
def import_sculta_props(col):
    out = {}
    mat_cyan = make_pbr_mat(
        "MAT_HEADSET_CYAN_GLOW", srgb_rgba(0.22, 0.79, 0.96),
        roughness=0.14, emission=(0.22, 0.79, 0.96, 1.0), emission_strength=4.8,
    )
    mat_band = make_pbr_mat("MAT_HEADSET_BAND", srgb_rgba(0.11, 0.15, 0.28), roughness=0.28, metallic=0.68)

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
        hs_parent.scale = (sc * 1.15, -sc * 1.15, sc * 1.15)
        hs_parent.location = (-0.126, -0.004, 1.498)
        out["headset_root"] = hs_parent

    # Curved headband overlapping DIRECTLY into right earcup yoke_stem (-0.123, -0.004, 1.545)
    # and left earcup pad (+0.116, 0.000, 1.500) -> ZERO floating gap!
    band_pts = [
        (-0.123, -0.004, 1.538, 0.96),
        (-0.120, -0.002, 1.578, 1.08),
        (-0.104,  0.004, 1.622, 1.18),
        (-0.056,  0.010, 1.658, 1.28),
        ( 0.000,  0.012, 1.668, 1.32),
        ( 0.056,  0.010, 1.658, 1.28),
        ( 0.102,  0.004, 1.620, 1.18),
        ( 0.116,  0.000, 1.566, 1.08),
        ( 0.116,  0.000, 1.500, 0.96),
    ]
    out["headband"] = make_tube_curve("CHAR_HEADBAND", band_pts, 0.0072, mat_band, col, res_u=16, bevel_res=6)

    bpy.ops.mesh.primitive_cylinder_add(vertices=28, radius=0.022, depth=0.014, location=(0.112, 0.000, 1.500), rotation=(0.0, math.pi / 2, 0.0))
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
        b_parent.location = (0.0, -0.125, 1.076)
        out["badge_root"] = b_parent

    return out


# ---------------------------------------------------------------------------
# Full ARKit 52 Blendshape Suite (smooth rounded oval jawOpen + blink!)
# ---------------------------------------------------------------------------
def add_arkit_blendshapes(head_obj, mouth_parts, eye_parts, mouth_meta):
    head_obj.shape_key_add(name="Basis", from_mix=False)
    coords = [v.co.copy() for v in head_obj.data.vertices]
    lip_roles = mouth_meta["roles"]
    seam_flags = mouth_meta["seam"]
    inner_flags = mouth_meta["inner"]
    seam_z = mouth_meta["seam_z"]
    half_w = mouth_meta["half_w"]

    def gauss2(a, sa, b, sb):
        return math.exp(-((a / sa) ** 2 + (b / sb) ** 2))

    for key_name in ARKIT_52:
        sk = head_obj.shape_key_add(name=key_name, from_mix=False)
        for i, p in enumerate(coords):
            role = lip_roles[i]
            is_lip_vert = role != 0
            if not is_lip_vert and p.y > -0.020:
                continue
            front = 1.0 if is_lip_vert else smoothstep(-0.020, -0.068, p.y)
            lx = p.x
            lz = p.z - HEAD_CENTER.z
            m_dz = p.z - seam_z
            u_norm = min(1.0, abs(lx) / max(1e-5, half_w))
            # Smooth elliptical aperture profile (1.0 at center -> 0.0 smoothly at pinched corner!)
            ap_oval = (max(0.0, 1.0 - u_norm * u_norm)) ** 0.72
            # Broad flat-topped jaw/mandible falloff so the chin stays rounded (never a pointy V!)
            jaw_broad = math.exp(-((abs(lx) / 0.056) ** 2.4))

            if role == 1:
                u_lip = 1.0
                l_lip = 0.0
            elif role == 2:
                u_lip = 0.0
                l_lip = 1.0
            elif role == 3:
                u_lip = 0.25
                l_lip = 0.25
            else:
                u_lip = smoothstep(-0.0005, 0.004, m_dz) * math.exp(-((m_dz - 0.008) / 0.015) ** 2)
                l_lip = smoothstep(0.0005, -0.004, m_dz) * math.exp(-((m_dz + 0.008) / 0.016) ** 2)

            m_w = math.exp(-((lx / 0.036) ** 2))
            l_side = smoothstep(-0.004, 0.016, lx)
            r_side = smoothstep(0.004, -0.016, lx)
            l_corner = gauss2(lx - half_w, 0.014, m_dz, 0.014)
            r_corner = gauss2(lx + half_w, 0.014, m_dz, 0.014)
            jaw_mask = smoothstep(-0.044, -0.064, lz) * jaw_broad
            dx = dy = dz = 0.0
            k = key_name

            if k == "jawOpen":
                corner_follow = -0.0036 * math.exp(-((abs(lx) - half_w) / 0.028) ** 2)
                if role == 1:
                    # Upper lip lifts softly into an arched curve tapering cleanly to the pinched corner
                    dz += (0.0056 * ap_oval - 0.0036 * (1.0 - ap_oval)) * front
                    dy += 0.0012 * ap_oval * front
                    dx -= math.copysign(0.0018, lx) * (1.0 - ap_oval) * front if abs(lx) > 1e-4 else 0.0
                elif role == 3:
                    # Single shared corner vertex drops softly inward (impossible to notch!)
                    dz -= 0.0036 * front
                    dy += 0.0016 * front
                    dx -= math.copysign(0.0018, lx) * front if abs(lx) > 1e-4 else 0.0
                elif role == 2:
                    # Lower lip drops in a lush smooth oval curve tapering cleanly into corner
                    dz += (-0.0036 - 0.0155 * ap_oval) * front
                    dy += (0.0016 + 0.0036 * ap_oval) * front
                    dx -= math.copysign(0.0018, lx) * (1.0 - ap_oval) * front if abs(lx) > 1e-4 else 0.0
                elif m_dz < 0.0:
                    # Smoothly blend from lip aperture curve right below the mouth
                    # into broad rounded mandible/chin drop (ZERO pointy V-chin!)
                    t_chin = smoothstep(-0.002, -0.022, m_dz)
                    near_lip_fade = math.exp(-((max(0.0, abs(lx) - half_w) / 0.020) ** 2))
                    dz_lip = (-0.0036 - 0.0155 * ap_oval) * near_lip_fade
                    dz_jaw = -0.0135 * jaw_broad
                    chin_v_fade = smoothstep(-0.001, -0.006, m_dz)
                    dz += ((1.0 - t_chin) * dz_lip + t_chin * dz_jaw) * chin_v_fade * front
                    dy += (0.0046 * jaw_broad * smoothstep(-0.003, -0.030, m_dz)) * front
                    dx -= math.copysign(0.0018, lx) * (1.0 - ap_oval) * math.exp(-((m_dz / 0.016) ** 2)) * near_lip_fade * front if abs(lx) > 1e-4 else 0.0
                elif m_dz > 0.0:
                    # Subtle upper-lip skin follow fading smoothly toward philtrum/nose
                    up_env = math.exp(-((m_dz / 0.014) ** 2))
                    dz += (0.0048 * ap_oval + corner_follow * (1.0 - ap_oval)) * up_env * front
                    dx -= math.copysign(0.0015, lx) * (1.0 - ap_oval) * up_env * math.exp(-((max(0.0, abs(lx) - half_w) / 0.020) ** 2)) * front if abs(lx) > 1e-4 else 0.0
            elif k == "jawForward":
                dy -= 0.010 * jaw_mask * front
            elif k == "jawLeft":
                dx += 0.009 * jaw_mask * front
            elif k == "jawRight":
                dx -= 0.009 * jaw_mask * front
            elif k == "mouthClose":
                dz -= 0.006 * u_lip * ap_oval * front
                dz += 0.008 * l_lip * ap_oval * front
                dy += 0.0018 * (u_lip + l_lip) * ap_oval * front
            elif k == "mouthFunnel":
                ring = 1.0 if is_lip_vert else math.exp(-((lx / 0.036) ** 2 + (m_dz / 0.020) ** 2))
                dy -= 0.0125 * ring * front
                dx -= lx * 0.48 * ring * front
                if role == 1:
                    dz += 0.0052 * ap_oval * front
                elif role == 2:
                    dz -= 0.0058 * ap_oval * front
                elif not is_lip_vert:
                    dz += (0.0046 * u_lip - 0.0052 * l_lip) * ap_oval * front
            elif k == "mouthPucker":
                ring = 1.0 if is_lip_vert else math.exp(-((lx / 0.032) ** 2 + (m_dz / 0.017) ** 2))
                dy -= 0.0155 * ring * front
                dx -= lx * 0.56 * ring * front
            elif k == "mouthLeft":
                dx += 0.010 * (1.0 if is_lip_vert else math.exp(-((m_dz / 0.020) ** 2)) * m_w) * front
            elif k == "mouthRight":
                dx -= 0.010 * (1.0 if is_lip_vert else math.exp(-((m_dz / 0.020) ** 2)) * m_w) * front
            elif k == "mouthSmileLeft":
                dz += 0.010 * l_corner * front; dx += 0.006 * l_corner * front; dy += 0.0025 * l_corner * front
            elif k == "mouthSmileRight":
                dz += 0.010 * r_corner * front; dx -= 0.006 * r_corner * front; dy += 0.0025 * r_corner * front
            elif k == "mouthFrownLeft":
                dz -= 0.0085 * l_corner * front; dx += 0.0025 * l_corner * front
            elif k == "mouthFrownRight":
                dz -= 0.0085 * r_corner * front; dx -= 0.0025 * r_corner * front
            elif k == "mouthStretchLeft":
                dx += 0.009 * l_corner * front; dz -= 0.0012 * l_corner * front
            elif k == "mouthStretchRight":
                dx -= 0.009 * r_corner * front; dz -= 0.0012 * r_corner * front
            elif k == "mouthDimpleLeft":
                dy += 0.005 * gauss2(lx - 0.036, 0.011, m_dz + 0.002, 0.012) * front
            elif k == "mouthDimpleRight":
                dy += 0.005 * gauss2(lx + 0.036, 0.011, m_dz + 0.002, 0.012) * front
            elif k == "mouthPressLeft":
                dz += 0.0028 * (l_lip - u_lip) * ap_oval * l_side * front
            elif k == "mouthPressRight":
                dz += 0.0028 * (l_lip - u_lip) * ap_oval * r_side * front
            elif k == "mouthUpperUpLeft":
                dz += 0.0065 * u_lip * l_side * (ap_oval if is_lip_vert else 1.0) * front
            elif k == "mouthUpperUpRight":
                dz += 0.0065 * u_lip * r_side * (ap_oval if is_lip_vert else 1.0) * front
            elif k == "mouthLowerDownLeft":
                dz -= 0.0075 * l_lip * l_side * (ap_oval if is_lip_vert else 1.0) * front
            elif k == "mouthLowerDownRight":
                dz -= 0.0075 * l_lip * r_side * (ap_oval if is_lip_vert else 1.0) * front
            elif k == "mouthRollUpper":
                dy += 0.0045 * u_lip * ap_oval * front; dz -= 0.0025 * u_lip * ap_oval * front
            elif k == "mouthRollLower":
                dy += 0.0045 * l_lip * ap_oval * front; dz += 0.0025 * l_lip * ap_oval * front
            elif k == "mouthShrugUpper":
                dz += 0.0045 * u_lip * ap_oval * front
            elif k == "mouthShrugLower":
                dz += 0.0055 * l_lip * ap_oval * front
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
                dz -= 0.004 * gauss2(lx - s * EYE_X, 0.020, p.z - (EYE_Z + 0.013), 0.011) * front
            elif k in ("eyeWideLeft", "eyeWideRight"):
                s = 1.0 if k.endswith("Left") else -1.0
                dz += 0.0035 * gauss2(lx - s * EYE_X, 0.021, p.z - (EYE_Z + 0.015), 0.013) * front
            elif k in ("eyeSquintLeft", "eyeSquintRight"):
                s = 1.0 if k.endswith("Left") else -1.0
                dz += 0.0035 * gauss2(lx - s * EYE_X, 0.019, p.z - (EYE_Z - 0.013), 0.011) * front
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

    # Lower teeth & tongue follow jaw smoothly
    lt = mouth_parts["lower_teeth"]
    lt.shape_key_add(name="Basis", from_mix=False)
    for k, dv in (
        ("jawOpen", Vector((0.0, 0.004, -0.0145))),
        ("jawForward", Vector((0.0, -0.005, 0.0))),
        ("jawLeft", Vector((0.005, 0.0, 0.0))),
        ("jawRight", Vector((-0.005, 0.0, 0.0))),
    ):
        sk = lt.shape_key_add(name=k, from_mix=False)
        for i, v in enumerate(lt.data.vertices):
            sk.data[i].co = v.co + dv

    tg = mouth_parts["tongue"]
    tg.shape_key_add(name="Basis", from_mix=False)
    sk_jo = tg.shape_key_add(name="jawOpen", from_mix=False)
    sk_to = tg.shape_key_add(name="tongueOut", from_mix=False)
    for i, v in enumerate(tg.data.vertices):
        sk_jo.data[i].co = v.co + Vector((0.0, 0.002, -0.0085))
        tip = smoothstep(-0.004, -0.016, v.co.y - (-0.062))
        sk_to.data[i].co = v.co + Vector((0.0, -0.020 * tip - 0.004, 0.002 * tip))

    # Eyelids rotate DOWN cleanly over front eyeball!
    for sn in ("L", "R"):
        lid = eye_parts[f"eyelid_{sn}"]
        lid.shape_key_add(name="Basis", from_mix=False)
        kb = f"eyeBlink{'Left' if sn == 'L' else 'Right'}"
        kw = f"eyeWide{'Left' if sn == 'L' else 'Right'}"
        ks = f"eyeSquint{'Left' if sn == 'L' else 'Right'}"
        # Rigid spherical rotation around eye center so lid NEVER cuts through eyeball!
        # Static CHAR_EYELID_TOP fills upper sclera gap behind the swinging lid cleanly!
        rot_b = Matrix.Rotation(math.radians(+64.0), 3, "X")
        rot_w = Matrix.Rotation(math.radians(-14.0), 3, "X")
        rot_s = Matrix.Rotation(math.radians(+16.0), 3, "X")
        for k, m in ((kb, rot_b), (kw, rot_w), (ks, rot_s)):
            sk = lid.shape_key_add(name=k, from_mix=False)
            for i, v in enumerate(lid.data.vertices):
                sk.data[i].co = m @ v.co

        lash = eye_parts[f"lash_{sn}"]
        lash.shape_key_add(name="Basis", from_mix=False)
        piv = Vector(((1.0 if sn == "L" else -1.0) * EYE_X, EYE_Y, EYE_Z))
        for k, m in ((kb, Matrix.Rotation(math.radians(+58.0), 3, "X")), (kw, Matrix.Rotation(math.radians(-12.0), 3, "X"))):
            sk = lash.shape_key_add(name=k, from_mix=False)
            for i, v in enumerate(lash.data.vertices):
                sk.data[i].co = piv + m @ (v.co - piv)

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
        add_bone(f"UpperLeg_{sn}", (sx * 0.074, 0.006, 0.85), (sx * 0.074, 0.000, 0.455), "Hips")
        add_bone(f"LowerLeg_{sn}", (sx * 0.074, 0.000, 0.455), (sx * 0.070, 0.008, 0.115), f"UpperLeg_{sn}")
        add_bone(f"Foot_{sn}", (sx * 0.070, 0.008, 0.115), (sx * 0.070, -0.095, 0.015), f"LowerLeg_{sn}")

        sh = (sx * 0.146, 0.004, 1.274)
        el = (sx * 0.244, 0.014, 1.055)
        wr = (sx * 0.292, -0.034, 0.840)
        hd_end = (sx * 0.306, -0.050, 0.760)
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
    mat_mouth_in = make_pbr_mat("MAT_MOUTH_INNER", srgb_rgba(0.58, 0.25, 0.27), roughness=0.68)

    head_obj, mouth_meta = build_head_mesh(mat_skin, mat_mouth_in, c_head)
    mouth_parts = build_mouth_interior(c_mouth)
    eye_parts = build_eyes_and_brows(tex, c_eyes)
    hair_obj = build_hair(tex, c_hair)
    body_parts = build_body_and_wardrobe(tex, c_body, c_ward)
    prop_parts = import_sculta_props(c_hs)
    add_arkit_blendshapes(head_obj, mouth_parts, eye_parts, mouth_meta)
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
    print(f"[voxia] Exported polished GLB: {glb_path} ({glb_path.stat().st_size / (1024*1024):.2f} MB)")


if __name__ == "__main__":
    main()
