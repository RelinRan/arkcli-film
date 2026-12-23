[English](README.md) | [简体中文](README.zh-CN.md)

# ArkCLI Film

A skill for short-drama development and editing, directing, storyboards, asset continuity, character voices (TTS), Ark Seedream/Seedance media production, video delivery, and policy-aware review.

## Features

- Screenplay writing and revision. Episode duration is configurable; 65–120 seconds is the default, and the agent asks whether to use it or a custom duration when the task does not specify one.
- Tagged screenplay body format (`[ACTION]`, `[DIALOGUE]`, `[PARENTHETICAL]`, `[TRANSITION]`) for searching and editing by line type.
- An asset library: text descriptions for characters, scenes, props (including costumes and machines), weapons, animals, actions, effects, and sounds, kept in sync with the screenplay's episodes and scenes and written to be used directly in Seedream/Seedance prompts.
- Once the screenplay and the asset Markdown are locked, reference images, character voice samples, and storyboards are produced in parallel and checked together at a "convergence gate" before any video is submitted.
- Director-led shot design and storyboard continuity.
- Screenplay diagnosis and revision, pre-generation shot checks, media-defect triage, and video delivery review.
- Request Markdown templates for Seedream images, Seedance video, and Ark TTS voice samples, with reusable Ark CLI helpers (offline preview, client preview, authorized submission, task recovery).
- Policy-aware content review and cached official references for offline use.

Ark CLI is not required for writing, storyboarding, prompt preparation, or offline review. Install it only when you intend to submit real image, video, or speech generation requests.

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

Ark CLI is needed only for real Ark image, video, or speech generation. Writing, directing, prompt preparation, and offline review do not require it.

### Prerequisites

- Node.js 16 or later for Ark CLI; some newer Agent Plan integrations require Node.js 18 or later.
- npm.
- The helper scripts need Python 3.9 or later. Pillow (`pip install pillow`) is needed only when a video request sets `return_last_frame=true`, to convert the returned tail frame to PNG.
- On Windows the scripts call the real `arkcli-windows-*.exe` behind `arkcli.cmd`. If it cannot be found automatically, point the `ARKCLI_FILM_CLI` environment variable at that executable.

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

### List and select models

