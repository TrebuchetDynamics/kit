---
name: procedural-drawing
description: "Render illustrations on the CPU and check repeatability."
license: MIT
---

# Procedural Drawing

Apply the [shared Ponytail method](../shared/PONYTAIL.md) and
[communication rules](../shared/COMMUNICATION.md).

1. **Select.** Only run on explicit selection. Search the [style index](styles.md)
   for the requested look. Open the matching library and scene example only.
   They are pinned upstream material ([source record](UPSTREAM.json),
   [MIT license](upstream/LICENSE)). Use their defaults only where the project
   has not supplied branding, tokens, framework choices or motion constraints.
2. **Preflight.** Use Python 3 with [NumPy and Pillow](upstream/requirements.txt).
   Run `python3 -B <skill>/scripts/preflight.py --format png` with the same Python
   as the scene ([script](scripts/preflight.py)). List only the required formats
   (`png`, `jpeg`, `gif`); include `png` if saving stages. For text, resolve the
   actual font files used by the selected scene and pass `--font PATH` for each.
   Record those files with the scene rather than relying on fallback fonts.
   For external video encoding, check the existing encoder (for example, list
   encoders with `ffmpeg -hide_banner -encoders`). Missing dependencies leave the
   affected operation unverified; report them and let the user prepare them.
3. **Render.** Adapt the selected example in the project, preserving its library
   imports and recording the seed, dimensions and runtime versions. A copied example
   finds its libraries relative to its own file, so point its `sys.path.insert` line
   (or `PYTHONPATH`) at the absolute `<this-skill>/upstream/lib`, and pass an explicit
   output path instead of writing into the current folder. Check the
   rendered result twice with identical inputs. Compare decoded pixels. If
   they differ, check the seed, fonts and runtime versions before rerendering.
   Use the
   [shared GUI decision](../shared/COMMON-CONTRACT.md#gui-actions-and-visual-evidence)
   and open the result before making visual claims. Report the scene, output,
   seed and results of the checks you ran.

## Boundaries

- For seeded browser sketches, use `/genart`. For unnamed UI work, use `/impeccable`.

**Done when:** the report identifies the scene, output, seed and decoded-pixel
comparison for two runs in the same environment. Report any missing prerequisite
or failed comparison separately from the visual inspection.
