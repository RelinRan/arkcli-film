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

### Screenwriting

Develop a short-drama premise into a shootable episode structure, or revise an existing screenplay while preserving its story events. Episode duration is a user-selectable constraint: 65?75 seconds is the default, and the agent asks whether to use that default or a custom duration when the task leaves it open. The workflow checks that dialogue, action, pauses, and episode endings fit the chosen runtime; it can add episodes when needed instead of cutting story material.

### Directing and storyboards

Turn screenplay beats into a production-ready shot plan. Each shot specifies the visible action, staging and screen direction, shot size, camera movement, timing, transitions, performance, and sound. The director checks that shots communicate the intended dramatic information and that adjacent shots preserve character positions, props, lighting, and scene continuity. Timing is reviewed after shot changes.

### Prompt design

Prepare image and video prompts from the actual story, approved character and asset references, and the cached Seedream/Seedance guidance. Image prompts describe composition, character or object identity, materials, lighting, and view requirements. Video prompts lay out visible events in time order, camera behavior, reference-material roles, dialogue attribution, and location-based sound. Request JSON contains only fields accepted by the selected model's current API schema; project notes and local paths stay outside the API payload.

### Policy review

Review screenplay text, dialogue, prompts, and planned media against the policy references bundled with the skill. The review identifies the specific content and potential issue, suggests a focused revision, and checks the revision again. It is a creative-risk screening step; it does not claim regulatory approval, filing, platform clearance, or publication eligibility.

### Image generation and review

Organize image assets under `reference-images/scenes/`, `machinery/`, `characters/`, `weapons/`, `items/`, and `costumes/`; keep relay frames under `reference-images/relay/`. Store generated videos under `video/`. Keep one editable native request JSON beside each intended image or shot. The helper can preview a request offline or submit it to Ark after explicit confirmation. Review returned images against the screenplay and asset brief for identity, composition, continuity, and unintended details; record findings and revise the request JSON before an authorized regeneration.

### Video generation and review

Keep one editable native request JSON for each storyboard shot under `video/`. The video workflow carries forward approved scene and character references, uses an accepted prior shot's tail frame as the next shot's opening reference when continuity requires it, and checks dialogue ownership, audio, action timing, and visual consistency. Requests use `generate_audio=true` and `return_last_frame=true` when supported by the selected model schema. The helper can preview offline; real submission requires explicit confirmation. Returned video and relay frames are reviewed against the shot plan, and the response and execution records preserve traceability.

### Typical production flow

1. Write or revise the screenplay and confirm the episode-duration choice.
2. Break each episode into timed shots and review directing, continuity, sound, and policy risks.
3. Prepare and review image assets and their request JSON.
4. Prepare video prompts and request JSON from the approved storyboard and references.
5. Preview requests offline; install and authenticate Ark CLI only if real generation is needed.
6. After confirming each specific generation, inspect the returned media and update the affected prompt or shot plan before any further generation.

## License and third-party material

This repository uses the MIT License. It covers original repository material. Cached vendor documentation, government policy texts, and other third-party materials remain subject to their respective copyright and license terms.
