---
name: cinema-director-vibe
display_name: 电影工业 · 导演视听大片
description: Cinema-grade directorial workflow built on Director's Treatment, continuous Infinite Canvas camera swoops, optical motion blur, rack focus, split-screen AR scan overlays, and deterministic Direction-to-Code compilation.
---

# Cinema Director Vibe — L2 Style

**Skill ID:** `cinema-director-vibe`  
**Canonical name:** 电影工业 · 导演视听大片  
**Type:** Complete Cinema Style (treatment + audiovisual shot list + optical physics + Direction-to-Code)

Architecture: `docs/08-l2-style-contract-aesthetic-intelligence.md`

---

## Style Identity

**Core feeling:** A true cinema-grade Vibe-Motion film — continuous spatial camera choreography, velocity-driven optical motion blur, rack focus, foreground parallax occlusion, and split-screen reality-vs-code scans. Zero slide-deck flipping.

**Audience experience:** Immersive spatial continuity where the camera physically dives across an infinite formula/story desk, slices reality open with AR scan beams, and lands on unforgettable visual metaphors.

**Four-Stage Cinema Directing Arc:**

1. **`01_treatment_hook`** — Director's Opening Hook (`studio_pbr_showcase` or `split_scan_ar`): open with optical rack focus (`blur_to_sharp`) and a strong visual motif.
2. **`02_infinite_canvas_dive`** — Continuous Infinite Canvas Swoop (`infinite_canvas`): arrange 3–5 related visuals, notes, and curves on one continuous 2.5D desk and fly the camera across them with motion blur instead of flipping isolated slides.
3. **`03_reality_scan_deconstruct`** — Split-Screen AR Scan (`split_scan_ar`) & 3D Metaphor: sweep a luminous scan line across real visuals to reveal wireframe depth tags and live code layers, alternating with J-Cut / Match Cut transitions.
4. **`04_cinematic_resolve`** — Iconic Optical Lock-up (`studio_pbr_showcase` / `kinetic_type`): pull back with deliberate rhythm contrast and acoustic decay.

**Format / duration:** Defined by **Production Brief** (`format.*`, `format.target_duration_seconds`). Adapts framing and stage geometry to 9:16 vertical or 16:9 widescreen.

See `style-profile.yaml` for structured taste coordinates.

---

## Applicability & Exclusions

| Suitable | Not suitable |
|----------|----------------|
| Software / AI / SaaS product launches | Everyday observational vlogs |
| Hardware feature showcases & teasers | Long-form interviews or talking-head essays |
| High-impact brand & release announcements | Unscripted documentary footage |

---

## Authority Model

| Layer | Role |
|-------|------|
| **This Style** | WHAT / WHEN / WHY |
| **style-profile.yaml** | Taste coordinates & contrast bias |
| **capability-policy.yaml** | L2 → L1 logical capability policy & fallback chain |
| **Common Craft** | `video-workflow/knowledge/editing-craft/` |
| **Owner Author Intent** | `Brief.content.author_intent` (sole Owner authority) |
| **Creative Direction** | `editing.creative_direction` (optional refinements) |
| **L1 / Runtime** | HOW |

---

## Blueprint Requirement

L3 **MUST** produce **Edit Blueprint** (beat-first) before Edit.

- Template: `video-workflow/templates/edit-blueprint.yaml`
- Runtime: `video-workflow/production/edit-blueprint.yaml`
- Every beat **MUST** define a concrete `visual_metaphor` before selecting footage or motion graphics.
- Motion graphic shots **MUST** specify `motion_spec` (`template_id`, `visual_metaphor`, `stage_container`, `camera_rig`, `lookdev_preset`, `props`, and optional `sfx_cues[]`).

---

## Capability Policy Relationship

Load `capability-policy.yaml` during Plan / Capability Resolution.

- REQUIRED missing → BLOCK / review
- PREFERRED missing → Style-defined fallback with explicit `degradation_level`
- OPTIONAL missing → omit

L1 vocabulary: `video-workflow/capabilities/logical-capability-vocabulary.yaml`

---

## Reference Loading Order

1. `style-profile.yaml`
2. `capability-policy.yaml`
3. `references/01-directing.md`
4. `references/02-visual-language.md`
5. `references/03-editing-rhythm.md`
6. `references/04-typography-graphics.md`
7. `references/05-sound-music.md`
8. `references/06-color-look-effects.md`
9. `references/07-taste.md`
10. `references/08-qa.md`

Common Craft may be consulted; **Craft does not override Style**.

---

## QA Relationship

| Layer | Source |
|-------|--------|
| Universal Technical QA | L3 + Common Craft structural rules |
| Common Aesthetic QA | `editing-craft/aesthetic-qa.md` |
| **Style Fidelity QA** | `references/08-qa.md` |

---

## Runtime Independence

Expressed in editorial, motion-design, and logical capability terms only — no NLE API or runtime script bindings in this Skill.
