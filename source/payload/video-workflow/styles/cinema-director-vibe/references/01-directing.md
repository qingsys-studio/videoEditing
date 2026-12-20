# Directing

## Style Goal

Direct every product launch film around a concrete **visual metaphor** rather than literal feature enumeration. Eliminate standardized corporate PPT cadence by structuring four dramatic acts (`01_hook` → `02_reveal` → `03_feature_choreography` → `04_outro_cta`) with sharp fast-versus-slow rhythm contrast.

## Inherit from Common Craft

Consult `video-workflow/knowledge/editing-craft/directing-story.md` for beat architecture, narrative arc tension, and audience attention control.

## Style Defaults

- **Mandatory Metaphor-First Rule:** Every Beat MUST define an explicit `visual_metaphor` before selecting footage or motion graphics.
- **Four-Act Launch Structure:**
  - `01_hook`: 1.5–4s perceptual metaphor hook (chaos vs clarity, friction vs instant snap).
  - `02_reveal`: 3–6s architectural 3D stage reveal of the flagship product.
  - `03_feature_choreography`: 15–35s continuous macro interaction & feature evolution.
  - `04_outro_cta`: 3–5s geometric array freeze and decisive brand lock-up.
- **Rhythm Contrast:** Alternate rapid kinetic bursts with surgical 1.5–2.5s stillness holds on key product proofs.

## Prefer When

- Opening with a visceral visual metaphor (e.g., collapsing clutter into a single glowing command bar) instead of reading a tagline.
- Linking consecutive features through spatial continuity rather than disconnected bullet points.
- Giving one undeniable hero moment the longest uninterrupted hold in the film.

## Allow When

- Compressing `03_feature_choreography` to 2 hero capabilities for 15–30s teaser cuts.
- Placing a single bold kinetic headline over negative space during a silence drop before `02_reveal`.

## Avoid When

- Repeating the voiceover word-for-word as literal on-screen bullet lists.
- Treating every feature with identical duration and equal visual energy (flat PPT pacing).

## Prohibit

- Standardized slide-deck narration ("Feature 1... Feature 2... Feature 3...") without visual metaphor or spatial escalation.
- Unmotivated stock handshakes, generic office smiles, or decorative filler clips.

## Exceptions

- Brief explicitly mandates a legal disclaimer card or partner logo slate at the end of `04_outro_cta`.

## Trade-offs

| Choice | Gain | Cost |
|--------|------|------|
| Metaphor-first directing | Immediate emotional differentiation | Requires tighter creative planning in Blueprint |
| Fast/slow rhythm contrast | Keynote-grade drama | Less room for verbose feature lists |

## Capability Intent

| Directing decision | Logical capability |
|--------------------|-------------------|
| Curate hero product captures | `visual.select_asset` |
| Render metaphor & stage shots | `graphics.motion.render_clip` → fallback `visual.reframe.static` |
| Assemble four-act beat arc | `edit.cut` |

## Blueprint Mapping

- `beats[].narrative_function`: maps to `01_hook`, `02_reveal`, `03_feature_choreography`, `04_outro_cta`.
- `beats[].visual_intent` and `assembly_plan.shots[].motion_spec.visual_metaphor`: encode the concrete visual metaphor.

## QA Signals

- Every beat declares a distinct `visual_metaphor`.
- Zero slide-deck literalism; clear escalation from hook to reveal to array freeze.

## Reference Cases

**Hook Metaphor:** Instead of showing "Fast Search" text, depict scattered translucent cards snapping magnetically into one razor-sharp result row on a bass drop.
