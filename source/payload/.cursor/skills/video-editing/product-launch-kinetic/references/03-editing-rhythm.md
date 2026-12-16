# Editing Rhythm

## Style Goal

Create dramatic **rhythm contrast** between kinetic velocity and deliberate stillness across Micro, Beat, and Macro tiers — keeping viewers locked in from frame one to the final lock-up.

## Inherit from Common Craft

Consult `video-workflow/knowledge/editing-craft/editing-rhythm.md` for cut motivation, hold discipline, and cadence integrity.

## Style Defaults

| Tier | Scope | Governs |
|------|-------|---------|
| **Micro** | 0.2s–1.2s inside a shot | Spring snap timing, cursor click impact, whip-pan acceleration |
| **Beat** | 1.5s–4.5s narrative unit | Metaphor landing, single feature proof, contrast hold |
| **Macro** | Full 30s–60s launch arc | `01_hook` burst → `02_reveal` breath → `03_feature_choreography` build → `04_outro_cta` lock |

- **Cut Grammar:** Hard match cuts dominate (~85%+); short dissolve (`4–6 frames`) reserved strictly for atmospheric reset or finale decay.
- **Speed Ramping:** Compress routine UI loading or cursor travel via `visual.motion.speed_change` so zero dead frames linger.

## Prefer When

- Following a 3-shot rapid kinetic sequence (0.8s–1.2s each) with a 2.5s surgical macro hold.
- Landing major visual reveals directly on acoustic impact points or silence drops.

## Allow When

- Using a brief `cross_dissolve` entering `04_outro_cta` when light trails resolve into the final mark.

## Avoid When

- Cutting at uniform 3.0s intervals across the entire video (metronomic slideshow feel).
- Holding dead UI loading spinners or idle mouse hover.

## Prohibit

- Sluggish 6s+ static holds with no visual evolution or kinetic tension.
- Repetitive fade-to-black transitions between features.

## Exceptions

- Owner local intent requests an extended contemplative hold on a flagship hero render.

## Trade-offs

| Choice | Gain | Cost |
|--------|------|------|
| High rhythm contrast | Unforgettable keynote cadence | Tighter tolerance for timing drift |
| Speed-ramped captures | Zero wasted frames | Requires careful source-range trimming |

## Capability Intent

| Rhythm decision | Logical capability |
|-----------------|-------------------|
| Primary kinetic join | `edit.cut` |
| Rare atmospheric transition | `edit.transition.cross_dissolve` → fallback `edit.transition.basic` |
| Compress dead UI motion | `visual.motion.speed_change` |

## Blueprint Mapping

- `beats[].pacing`: `fast` | `medium-fast` | `medium` | `slow` (explicitly alternated for contrast).
- `assembly_plan.shots[].timeline_duration_sec`: encodes exact shot cadence.

## QA Signals

- Clear Micro-to-Macro escalation; measurable contrast between fast bursts and hero holds.
- Zero dead UI frames or monotonous slide-deck intervals.

## Reference Cases

**Hook-to-Reveal Drop:** Three 0.8s `whip_pan` clutter beats snap to a 0.3s acoustic vacuum, then `02_reveal` holds 3.0s on `orbit_reveal`.
