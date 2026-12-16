---
name: product-launch-kinetic
display_name: 产品宣发 · 动力学视觉
description: High-energy kinetic product launch editing strategy built around visual metaphors, continuous 3D stage choreography, spring-driven camera moves, tactile physical sound design, and cinematic lookdev.
---

# Product Launch Kinetic — L2 Style

**Skill ID:** `product-launch-kinetic`  
**Canonical name:** 产品宣发 · 动力学视觉  
**Type:** Complete Style (directing + visual metaphor + motion choreography + sound + lookdev)

Architecture: `docs/08-l2-style-contract-aesthetic-intelligence.md`

---

## Style Identity

**Core feeling:** A flagship product keynote film — tactile, architectural, high-contrast, and kinetically alive. Never a flat corporate slideshow or standardized PPT deck.

**Audience experience:** Immediate sensory hook, unmistakable product superiority, rhythmic contrast between high-velocity transitions and surgical macro stillness.

**Four-Act Narrative Arc:**

1. **`01_hook`** — Visual Metaphor Hook: open with a concrete perceptual metaphor (never literal feature reading) paired with a tactile bass/impact anchor.
2. **`02_reveal`** — 3D Stage Reveal: unveil the product inside an architectural 3D container (`glass_browser_3d` or `device_mockup_float`) via spring-damped orbit or dolly.
3. **`03_feature_choreography`** — Macro Interaction & Continuous Camera Evolution: demonstrate 2–4 core workflows through continuous space (`spring_dolly_in`, `whip_pan`, `match_cut`, `macro_cursor_focus`), never disconnected slide fades.
4. **`04_outro_cta`** — Array Freeze & Signature CTA: pull back to a decisive geometric array or iconic mark lock-up with clean acoustic decay.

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
