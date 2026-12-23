# Duplicator - linked scene copies with free animation, for Blender

Duplicator makes a new scene that looks like a Linked Copy, but lets you change the animation without touching the scene you copied. The objects are new; the object data (meshes, curves, armatures...) is shared.

Edit a mesh in one scene and it changes in both. Move or animate an object and only that scene changes.

## Installation

Needs Blender 5.2 or newer. Tested with 5.2.0 LTS and 5.3.1 on Windows.

1. Download `duplicator-1.2.0.zip`.
2. Drag it into the Blender window, or use **Edit → Preferences → Add-ons → Install from Disk**.

## Using it

Run **Duplicator** from any of these places:

- the link icon at the top right, next to the scene and view layer selectors
- **Properties → Scene → Duplicator**
- the **Object** menu in the 3D Viewport

Give the new scene a name, choose what else to separate, and press **Create**.

| Option | Default | What it does |
|---|---|---|
| Cameras | on | own camera data: focal length, depth of field |
| Lights | on | own light data: power, color |
| World | off | own world |

## What is shared

| Shared by both scenes | Separate in the new scene |
|---|---|
| Meshes, curves, armatures and other object data | Objects and collections |
| Materials | Actions, NLA strips and drivers on objects |
| Shape keys | Transforms, modifiers and constraints |
| World (unless separated) | Cameras and lights (unless shared) |
| | Markers and compositor |

Parents, constraints, modifiers, drivers and marker cameras in the new scene point to the new objects.

## Limits

- Animation stored on shared data, such as shape keys and materials, stays shared.
- Objects inside instanced collections stay shared, including their animation. Duplicator warns you when there is any.
- Objects linked from another `.blend` file should stay shared too. This case has not been tested.
- Duplicator warns you when shared data still points to an object of the source scene.

## Building

```
blender --command extension build --source-dir .
```

## License

GPL-3.0-or-later, see `LICENSE`.
