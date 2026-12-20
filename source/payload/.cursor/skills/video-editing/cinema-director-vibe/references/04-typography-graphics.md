# Typography & Graphics

## Style Goal

Treat typography and 3D stage containers as primary architectural storytelling elements — bold kinetic headlines, sculptural UI stages, and intentional **caption-free** hero reveals rather than cluttered subtitle boxes.

## Inherit from Common Craft

Consult `video-workflow/knowledge/editing-craft/typography-graphics.md` for legibility physics, safe zones, and hierarchy discipline.

## Style Defaults

### Canonical Full-Frame 3D Spatial Stages (Zero Web-Card Templates)

| `stage_container` | Role | Typical Use |
|-------------------|------|-------------|
| `terrain_radar` | 3D wireframe topographic / radar scan mesh with HDR glowing contours | Aerospace / GIS / spatial simulation hooks & world-building |
| `trajectory_arc` | 3D glowing great-circle / Bezier flight arcs with particle streams & pulse rings | Routing, logistics, telemetry, network & global scale |
| `particle_metaphor` | 1,500+ additive 3D particle vortex / flow field / geometric morph | `01_hook` visual metaphor & energy convergence |
| `glass_browser_3d` / `spatial_screen` | Borderless WebGL 3D holographic screen plane with HDR rim & HUD telemetry leads | Full-frame UI showcase without browser chrome or web cards |
| `macro_magnifier` | Continuous 3D camera push-in to holographic screen with HUD target lock | Surgical interaction & telemetry proof |
| `device_mockup_float` | Floating 3D spatial display plane with dynamic parallax | Cross-device showcase |
| `kinetic_headline` | Full-frame spatial typography + live HUD telemetry readouts + 3D particle ring | High-impact statements & `04_outro_cta` |

- **Continuous Motion Discipline:** Every shot MUST maintain continuous 3D camera motion throughout its full duration — never freeze in a static "standing" pose.
- **Domain-Tailored 3D Metaphors:** Tailor 3D geometry to the product's domain (e.g., wireframe terrain + glowing flight arcs for aviation/GIS simulation; particle convergence for AI/data engines).
- **Typography Hierarchy:** Ultra-concise 2–5 word spatial headlines paired with hairline HUD telemetry rulers; yield to **caption-free** moments during `01_hook` and `04_outro_cta`.

## Prefer When

- Framing product screenshots inside `glass_browser_3d` or `device_mockup_float` instead of pasting raw flat rectangles.
- Keeping `01_hook` and `04_outro_cta` **caption-free** so `kinetic_headline` owns full visual authority.

## Allow When

- Enabling concise semantic narration captions during `03_feature_choreography` when Brief enables subtitles.

## Avoid When

- Overlaying long paragraph copy on top of active UI demonstrations.
- Stacking narration captions directly over oversized `kinetic_headline` frames.

## Prohibit

- SaaS landing-page web layouts ("top pill badge + centered browser mockup box + bottom two-column feature cards").
- Static camera "standing still" frames with zero continuous spatial motion.
- Flat unstyled PowerPoint bullet lists or generic clipart icons.
- Shrinking UI or text below mobile readability thresholds to cram extra copy.

## Exceptions

- Brief requires full-coverage accessibility captions throughout all four acts.

## Trade-offs

| Choice | Gain | Cost |
|--------|------|------|
| 3D stage containers | Flagship depth & brand authority | Relies on procedural motion renderer or fallback |
| Caption-free hero beats | Clean sculptural impact | Relies on headline + audio clarity |

## Capability Intent

| Typography / Graphics decision | Logical capability |
|--------------------------------|-------------------|
| Render procedural motion clips | `graphics.motion.render_clip` → fallback `visual.reframe.static` |
| Animate 3D UI stage showcases | `graphics.ui_showcase.animate` → fallback `visual.reframe.static` |
| Narration captions when enabled | `subtitle.segment.semantic`, `subtitle.render.basic` |
| Sparse headline/number highlight | `subtitle.style.keyword_emphasis` |

## Blueprint Mapping

- `assembly_plan.shots[].motion_spec.stage_container`: selects one of the 5 canonical containers.
- `assembly_plan.shots[].motion_spec.props`: passes concise `headline`, `subtext`, and real screenshot references.

## QA Signals

- Zero flat PPT slide aesthetics; every motion graphic declares a valid `stage_container`.
- Hero headlines remain razor-sharp and unobstructed.

## Reference Cases

**Feature Proof:** Screenshot mounted in `glass_browser_3d` paired with `macro_magnifier` highlighting a single 1-click button while narration captions stay concise in the lower safe band.
