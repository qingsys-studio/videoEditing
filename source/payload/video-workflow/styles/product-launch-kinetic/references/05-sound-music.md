# Sound & Music

## Style Goal

Anchor every kinetic camera move and UI interaction in **tactile physical sound design** paired with an assertive, rhythm-forward soundtrack and strategic **Silence** drops.

## Inherit from Common Craft

Consult `video-workflow/knowledge/editing-craft/sound-music.md` for loudness hierarchy, mix balance, and intelligibility discipline.

## Style Defaults

### Tactile Physics SFX Mapping

| Visual / Motion Event | Required SFX Cue | Timing Anchor |
|-----------------------|------------------|---------------|
| `whip_pan` / fast camera sweep | `whoosh` | Centered on peak motion blur velocity |
| `macro_cursor_focus` / UI click | `ui_click` | Exact frame of button depression / state snap |
| `01_hook` impact / `02_reveal` hero drop | `bass_drop` | Frame 0 of reveal lock-in |
| Pre-reveal tension reset | `Silence` (0.2s–0.4s vacuum) | Immediately preceding `bass_drop` |

- **Voice Priority:** Narration remains crystal clear above music and SFX (`audio.music.level_under_voice` fallback when auto ducking is unavailable).
- **Music Energy:** Modern percussive electronic or minimal architectural pulse that accelerates into `03_feature_choreography` and decays cleanly at `04_outro_cta`.

## Prefer When

- Pairing every `whip_pan` with a crisp directional `whoosh` and every UI state change with a tactile `ui_click`.
- Cutting music to brief **Silence** (0.25s) right before the `02_reveal` `bass_drop`.

## Allow When

- Letting soundtrack percussion carry rhythmic impact when discrete SFX assets are unavailable (`audio.sfx.place` fallback to `audio.music.place`).

## Avoid When

- Stacking harsh synthetic risers over dense narration consonants.
- Letting background music run flat and monotonous without section contrast.

## Prohibit

- Clipping true peak ceilings or drowning narration intelligibility.
- Cartoonish comedy sound effects that undermine flagship product credibility.

## Exceptions

- Brief explicitly disables background music (`features.background_music: false`): preserve tactile SFX + voice cleanly.

## Trade-offs

| Choice | Gain | Cost |
|--------|------|------|
| Frame-accurate tactile SFX | Visceral physical polish | Requires explicit `sfx_cues` timing in Blueprint |
| Pre-reveal Silence vacuum | Massive reveal impact | Demands clean acoustic tail management |

## Capability Intent

| Sound decision | Logical capability |
|----------------|-------------------|
| Narration master track | `audio.voice.place` |
| Tactile SFX events (`whoosh`, `ui_click`, `bass_drop`) | `audio.sfx.place` → fallback `audio.music.place` |
| Music level under voice | `audio.music.duck` → fallback `audio.music.level_under_voice` |
| Launch soundtrack bed & fades | `audio.music.place`, `audio.music.crossfade` |

## Blueprint Mapping

- `assembly_plan.shots[].motion_spec.sfx_cues[]`: declares `{ type: "whoosh"|"ui_click"|"bass_drop", offset_sec, volume }`.
- `beats[].sound_music_intent`: marks `bass_drop`, `Silence` vacuum, or narration-priority zones.

## QA Signals

- Major kinetic transitions and clicks have matched acoustic feedback.
- Final mix meets loudness & true-peak ceilings with zero clipping.

## Reference Cases

**Reveal Vacuum:** Music cuts to 0.3s **Silence** at end of `01_hook`, then `bass_drop` hits synchronously with `orbit_reveal` of `glass_browser_3d`.
