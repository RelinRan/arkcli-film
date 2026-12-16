[English](README.md) | [简体中文](README.zh-CN.md)

# ArkCLI Film

用于短剧编剧、剧本返修、导演运镜、分镜设计、政策自查，以及准备 Ark Seedream/Seedance 请求的 skill。

## 功能

- 编写和返修剧本；每集时长可配置，默认 65–75 秒。任务未指定时长时，Agent 会询问采用默认值还是自定义时长。
- 导演运镜设计和分镜连续性管理。
- Seedream 图片、Seedance 视频请求 JSON，以及可复用的 Ark CLI 执行脚本。
- 政策内容自查和离线查阅的官方资料缓存。

编剧、分镜、提示词准备和离线审查不需要 Ark CLI。只有准备提交真实图片或视频生成请求时才安装。

## 安装 skill

本仓库根目录就是 skill 目录，因为其中包含 `SKILL.md`。请选择个人级安装（所有项目可用）或项目级安装（仅当前仓库可用），并先创建目标父目录。

### 使用 `npx skills` 快速安装

当前 Skills CLI 要求 Node.js 22.20 或更新版本。这是安装器自身的要求，与下文 Ark CLI 的 Node.js 要求不同。在项目根目录运行，可安装到当前项目：

```bash
npx skills add RelinRan/arkcli-film --skill arkcli-film -a codex -a claude-code
```

若要安装到个人目录、供多个项目共用，添加 `-g`：

```bash
npx skills add RelinRan/arkcli-film --skill arkcli-film -g -a codex -a claude-code
```

