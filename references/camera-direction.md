# Camera Direction System

Use this workflow whenever writing, revising, or reviewing a storyboard or Seedance shot prompt. Camera choices must clarify story information, character relationships, action geography, and emotional change. Do not add movement merely for visual activity.

This is the skill’s own directing workflow. For video prompts and camera language, consult Ark’s official documentation for the exact selected Seedance model, version, and task mode. Seedream documentation governs image prompts and image-generation capabilities. Verify each modality’s generation capabilities and limits against its exact model/version/task documentation and API schema. See [storyboard.md](storyboard.md).

## Quality baseline: classical Hollywood continuity directing

- Set the audience's point of view and information priority for each beat. Decide whose choice, reaction, or discovery the audience needs to see, and when.
- Block the performance before placing the camera. Establish geography when needed, then choose the minimum coverage that makes the action and emotional turn readable. A wide shot can establish distance or power, an insert can reveal evidence, and a close-up should earn its place with a readable decision or reaction.
- Motivate reframing, camera moves, and cuts with performance, information, action, or sound. Preserve the axis, eyelines, and action phase across cuts; break continuity deliberately only when the audience can still follow the scene or the disorientation is intended by the project.
- Review the shot in sequence: what would the audience miss if this shot were removed, and does the next shot follow from the actual ending state? This is a creative quality baseline, not a mandatory shot list, an editing service, or a Seedance API rule.

## 1. Read the scene before choosing shots

For each scene, identify:
- Dramatic purpose: what changes by the end of the scene, and what the audience must learn, feel, or anticipate.
- Beat map: setup, trigger, response, decision, action, consequence, and hook. Keep only beats present in the script; do not invent plot facts to justify a shot.
- Information priority: the one visual fact that must read first, then secondary details.
- Performance state: each character's objective, emotional turn, physical limits, and who has control at each beat.
- Production constraints: runtime, references actually available, location continuity, dialogue/audio rules, and model-supported request fields.

Choose a camera move only when it reveals, withholds, follows, contrasts, or changes the audience's relationship to a beat. If a static frame communicates more clearly, hold the frame.

## 2. Build a spatial plan

Before timing the shot, define a stable screen map:
- Establish the location, entrance/exit paths, obstacles, height differences, and important props.
- Mark each character's screen position, facing, eyeline target, and intended movement path.
- Establish the action axis between interacting characters or along the main movement. Keep camera coverage on a consistent side of the axis unless a motivated on-screen move visibly crosses it or a neutral transition re-establishes geography.
- Track screen direction. A character moving left-to-right should not reverse direction between adjacent views without a shown turn, camera crossing, or clear geographic re-establishment.
- Keep eyelines and shot/reverse-shot angles compatible. State who looks at whom; do not let a listener appear to speak another character's line.
- For complex groups, block positions by screen zone and depth plane. Preserve recognizable silhouettes, clothing, props, and separation.

A camera move cannot repair unclear blocking. Simplify the blocking first.

## 3. Select shot size and angle by purpose

Pick the minimum coverage that communicates the beat:
- Extreme wide/wide: geography, scale, isolation, approach, escape, or the relation between a person and a large environment.
- Full/medium-wide: body action, entrances, exits, stance, and prop handling.
- Medium: interaction, controlled gesture, dialogue with visible body orientation.
- Close-up: a readable decision, emotional change, or a specific action detail.
- Extreme close-up/insert: a plot-relevant control, wound, object state, or small visual clue. Use only when the viewer must inspect it.

For each setup, specify camera height and angle only if they affect meaning or readability: eye-level for neutral exchange; high/low angle for a deliberate power or vulnerability relation; overhead for a legible spatial pattern; ground-level for a motivated scale or movement view. Avoid arbitrary Dutch angles, excessive low angles, and repeated close-ups without new information.

If a shot changes scale, state the start and end framing and the reason the change occurs. Avoid calling a framing change a zoom if the camera physically moves, and avoid combining incompatible lens/camera instructions.

## 4. Design camera movement as a motivated path

For each moving setup, write five things:
1. Start: framing, camera position/height, subject placement, and what is visible.
2. Trigger: the exact character action, reveal, or sound that starts the move.
3. Path: one primary camera action (pan, tilt, dolly/truck, crane, orbit, handheld follow, or a clearly described combination), its direction, and what it follows or reveals.
4. End: final framing, subject placement, and the new information or relationship now visible.
5. Settle: whether the camera stops, holds, or continues into the next beat.

Use one dominant movement per shot. Add a secondary movement only when it is physically compatible and narratively necessary. Describe direction in scene coordinates or relative to a fixed landmark; do not rely on ambiguous phrases such as “move dramatically.”

Movement vocabulary:
- Pan/tilt: rotate from a fixed camera position to follow or reveal across the frame.
- Dolly/truck: translate the camera toward/away from or laterally alongside a subject; preserve the intended screen geography.
- Crane: change camera height and position along a controlled vertical/arc path.
- Orbit: move around a subject with a stated arc and stable subject relation; do not rotate around a talking character in a way that makes face, eyeline, or lip-sync ambiguous.
- Follow/track: travel with a subject at a stated distance and direction; keep feet, obstacles, and movement readable.
- Handheld: use only for a motivated point of view or physical instability; define restrained intensity and keep the action legible.
- Zoom: change focal length from a fixed position; use sparingly and distinguish it from physical camera travel.
- Rack focus: shift attention between visible depth planes while the camera stays still; identify the near and far subjects and the focus cue.

