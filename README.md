[English](README.md) | [简体中文](README.zh-CN.md)

# ArkCLI Film

A skill for short-drama development and editing, directing, storyboards, asset continuity, Ark Seedream/Seedance media production, video delivery, and policy-aware review.

## Features

- Screenplay writing and revision. Episode duration is configurable; 65–120 seconds is the default, and the agent asks whether to use it or a custom duration when the task does not specify one.
- Tagged screenplay body format (`[ACTION]`, `[DIALOGUE]`, `[PARENTHETICAL]`, `[TRANSITION]`) for searching and editing by line type.
- An asset library: text descriptions for characters, scenes, props (including costumes and machines), weapons, animals, actions, effects, and sounds, kept in sync with the screenplay's episodes and scenes and written to be used directly in Seedream/Seedance prompts.
- Director-led shot design and storyboard continuity.
- Screenplay diagnosis and revision, pre-generation shot checks, media-defect triage, and video delivery review.
- Seedream image and Seedance video request JSON, with reusable Ark CLI execution helpers.
- Policy-aware content review and cached official references for offline use.

Ark CLI is not required for writing, storyboarding, prompt preparation, or offline review. Install it only when you intend to submit real image or video generation requests.

## Install the skill

This repository root is the skill folder because it contains `SKILL.md`. Choose either a personal installation, available across your projects, or a project installation, available only in the current repository. Create the parent folder before cloning.

### Quick install with `npx skills`

The Skills CLI currently requires Node.js 22.20 or later. This is a prerequisite for the installer and is separate from the Ark CLI runtime requirement below. Install for the current project (run from the project root):

```bash
npx skills add RelinRan/arkcli-film --skill arkcli-film -a codex -a claude-code
```

For a personal installation shared across projects, add `-g`:

```bash
npx skills add RelinRan/arkcli-film --skill arkcli-film -g -a codex -a claude-code
```

