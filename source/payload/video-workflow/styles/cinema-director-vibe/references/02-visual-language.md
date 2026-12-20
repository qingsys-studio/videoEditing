# Visual Language

## Style Goal

Construct a continuous 3D spatial language driven by spring physics and intentional camera choreography. Every camera move communicates product precision; linear mechanical drift and unmotivated fades are strictly banned.

## Inherit from Common Craft

Consult `video-workflow/knowledge/editing-craft/visual-language.md` for shot size hierarchy, eye trace, and aspect adaptation.

## Style Defaults

### Continuous Spatial Camera Primitives

| Primitive | Perceptual Effect | Narrative Role | Capability Intent |
|-----------|-------------------|----------------|-------------------|
| `spring_dolly_in` | Elastic urgency snapping into surgical focus | Hero reveal / macro emphasis | `visual.motion.push_in` → fallback `visual.reframe.static` |
| `orbit_reveal` | Architectural depth and flagship physicality | `02_reveal` 3D stage unveiling | `graphics.ui_showcase.animate` → fallback `visual.reframe.static` |
| `whip_pan` | High-velocity momentum bridging adjacent ideas | Fast feature handoff | `visual.motion.pan` → fallback `visual.reframe.static` |
| `match_cut` | Effortless conceptual unity across spaces | Metaphor-to-UI transition | `edit.cut` |
| `macro_cursor_focus` | Tactile intimacy on a single interaction | `03_feature_choreography` proof | `graphics.ui_showcase.animate` → fallback `visual.reframe.static` |

- **Curve Discipline:** Spring-damped overshoot or exponential ease-out (`cubic-bezier` / spring physics) only.
- **Aspect Adaptation:** 9:16 stacks 3D UI vertically with macro zoom; 16:9 uses wide architectural depth.

## Prefer When

- Pushing (`push`) from a wide 3D stage straight into a macro cursor click without cutting away.
- Using `match_cut` on geometric alignment (circle-to-button, line-to-timeline) to fuse metaphor and real UI.

## Allow When

- Falling back to high-contrast static punch-in framing (`visual.reframe.static`) when external animated camera rendering is unavailable.

## Avoid When

- Showing full-screen uncropped desktop UI at tiny mobile scale where controls become unreadable.
- Mixing conflicting camera directions across consecutive cuts without a reset beat.

## Prohibit

- Constant-velocity `linear` interpolation on camera or UI transforms.
- Generic cross-fade slide transitions that break spatial continuity.
- Unintended black bars or stretched aspect ratios.

## Exceptions

- Brief requests a literal full-frame compliance screenshot with zero crop.

## Trade-offs

| Choice | Gain | Cost |
|--------|------|------|
| Spring-damped camera rigs | Tactile, flagship kinetic feel | Demands tight timing alignment with SFX |
| Macro UI framing | Instant mobile readability | Hides surrounding chrome context |

## Capability Intent

| Visual decision | Logical capability |
|-----------------|-------------------|
| Spring dolly push | `visual.motion.push_in` → fallback `visual.reframe.static` |
| Lateral whip sweep | `visual.motion.pan` → fallback `visual.reframe.static` |
| 3D UI stage showcase | `graphics.ui_showcase.animate` → fallback `visual.reframe.static` |
| Hard match cut | `edit.cut` |

## Blueprint Mapping

- `assembly_plan.shots[].motion_spec.camera_rig`: selects `spring_dolly_in` | `orbit_reveal` | `whip_pan` | `match_cut` | `macro_cursor_focus`.
- `assembly_plan.shots[].reframe`: ensures full-bleed framing on footage clips.

## QA Signals

- Camera movement carries clear Perceptual Effect; zero linear drift, zero black bars.
- UI interactions remain legible at target delivery resolution.

## Reference Cases

**Macro Reveal:** `orbit_reveal` unveils `glass_browser_3d`, immediately chaining into `spring_dolly_in` and `macro_cursor_focus` on the primary action button.