Do not stack “push in, orbit, crane up, whip pan, and zoom” into one short shot. Do not request impossible camera paths through solid objects or through a person. Avoid uncontrolled shake, random reframing, and rapid movement that hides the story action.

## 5. Tie camera to performance and action

Block the actor first, then make camera movement support the performance:
- Specify body orientation, facing, eyeline, hand/prop use, and action completion. Head and neck remain within natural range; a turn to address someone begins with the shoulders and torso as appropriate.
- Keep the speaker's face and mouth readable during dialogue when the scene requires visible speech. For an off-screen line, name the off-screen source and preserve the visible listener's reaction without false lip movement.
- For two or more people, bind every line and action to a named character and screen position. Do not let a camera move swap identities, clothing, props, or speaking ownership.
- During combat or fast action, define who initiates, the target, contact or near miss, reaction, recovery, and resulting positions. Use screen direction and clear landmarks. Prefer readable action beats over a blur of cuts or camera movement.
- Do not use camera movement to conceal continuity errors, extra limbs, backward locomotion, disappearing props, or physically impossible movement.

## 6. Time the shot and its internal beats

Time every shot from the actual performance and camera path, not from a desired template. For each shot, create continuous intervals with no unexplained gaps or overlaps. Include:
- movement lead-in and camera start;
- action and reaction, including impact, recovery, and readable pauses;
- dialogue at natural delivery speed, with the correct speaker and any required pronunciation guidance;
- camera travel, reveal, focus change, and settling time;
- time for the audience to recognize critical text, symbols, or visual evidence;
- room tone and action sound through pauses, subject to project audio rules.

Parallelize only events that can visibly and physically occur together. Sequential actions must receive sequential time. Never solve a duration mismatch by rushing dialogue, accelerating character movement, cutting off an emotional beat, or hiding a required reveal. Recalculate the shot and episode duration after any change. The episode must satisfy the duration selected by the user or project. If unspecified, default to 65–120 seconds and ask whether to use that default or a custom duration before episode breakdown. Report if the script cannot fit without changing story content.

## 7. Design edits and transitions

For each cut or transition, state the visual or sound cue that motivates it and verify the resulting geography:
- Cut on action when it preserves movement direction and action phase.
- Use a reaction cut when the reaction adds information.
- Use a match on shape, motion, light, or sound only when the relation is intentional and understandable.
- Use a wide or neutral view to re-establish space after a motivated axis crossing or confusing movement.
- Do not add a transition effect unless it is specified, supported, and story-relevant.
- Preserve sound continuity across cuts when the same physical source continues. Follow project-specific restrictions on music and non-diegetic sound.

Storyboards are written in parallel with reference images and voice samples, so at design time the handoff frame does not exist yet. For same-location adjacent Seedance shots, record the relay relation in the shot design ("接 <previous shot ID> 尾帧") and keep the request item at its agreed path (`@reference/frames/<previous shot ID>-L.png`), marked as pending. Before submitting the later shot, wait until the previous shot's video has passed review and its returned last frame has been saved, then verify the path and the picture and design the next camera move from that exact composition. Keep character positions, scale, facing, prop state, lighting, and camera orientation consistent. If the planned move cannot plausibly start from the handoff frame, revise the shot or document a justified scene/time discontinuity; never imply a nonexistent frame exists.

## 8. Convert the plan into Seedance-ready instructions

Keep the storyboard/camera plan detailed enough for production, but make the generation prompt concise and executable. Order the prompt by visible time:
- identify the actual reference subjects/materials and their roles;
- establish the scene and opening composition;
- describe the causal action and performance;
- give the camera start, trigger, single dominant path, and end composition;
- specify relevant light, physical scale, and diegetic sound;
- include negative constraints only when they prevent a likely error.

Do not include unsupported API parameters in the prompt JSON. Keep project-only notes such as approval state, local file paths, voice binding IDs, review status, and timing diagnostics outside the native API request fields unless the current schema explicitly supports them. Prompt optimizers may suggest wording, but the director must verify story, references, spatial continuity, camera feasibility, duration, dialogue ownership, and model schema.

## 9. Required shot record

Each storyboard shot must record:
- episode / scene / shot ID and duration;
- dramatic beat and audience information priority;
- shot size, camera height/angle, and opening composition;
- character screen positions, facing, eyelines, paths, and prop ownership;
- camera movement: trigger, path/direction, end composition, and settle/hold;
- visible action and performance in time order;
- dialogue speaker, exact line, delivery window, and pronunciation aid when needed;
- diegetic environment/action sound and its source;
- cut/transition cue and continuity handoff state;
- references used and whether the opening/ending frame is real, generated, approved, or pending.

## 10. Director's self-review

Before delivery, check each item and revise failures:
- Does every shot serve a dramatic beat or deliver necessary geography/information?
- Can a reader draw where each person and important object is at the start and end?
- Is the action axis, screen direction, eyeline, and facing consistent or visibly re-established?
- Is every camera move motivated, physically possible, and limited to a readable path?
- Are start, trigger, path, end, and settle specified for every moving camera?
- Can dialogue, lip-sync, gesture, action, and camera timing all fit at natural speed?
- Are cuts and same-scene handoffs executable from the real prior frame?
- Are continuity, sound, model reference roles, and supported API fields correct?
- Does the episode duration fit the user- or project-selected duration, using the 65–120 second default only when no duration was specified, without losing plot beats?

Record unresolved media-dependent items as pending review. Text review alone does not establish that generated camera motion, performance, sound, or continuity passed media inspection.