该命令同时为 Codex 和 Claude Code 安装 skill。只安装给其中一个时，保留对应的 `-a codex` 或 `-a claude-code` 参数。安装后新开 Agent 会话。请查看 [Skills CLI 命令参考](https://github.com/vercel-labs/skills/blob/main/docs/commands.md) 获取当前选项。
### Codex

个人级安装：

```bash
mkdir -p "$HOME/.agents/skills"
git clone https://github.com/RelinRan/arkcli-film.git "$HOME/.agents/skills/arkcli-film"
```

项目级安装：在项目根目录运行：

```bash
mkdir -p .agents/skills
git clone https://github.com/RelinRan/arkcli-film.git .agents/skills/arkcli-film
```

Windows PowerShell 个人级目录为 `%USERPROFILE%\.agents\skills\arkcli-film`：

```powershell
New-Item -ItemType Directory -Force "$env:USERPROFILE\.agents\skills"
git clone https://github.com/RelinRan/arkcli-film.git "$env:USERPROFILE\.agents\skills\arkcli-film"
```

### Claude Code

个人级安装：

```bash
mkdir -p "$HOME/.claude/skills"
git clone https://github.com/RelinRan/arkcli-film.git "$HOME/.claude/skills/arkcli-film"
```

项目级安装：在项目根目录运行：

```bash
mkdir -p .claude/skills
git clone https://github.com/RelinRan/arkcli-film.git .claude/skills/arkcli-film
```

Windows PowerShell 下，Claude Code 个人级安装命令如下：

```powershell
New-Item -ItemType Directory -Force "$env:USERPROFILE\.claude\skills"
git clone https://github.com/RelinRan/arkcli-film.git "$env:USERPROFILE\.claude\skills\arkcli-film"
```

安装后新开 Codex 或 Claude Code 会话，让 Agent 发现 skill。请保留目录名 `arkcli-film`。
## Ark CLI 安装与使用

只有实际调用 Ark 生成图片或视频时才需要 Ark CLI。编剧、导演、提示词准备和离线审查均无需安装。

### 环境要求

- Ark CLI 使用 Node.js 16 或更新版本；部分较新的 Agent Plan 集成要求 Node.js 18 或更新版本。
- npm。

### 安装 Ark CLI

在 PowerShell 或终端运行：

```bash
node --version
npm --version
npm install -g @volcengine/ark-cli@latest
arkcli --version
```

### 认证

```bash
arkcli auth login
arkcli auth status
```

远程机器没有浏览器时，运行 `arkcli auth login --no-browser` 并按终端提示完成认证。

### 查询模型可用性

生成前查询当前 CLI 支持的模型，以及账号已开通的模型。默认图片模型为 Doubao Seedream 5.5，默认视频模型为 Doubao Seedance 2.5 Flash；实际请求使用当前可调用的模型 ID。

### 离线预览请求

以下命令仅校验和预览请求，不会调用 Ark：

```bash
python scripts/ark_film_generate.py path/to/request.json --kind image
python scripts/ark_film_generate.py path/to/request.json --kind video
```

### 提交生成请求

先检查请求 JSON、模型、参考素材、输出位置和预期费用。只有明确授权本次生成后，才添加 `--confirm`：

```bash
python scripts/ark_film_generate.py path/to/request.json --kind image --confirm
python scripts/ark_film_generate.py path/to/request.json --kind video --confirm
```

## 推荐项目目录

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

这些是新项目的英文默认目录。处理现有项目时遵循其说明和当前素材位置；未经授权不要迁移已有素材。

## 各工作流程说明

### 编剧

将短剧创意整理为可拍摄的分集结构，或在保留剧情事件的前提下返修现有剧本。每集时长由用户选择：默认 65–75 秒；任务没有指定时，Agent 会询问采用默认时长还是自定义时长。编剧流程会核对白、动作、停顿和集尾是否适配时长；内容放不下时可以增加集数，不删减剧情。

### 导演与分镜

把剧本节拍拆解为可执行的分镜计划。每镜写清可见动作、场面调度与画面方向、景别、运镜、时间、转场、表演和声音。导演检查镜头是否传达剧情信息，并检查相邻镜头中人物位置、道具、光线和场景的连续性。分镜修改后重新核对时长。

### 提示词设计

根据实际剧情、已确认的人物和素材参考，以及缓存的 Seedream/Seedance 指南编写提示词。图片提示词描述构图、人物或物件身份、材质、光线和视图要求。视频提示词按时间顺序描述可见事件、摄影机运动、参考素材用途、对白归属和场景内声音。请求 JSON 只包含所选模型当前 API schema 支持的字段；项目备注和本地路径不写入 API 请求体。

### 政策自查

依据 skill 随附的政策资料，检查剧本、对白、提示词和计划生成的媒体。审查会定位具体内容和潜在问题，提出针对性修改，并复查修改结果。该步骤用于创作风险初筛，不代表监管审批、备案、平台审核通过或可以发布。

### 生图与图片审查

图片素材按 `reference-images/scenes/`、`machinery/`、`characters/`、`weapons/`、`items/` 和 `costumes/` 管理；接力帧放在 `reference-images/relay/`，生成视频放在 `video/`。每张目标图片或每个分镜旁保存一份可编辑的原生请求 JSON。辅助脚本可离线预览，也可在获得本次明确确认后提交 Ark。生成后对照剧本和素材设定检查人物身份、构图、连续性及无关细节，记录问题；如需重生成，先修改请求 JSON，并再次取得本次生成授权。

### 生视频与视频审查

在 `video/` 中为每个分镜保存一份可编辑的原生请求 JSON。视频流程沿用已确认的场景和角色参考；需要连续性时，将前一镜已生成并验收的尾帧作为下一镜首帧参考，并核对对白归属、声音、动作时序和画面连续性。在所选模型 schema 支持时，请求使用 `generate_audio=true` 和 `return_last_frame=true`。辅助脚本支持离线预览；提交真实生成前必须取得明确确认。生成后按分镜计划检查视频和接力帧，并保存响应及执行记录以便追溯。

### 常见制作流程

1. 编写或返修剧本，并确定每集时长设置。
2. 将每集拆成有时间安排的镜头，检查导演设计、连续性、声音和政策风险。
3. 准备并审查图片素材及其请求 JSON。
4. 根据已确认的分镜和参考素材编写视频提示词及请求 JSON。
5. 离线预览请求；只有确实要生成媒体时才安装并认证 Ark CLI。
6. 对每次具体生成先确认，再审查返回媒体；如需继续生成，先更新相关提示词或分镜。


## 许可与第三方材料

本仓库采用 MIT License，适用于仓库原创内容。缓存的厂商文档、政府政策文本及其他第三方资料仍受各自版权和许可条款约束。