There is no built-in default model. Before the first generation in a project, run the read-only listing (official catalog × the account's activation state × callable resources and endpoint status, reporting the CLI version, query time and failed steps) and give it to the user, then record the user's choices in the project. Public availability does not mean the account has activated a model.

```bash
python scripts/ark_film_models.py list
python scripts/ark_film_models.py select --video <callable ID> --image <callable ID> --tts <TTS model>
python scripts/ark_film_models.py show
```

Each option can repeat: the first value is the default, the others are allowed. The request JSON `model` must be one of the recorded callable IDs; the executor, the preflight and the voice script pass only those, on the profile each was verified on. Models that the listing puts in other groups (not activated, retiring, shut down, unverified) are reported as such and never substituted. See [references/models.md](references/models.md) (Chinese).

### Project preflight

Copy `ark_film_preflight.py`, `ark_film_generate.py`, `ark_film_voice.py`, and `ark_film_models.py` into the project's `scripts/` directory. Run the read-only checker for the whole project or just the shot being submitted. New video submissions automatically check the current shot before contacting Ark or writing a generation record, including that the request's video model is one the user selected for the project. Asset creation and storyboard writing remain parallel, and existing-task recovery stays available.

```bash
python scripts/ark_film_preflight.py .
python scripts/ark_film_preflight.py . --shot storyboard/EP001-S001-001.md --json
```

A passing result still requires manual media review, current model/schema checks, and authorization for the specific generation. See [references/preflight.md](references/preflight.md) for custom paths, supported Markdown conventions, and limitations.

### Preview requests offline

Each request JSON is kept as a `json` block inside its own Markdown (the image-prompt Markdown and the `## 请求 JSON` section of each storyboard shot). These commands validate the request locally and report the route; they do not call the Ark CLI:

```bash
python scripts/ark_film_generate.py reference/characters/C01.md --kind image
python scripts/ark_film_generate.py storyboard/EP001-S001-001.md --kind video
```

Add `--dry-run` for an arkcli client preview: the CLI validates the arguments with zero network access and nothing is recorded. The preview prints `route=api` (the body is passed as-is through a raw Action) or `route=gen` (local media referenced by the request is uploaded through `arkcli +gen`) and lists the files that would be uploaded.

### Submit a generation request

Review the request JSON, model, references, output location, and expected cost first. Add `--confirm` only when you authorize that specific generation; it also authorizes uploading the local media the request references to the account's TOS:

```bash
python scripts/ark_film_generate.py reference/characters/C01.md --kind image --confirm
python scripts/ark_film_generate.py storyboard/EP001-S001-001.md --kind video --confirm
```

See [references/generation.md](references/generation.md#状态与恢复) for outcomes and recovery: a `not_submitted` record can be fixed and resubmitted; an `unknown_or_running` record must be resolved first with `arkcli gen list`, then `--attach-task` or `--abandon-record`, and is never resubmitted blindly.

### Generate a character voice sample (TTS)

```bash
# offline preview (no CLI call)
python scripts/ark_film_voice.py --character 林云舟 --speaker <official-voice-id> --voice-spec "30岁男性，中低音，略带沙哑，语速偏慢" --text "这件事我得先想清楚，明天再给你答复。"
# add --dry-run for the arkcli client preview; add --confirm only with the user's authorization for this synthesis
```

`--confirm` saves the sample as `tones/<character>.mp3` and inserts or replaces the character's row in `tones/tones.md` (previous files are backed up under `back/tones/`). After the user approves the sample by listening, change its note from "待试听" to "已确认". Rules are in [references/tts.md](references/tts.md) (Chinese).

## Suggested project layout

```text
project/
├── novel/                 source novel and material
├── screenplay/            episode screenplays
├── settings/              the user's platform credentials and configuration (JSON); models.json holds the selected models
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

`scripts/` holds every helper script the project agent runs (Python, shell, HTML, and similar); `official/` holds the project's local cache of official documentation; `evidence/` holds the user's own listing materials, such as operation screenshots, software copyright certificates, authorizations, and filing documents — the agent only checks the inventory and never generates or alters them; `editing/` is reserved for the user's own editing project files and the agent does not write there; `settings/` holds the user's own platform credentials and configuration, mostly JSON such as the Ark API key or a CLI profile; the agent reads only the settings it needs and never writes key material into the conversation, records, prompts, or request JSON. The scripts use the identity configured in arkcli and never load credentials from `settings/`. The one file they read and write there is `settings/models.json`, the model selection that `ark_film_models.py select` records from the user's choices (callable IDs and profile names and types, no key material); each choice runs on the profile it was verified on. `back/` holds backups taken before an existing file is overwritten, replaced, or deleted; `record/` logs each generation, change, file replacement or deletion, and review conclusion so problems can be traced quickly; `music/` holds the user's own music files for post-production editing and never enters generation prompts or request JSON; `tones/` holds the fixed character voice samples and the `tones.md` ledger. These are English defaults for new projects. For an existing project, follow its instructions and current asset locations; do not migrate existing assets without authorization. Projects that use earlier category folder names (for example `参考图/`, `reference-images/`, `creator-center/`, or singular/legacy names such as `scene/`, `item/`, `machinery/`) follow their own instructions.

## What each workflow does

The complete rules for each workflow are in the matching document under `references/`. The project's own `AGENTS.md` and the user's current instructions take precedence over the defaults described here.

### Screenplay review

Review each script using [the skill’s own criteria](references/review.md), not an official Ark script rubric. Every script gets the general criteria: ten dimensions covering theme, structure, characterization, conflict, pacing and hooks, continuity and information, dialogue and scenes, feasibility, setting consistency, and compliance, plus a per-topic pass over plot, theme, emotion, comedy, fights, action, characters, weapons, scenes, costumes, machinery, props, effects, animals, sound, and dialogue. Scripts built on a non-real-world setting (science fiction, fantasy, and similar genres) add setting-specific points to the same rows, so the result is one conclusion table. Each verdict is pass, issue, pending, or not applicable; issues are marked blocking or advisory, cite the episode, scene, or line, propose the smallest fix, and note whether duration or storyboards are affected.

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

The production flow is: (0) the user chooses the video, image and TTS models from Ark's supported, activated models for the account and the choice is recorded in the project (see “List and select models”); (1) the screenplay is written and locked; (2) the director writes the detailed asset Markdown from the screenplay and current platform prompt rules; (3) three tracks run in parallel, each depending only on steps 1 and 2 — reference images are generated from the Seedream asset descriptions, one fixed voice sample per speaking character is synthesized with the selected Ark TTS model and bound in `tones/tones.md`, and the shot-by-shot storyboard is written from the screenplay and assets while referencing images and samples by their agreed paths; (4) at the convergence gate, video generation is submitted only after reference images, voice bindings, and storyboard are all complete and have passed preflight. Any upstream change is propagated to every affected downstream artifact.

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
- **Entries**: each asset has one entry with its purpose, category and state, scene appearances, specifications, attributes, reverse locks (what must not appear or must not change), reference images, change notes, and primary model's prompt description. The prompt description is the last field; it merges the fields above it: Seedream entries follow "subject + action + environment (adding style, color, lighting, and composition when needed)", and Seedance entries follow the recommended order "reference mapping → one-sentence overview → timestamped action → closing notes". The description of the file's own model is required and must be detailed enough for its intended generation; the other model's description is never added to the same asset file. An entry that gets a reference image ends with `[SEEDREAM]提示词` → `媒体状态` (media state) → the `生成记录` (generation records) table: the prompt sits directly above the media state, and the media state is followed by one horizontal table with the columns 时间 | 请求 | 响应 | 状态 (time | request | response | status) that gains one row per generation. Entries without a reference image carry none of these three items. The `[SEEDANCE]提示词` of `actions.md`, `effects.md`, and `sound.md` is not submitted for generation on its own; it only serves as partial reference for the storyboard prompts. Storyboards reuse the visible features and state applicable to the current shot.
- **File encoding**: project Markdown, especially `assets/*.md`, uses UTF-8 without a BOM. Read each write back as strict UTF-8 and check the Chinese text. If literal question marks or garbled text appear, recover from an authoritative source or backup; re-encoding cannot restore text already replaced with `?`. See [references/assets.md](references/assets.md).
- For file-based authoring, stage the complete document in a UTF-8 source file and write it with `python scripts/write_utf8_markdown.py source.md assets/character.md`. The helper rejects invalid UTF-8, a BOM, replacement characters, and suspicious runs of question marks unless explicitly overridden.
- **Sync with the screenplay**: an entry's scene list matches the scene numbers in the screenplay's scene headings. When the screenplay adds a character, prop, or scene, or when an asset's appearance or state changes, the other side is updated in the same edit, and a two-way check is run before delivery.
- **Reference images**: the subfolders of `reference/` match the asset files of the same name, and each reference image is stored in the matching subfolder with a same-named image-prompt Markdown (`reference/characters/C01.md` next to `C01.png`) that holds the request JSON as a `json` block in its `## 请求 JSON` section; no separate request .json file is kept. `assets/*.md` hold the descriptions and the `生成记录` table copied back by the executor for each reference-image entry. `relay/` holds only relay frames.
- **Character voices**: every character with lines gets one fixed sample `tones/<character>.mp3`; the ledger `tones/tones.md` records the character, voice source, `voice_spec`, sample path, and confirmation state. Voice samples are produced in parallel with reference images and storyboards with the TTS model the user selected for the project. When the listing offers no selectable speech model (for example, no Agent Plan speech subscription), check the Seed-Audio 1.5 alternative in [references/tts.md](references/tts.md) (Chinese).
- **Music**: videos generated by Seedance do not include theme music or BGM. Music is not written into prompts or request JSON; it may be recorded only as a post-production suggestion in a separate section of `sound.md`.

See [references/assets.md](references/assets.md) (Chinese).

### Directing and storyboards

Whenever storyboard Markdown uses an asset from `assets/*.md`, its shot design and prompts must carry that asset's specifications, attributes, applicable state, and dedicated prompt description, following Ark CLI Seedream or Seedance rules for the actual image or video task. Each shot records the source and concrete description in its shot-asset description table (资产分镜描述); a name, ID, or link alone is insufficient. Complete missing asset information before updating dependent shots. See [asset descriptions in storyboards](references/storyboard.md#分镜中的资产描述).

Turn screenplay beats into a shot plan that can be used directly for generation. Every shot serves a dramatic beat or delivers necessary spatial information. Storyboards are written in parallel with reference images and voice samples: media is referenced by its agreed path (reference images `@reference/<category>/<ID>.png`, optional voice samples `@tones/<character>.mp3` for eligible dialogue shots, relay frames `@reference/relay/<previous shot ID>-L.png`), so the files need not exist yet; their presence is verified shot by shot at the convergence gate before any video is submitted.

- **Shot design**: Each shot records its episode, scene, and shot ID, duration, shot size, camera height and angle, opening composition, and the information the audience needs to see first. No camera movement is added when a static frame reads more clearly.
- **Binding tables and the video prompt**: Each shot writes its shot design table, shot-asset descriptions, asset binding table (one row per media item in the request: number, asset ID, path, role, what it provides), and voice binding table (one row per reference audio, `voice_spec` copied verbatim from `tones/tones.md`), then merges them into the `## 视频提示词` section in Seedance's recommended order: reference mapping, one-sentence overview, timestamped action, closing notes. When a table, the prompt, or the request JSON changes, update the others.
- **Staging**: The screen position, facing, eyeline, movement path, and prop ownership of every character are fixed before the camera is placed. Adjacent shots keep a consistent action axis and screen direction; an axis crossing or a change of direction needs an on-screen cause or a neutral shot that re-establishes the space.
- **Camera movement**: Every moving shot specifies its opening composition, the action that triggers the move, its path and direction, its ending composition, and how it settles. One dominant movement per shot; push-ins, pans, orbits, and cranes are not stacked in a single short shot.
- **Timing and transitions**: Shots are timed interval by interval from the actual performance and camera path, and actions that must happen in sequence get sequential time. Each cut states what motivates it, and sound from the same source stays continuous across it.
- **Handoffs between shots**: Choose the handoff task type with the required inputs in mind. Omni-reference with reference audio cannot be combined with `first_frame`/`last_frame`; use the approved tail as an ordinary reference image and prompt that image N is the opening frame, accepting weaker frame consistency, or use strict `first_frame` mode and add dialogue in post.

Timing is reviewed again after any shot change. See [references/storyboard.md](references/storyboard.md) and [references/camera-direction.md](references/camera-direction.md).

### Prompt design

Prepare image and video prompts from the actual story, approved character and asset references, and the cached Seedream/Seedance guidance.

- **Image layout**: every reference uses a 16:9 canvas (9:16 only for the tall-build animal combo board) with the watermark off. Characters use one three-view board (front | side | back in equal columns, feet on one baseline, 1.5K by default); weapons use one single-object board (centered, long weapons spanning 70-80% of the width); scenes use one setting board per space with clear scene and background layers; props, including costumes and machines, into a simple single-object board or a complex multi-view board (costume boards show the garment laid flat or hanging, never a person wearing it); animals into a horizontal full-body board (16:9, 15% space ahead of the head, 10-15% behind the tail) or a tall-build combo board (9:16, full body on top, two detail cells below). The default resolution is 1.5K (about 2048×1152, 2.36 megapixels at 16:9); 1K is enough for simple props and simple weapons. Keep 5-10% margins.
- **Transformation states**: when a transformation or form-change state exists, assets add a separate entry and one extra reference image whose colors follow the pre-transformation baseline.
- **Character image prompts**: The project's visual baseline and character settings are read first, then the prompt is written for its purpose: three-view board, model sheet, expression sheet, action sheet, costume detail, or video still. Appearance descriptions preserve the character's stable features and the applicable costume/state, and a prompt that uses reference images states what is referenced and what must stay unchanged. Setting boards such as the three-view board are appearance baselines used as Seedance `reference_image`; they are not used as a video first frame.
- **Aspect ratio and resolution**: reference images default to the 16:9 board layout and video defaults to landscape 16:9 (9:16 for vertical projects); a vertical project must confirm whether the reference boards switch to 9:16 so the video is not cropped. Images default to the 1.5K tier, within the default ceiling of 2.61 megapixels (Seedream 5.5 defaults to 2K when `size` is omitted, so the request states `"size": "1.5K"` explicitly; 2K is used only after the user or the project raises the ceiling), and video to 720p. These are defaults only: the user may choose any other ratio or resolution the current image/video models support, verified against the current model documentation and CLI schema before the request.
- **Image prompts**: describe composition, character or object identity, materials, lighting, and view requirements, with an aspect ratio that matches the target video.
- **Video prompts**: describe visible events in time order: performance, camera movement, the role of each reference asset, the speaker of each line, and location-based sound. A shot with dialogue must have dialogue audio; a shot without dialogue keeps ambient or action sound. Appearance and sound descriptions come from the asset library, and theme music and BGM are not added.
- **Pronunciation and voice**: Keep one approved, fixed voice sample per character with lines in `$project/tones/<character>.mp3` and reuse it only for dialogue shots that support audio references. Omit it in strict first-frame and first/last-frame modes. Samples are synthesized with `scripts/ark_film_voice.py` (it calls `arkcli +gen --modality audio` with the TTS model the user selected for the project; that command requires an Agent Plan personal or team profile) from the character's voice description and one official voice ID, and become the baseline only after the user approves them by listening. Maintain `tones/tones.md` with `character | speaker_id | voice_spec | tone_path | note (source/version/confirmation)`; use `note` for sample source, version, and audition confirmation, not prompt binding or API fields. Storyboard request JSON references the sample as `@tones/<character>.mp3`, an `audio_url` item with role `reference_audio` numbered in `content` order. Prompts must match `voice_spec` and explicitly bind every spoken line to its character and audio index, saying to use only the audio tone and not its content or dialogue. Samples are neutral short lines without story information and stay within the model's reference-audio duration (2–30 seconds for Seedance 2.5; re-verify). Add state-specific samples only when needed and approved, then reuse them by state rather than regenerating per shot.
- **Input eligibility and result retention**: Check reference media eligibility, source requirements, task ID lifetime, and output URL lifetime against the actual model and current Ark docs; do not assume a general rule from an offline snapshot. Query tasks and download generated files promptly instead of treating temporary URLs as an archive.
- **Frame handoff and audio**: First-frame/first-and-last-frame video tasks are mutually exclusive with omni-reference tasks containing reference audio. If both continuity and voice reference are required, pass the approved tail frame as an ordinary reference image and state “the first frame is image N,” accepting weaker first-frame consistency. For strict first-frame matching, use `first_frame` and produce dialogue in post. Verify audio count, duration, format, and size against the actual model ID, current Ark documentation, and schema before each generation; offline snapshots alone do not establish current limits.
- **Subtitles**: Seedance video must contain no generated or burned-in subtitles, dialogue text, titles, or other overlay text. Create subtitles separately in post from the locked screenplay.
- **Watermark**: image and video requests explicitly set `"watermark": false`; the image API defaults to watermarking, so the field is never omitted. Watermark stays on only when the user explicitly asks for it. Turning the watermark off does not remove the labeling obligation: before publication the user adds the explicit AI-generated label to the finished video, and the skill lists that as a required step at every handover.
- **Request JSON**: each intended image's prompt Markdown and each storyboard shot Markdown keeps its native request JSON as a `json` block in its `## 请求 JSON` section; no separate request .json file is stored. It contains only fields accepted by the selected model's current API schema; voice IDs, review status, and other project notes stay out of the request body. The one exception is the `url` of a media content item, which may be a project-relative path (`@reference/…`, `@tones/…`); the executor uploads it through `arkcli +gen` at submission time and replaces it with an accessible address.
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

Images generated from asset Markdown are organized by category under `reference/`: `characters/`, `scenes/`, `weapons/`, `props/`, and `animals/`, matching the five Seedream asset files under `assets/` (costume and machine references live in `props/`); relay frames are kept under `reference/relay/`. Each reference image is paired with a same-named image-prompt Markdown that holds its request JSON and generation records; every generation's row is also copied back into that asset's `生成记录` table in `assets/*.md`.

- The helper can preview a request offline or submit it to Ark once that specific generation is confirmed. Failed requests are not retried automatically, to avoid duplicate charges.
- Returned images are checked against the screenplay, storyboard, and asset entries: whether identity, costume, and prop ownership are correct, whether the composition fits the shot's purpose, and whether there are malformed limbs, structural defects, unrelated objects, or garbled text.
- Record the shot, failed acceptance criterion, and diagnosed cause in the corresponding Markdown. Update the single current prompt and related request fields; each new actual generation adds one row to the `## 生成记录` table while earlier rows remain intact. Confirm that another remote call is within the current authorization; the rows of that Markdown's record table remain the traceability record, with no sibling `<base name>.response.json`.

### Character voice samples and review

Sample generation is described under "Generate a character voice sample (TTS)" above. After synthesis, check that the file is a real MP3 within the allowed duration, contains a single voice with no music or sound-effects residue, is a neutral line without story information, and that its `tones/tones.md` row matches the file. Whether the timbre fits the character and whether pronunciation is right is confirmed by the user by listening; the note is then changed to "已确认". A shot uses `reference_audio` only when it has dialogue and the current model/task mode supports voice reference. Silent shots omit the audio item, and strict first-frame mode cannot include it. Only a sample actually referenced by the shot must pass the audio part of that shot's convergence gate.

### Video generation and review

The video request JSON is kept as a `json` block in the `## 请求 JSON` section of each storyboard shot Markdown, and generated videos are saved under `video/`.

- The video workflow carries forward approved reference images and confirmed voice samples. Choose the task mode before handing off a tail frame: use a normal reference image in omni-reference mode when reference audio is needed, or use `first_frame` without reference audio for strict frame matching. When `return_last_frame=true` is requested, the executor saves the returned tail frame as `reference/relay/<shot ID>-L.png` (a real PNG).
- Select fields such as `generate_audio` and `return_last_frame` according to each shot's audio and handoff needs. Set them only when the current schema supports them and the shot requires them; they are not mandatory for every shot.
- After submission, the recorded task ID is polled until the task reaches a final state. If a request times out or its status is unknown, the task is queried instead of resubmitted, and failed tasks are not retried automatically, to avoid duplicate charges.
- Returned video is checked against the shot plan: event order, camera movement, character facing and lip movement, dialogue ownership and pronunciation, continuity of actions and props, scene lighting, and visual defects. A missing relay frame, one that cannot be decoded, or one that does not match the next shot's handoff state is marked as not passed.
- Keep exactly one current prompt section in each image/video Markdown file; update it in place when the user revises the prompt. `## 生成记录` is one horizontal table with the columns 时间 | 请求 | 响应 | 状态 (time | request | response | status), and each actual generation adds one row recording the complete Ark request, Ark response, request hash, task ID, and status. Multiline JSON does not fit a Markdown pipe table, so the executor writes an HTML table and shows the JSON as JSON, folded inside the cell. During asynchronous polling that row is updated in place. Resolve active or unknown tasks by task ID before proceeding. Identical completed request hashes are blocked; pass `--regenerate` only when a repeat paid call is intended.

### Video delivery and post-production handover

A Seedance video is ready for delivery only after it is saved under `$project/video/` and passes media review: named by shot ID, consistent with its Markdown record, and counted only when Ark actually returned it and the download finished. Editing is entirely the user's job in their own video software; the agent does not cut, subtitle, mix, color, or export a master. It hands over the `video/` media, screenplay, storyboard, assets, voice ledger, music suggestions, and optional text materials such as a shot list, duration totals, and subtitle text. **Before publication the user adds the explicit AI-generated label to the finished video** (per the AI-generated synthetic content labeling measures and the target platform's rules): the skill turns the platform watermark off at generation time as the project requires, so this step is listed as mandatory at every handover. Do not use editing to conceal story or generation defects. If new media is necessary, identify the cause, change only the relevant input, and obtain authorization for that generation. See [references/post-production.md](references/post-production.md).

### Creator center and covers

When preparing listing information and cover images for a platform's creator center:

- `publish/` holds release-related outputs: today the Douyin and Hongguo covers that meet creator-center listing requirements, plus `publish/info.md`. Listing evidence such as operation screenshots or copyright certificates belongs in `evidence/`.
- `publish/info.md` holds the work information. The title is limited to 20 characters and the description to 200; both counts are checked on output.
- Covers are stored alongside it: `publish/hong-guo-cover.png` for Hongguo (红果), which requires a 7:10 aspect ratio and at least 350×500 pixels; `publish/dou-yin-cover.png` for Douyin, which requires 2:3 and at least 480×720. Both allow files up to 5 MB in JPG/JPEG or PNG, and Hongguo also accepts BMP.
- Actual resolution, aspect ratio, format, and file size are each checked; a near-match is not reported as meeting the specification. Cover copy and imagery also go through the policy and copyright screening.

See [references/deliverables.md](references/deliverables.md) (Chinese).

### Typical production flow

The writing and directing workflow can draw on [Ark Gallery’s production example](https://ark.volcengine.com/region:cn-beijing/docs/create-videos-with-literary-copyright). For prompt structure, camera wording, and generation limits, follow Ark’s docs for the selected Seedance model and task mode.

Plan each shot against the selected Ark video model and task type, not a fixed template length. The shot header, prompt timeline and request `duration` must agree. See [the storyboard rules](references/storyboard.md) (Chinese).

Before the parallel tracks start, the user chooses the video, image and TTS models from Ark's supported, activated models for the account (`python scripts/ark_film_models.py list`, then `select`); every request and voice sample afterwards uses only the recorded models.

1. Complete and lock the screenplay, story facts, and episode duration.
2. Have the director write the required asset Markdown from the locked screenplay and current platform prompt rules. Each file carries only its own model's detailed description (Seedream for character, weapons, scene, props, animals; Seedance for actions, sound, effects). When an asset or storyboard file already exists, ask before reusing, replacing, or deleting it.
3. Run three tracks in parallel. Each depends only on steps 1 and 2, and finishing one never gates another:
   - **Reference images**: from the Seedream asset descriptions, write the image prompt and request JSON in `reference/<category>/<ID>.md`, generate the images, and review them one by one; a rejected image is never passed to a video task as an approved baseline.
   - **Character voices**: from the characters' voice descriptions, generate one fixed sample `tones/<character>.mp3` with `scripts/ark_film_voice.py` (Ark TTS, with the TTS model the user selected for the project); if the listing offers no selectable speech model, check the Seed-Audio 1.5 alternative. After the user approves a sample by listening, mark the row in `tones/tones.md` as "已确认". Use it only on shots with dialogue when the current model and task mode support `reference_audio`; silent shots and strict first-frame tasks omit the audio item.
   - **Storyboard**: the director writes the shot-by-shot storyboard Markdown from the screenplay and assets, referencing reference images and samples by their agreed paths. Make each shot's video prompt detailed, temporally ordered, executable within the shot duration, and compliant with current prompt rules and policy requirements, merging the shot design table, binding tables, and shot-asset descriptions using the selected Seedance model’s official prompt guidance. For 2.5, the usual order is reference mapping (when references are used), a one-sentence overview, timestamped action, and closing notes.
4. At the convergence gate — only once reference images, voice bindings, and storyboard are all complete — cross-check IDs, states, source lines, the actual media files, sample confirmation state, audio order, handoff mode, and current model input eligibility.
5. Preview offline and complete the hit-rate preflight for current model schema, inputs, continuity, timing, policy, and open issues. Fix hard blockers before submission.
6. Confirm each specific generation, inspect the actual media, and make the smallest root-cause revision. Keep one current prompt and one row per generation in the `## 生成记录` table of each Markdown record.
7. Deliver the approved shot videos to `$project/video/` and hand over the screenplay, storyboard, assets, and voice ledger, reminding the user to add the explicit AI-generated label before publication; the user performs all editing in their own video software.

Before the convergence gate, a missing or delayed track never blocks the other two. After it, when an upstream fact or asset changes, update its source document and recheck all affected references, voice bindings, and storyboard prompts before any further video generation.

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
| [Agent Plan speech models: personal](https://ark.volcengine.com/region:cn-beijing/docs/agent-plan-personal-voice-model), [team](https://ark.volcengine.com/region:cn-beijing/docs/agent-plan-enterprise-voice-model) | Access to `doubao-seed-tts-2.0` speech synthesis (TTS). Offline snapshots: `references/official/agent-plan-personal-voice-model.md` and `agent-plan-enterprise-voice-model.md` (2026-12-19). |
| [Doubao speech synthesis 2.0 voice list](https://docs.volcengine.com/docs/DoubaoVoice/Tonelist-1?lang=zh) | Official voice IDs and previews. The page is outside the arkcli docs catalog and is not cached; read it online when choosing a voice. |
| [Seed-Audio-1.5 tutorial](https://ark.volcengine.com/region:cn-beijing/docs/seed-audio-1-5) | Ark audio generation model (text-to-audio, preset voices), the alternative sample source when no Agent Plan is available. Offline snapshot: `references/official/seed-audio-1-5.md` (2026-12-19). |
| [Image prompt template](references/templates/reference-image.md), [storyboard shot template](references/templates/storyboard-shot.md) | Skeletons for `reference/<category>/<ID>.md` and `storyboard/<episode>-<scene>-<shot>.md`. |
| [Seedream prompt manual](https://jimeng.jianying.com/tutorials/seedream-5-5/) | Seedream prompt-writing and image-generation guidance. Offline copy: `references/official/seedream-prompt-manual.html`. |
| [Micro-drama development measures (2026)](https://www.nrta.gov.cn/art/2026/7/31/art_1588_73827.html) | Requirements related to micro-drama development and distribution. Offline copy: `references/official/policies/policy-microdrama-2026.html`. |
| [AI-generated synthetic content labeling measures](https://www.nrta.gov.cn/art/2025/3/14/art_113_70340.html) | Labeling requirements for AI-generated and synthetic content. Offline copy: `references/official/policies/policy-ai-label-2025.html`. |
| [Online short-video content review rules (2021)](https://www.nrta.gov.cn/art/2021/12/15/art_110_59299.html) | Content review reference for online short videos. Offline copy: `references/official/policies/policy-shortvideo-2021.html`. |
| [Douyin short-drama mini-program rules](https://partner.open-douyin.com/docs/resource/zh-CN/mini-app/operation/industry-norm/1/short-drama-app-operation) | Operating rules for short dramas distributed through Douyin mini-programs. Offline copy: `references/official/policies/douyin-miniapp-short-drama.html`. |
| [zenstory-ai/drama-skills (GitHub)](https://github.com/zenstory-ai/drama-skills) | Reference project for writing, breakdown, review, and storyboard methods; this skill paraphrases its methods. License and cached-file records: `references/official/drama-skills-sources.md` and `references/official/drama-skills-LICENSE.txt`. |

Ark and policy snapshots were retrieved on **2026-12-16** (the speech-model documents on 2026-12-19); verify the current official versions before use. Third-party materials remain subject to their own terms. The repository MIT License applies only to material covered by that license.
