# SPDX-License-Identifier: GPL-3.0-or-later
"""Copy a scene so that objects share their data but own their animation.

Blender's "Full Copy" already duplicates objects and collections and relinks
everything between them (parents, constraints, modifiers, drivers, markers,
compositor). What it duplicates *below* the objects is decided by the
"Duplicate Data" preferences, so those are switched off for the duration of the
copy. Actions are then copied here, because Blender leaves NLA strips and Action
constraints on the original action and splits actions that objects share.
"""

from contextlib import contextmanager

import bpy
from bpy.props import BoolProperty, StringProperty


@contextmanager
def duplicate_only(prefs, wanted):
    """Temporarily enable just the `wanted` "Duplicate Data" preferences."""
    edit = prefs.edit
    was_dirty = prefs.is_dirty
    saved = {
        p.identifier: getattr(edit, p.identifier)
        for p in edit.bl_rna.properties
        if p.identifier.startswith("use_duplicate_")
    }
    try:
        for name in saved:
            setattr(edit, name, name in wanted)
        yield
    finally:
        for name, value in saved.items():
            setattr(edit, name, value)
        prefs.is_dirty = was_dirty


def share_world(source, new):
    """Use the source world in the new scene and drop the copy made of it."""
    copy, original = new.world, source.world
    if copy is None or copy == original:
        return
    copy.user_remap(original)
    bpy.data.worlds.remove(copy)


def nla_strips(strips):
    for strip in strips:
        yield strip
        if strip.type == 'META':
            yield from nla_strips(strip.strips)


def action_users(block):
    """Everything in a data-block that has an action and an action slot."""
    adt = block.animation_data
    if adt:
        # The action of a strip in tweak mode cannot be replaced.
        if adt.use_tweak_mode:
            adt.use_tweak_mode = False
        yield adt
        for track in adt.nla_tracks:
            yield from nla_strips(track.strips)
    if isinstance(block, bpy.types.Object):
        owners = [block, *(block.pose.bones if block.pose else ())]
        for owner in owners:
            for constraint in owner.constraints:
                if constraint.type == 'ACTION':
                    yield constraint


def separate_actions(blocks):
    """Give the new data-blocks their own actions, shared among them as before."""
    copies = {}
    for block in blocks:
        parts = [block, getattr(block, "node_tree", None)]
        for part in parts:
            if part is None or not hasattr(part, "animation_data"):
                continue
            for user in action_users(part):
                action = user.action
                if action is None:
                    continue
                slot = user.action_slot.identifier if user.action_slot else None
                if action not in copies:
                    copies[action] = action.copy()
                user.action = copies[action]
                user.action_slot = copies[action].slots[slot] if slot else None


def animated_instances(objects):
    """Instanced collections whose animated objects both scenes keep sharing."""
    collections = {ob.instance_collection for ob in objects if ob.instance_collection}
    return sorted(
        collection.name
        for collection in collections
        if any(ob.animation_data for ob in collection.all_objects)
    )

def shared_links_to_source(new, source_objects):
    """Data-blocks used by the new scene that still point at source objects."""
    uses = {}
    for used, users in bpy.data.user_map().items():
        for user in users:
            uses.setdefault(user, []).append(used)

    found = set()
    seen = {new}
    stack = [new]
    while stack:
        block = stack.pop()
        for used in uses.get(block, ()):
            if used in source_objects:
                found.add(block)
            elif used not in seen and not isinstance(used, bpy.types.Scene):
                seen.add(used)
                stack.append(used)
    return sorted(found, key=lambda block: block.name)


