# Color, Look & Effects

## Style Goal

Apply cohesive **LookDev post-processing** so every live capture and procedural 3D stage feels shot on the same flagship optical system — disciplined dual-palette contrast, subtle `film_grain`, controlled specular `bloom`, and optical depth of field (`dof`).

## Inherit from Common Craft

Consult `video-workflow/knowledge/editing-craft/color-look-effects.md` for primary balance, exposure continuity, and restraint.

## Style Defaults

### Canonical LookDev Presets

| `lookdev_preset` | Palette & Surface | Optical Finish |
|------------------|-------------------|----------------|
| `obsidian_neon_dark` | Deep obsidian canvas (`#0B0F19`) + electric accent rim light | Subtle `film_grain` (low), specular `bloom` on accents, shallow `dof` on 3D edges |
| `alabaster_studio_minimal` | Architectural matte off-white (`#F4F5F7`) + graphite ink typography | Soft studio ambient occlusion, ultra-fine `film_grain`, gentle highlight `bloom` |

- **Color Discipline:** Commit to **one** primary palette per film (dark obsidian OR minimal light studio) plus at most one brand accent hue.
- **Optical Unity:** Keep `film_grain`, `bloom`, and `dof` subtle enough to add tactile depth without muddying UI text sharpness.

## Prefer When

- Matching footage primary exposure and white balance to the selected `lookdev_preset` so screen captures blend seamlessly with 3D stages.
- Using shallow `dof` to separate foreground `macro_magnifier` callouts from background UI chrome.

## Allow When

- Shifting subtly from `obsidian_neon_dark` in `01_hook` to `alabaster_studio_minimal` on `02_reveal` as a deliberate darkness-to-clarity metaphor.

## Avoid When

- Mixing clashing rainbow gradients across consecutive shots.
- Overdriving `bloom` until UI typography halos and loses legibility.

## Prohibit

- Cheap glitch filters, heavy chromatic aberration spam, or uncalibrated washed-out captures.
- Pure `#000000` dead-black letterbox framing that reads as an encoding defect.

## Exceptions

- Brand guidelines in Brief mandate a specific custom accent palette.

## Trade-offs

| Choice | Gain | Cost |
|--------|------|------|
| Dual-palette restraint | Immediate flagship brand cohesion | Limits decorative color variety |
| Subtle `film_grain` + `bloom` + `dof` | Eliminates sterile digital/PPT flatness | Must stay calibrated to preserve text sharpness |

## Capability Intent

| Color / LookDev decision | Logical capability |
|--------------------------|-------------------|
| Primary exposure & balance | `color.primary_balance` |
| Cohesive launch look | `color.look.apply` |
| Procedural stage LookDev | `graphics.motion.render_clip` → fallback `visual.reframe.static` |

## Blueprint Mapping

- `assembly_plan.shots[].motion_spec.lookdev_preset`: `obsidian_neon_dark` | `alabaster_studio_minimal`.
- `beats[].color_effect_intent`: records palette polarity and optical emphasis.

## QA Signals

- Consistent palette polarity across footage and procedural graphics.
- Tactile surface polish (`film_grain`, `bloom`, `dof`) never degrades UI text readability.

## Reference Cases

**Obsidian Reveal:** `obsidian_neon_dark` pairs deep slate surfaces with rim-lit `glass_browser_3d`, subtle highlight `bloom` on the primary CTA button, and shallow `dof` framing.
