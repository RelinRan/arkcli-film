[English](README.md) | [简体中文](README.zh-CN.md)

# ArkCLI Film

A skill for short-drama writing, revision, directing, storyboards, policy-aware review, and Ark Seedream/Seedance request preparation.

## Features

- Screenplay writing and revision. Episode duration is configurable; 65–75 seconds is the default, and the agent asks whether to use it or a custom duration when the task does not specify one.
- Director-led shot design and storyboard continuity.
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
python scripts/ark_film_generate.py path/to/request.json --kind image
python scripts/ark_film_generate.py path/to/request.json --kind video
```

### Submit a generation request

Review the request JSON, model, references, output location, and expected cost first. Add `--confirm` only when you authorize that specific generation:

```bash
python scripts/ark_film_generate.py path/to/request.json --kind image --confirm
python scripts/ark_film_generate.py path/to/request.json --kind video --confirm
```

## Suggested project layout

```text
project/
├── novel/
├── screenplay/
├── settings/
├── storyboard/
├── reference-images/
│   ├── scenes/
│   ├── machinery/
│   ├── characters/
│   ├── weapons/
│   ├── items/
│   ├── costumes/
│   └── relay/
├── video/
├── creator-center/
├── evidence/
├── editing/
├── scripts/
└── tones/
```

These are English defaults for new projects. For an existing project, follow its instructions and current asset locations; do not migrate existing assets without authorization.

## What each workflow does

The complete rules for each workflow are in the matching document under `references/`. The project's own `AGENTS.md` and the user's current instructions take precedence over the defaults described here.

### Screenwriting

Develop a short-drama premise into a shootable episode structure, or revise an existing screenplay while preserving its story events. The screenplay uses a standard screenplay format: title and version, episode title, scene headings (interior/exterior, location, time), visible action, character names, line-by-line dialogue, and only the performance and transition cues that are needed.

- **Development and episode breakdown**: For a new drama, define the genre, target audience, central conflict, and ending direction first, then structure the whole story and split it into episodes. Each episode states its goal, obstacle, key action, result or new information, and the hook it ends on.
- **Adaptation and revision**: When adapting a novel or an old draft, use a plot-coverage table to map every story beat to its episode and scene. Before revising, diagnose the problems, rank them by impact, and locate each one to an episode, scene, or line.
- **Duration**: Episode duration is set by the user or project; 65–75 seconds is the default, and the agent asks whether to use that default or a custom duration when the task leaves it open. Dialogue is estimated at natural speaking speed, with time allowed for action, reactions, and transitions, and the result is a per-scene timing plan. These are text estimates, not measured runtimes.
- **Fitting the content**: When the material does not fit, remove repeated information and reorder the pacing first; add episodes if it still does not fit. Story beats are not cut, dialogue is not sped up, and deaths, betrayals, or twists are not added for extra drama.
- **Continuity**: Track character goals, what each character knows, injuries, prop ownership, the timeline, and unresolved setups, and check each episode against the previous one before writing it.
- **Handoff**: The delivery notes which passages changed and why, what was preserved, and which facts the user still needs to decide.

See [references/screenplay.md](references/screenplay.md) (Chinese).

### Directing and storyboards

Turn screenplay beats into a shot plan that can be used directly for generation. Every shot serves a dramatic beat or delivers necessary spatial information.

- **Shot design**: Each shot records its episode, scene, and shot ID, duration, shot size, camera height and angle, opening composition, and the information the audience needs to see first. No camera movement is added when a static frame reads more clearly.
- **Staging**: The screen position, facing, eyeline, movement path, and prop ownership of every character are fixed before the camera is placed. Adjacent shots keep a consistent action axis and screen direction; an axis crossing or a change of direction needs an on-screen cause or a neutral shot that re-establishes the space.
- **Camera movement**: Every moving shot specifies its opening composition, the action that triggers the move, its path and direction, its ending composition, and how it settles. One dominant movement per shot; push-ins, pans, orbits, and cranes are not stacked in a single short shot.
- **Timing and transitions**: Shots are timed interval by interval from the actual performance and camera path, and actions that must happen in sequence get sequential time. Each cut states what motivates it, and sound from the same source stays continuous across it.
- **Handoffs between shots**: For adjacent shots in the same location, the previous shot's actual generated and approved tail frame becomes the next shot's opening reference, and the next camera move is designed from that composition. If the previous tail frame has not been generated or approved, the item is marked as pending.

Timing is reviewed again after any shot change. See [references/storyboard.md](references/storyboard.md) and [references/camera-direction.md](references/camera-direction.md).

### Prompt design

Prepare image and video prompts from the actual story, approved character and asset references, and the cached Seedream/Seedance guidance.

- **Character image prompts**: The project's visual baseline and character settings are read first, then the prompt is written for its purpose: model sheet, expression sheet, action sheet, costume detail, or video still. Appearance descriptions match the character settings word for word, and a prompt that uses reference images states what is referenced and what must stay unchanged.
- **Image prompts**: describe composition, character or object identity, materials, lighting, and view requirements, with an aspect ratio that matches the target video.
- **Video prompts**: describe visible events in time order: performance, camera movement, the role of each reference asset, the speaker of each line, and location-based sound. A shot with dialogue must have dialogue audio; a shot without dialogue keeps ambient or action sound. Music is not added by default.
- **Pronunciation and voice**: Rare characters and characters with several readings are annotated with pinyin in a separate pronunciation aid. Voice bindings live in the project configuration and are not API parameters.
- **Request JSON**: One editable native request JSON is stored beside each intended image and each shot, under the same base name as the media file. It contains only fields accepted by the selected model's current API schema; local paths, voice IDs, review status, and other project notes stay out of the request body.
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

Images are organized by category under `reference-images/`: `scenes/`, `machinery/`, `characters/`, `weapons/`, `items/`, and `costumes/`. Relay frames are kept under `reference-images/relay/`.

- One editable native request JSON is stored beside each intended image.
- The helper can preview a request offline or submit it to Ark once that specific generation is confirmed. Failed requests are not retried automatically, to avoid duplicate charges.
- Returned images are checked against the screenplay, storyboard, and asset brief: whether identity, costume, and prop ownership are correct, whether the composition fits the shot's purpose, and whether there are malformed limbs, structural defects, unrelated objects, or garbled text.
- Findings are recorded with their location and cause. Only the affected fields in the request JSON are changed, and earlier responses are kept. The new generation needs its own confirmation.
- The response is saved as `<base name>.response.json` for traceability.

### Video generation and review

One editable native request JSON is stored for each storyboard shot under `video/`.

- The video workflow carries forward approved scene and character references. When continuity requires it, an approved tail frame from the previous shot becomes the next shot's opening reference. The API returns tail frames as JPEG; they are re-encoded as real PNG files before being used as relay frames.
- Requests use `generate_audio=true` and `return_last_frame=true` when supported by the selected model schema.
- After submission, the recorded task ID is polled until the task reaches a final state. If a request times out or its status is unknown, the task is queried instead of resubmitted, and failed tasks are not retried automatically, to avoid duplicate charges.
- Returned video is checked against the shot plan: event order, camera movement, character facing and lip movement, dialogue ownership and pronunciation, continuity of actions and props, scene lighting, and visual defects. A missing relay frame, one that cannot be decoded, or one that does not match the next shot's handoff state is marked as not passed.
- The response is saved as `<base name>.response.json`, with the full CLI output, exit code, request hash, and time, for traceability.

### Creator center and covers

When preparing listing information and cover images for a platform's creator center:

- `creator-center/作品信息.md` holds the work information. The title is limited to 20 characters and the description to 200; both counts are checked on output.
- Covers: Hongguo (红果) requires a 7:10 aspect ratio and at least 350×500 pixels; Douyin requires 2:3 and at least 480×720. Both allow files up to 5 MB in JPG/JPEG or PNG, and Hongguo also accepts BMP.
- Actual resolution, aspect ratio, format, and file size are each checked; a near-match is not reported as meeting the specification. Cover copy and imagery also go through the policy and copyright screening.

See [references/deliverables.md](references/deliverables.md) (Chinese).

### Typical production flow

1. Write or revise the screenplay and confirm the episode-duration choice.
2. Break each episode into timed shots and review directing, continuity, sound, and policy risks.
3. Prepare and review image assets and their request JSON.
4. Prepare video prompts and request JSON from the approved storyboard and references.
5. Preview requests offline; install and authenticate Ark CLI only if real generation is needed.
6. After confirming each specific generation, inspect the returned media and update the affected prompt or shot plan before any further generation.

## License and third-party material

This repository uses the MIT License. It covers original repository material. Cached vendor documentation, government policy texts, and other third-party materials remain subject to their respective copyright and license terms.