class SCENE_OT_duplicator(bpy.types.Operator):
    """Create a new scene whose objects share object data with this scene but have their own animation"""

    bl_idname = "scene.duplicator"
    bl_label = "Duplicator"
    bl_options = {'REGISTER', 'UNDO'}

    name: StringProperty(
        name="Name",
        description="Name of the new scene. Leave empty for an automatic name",
        options={'SKIP_SAVE'},
    )
    copy_cameras: BoolProperty(
        name="Cameras",
        description="Give the new scene its own camera data, so focal length and "
        "depth of field can be animated separately",
        default=True,
    )
    copy_lights: BoolProperty(
        name="Lights",
        description="Give the new scene its own light data, so power and color "
        "can be animated separately",
        default=True,
    )
    copy_world: BoolProperty(
        name="World",
        description="Give the new scene its own world",
        default=False,
    )

    @classmethod
    def poll(cls, context):
        return context.window is not None and context.scene is not None

    def invoke(self, context, _event):
        self.name = context.scene.name + " Copy"
        return context.window_manager.invoke_props_dialog(self, confirm_text="Create")

    def draw(self, _context):
        layout = self.layout
        layout.use_property_split = True
        layout.use_property_decorate = False
        layout.prop(self, "name")
        col = layout.column(heading="Also Separate")
        col.prop(self, "copy_cameras")
        col.prop(self, "copy_lights")
        col.prop(self, "copy_world")

    def execute(self, context):
        source = context.scene
        if context.object and context.object.mode != 'OBJECT':
            bpy.ops.object.mode_set(mode='OBJECT')

        wanted = set()
        if self.copy_cameras:
            wanted.add("use_duplicate_camera")
        if self.copy_lights:
            wanted.add("use_duplicate_light")

        before = set(bpy.data.user_map())
        with duplicate_only(context.preferences, wanted):
            result = bpy.ops.scene.new(type='FULL_COPY')
        new = context.window.scene
        if 'FINISHED' not in result or new == source:
            self.report({'ERROR'}, "Blender could not copy the scene")
            return {'CANCELLED'}

        if self.name.strip():
            new.name = self.name.strip()
        if not self.copy_world:
            share_world(source, new)
        separate_actions([block for block in bpy.data.user_map() if block not in before])

        new_objects = set(new.collection.all_objects)
        source_objects = set(source.collection.all_objects)
        library = len(new_objects & source_objects)
        if library:
            self.report(
                {'WARNING'},
                f"{library} objects from a linked library stay shared with the source scene",
            )
        blocks = shared_links_to_source(new, source_objects - new_objects)
        if blocks:
            names = ", ".join(f'{b.id_type.title()} "{b.name}"' for b in blocks[:5])
            more = f" and {len(blocks) - 5} more" if len(blocks) > 5 else ""
            self.report(
                {'WARNING'},
                f"Shared data still follows objects of the source scene: {names}{more}",
            )
        instances = animated_instances(new_objects)
        if instances:
            self.report(
                {'WARNING'},
                "Animation inside instanced collections stays shared: " + ", ".join(instances[:5]),
            )
        self.report({'INFO'}, f'Created scene "{new.name}" with {len(new_objects)} objects')
        return {'FINISHED'}


class SCENE_PT_duplicator(bpy.types.Panel):
    bl_label = "Duplicator"
    bl_space_type = 'PROPERTIES'
    bl_region_type = 'WINDOW'
    bl_context = "scene"

    def draw(self, _context):
        self.layout.operator(SCENE_OT_duplicator.bl_idname, icon='SCENE_DATA')


def draw_header_button(self, context):
    if context.region.alignment == 'RIGHT':
        self.layout.operator(
            SCENE_OT_duplicator.bl_idname, text="", icon='LINKED'
        )


def draw_menu_item(self, _context):
    self.layout.separator()
    self.layout.operator(SCENE_OT_duplicator.bl_idname, icon='SCENE_DATA')


classes = (
    SCENE_OT_duplicator,
    SCENE_PT_duplicator,
)


def register():
    for cls in classes:
        bpy.utils.register_class(cls)
    bpy.types.TOPBAR_HT_upper_bar.append(draw_header_button)
    bpy.types.VIEW3D_MT_object.append(draw_menu_item)


def unregister():
    bpy.types.VIEW3D_MT_object.remove(draw_menu_item)
    bpy.types.TOPBAR_HT_upper_bar.remove(draw_header_button)
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)