The command targets both Codex and Claude Code. To install for only one, keep the corresponding `-a codex` or `-a claude-code` option. Start a new agent session after installation. See the [Skills CLI reference](https://github.com/vercel-labs/skills/blob/main/docs/commands.md) for current options.
### Codex

Personal installation:

```bash
mkdir -p "$HOME/.agents/skills"
git clone https://github.com/RelinRan/arkcli-film.git "$HOME/.agents/skills/arkcli-film"
```

Project installation, run from the project root:

```bash
mkdir -p .agents/skills
git clone https://github.com/RelinRan/arkcli-film.git .agents/skills/arkcli-film
```

On Windows PowerShell, the personal destination is `%USERPROFILE%\.agents\skills\arkcli-film`:

```powershell
New-Item -ItemType Directory -Force "$env:USERPROFILE\.agents\skills"
git clone https://github.com/RelinRan/arkcli-film.git "$env:USERPROFILE\.agents\skills\arkcli-film"
```

### Claude Code

Personal installation:

```bash
mkdir -p "$HOME/.claude/skills"
git clone https://github.com/RelinRan/arkcli-film.git "$HOME/.claude/skills/arkcli-film"
```

Project installation, run from the project root:

```bash
mkdir -p .claude/skills
git clone https://github.com/RelinRan/arkcli-film.git .claude/skills/arkcli-film
```

On Windows PowerShell, install Claude Code skills to `%USERPROFILE%\.claude\skills\arkcli-film`:

```powershell
New-Item -ItemType Directory -Force "$env:USERPROFILE\.claude\skills"
git clone https://github.com/RelinRan/arkcli-film.git "$env:USERPROFILE\.claude\skills\arkcli-film"
```

Start a new Codex or Claude Code session after installation so it can discover the skill. Keep the folder name `arkcli-film`.
## Ark CLI

Ark CLI is needed only for real Ark image or video generation. Writing, directing, prompt preparation, and offline review do not require it.

### Prerequisites

- Node.js 16 or later for Ark CLI; some newer Agent Plan integrations require Node.js 18 or later.
- npm.

### Install Ark CLI

Run in PowerShell or a terminal:

```bash
node --version
npm --version
npm install -g @volcengine/ark-cli@latest
arkcli --version
```

### Authenticate

```bash
arkcli auth login
arkcli auth status
```

On a remote machine without a browser, run `arkcli auth login --no-browser` and follow the terminal instructions.

### Check model availability

Before generation, check the models supported by the current CLI and the models enabled for the account. The defaults are Doubao Seedream 5.5 for images and Doubao Seedance 2.5 Flash for video; use the current callable model IDs.

### Preview requests offline

These commands validate and preview the request without calling Ark:

```bash
python scripts/ark_film_generate.py path/to/P001.md --kind image
python scripts/ark_film_generate.py path/to/storyboard/EP001-S001-001.md --kind video
```

### Submit a generation request

Review the request JSON, model, references, output location, and expected cost first. Add `--confirm` only when you authorize that specific generation:

```bash
python scripts/ark_film_generate.py path/to/P001.md --kind image --confirm
python scripts/ark_film_generate.py path/to/storyboard/EP001-S001-001.md --kind video --confirm
```

## Suggested project layout

```text
project/
├── novel/                 source novel and material
├── screenplay/            episode screenplays
├── settings/              the user's platform credentials and configuration (JSON)
├── storyboard/            shot-by-shot storyboard Markdown
├── assets/                eight asset description files (character, scene, weapons, props incl. costumes and machines, animals, actions, effects, sound)
├── reference/             reference images and relay frames
│   ├── characters/        character references
│   ├── scenes/            scene references
│   ├── weapons/           weapon references
│   ├── props/             prop references (incl. costumes and machines)
│   ├── animals/           animal references
│   └── relay/             relay frames
├── video/                 generated shot videos
├── publish/               release outputs: info.md plus Douyin/Hongguo covers
│   ├── info.md
│   ├── hong-guo-cover.png
│   └── dou-yin-cover.png
├── evidence/              the user's own listing materials (screenshots, copyright certificates, authorizations, filings)
├── editing/               the user's own editing projects (the agent does not write here)
├── official/              local official-document cache with sources.json
├── back/                   backups: original files kept before overwrite, replace, or delete
├── record/                 operation log: generations, changes, and reviews for traceability
├── music/                  the user's own music files for post-production editing
├── scripts/               helper scripts the project agent runs (Python, shell, HTML, and similar)
└── tones/                 fixed character voice samples and the tones.md ledger
```

`scripts/` holds every helper script the project agent runs (Python, shell, HTML, and similar); `official/` holds the project's local cache of official documentation; `evidence/` holds the user's own listing materials, such as operation screenshots, software copyright certificates, authorizations, and filing documents — the agent only checks the inventory and never generates or alters them; `settings/` holds the user's own platform credentials and configuration, mostly JSON such as the Ark API key or a CLI profile; the agent reads only the settings it needs and never writes key material into the conversation, records, prompts, or request JSON; `back/` holds backups taken before an existing file is overwritten, replaced, or deleted; `record/` logs each generation, change, file replacement or deletion, and review conclusion so problems can be traced quickly; `music/` holds the user's own music files for post-production editing and never enters generation prompts or request JSON. These are English defaults for new projects. For an existing project, follow its instructions and current asset locations; do not migrate existing assets without authorization. Projects that use the earlier category names (`scenes/`, `items/`, `machinery/`, and so on) follow their own instructions.

## What each workflow does

The complete rules for each workflow are in the matching document under `references/`. The project's own `AGENTS.md` and the user's current instructions take precedence over the defaults described here.

### Screenplay review

Review a script item by item with [references/review.md](references/review.md): general drama criteria cover theme, structure, characterization, conflict, dialogue and scenes, feasibility, and compliance, plus a per-topic pass over plot, theme, emotion, comedy, fights, action, characters, weapons, scenes, costumes, machinery, props, effects, and dialogue. Science-fiction scripts add criteria for the sci-fi premise, dramatic tension, thematic expression, audiovisual potential, and production feasibility. Findings cite the episode, scene, or line, propose the smallest fix, and note whether duration or storyboards are affected.

### Screenwriting

Develop a short-drama premise into a shootable episode structure, or revise an existing screenplay while preserving its story events. The screenplay uses a standard screenplay format: title and version, episode title, scene headings (interior/exterior, location, time), visible action, character names, line-by-line dialogue, and only the performance and transition cues that are needed.

Every line of the screenplay body starts with a fixed tag so that lines can be searched and edited by type. The whole script uses only four tags:

- **Scene heading**: no tag. It states the episode, scene number, interior or exterior, location, and time, for example `EP001-S001 外景·学校门口·清晨` (exterior, school gate, early morning).
- **`[ACTION]` action and environment**: describes what the audience can see and hear in the present tense. It does not state inner thoughts that cannot be shown.
- **`[DIALOGUE]` character dialogue**: on its own line, with the character name followed by the line.
- **`[PARENTHETICAL]` tone or action cue**: used only when necessary. It is written on its own line directly above the dialogue it applies to, as a short parenthetical, for example `[PARENTHETICAL]（低声）` (in a low voice).
- **`[TRANSITION]` transition cue**: such as "cut to" or "fade out". Written only when needed; not every scene requires one.

- **Development and episode breakdown**: For a new drama, define the genre, target audience, central conflict, and ending direction first, then structure the whole story and split it into episodes. Each episode states its goal, obstacle, key action, result or new information, and the hook it ends on.
- **Adaptation and revision**: When adapting a novel or an old draft, use a plot-coverage table to map every story beat to its episode and scene. Before revising, diagnose the problems, rank them by impact, and locate each one to an episode, scene, or line.
- **Duration**: Episode duration is set by the user or project; 65–120 seconds is the suggested default (not a hard limit, and it grows with the content), and the agent asks whether to use that default or a custom duration when the task leaves it open. Dialogue is estimated at natural speaking speed, with time allowed for action, reactions, and transitions, and the result is a per-scene timing plan. These are text estimates, not measured runtimes.
- **Fitting the content**: When the material does not fit, remove repeated information and reorder the pacing first; add episodes if it still does not fit. Story beats are not cut, dialogue is not sped up, and deaths, betrayals, or twists are not added for extra drama.
- **Continuity**: Track character goals, what each character knows, injuries, prop ownership, the timeline, and unresolved setups, and check each episode against the previous one before writing it.
- **Handoff**: The delivery notes which passages changed and why, what was preserved, and which facts the user still needs to decide.

See [references/screenplay.md](references/screenplay.md) (Chinese).

### Asset library

After the screenplay is complete and its story facts are locked, the director documents recurring visual and audio elements in the project's `assets/` folder. Each entry carries the detailed description required by its own file's model: Seedream reference-image descriptions for character, weapons, scene, props (including costumes and machines), and animals; Seedance video descriptions for actions, sound, and effects. A single asset file never mixes Seedream and Seedance descriptions. Descriptions are checked against current platform prompt rules and policy requirements.

| File | Contents |
|---|---|
| `character.md` | Leads, supporting roles, extras; appearance, age, special makeup |
| `scene.md` | Living rooms, alleys, abandoned factories, and so on; interior or exterior, day or night, dressing requirements |
| `props.md` | Props such as letters, phones, keys, and backpacks, plus costumes (everyday, battle-worn, wigs, wound makeup) and machines (cars, motorcycles, aircraft, mechanical creatures) |
| `weapons.md` | Performance props such as knives and guns; appearance, scenes of use, damage state |
| `animals.md` | Cats, dogs, pets, and so on |
| `actions.md` | Chases, falls, fights; participating characters, location, stunt-direction needs |
| `effects.md` | Sparks, smoke, breakage; practical or post-production |
| `sound.md` | Ambient and action sounds such as rain or explosions |

- **Category rules**: `character.md`, `weapons.md`, `scene.md`, `props.md`, and `animals.md` use Ark CLI Seedream specifications, attributes, and reference-image descriptions for characters, weapons, scenes, props (including costumes and machines), and animals. `actions.md` covers Seedance action and combat, `sound.md` covers sound, and `effects.md` covers effects. These are this skill's Markdown authoring conventions; see the [per-file requirements](references/assets.md#按文件确定模型与描述要求).
- **Entries**: each asset has one entry with its purpose, category and state, scene appearances, specifications, attributes, primary model's prompt description, and change notes. The description of the file's own model is required and must be detailed enough for its intended generation; the other model's description is never added to the same asset file. Storyboards reuse the visible features and state applicable to the current shot.
- **File encoding**: project Markdown, especially `assets/*.md`, uses UTF-8 without a BOM. Read each write back as strict UTF-8 and check the Chinese text. If literal question marks or garbled text appear, recover from an authoritative source or backup; re-encoding cannot restore text already replaced with `?`. See [references/assets.md](references/assets.md).
- For file-based authoring, stage the complete document in a UTF-8 source file and write it with `python scripts/write_utf8_markdown.py source.md assets/character.md`. The helper rejects invalid UTF-8, a BOM, replacement characters, and suspicious runs of question marks unless explicitly overridden.
- **Sync with the screenplay**: an entry's scene list matches the scene numbers in the screenplay's scene headings. When the screenplay adds a character, prop, or scene, or when an asset's appearance or state changes, the other side is updated in the same edit, and a two-way check is run before delivery.
- **Reference images**: the subfolders of `reference/` match the asset files of the same name, and each reference image is stored in the matching subfolder with its request JSON recorded as a ```json block inside the asset Markdown; no separate request .json file is kept. `relay/` holds only relay frames.
- **Music**: videos generated by Seedance do not include theme music or BGM. Music is not written into prompts or request JSON; it may be recorded only as a post-production suggestion in a separate section of `sound.md`.

See [references/assets.md](references/assets.md) (Chinese).

### Directing and storyboards

Whenever storyboard Markdown uses an asset from `assets/*.md`, its shot design and prompts must carry that asset's specifications, attributes, applicable state, and dedicated prompt description, following Ark CLI Seedream or Seedance rules for the actual image or video task. Each shot records the source and concrete description; a name, ID, or link alone is insufficient. Complete missing asset information before updating dependent shots. See [asset descriptions in storyboards](references/storyboard.md#分镜中的资产描述).

Turn screenplay beats into a shot plan that can be used directly for generation. Every shot serves a dramatic beat or delivers necessary spatial information.

- **Shot design**: Each shot records its episode, scene, and shot ID, duration, shot size, camera height and angle, opening composition, and the information the audience needs to see first. No camera movement is added when a static frame reads more clearly.
- **Staging**: The screen position, facing, eyeline, movement path, and prop ownership of every character are fixed before the camera is placed. Adjacent shots keep a consistent action axis and screen direction; an axis crossing or a change of direction needs an on-screen cause or a neutral shot that re-establishes the space.
- **Camera movement**: Every moving shot specifies its opening composition, the action that triggers the move, its path and direction, its ending composition, and how it settles. One dominant movement per shot; push-ins, pans, orbits, and cranes are not stacked in a single short shot.
- **Timing and transitions**: Shots are timed interval by interval from the actual performance and camera path, and actions that must happen in sequence get sequential time. Each cut states what motivates it, and sound from the same source stays continuous across it.
- **Handoffs between shots**: Choose the handoff task type with the required inputs in mind. Omni-reference with reference audio cannot be combined with `first_frame`/`last_frame`; use the approved tail as an ordinary reference image and prompt that image N is the opening frame, accepting weaker frame consistency, or use strict `first_frame` mode and add dialogue in post.

Timing is reviewed again after any shot change. See [references/storyboard.md](references/storyboard.md) and [references/camera-direction.md](references/camera-direction.md).

### Prompt design

Prepare image and video prompts from the actual story, approved character and asset references, and the cached Seedream/Seedance guidance.

- **Image layout**: every reference uses a 16:9 canvas (9:16 only for the tall-build animal combo board) with the watermark off. Characters use one three-view board (front | side | back in equal columns, feet on one baseline, 2K recommended); weapons use one single-object board (centered, long weapons spanning 70-80% of the width); scenes use one setting board per space with clear scene and background layers; props, including costumes and machines, into a simple single-object board or a complex multi-view board (costume boards show the garment laid flat or hanging, never a person wearing it); animals into a horizontal full-body board (16:9, 15% space ahead of the head, 10-15% behind the tail) or a tall-build combo board (9:16, full body on top, two detail cells below). 2K is the main resolution, 1.5K for simple props and simple weapons, with 5-10% margins.
- **Transformation states**: when a transformation or form-change state exists, assets add a separate entry and one extra reference image whose colors follow the pre-transformation baseline.
- **Character image prompts**: The project's visual baseline and character settings are read first, then the prompt is written for its purpose: model sheet, expression sheet, action sheet, costume detail, or video still. Appearance descriptions preserve the character's stable features and the applicable costume/state, and a prompt that uses reference images states what is referenced and what must stay unchanged.
- **Aspect ratio and resolution**: reference images default to the 16:9 board layout and video defaults to landscape 16:9 (9:16 for vertical projects); a vertical project must confirm whether the reference boards switch to 9:16 so the video is not cropped. Images default to at most 2.61 megapixels and video to 720p. These are defaults only: the user may choose any other ratio or resolution the current image/video models support, verified against the current model documentation and CLI schema before the request.
- **Image prompts**: describe composition, character or object identity, materials, lighting, and view requirements, with an aspect ratio that matches the target video.
- **Video prompts**: describe visible events in time order: performance, camera movement, the role of each reference asset, the speaker of each line, and location-based sound. A shot with dialogue must have dialogue audio; a shot without dialogue keeps ambient or action sound. Appearance and sound descriptions come from the asset library, and theme music and BGM are not added.
- **Pronunciation and voice**: Keep one approved, fixed-speaker voice sample per character in `$project/tones/character-name.mp3` and reuse it for every shot. Maintain `tones/tones.md` with `character | speaker_id | voice_spec | tone_path | note (source/version/confirmation)`; use `note` for sample source, version, and audition confirmation, not prompt binding or API fields. Prompts must match `voice_spec` and explicitly bind every spoken line to its character and audio index in `content` order, saying to use only the audio tone and not its content or dialogue. Add state-specific samples only when needed and approved, then reuse them by state rather than regenerating per shot. Submit samples as `audio_url` content with role `reference_audio` only when the selected model schema supports it.
- **Input eligibility and result retention**: Check reference media eligibility, source requirements, task ID lifetime, and output URL lifetime against the actual model and current Ark docs; do not assume a general rule from an offline snapshot. Query tasks and download generated files promptly instead of treating temporary URLs as an archive.
- **Frame handoff and audio**: First-frame/first-and-last-frame video tasks are mutually exclusive with omni-reference tasks containing reference audio. If both continuity and voice reference are required, pass the approved tail frame as an ordinary reference image and state “the first frame is image N,” accepting weaker first-frame consistency. For strict first-frame matching, use `first_frame` and produce dialogue in post. Verify audio count, duration, format, and size against the actual model ID, current Ark documentation, and schema before each generation; offline snapshots alone do not establish current limits.
- **Subtitles**: Seedance video must contain no generated or burned-in subtitles, dialogue text, titles, or other overlay text. Create subtitles separately in post from the locked screenplay.
- **Watermark**: image and video requests explicitly set `"watermark": false`; the image API defaults to watermarking, so the field is never omitted. Watermark stays on only when the user explicitly asks for it.
- **Request JSON**: each intended image and each shot keeps its native request JSON as a ```json block inside the matching Markdown; no separate request .json file is stored. It contains only fields accepted by the selected model's current API schema; local paths, voice IDs, review status, and other project notes stay out of the request body.
- **Policy check**: Finished prompts are checked against the policy references, and any non-compliant item is corrected before delivery.

Specifications and templates for character images are in [references/seedream-character-image-guide.md](references/seedream-character-image-guide.md) (Chinese).

### Policy review

Review screenplay text, dialogue, prompts, and planned media against the policy references bundled with the skill. The review identifies the specific content and potential issue, suggests a focused revision, and checks the revision again. It is a creative-risk screening step; it does not claim regulatory approval, filing, platform clearance, or publication eligibility.

The review uses the following standards:

- *Measures for the Administration of Micro-Drama Development* (National Radio and Television Administration Order No. 16, effective 2026-09-01): per episode, checks subject-matter treatment, production, review, and distribution responsibilities, and the filing and licensing requirements for each micro-drama category.
- *Measures for Labeling AI-Generated Synthetic Content* (Cyberspace Administration of China, Ministry of Industry and Information Technology, Ministry of Public Security, National Radio and Television Administration; effective 2025-09-01): checks explicit and implicit labels on AI-generated content and the responsibilities of generation and distribution; labels must not be removed, altered, forged, or concealed.
- *Detailed Rules for the Review of Online Short-Video Content (2021)* (China Netcasting Services Association): screens for glamorized illegal activity, violence and gore, pornography and vulgarity, harm to minors, discrimination, dangerous imitation, misinformation, infringement, and violations of public morality.
- *Operating Standards for Short-Drama Mini Programs* (Douyin Open Platform): applies only when distributing through a Douyin short-drama mini program; checks qualifications, content, safety, user rights, advertising and transactions, and complaint handling.

A concise summary of the review points is in [references/policy.md](references/policy.md) (Chinese). Offline copies of these documents are stored under `references/official/policies/`; source links and the retrieval date (2026-12-16) are in [references/official/sources.json](references/official/sources.json). Before distribution or platform submission, verify against the current official documents and the target platform's latest rules.

### Image generation and review

Images generated from asset Markdown are organized by category under `reference/`: `characters/`, `scenes/`, `weapons/`, `props/`, and `animals/`, matching the five Seedream asset files under `assets/` (costume and machine references live in `props/`); relay frames are kept under `reference/relay/`.

- One editable native request JSON is stored as a ```json block inside the image Markdown.
- The helper can preview a request offline or submit it to Ark once that specific generation is confirmed. Failed requests are not retried automatically, to avoid duplicate charges.
- Returned images are checked against the screenplay, storyboard, and asset entries: whether identity, costume, and prop ownership are correct, whether the composition fits the shot's purpose, and whether there are malformed limbs, structural defects, unrelated objects, or garbled text.
- Record the shot, failed acceptance criterion, and diagnosed cause in the corresponding Markdown. Update the single current prompt and related request fields; each new actual generation gets its own record table while earlier generation tables remain intact. Confirm that another remote call is within the current authorization; the Markdown request/response tables remain the traceability record, with no sibling `<base name>.response.json`.

### Video generation and review

One editable native request JSON is stored as a ```json block inside each storyboard shot Markdown.

- The video workflow carries forward approved scene and character references. Choose the task mode before handing off a tail frame: use a normal reference image in omni-reference mode when reference audio is needed, or use `first_frame` without reference audio for strict frame matching. The API returns tail frames as JPEG; re-encode as real PNG for relay storage.
- Select fields such as `generate_audio` and `return_last_frame` according to each shot's audio and handoff needs. Set them only when the current schema supports them and the shot requires them; they are not mandatory for every shot.
- After submission, the recorded task ID is polled until the task reaches a final state. If a request times out or its status is unknown, the task is queried instead of resubmitted, and failed tasks are not retried automatically, to avoid duplicate charges.
- Returned video is checked against the shot plan: event order, camera movement, character facing and lip movement, dialogue ownership and pronunciation, continuity of actions and props, scene lighting, and visual defects. A missing relay frame, one that cannot be decoded, or one that does not match the next shot's handoff state is marked as not passed.
- Keep exactly one current prompt section in each image/video Markdown file; update it in place when the user revises the prompt. Give each actual generation its own table recording the complete Ark request, Ark response, request hash, task ID, and status. The executor uses an HTML table for multiline JSON so newlines and pipe characters do not break the record. Update that table during asynchronous polling. Resolve active or unknown tasks by task ID before proceeding. Pass `--record-md` when the corresponding Markdown file is not adjacent to the request JSON. Identical completed request hashes are blocked; pass `--regenerate` only when a repeat paid call is intended.

### Video delivery and post-production handover

A Seedance video is delivered as soon as it is saved under `$project/video/`: named by shot ID, consistent with its Markdown record, and counted only when Ark actually returned it and the download finished. Editing is entirely the user's job in their own video software; the agent does not cut, subtitle, mix, color, or export a master. It hands over the `video/` media, screenplay, storyboard, assets, voice ledger, music suggestions, and optional text materials such as a shot list, duration totals, and subtitle text. Do not use editing to conceal story or generation defects. If new media is necessary, identify the cause, change only the relevant input, and obtain authorization for that generation. See [references/post-production.md](references/post-production.md).

### Creator center and covers

When preparing listing information and cover images for a platform's creator center:

- `publish/` holds release-related outputs: today the Douyin and Hongguo covers that meet creator-center listing requirements, plus `publish/info.md`. Listing evidence such as operation screenshots or copyright certificates belongs in `evidence/`.
- `publish/info.md` holds the work information. The title is limited to 20 characters and the description to 200; both counts are checked on output.
- Covers are stored alongside it: `publish/hong-guo-cover.png` for Hongguo (红果), which requires a 7:10 aspect ratio and at least 350×500 pixels; `publish/dou-yin-cover.png` for Douyin, which requires 2:3 and at least 480×720. Both allow files up to 5 MB in JPG/JPEG or PNG, and Hongguo also accepts BMP.
- Actual resolution, aspect ratio, format, and file size are each checked; a near-match is not reported as meeting the specification. Cover copy and imagery also go through the policy and copyright screening.

See [references/deliverables.md](references/deliverables.md) (Chinese).

### Typical production flow

1. Complete and lock the screenplay, story facts, and episode duration.
2. Have the director write the required asset Markdown from the locked screenplay and current platform prompt rules. Each file carries only its own model's detailed description (Seedream for character, weapons, scene, props, animals; Seedance for actions, sound, effects). When an asset or storyboard file already exists, ask before reusing, replacing, or deleting it.
3. Generate reference images from the asset Markdown, review them, and mark approved images as the visual baselines for video.
4. Generate each character's fixed voice sample MP3 from the asset voice description using an Ark-supported TTS model enabled for the current identity; verify its current model ID and schema first; review the sample and register the character-to-file binding, speaker information, and stable voice description in `tones/tones.md`.
5. After the references and voice bindings are approved, write the shot-by-shot storyboard Markdown from the screenplay and assets. Make each Seedance prompt detailed, temporally ordered, executable within the shot duration, and compliant with current prompt rules and policy requirements.
6. Once reference images, voice bindings, and storyboard are complete, cross-check IDs, states, source lines, reference bindings, audio order, handoff mode, and current model input eligibility.
7. Preview offline and complete the hit-rate preflight for current model schema, inputs, continuity, timing, policy, and open issues. Fix hard blockers before submission.
8. Confirm each specific generation, inspect the actual media, and make the smallest root-cause revision. Keep one current prompt and one table per generation in each Markdown record.
9. Deliver the approved shot videos to `$project/video/` and hand over the screenplay, storyboard, assets, and voice ledger; the user performs all editing in their own video software.

Do not start a dependent stage before its inputs are complete and approved. When an upstream fact or asset changes, update its source document and recheck all affected references, voice bindings, and storyboard prompts before video generation.

## License and third-party material

This repository uses the MIT License. It covers original repository material. Cached vendor documentation, government policy texts, and other third-party materials remain subject to their respective copyright and license terms.

### Tagged-script handoff

Tags apply to story paragraphs, not headings or review tables. Remove them before model/TTS input while retaining the original lines and cues. A scene can have multiple uniquely numbered shots. Asset entries map stable identities and applicable states to all episode/scene appearances; update both directions with affected timing. Reuse visible current-state features rather than whole documents or conflicting states. Music suggestions remain separate and are never submitted to generate theme music or BGM. See [assets.md](references/assets.md) and [screenplay.md](references/screenplay.md).

## References

Official documents are read from local Markdown caches first, so the same pages are not fetched again: when a document is missing, fetch it through the Ark CLI docs command or a known official URL, save it as `.md`, and then cite it; when a cache exists, check its recorded retrieval date and refresh anything older than one month. Skill-level caches live in `references/official/`; caches a project agent needs live in `$project/official/`. Each records source URLs, retrieval dates, and file status in its own `sources.json`.

| Resource | Description |
|---|---|
| [Ark CLI documentation](https://docs.volcengine.com/docs/ark/ark-cli?lang=zh) | Ark CLI installation, authentication, and commands. Offline snapshot: `references/official/ark-cli.md`. |
| [Ark chat and generation](https://docs.volcengine.com/docs/ark/chat-and-generation?lang=zh) | General Ark chat, generation, and CLI usage. Offline snapshot: `references/official/chat-and-generation.md`. |
| [Seedream 5.5 documentation](https://docs.volcengine.com/docs/ark/seedream-5-5?lang=en) | Seedream model capabilities and usage. Offline snapshot: `references/official/seedream-5-5.md`. |
| [Image generation API](https://docs.volcengine.com/docs/ark/image-generation-api?lang=zh) | Image generation request fields and API constraints. Offline snapshot: `references/official/image-generation-api.md`. |
| [Seedance 2.5 documentation](https://docs.volcengine.com/docs/ark/seedance-2-5?lang=zh) | Seedance 2.5 video generation, inputs, tasks, and Draft mode (Draft is not supported by 2.5 Flash). Offline snapshot: `references/official/seedance-2-5.md`. |
| [Seedance 2.5 prompt guide](https://docs.volcengine.com/docs/ark/seedance-2-5-prompt-guide?lang=zh) | Video prompt structure and creative guidance. Offline snapshot: `references/official/seedance-2-5-prompt-guide.md`. |
| [Create video generation task API](https://docs.volcengine.com/docs/ark/create-video-generation-task-api?lang=zh) | Request fields and structure for creating video tasks. Offline snapshot: `references/official/create-video-generation-task-api.md`. |
| [Tone ledger template](references/templates/tones.md) | Copy to each project's `tones/tones.md` and record each character's `speaker_id`, stable `voice_spec`, sample path, and optional maintenance note. |
| [Get video generation task API](https://docs.volcengine.com/docs/ark/get-video-generation-task-api?lang=zh) | Querying asynchronous task status and results. Offline snapshot: `references/official/get-video-generation-task-api.md`. |
| [Seedream prompt manual](https://jimeng.jianying.com/tutorials/seedream-5-5/) | Seedream prompt-writing and image-generation guidance. Offline copy: `references/official/seedream-prompt-manual.html`. |
| [Micro-drama development measures (2026)](https://www.nrta.gov.cn/art/2026/7/31/art_1588_73827.html) | Requirements related to micro-drama development and distribution. Offline copy: `references/official/policies/policy-microdrama-2026.html`. |
| [AI-generated synthetic content labeling measures](https://www.nrta.gov.cn/art/2025/3/14/art_113_70340.html) | Labeling requirements for AI-generated and synthetic content. Offline copy: `references/official/policies/policy-ai-label-2025.html`. |
| [Online short-video content review rules (2021)](https://www.nrta.gov.cn/art/2021/12/15/art_110_59299.html) | Content review reference for online short videos. Offline copy: `references/official/policies/policy-shortvideo-2021.html`. |
| [Douyin short-drama mini-program rules](https://partner.open-douyin.com/docs/resource/zh-CN/mini-app/operation/industry-norm/1/short-drama-app-operation) | Operating rules for short dramas distributed through Douyin mini-programs. Offline copy: `references/official/policies/douyin-miniapp-short-drama.html`. |
| [zenstory-ai/drama-skills (GitHub)](https://github.com/zenstory-ai/drama-skills) | Reference project for writing, breakdown, review, and storyboard methods; this skill paraphrases its methods. License and cached-file records: `references/official/drama-skills-sources.md` and `references/official/drama-skills-LICENSE.txt`. |

Ark and policy snapshots were retrieved on **2026-12-16**; verify the current official versions before use. Third-party materials remain subject to their own terms. The repository MIT License applies only to material covered by that license.
