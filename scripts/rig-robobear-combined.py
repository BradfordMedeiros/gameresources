import bpy
import os
import sys
from mathutils import Matrix, Vector


ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
SOURCE_ROBOBEAR = os.path.join(ROOT, "characters", "robobear.blend")
OUTPUT_BLEND = os.path.join(ROOT, "characters", "robobear-rigged.blend")
OUTPUT_GLTF = os.path.join(ROOT, "build", "characters", "robobear-rigged.gltf")


def fail(message):
    raise RuntimeError(message)


def find_combined_armature():
    candidates = [
        os.path.join(ROOT, "animations", "combined1.blend"),
        os.path.join(ROOT, "animations", "combined.blend1"),
        os.path.join(ROOT, "animations", "combined.blend"),
    ]
    for candidate in candidates:
        if os.path.exists(candidate):
            return candidate
    fail("Could not find a combined armature blend file")


def find_armature():
    armatures = [obj for obj in bpy.context.scene.objects if obj.type == "ARMATURE"]
    if not armatures:
        fail("The combined animation file does not contain an armature")
    preferred = [obj for obj in armatures if obj.name.lower() in {"armature", "combinedarmature"}]
    return preferred[0] if preferred else armatures[0]


def append_robobear():
    with bpy.data.libraries.load(SOURCE_ROBOBEAR, link=False) as (source, destination):
        destination.objects = list(source.objects)

    objects = [obj for obj in destination.objects if obj is not None]
    for obj in objects:
        if obj.name not in bpy.context.scene.objects:
            bpy.context.collection.objects.link(obj)
    return [obj for obj in objects if obj.type == "MESH"]


def world_bounds(objects):
    corners = []
    for obj in objects:
        corners.extend(obj.matrix_world @ Vector(corner) for corner in obj.bound_box)
    if not corners:
        fail("Robobear contains no mesh objects")
    minimum = Vector((
        min(point.x for point in corners),
        min(point.y for point in corners),
        min(point.z for point in corners),
    ))
    maximum = Vector((
        max(point.x for point in corners),
        max(point.y for point in corners),
        max(point.z for point in corners),
    ))
    return minimum, maximum


def deselect_all():
    for obj in bpy.context.view_layer.objects:
        obj.select_set(False)


def apply_object_transforms(obj):
    if obj.parent is not None:
        fail("Cannot bake transforms for a parented object")
    obj.data.transform(obj.matrix_world)
    obj.matrix_world = Matrix.Identity(4)


def fit_model_to_armature(armature, model):
    mesh_min, mesh_max = world_bounds([model])
    armature_min, armature_max = world_bounds([armature])
    mesh_height = mesh_max.z - mesh_min.z
    armature_height = armature_max.z - armature_min.z
    if mesh_height <= 0 or armature_height <= 0:
        fail("Could not determine positive model and armature heights")

    model.scale *= armature_height / mesh_height
    bpy.context.view_layer.update()
    mesh_min, _ = world_bounds([model])
    model.location += armature_min - mesh_min
    bpy.context.view_layer.update()
    apply_object_transforms(model)


def join_meshes(meshes):
    deselect_all()
    for mesh in meshes:
        mesh.select_set(True)
    bpy.context.view_layer.objects.active = meshes[0]
    if len(meshes) > 1:
        bpy.ops.object.join()
    model = meshes[0]
    model.name = "model"
    model.data.name = "robobear"
    return model


def skin_model(model, armature):
    deselect_all()
    model.select_set(True)
    armature.select_set(True)
    bpy.context.view_layer.objects.active = armature
    bpy.ops.object.parent_set(type="ARMATURE_AUTO")

    if model.parent != armature:
        model.parent = armature
        model.matrix_parent_inverse = armature.matrix_world.inverted()

    armature_modifiers = [
        mod for mod in model.modifiers
        if mod.type == "ARMATURE" and mod.object == armature
    ]
    if not armature_modifiers:
        modifier = model.modifiers.new(name="Armature", type="ARMATURE")
        modifier.object = armature

    weighted_vertices = sum(
        1 for vertex in model.data.vertices
        if any(group.group in {vg.index for vg in model.vertex_groups} for group in vertex.groups)
    )
    print("Skinning:", model.name)
    print("  parent:", model.parent.name if model.parent else "None")
    print("  armature modifiers:", len(armature_modifiers) or 1)
    print("  vertex groups:", len(model.vertex_groups))
    print("  weighted vertices:", weighted_vertices, "/", len(model.data.vertices))
    if not model.vertex_groups or weighted_vertices == 0:
        fail("Automatic armature weighting produced no usable vertex groups")


def save_outputs():
    os.makedirs(os.path.dirname(OUTPUT_GLTF), exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=OUTPUT_BLEND)
    bpy.ops.export_scene.gltf(
        filepath=OUTPUT_GLTF,
        export_format="GLTF_SEPARATE",
        export_nla_strips=True,
        export_animations=True,
        use_selection=False,
    )


def main():
    if not os.path.exists(SOURCE_ROBOBEAR):
        fail("Missing characters/robobear.blend")

    source_combined = find_combined_armature()
    print("Using combined armature:", source_combined)
    bpy.ops.wm.open_mainfile(filepath=source_combined)
    armature = find_armature()
    meshes = append_robobear()
    model = join_meshes(meshes)
    fit_model_to_armature(armature, model)
    skin_model(model, armature)
    save_outputs()
    print("Created:", OUTPUT_BLEND)
    print("Created:", OUTPUT_GLTF)


if __name__ == "__main__":
    main()
