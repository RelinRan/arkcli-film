[English](README.md) | [简体中文](README.zh-CN.md)

# ArkCLI Film

用于短剧开发与剧本编辑、导演设计、资产与分镜、角色音色（TTS）、Ark Seedream/Seedance 媒体制作、视频交付与政策自查的 skill。

## 功能

- 编写和返修剧本；每集时长可配置，默认 65–120 秒。任务未指定时长时，Agent 会询问采用默认值还是自定义时长。
- 带固定标记的剧本正文格式（`[ACTION]`、`[DIALOGUE]`、`[PARENTHETICAL]`、`[TRANSITION]`），便于按类型检索和修改。
- 资产描述库：角色、服装、场景、道具、武器、机械、动物、动作、特效、声音各有文字描述，与剧本的集数和场次保持同步，可直接用于 Seedream/Seedance 提示词。
- 剧本定稿、资产建库后，参考图、角色音色、分镜三条支线并行制作，视频提交前的“汇合门”只核验本镜实际需要的输入。
- 导演运镜设计和分镜连续性管理。
- 剧本诊断返修、分镜生成预检、媒体缺陷归因修订和视频交付验收。
- Seedream 图片、Seedance 视频、Ark TTS 角色样音的请求 Markdown 模板，以及可复用的 Ark CLI 执行脚本（离线预览、客户端预览、授权后提交、任务恢复）。
- 政策内容自查和离线查阅的官方资料缓存。

编剧、分镜、提示词准备和离线审查不需要 Ark CLI。只有准备提交真实图片、视频或语音生成请求时才安装。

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

只有实际调用 Ark 生成图片、视频或语音时才需要 Ark CLI。编剧、导演、提示词准备和离线审查均无需安装。

### 环境要求

- Ark CLI 使用 Node.js 16 或更新版本；部分较新的 Agent Plan 集成要求 Node.js 18 或更新版本。
- npm。
- 执行脚本需要 Python 3.9 或更新版本；只在视频请求 `return_last_frame=true`（把返回的尾帧转成 PNG）时需要 Pillow（`pip install pillow`）。
- Windows 上脚本直接调用 `arkcli.cmd` 背后的 `arkcli-windows-*.exe`；自动查找失败时把环境变量 `ARKCLI_FILM_CLI` 指向该可执行文件。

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

### 列出并选择模型

没有内置默认模型。每个项目第一次生成前，先运行只读清单（官方目录 × 账号开通状态 × 可调用资源与接入点状态，并报告 CLI 版本、查询时间和失败步骤），把清单交给用户，再把用户的选择记录到项目。公开支持不代表账号已开通。

```bash
python scripts/ark_film_models.py list
python scripts/ark_film_models.py select --video "用户点名的视频调用ID"
python scripts/ark_film_models.py show
```

只传用户已选的模态，不必凑齐三项。每个选项可重复，首个值是本模态默认值，其余是允许值。请求 JSON 的 `model` 只能填本模态已登记且当前身份可用的调用 ID；尚未选择可先写文字草稿，不提交或预览可执行请求。清单分类如实报告，不拿其他模型顶替。详见 [references/models.md](references/models.md)。

### 项目级预检

将 `ark_film_preflight.py`、`ark_film_generate.py`、`ark_film_voice.py`、`ark_film_models.py` 一起复制到项目 `scripts/`。只读检查整个项目或当前镜头，新视频提交前也会自动检查当前镜头（含请求的视频模型是用户为项目选过的调用 ID），失败时不调用 Ark、不写生成记录。资产制作和分镜编写继续并行，旧任务恢复保持可用。

```bash
python scripts/ark_film_preflight.py .
python scripts/ark_film_preflight.py . --shot storyboard/EP001-S001-001.md --json
```

通过仍需实际媒体验收、当前模型/schema 核验和本次生成授权。自定义目录、支持的 Markdown 格式及边界见 [references/preflight.md](references/preflight.md)。

### 离线预览请求

请求 JSON 以 `json` 代码块保存在各自的 Markdown 中（图片提示词 Markdown、分镜 Markdown 的 `## 请求 JSON` 小节）。以下命令只做本地校验和路由预览，不调用 Ark CLI：

```bash
python scripts/ark_film_generate.py reference/characters/C01.md --kind image
python scripts/ark_film_generate.py storyboard/EP001-S001-001.md --kind video
```

加 `--dry-run` 为 arkcli 客户端预览：由 CLI 校验参数，零网络、不写记录。预览会打印 `route=api`（请求原样走 raw Action）或 `route=gen`（经 `arkcli +gen` 上传请求引用的本地素材），以及将上传的文件清单。

### 提交生成请求

先检查请求 JSON、模型、参考素材、输出位置和预期费用。只有明确授权本次生成后，才添加 `--confirm`（它同时授权把请求引用的本地素材上传到账号的 TOS）：

```bash
python scripts/ark_film_generate.py reference/characters/C01.md --kind image --confirm
python scripts/ark_film_generate.py storyboard/EP001-S001-001.md --kind video --confirm
```

提交结果与恢复方式见 [references/generation.md](references/generation.md#状态与恢复)：`not_submitted` 可修正后直接重提；`unknown_or_running` 必须先用 `arkcli gen list` 查清任务，再用 `--attach-task` 或 `--abandon-record` 处理，不得重复提交。

### 生成角色样音（TTS）

```bash
# 离线预览（不调用 CLI）
python scripts/ark_film_voice.py --character 林云舟 --speaker <官方音色ID> --voice-spec "30岁男性，中低音，略带沙哑，语速偏慢" --text "这件事我得先想清楚，明天再给你答复。"
# arkcli 客户端预览：加 --dry-run；取得用户对这次合成的明确授权后：加 --confirm
```

`--confirm` 保存样音及台账行（覆盖前备份）。在 `tones/tones.md` 原备注列保留来源、版本和 `sha256=<64 位十六进制摘要>`；只在用户试听所对应实际文件后标“已确认”。也可接收用户手工从方舟制作入口取得的样音，走同一核验。详见 [references/tts.md](references/tts.md)、[references/media-review.md](references/media-review.md)。

## 推荐项目目录

```text
project/
├── novel/                 原著与小说素材
├── screenplay/            分集剧本
├── settings/              用户的平台凭证与配置（JSON）；models.json 为用户选定的模型
├── storyboard/            逐镜分镜 Markdown
├── assets/                八类资产描述 md（角色、场景、武器、道具（含服装、机械）、动物、动作、特效、声音）
├── reference/             参考图与帧文件
│   ├── characters/        角色参考图
│   ├── scenes/            场景参考图
│   ├── weapons/           武器参考图
│   ├── props/             道具参考图（含服装、机械）
│   ├── animals/           动物参考图
│   └── frames/            各镜关键帧（F/M/L）与接力尾帧
├── video/                 生成的镜头视频
├── publish/               发布产物：info.md 与抖音/红果封面
│   ├── info.md
│   ├── hong-guo-cover.png
│   └── dou-yin-cover.png
├── evidence/              用户自己的上架材料（操作截图、软著、授权、备案等）
├── editing/               用户自己的剪辑工程（agent 不写入）
├── official/              官方文档本地缓存，附 sources.json
├── back/                   备份：覆盖、替换或删除文件前留存原件
├── record/                 操作记录：生成、变更、验收，便于溯源排查
├── music/                  用户自己的音乐文件，供后期剪辑使用
├── scripts/               项目代理运行用的辅助脚本（python、shell、html 等）
└── tones/                 角色固定音色 mp3 与 tones.md 台账
```

这些是新项目的英文默认目录。`scripts/` 存放项目代理运行逻辑的全部辅助代码（python、shell、html 等脚本）；`official/` 存放项目需要的官方文档本地缓存；`evidence/` 由用户存放上架所需的操作截图、软件著作权登记文件、授权或备案材料等，agent 只核对清单，不代为生成或修改；`editing/` 留给用户自己的剪辑工程文件，agent 不写入；`settings/` 存放用户自己的平台凭证与配置（主要为 JSON，如 Ark API Key、profile），agent 只读取需要的配置项，不把密钥明文写进对话、记录、提示词或请求 JSON。脚本使用 arkcli 已配置的身份，不从 `settings/` 读取凭证；在该目录里只读写一个文件 `settings/models.json`——`ark_film_models.py select` 按用户的选择记录的模型清单（只有调用 ID 与 profile 名称、类型，不含密钥），每个选择都固定在核验它的 profile 上执行；`back/` 只作备份，覆盖、替换或删除已有文件前先把原件复制进去；`record/` 记录每次生成、变更、文件替换删除和验收结论，便于溯源与快速定位问题；`music/` 存放用户自己的音乐文件，供后期剪辑使用，不进入生成提示词或请求 JSON；`tones/` 存放角色固定样音与音色台账 `tones.md`。处理现有项目时遵循其说明和当前素材位置；未经授权不要迁移已有素材。使用旧版类别目录名（如 `参考图/`、`reference-images/`、`creator-center/`，或 `scene/`、`item/`、`machinery/` 等旧名或单数目录）的已有项目，按其项目说明处理。

## 各工作流程说明

检查 drama/短剧项目时，覆盖剧本、设定、资产、分镜、提示词及生成记录的编剧、导演、平台规格和政策问题；发现明确问题时直接增删改并复核。各流程的完整规则在 `references/` 下的对应文档中。项目自身的 `AGENTS.md` 和用户当前要求优先于这里的默认规则。

### 剧本评审

按 [技能自定义标准](references/review.md) 逐项评审，不是方舟官方剧本评分表。所有剧本用通用标准：主题立意、故事结构、人物塑造、戏剧冲突、节奏与钩子、连续性与信息、台词与场景、可执行性、设定自洽、规范与合规十个维度，以及剧情、主题、情感、搞笑、打斗、动作、角色、武器、场景、服饰、器械、道具、特效、动物、声音、对白分项。科幻、玄幻、奇幻等设定类作品在同一张结论表里追加设定类要求。结论取通过、有问题、待确认、不适用，问题标注阻断或建议，定位到集、场或原句，给出最小修改建议，并标注是否影响时长与分镜。

### 编剧

将短剧创意整理为可拍摄的分集剧本，或在保留剧情事件的前提下返修现有剧本。剧本采用常规影视剧本格式：剧名与版本、集标题、场次标头（内外景、地点、时间）、可见动作、角色名、逐句对白，以及必要的表演和转场提示。

剧本正文每行以固定标记开头，便于后续按类型检索和修改，全集只用四种：

- **场景标题**：不加标记，写明集数、场次编号、内外景、地点和时间，如 `EP001-S001 外景·学校门口·清晨`。
- **`[ACTION]` 动作与环境**：用现在时描述观众能看到、听到的内容，不直接写无法呈现的内心活动。
- **`[DIALOGUE]` 人物对白**：单独成行，先写人物名，再写台词。
- **`[PARENTHETICAL]` 语气或动作提示**：确有必要时单独成行，放在所提示对白的上一行，用括号简短标注，如 `[PARENTHETICAL]（低声）`。
- **`[TRANSITION]` 转场提示**：如“切至：”“淡出。”，需要时再写，不必每场都加。

- **开发与分集**：新剧先确定题材、目标观众、核心冲突和结局方向，再设计全剧结构并分集。每集写明本集目标、阻碍、关键行动、结果或新信息，以及结尾的悬念落点。
- **改编与返修**：改编小说或旧稿时，用情节覆盖表核对每个情节点对应的集和场。返修前先诊断问题，按影响大小排序并定位到集、场或具体句子，再动手改稿。
- **时长**：每集时长由用户或项目指定，未指定时默认建议 65–120 秒（建议值，不强制，内容增加时时长相应增加）；任务没有说明时，Agent 会询问采用默认时长还是自定义时长。对白按自然语速估算，并为动作、反应和转场留出时间，给出逐场的时间分配；这是文本估算，不是实测。
- **内容取舍**：内容放不下时，先去除重复信息、重排节奏，仍然不够就增加集数。不删减剧情，不加快台词，也不为了“更戏剧化”擅自添加死亡、背叛或反转。
- **连续性**：记录人物目标、各角色的知情状态、伤情、道具归属、时间线和未回收的伏笔，每集开始前核对与上一集的承接。
- **交付**：说明改动了哪些位置及原因、保留了什么、还有哪些事实需要用户决定。

详见 [references/screenplay.md](references/screenplay.md)。

### 资产库

完整制作先定稿剧本、编写资产，再并行制作参考图、角色样音和分镜。每条支线选择本模态模型后才定稿可执行请求；分镜草稿无需等待选型、出图或样音。“汇合门”只检查该镜实际使用的素材及接力安排；未使用的支线不阻塞。上游修改后复核受影响的下游产物。

剧情里会出现在画面或声音中、需要跨场次保持一致的内容，由导演在剧本定稿后整理为资产描述，保存在项目的 `assets/` 下。每个条目只提供其所属文件模型的专用描述：character、weapons、scene、props、animals 提供符合当前 Seedream 提示词规则和政策要求的详细图像描述（服装与机械归入 props）；actions、sound、effects 提供符合当前 Seedance 规则和政策要求的详细描述，同一文件内两类描述不得并存。

| 文件 | 内容 |
|---|---|
| `character.md` | 主角、配角、群演；人物外形、年龄、特殊妆造 |
| `scene.md` | 客厅、巷道、废弃工厂等；内外景、日夜、布置要求 |
| `props.md` | 信件、手机、钥匙、背包等道具，以及服装（日常服、战损服、假发、伤妆）和机械（汽车、摩托车、飞机、机械生物等） |
| `weapons.md` | 刀、枪等表演道具；外观、使用场次、损坏状态 |
| `animals.md` | 猫、狗、宠物等 |
| `actions.md` | 追逐、摔倒、对打等；参与角色、地点、动作指导需求 |
| `effects.md` | 火花、烟雾、破碎效果等；实拍或后期制作 |
| `sound.md` | 雨声、爆炸声等环境声音与动作声 |

- **分类规范**：`character.md`、`weapons.md`、`scene.md`、`props.md`、`animals.md` 分别按 Ark CLI Seedream 的角色、武器、场景、道具（含服装、机械）、动物用途编写规格、属性与 `[SEEDREAM]提示词`；`actions.md` 覆盖 Seedance 动作与打斗，`sound.md` 覆盖声音，`effects.md` 覆盖特效，这三类写 `[SEEDANCE]提示词`。同一资产 md 内 Seedream 与 Seedance 描述不得并存；机械与动物特征并存的对象只归入 `props.md` 的机械类。具体字段见 [资产分类规则](references/assets.md#按文件确定模型与描述要求)。这些是本 skill 的 Markdown 编写约定。
- **条目**：每个资产一个条目，包含用途、类别与状态、出场场次、规格、属性、反锁（不得出现或不得改变的内容）、参考图、变化与备注和对应模型的专用提示词描述，专用提示词排在描述字段的最后。Seedream 图片提示词按实际选用型号和图片任务的方舟官方指南撰写；Seedance 视频提示词按实际选用型号和任务模式的方舟官方指南撰写。所属模型的专用描述必填，同一文件不写另一模型的描述。描述必须详细、可直接用于对应任务，并符合当期平台规则与政策要求。要生成参考图的条目以 `[SEEDREAM]提示词` → `媒体状态` → `生成记录` 表结尾：提示词紧挨在媒体状态上方，媒体状态之后是“时间 | 请求 | 响应 | 状态”的横向生成记录表，每执行一次生成多一行；不生成参考图的条目不写这三项。`actions.md`、`effects.md`、`sound.md` 的 `[SEEDANCE]提示词` 不单独提交生成，只为后续分镜提示词提供部分参考。分镜取用本镜可见特征与适用状态。
- **文件编码**：项目 Markdown（尤其 `assets/*.md`）统一使用 UTF-8 无 BOM；写入后严格按 UTF-8 回读并核对中文。发现字面问号或乱码时先找权威原稿/备份，不能靠重新编码恢复已被 `?` 替换的文字。详见 [references/assets.md](references/assets.md)。
- 文件写入可先把完整 Markdown 保存为 UTF-8 源文件，再运行 `python scripts/write_utf8_markdown.py 源文件.md assets/character.md`；该工具会拦截无效编码、BOM、替换字符和疑似问号乱码。
- **与剧本同步**：条目的出场场次与剧本场景标题的编号对应。剧本新增了人物、道具或场次，或者资产的外观、状态发生变化时，同一次改动内同步另一处；交付前做双向核对。
- **参考图**：`reference/` 的子目录与同名资产 md 对应，参考图放在对应子目录，每张图配一份同基名的图片提示词 Markdown（例如 `reference/characters/C01.md` ↔ `C01.png`；按实际编码和扩展名绑定），请求 JSON 以 `json` 代码块保存在该 Markdown 的 `## 请求 JSON` 小节；`assets/*.md` 放资产描述，执行器生成后会把每张图的“生成记录”表抄回对应条目，不放请求 JSON；`frames/` 存放各镜关键帧（开始帧、中间帧、结尾帧，见 [关键帧生成规则](references/storyboard.md#关键帧生成规则)）和接力尾帧，没有对应的资产条目。
- **角色音色**：有参考音色需求时，使用用户所选的 Ark TTS 模型或用户手工提供的方舟样音。没有可选语音模型时检查 Seed-Audio 1.5 备选。样音制作与参考图、分镜并行；台账记实际来源、样音路径、`voice_spec`、文件摘要及用户试听确认。
- **音乐**：Seedance 生成的视频不加入主题音乐和 BGM。配乐不写入提示词和请求 JSON，只可作为后期建议记录在 `sound.md` 的单独小节中。

详见 [references/assets.md](references/assets.md)。

分镜保存在 `storyboard/`，每个拆分镜采用 `EP001-S001-001.md` 命名（骨架见 [分镜模板](references/templates/storyboard-shot.md)）；图片提示词 Markdown 与图片同名，放在 `reference/` 对应子目录（骨架见 [图片提示词模板](references/templates/reference-image.md)）。请求 JSON 以 `json` 代码块保存在这些 Markdown 的 `## 请求 JSON` 小节，执行器直接以该 Markdown 为输入，不另存请求 .json。每份图片/视频 Markdown 的提示词始终保留一份当前版本，用户修改时原位更新；每个 Markdown 的 `## 生成记录` 是一张横向表，表头“时间 | 请求 | 响应 | 状态”，每执行一次生成多一行（执行器写入）：时间、完整的 Ark 请求与响应 JSON、状态与 request hash、task ID；同一异步任务轮询只更新所在行。多行 JSON 放不进 Markdown 管道表，执行器写成 HTML 表格，JSON 在单元格内原样呈现并折叠显示。Ark 请求/响应/状态不另存同基名 `.response.json` 或 `.execution.json`。视频任务恢复用 `--record-md <分镜.md> --resume-task <task-id> --confirm`；已记录响应的生图文件恢复用 `--resume-record <record-id> --confirm`。相同 request hash 已完成时会拒绝重复提交；确需再次生成时显式加 `--regenerate`。具体字段以当前模型 schema 为准。视频文件按分镜编号保存在 `video/`，返回的尾帧转存为 `reference/frames/EP001-S001-001-L.png`；分镜关键帧按 [关键帧生成规则](references/storyboard.md#关键帧生成规则) 保存在同一目录，命名为 `EP001-S001-001-F.png`（开始帧）、`EP001-S001-001-M.png`（中间帧）、`EP001-S001-001-L.png`（结尾帧），各配一份同基名的图片提示词 Markdown。
### 导演与分镜

分镜 Markdown 中凡涉及 `assets/*.md`，镜头设计和提示词均须承接对应资产的规格、属性、适用状态与专用描述，并按图片/视频用途遵循 Ark CLI Seedream/Seedance 规则。每镜在资产分镜描述表中记录资产来源及本镜具体描述，不能只写名称、ID 或链接；缺项先补资产，再同步分镜。详见 [分镜中的资产描述](references/storyboard.md#分镜中的资产描述)。

按剧本节拍拆镜；未选视频模型可先写叙事草稿，定稿请求时再核验模式和时长。仅按需引用约定路径的参考图、本镜关键帧、样音或上一镜尾帧；未选图片/语音模型或尚未出图、出样音不妨碍起草。

- **镜头设计**：每镜写明集、场、镜号和时长，景别、机位高度与角度、开场构图，以及观众需要先看到的信息。固定画面表达更清楚时，不加运镜。
- **关键帧**：每镜的开始帧、中间帧、结尾帧依次用 Seedream 生成：开始帧参考角色参考图（锁定人脸和发型）和场景参考图（锁定布局及人物姿势）；中间帧参考新生成的开始帧；结尾帧直接参考新生成的中间帧，保持关联逻辑锁定。三帧保持 1.5K 档位，保存为 `reference/frames/<镜号>-F.png`、`-M.png`、`-L.png`，验收后开始帧在视频请求里作 `first_frame`，首尾帧任务再以结尾帧作 `last_frame`；`reference/relay/` 不再使用。详见 [关键帧生成规则](references/storyboard.md#关键帧生成规则)。
- **绑定表与视频提示词**：每镜依次写镜头设计表、资产分镜描述、资产绑定表（请求里的每个素材项一行：素材编号、资产ID、文件路径、role、提供什么/参考什么）和音色绑定表（每个音频素材项一行；草稿用角色资产的暂定声音描述，定稿对齐已确认台账的 `voice_spec`），再融合成 `## 视频提示词`。以所选 Seedance 版本和任务的官方指南为准；“素材指代 → 一句话概述 → 具体情节描述 → 结尾”是 2.5 示例；表格、提示词与请求 JSON 任一改动后同步其余。
- **空间调度**：先确定每个人物的画面位置、朝向、视线、移动路线和道具归属，再安排镜头。相邻镜头保持动作轴线和画面方向一致；越轴或方向变化需要有画面内的依据，或用中性镜头重新交代空间。
- **运镜**：每个运动镜头写清起点构图、触发动作、路径与方向、终点构图和停止方式。每镜以一个主要运动为主，不在一个短镜头里叠加推拉、摇移、环绕和升降。
- **时间与转场**：按实际表演和运镜路径逐段计时，必须先后发生的动作按顺序分配时间。每个剪辑点写明切换依据，来自同一声源的声音在切换前后保持连续。
- **镜间衔接**：分别记入入接和出接。有入接才要求上一镜的视频和尾帧均经过实际验收；仅有出接需求或用户明确要求才请求返回尾帧。严格匹配走严格帧模式；需要参考音频且模式支持时，可用普通参考图接力，接受较弱的一致性。

分镜修改后重新核对时长。详见 [references/storyboard.md](references/storyboard.md) 和 [references/camera-direction.md](references/camera-direction.md)。

### 提示词设计

图片提示词按实际选用的 Seedream 型号、版本及图片任务对照方舟官方指南编写；视频提示词和运镜写法按实际选用的 Seedance 型号、版本及任务模式对照方舟官方指南编写。提示词分别使用对应模态的指南。

- **生图布局**：除高挑动物组合板为 9:16 外统一 16:9 画布，水印关闭。角色用三视图板（正面|侧面|背面三栏等高）；武器用单件主展示板（居中、长武器占宽 70%~80%）；场景用场景设定板（一图一个空间，场景与背景层次分明）；道具（含服装、机械）分简单单件板与复杂多视图板，服装类参考图只生成服饰单品（平铺或悬挂），不生成人物穿着；动物分横向全身板（16:9，头前留 15%、尾后留 10%~15%）与高挑组合板（9:16，上侧全身、下侧左右两个特写框）。按所选版本填写目标宽高；边缘留白 5%~10%。
- **变身状态**：有变身或形态切换状态时，assets 为该状态额外建条目并多生成一张参考图，配色参照未变身之前的基准。
- **角色图片提示词**：先读取项目的视觉基准和角色设定，再按用途编写，如三视图板、定妆图、表情图、动作图、服装细节图或视频静帧。外观描述保持角色稳定特征及适用服装、状态一致；使用参考图时，写明参考什么、保持什么不变。三视图板等设定板是外观基准，供 Seedance 作 `reference_image`，不当视频首帧。
- **画幅与分辨率**：图片保留目标宽高及通常 261 万像素上限，`size` 按实际型号填写；欲输出 2048×1152，Seedream 4.0 可写 `2048x1152`，不支持 `1.5K` 或 `output_format`，核对实际 JPEG 编码。支持 `1.5K` 的版本可按契约选档或指定像素，验收实际宽高。视频通常 16:9、720p（竖屏项目 9:16）；Seedance 2.5 严格首帧/首尾帧必须 `ratio: "adaptive"`，画幅跟随首图。其他型号或模式须另查。
- **图片提示词**：描述构图、人物或物件身份、材质、光线和视图要求，画幅与目标视频一致。
- **视频提示词**：按实际所选 Seedance 版本和任务指南写可见事件、运镜、素材用途和现场声。逐镜选择原生对白、参考音色引导或后期补配，逐句交接角色、原句、时间窗、语气与口型/表演锚点。后期补配由用户操作，agent 不剪辑、不合成对白轨；不加入主题音乐和 BGM。
- **读音与固定音色**：每个有台词的角色在 `$项目文件/tones/角色名.mp3` 保存一段固定样音，用 `scripts/ark_film_voice.py`（内部调用 `arkcli +gen --modality audio`，模型取用户为项目选定的 TTS 调用 ID，需 Agent Plan 个人版/企业版）按角色声音设定和固定的官方音色 ID 生成，经用户试听确认后作为全片固定音色基准；在 `tones/tones.md` 用 `character | speaker_id | voice_spec | tone_path | note (source/version/confirmation)` 维护映射和备注。`note` 记录样音来源、版本和试听确认状态，不拼入提示词或 API 请求。仅当本镜有对白且模型和任务模式支持音色参考时，分镜请求 JSON 才以 `@tones/角色名.mp3` 引用样音，作为 `reference_audio` 内容项按 `content` 顺序编号传入；提示词逐句绑定角色和音频编号，`voice_spec` 与台账一致，并明确“只参考音色，不参考其内容和台词”。样音用不含剧情信息的中性短句，时长在模型允许的范围内（Seedance 2.5 单段参考音频为 2–30 秒，使用前复核）。情绪差异较大的场景可经确认增加按状态复用的样音，不按镜头重生成。
- **镜间接力与音频**：严格帧任务不得混入音频参考，但实际型号支持时仍可用原生对白；也可交由用户后期补配。需要音色参考时，可用模式支持的普通参考图接力。严格帧的 2.5 模式须用 `adaptive`，实际输出画幅核对输入首帧；音频、图像限制以当次模型契约为准。
- **任务记录保留**：异步任务和产物 URL 的有效期、可下载次数按实际模型及当前 Ark 文档核验；提交后尽快查询任务并转存生成文件，不将临时 URL 当作归档。
- **字幕**：Seedance 生成的视频画面不生成、不烧录字幕、台词、标题或叠加文字；字幕在后期依据定稿剧本单独制作。
- **水印**：图片和视频请求都显式写入 `"watermark": false` 关闭水印，不依赖模型默认值（图片接口默认开启）；只有用户明确要求时才保留水印。关闭水印不免除标识义务：对外发布前由用户在成片上自行添加 AI 生成显式标识，交付时列为必办事项。
- **请求 JSON**：每张目标图片的提示词 Markdown、每个分镜 Markdown 各保存一份可编辑的原生请求 JSON（`## 请求 JSON` 小节的 `json` 代码块）。JSON 只包含所选模型当前 API schema 支持的字段；音色 ID、审核状态等项目备注不写入请求体。唯一的例外是素材内容项的 `url` 可写项目相对路径（`@reference/…`、`@tones/…`），由执行器在提交时经 `arkcli +gen` 上传并换成可访问地址。
- **政策自查**：提示词完成后按政策资料自查，并在交付前修正不符合项。

角色图片提示词的规格和模板见 [references/seedream-character-image-guide.md](references/seedream-character-image-guide.md)。

### 政策自查

依据 skill 随附的政策资料，检查剧本、对白、提示词和计划生成的媒体。审查会定位具体内容和潜在问题，提出针对性修改，并复查修改结果。该步骤用于创作风险初筛，不代表监管审批、备案、平台审核通过或可以发布。

自查依据以下规范：

- 国家广播电视总局《微短剧发展管理办法》（总局令第 16 号，2026-09-01 施行）：逐集检查题材呈现、制作、审核和发行责任，以及按分类对应的备案与许可要求。
- 国家互联网信息办公室、工业和信息化部、公安部、国家广播电视总局《人工智能生成合成内容标识办法》（2025-09-01 施行）：检查 AI 生成内容的显式和隐式标识，以及生成、传播环节的责任；不得移除、篡改、伪造或隐匿标识。
- 中国网络视听节目服务协会《网络短视频内容审核标准细则（2021）》：筛查美化违法违规、暴力血腥、色情低俗、侵害未成年人权益、歧视、危险模仿、虚假信息、侵权和违背社会公德等内容。
- 抖音开放平台《短剧类小程序运营规范》：仅在通过抖音短剧类小程序发行时适用，检查资质、内容、安全、用户权益、广告交易和投诉处理等要求。

简要的自查要点见 [references/policy.md](references/policy.md)。以上文件的离线副本保存在 `references/official/policies/`，来源链接和检索日期（2026-12-16）见 [references/official/sources.json](references/official/sources.json)。实际发行或提交平台前，请核对现行官方文件和目标平台的最新规则。

### 生图与图片审查

由资产 md 生成的参考图按类别存放在 `reference/` 下的 `characters/`、`scenes/`、`weapons/`、`props/`、`animals/`，与 `assets/` 下的五类 Seedream 资产 md 对应（服装与机械的参考图放 `props/`）；分镜关键帧（开始帧 F、中间帧 M、结尾帧 L）和接力尾帧放在 `reference/frames/`。每张参考图配一份同基名的图片提示词 Markdown，请求 JSON 与生成记录都写在该 Markdown 中；每次生成的记录同时抄回该资产条目在 `assets/*.md` 的“生成记录”表。关键帧也各配同基名的图片提示词 Markdown，但不对应资产条目，记录不抄回。

- 辅助脚本可离线预览请求，也可在获得本次明确确认后提交 Ark。失败时不自动重试，以免重复计费。
- 实际打开图像核对编码、宽高、内容和缺陷。通用资产图对照剧本和资产条目，无需等分镜；按镜静帧另查该镜。通过后在 `## 验收` 中写 `- 文件指纹：<64 位十六进制 SHA-256>`，从对应 `saved_file_sha256` 复制或验收手工/旧文件后离线计算。
- 发现问题时定位具体镜头、验收项和根因，只修改当前提示词及相关请求字段；新一轮实际生成在生成记录表里新增一行，原有记录行保留。再次生成前确认本次调用已获授权；响应追溯以对应 Markdown 生成记录表的各行为准，不另存同基名 `.response.json`。

### 角色音色与样音审查

检查实际 MP3、格式、时长和台账。当用户试听通过该文件版本后才标“已确认”，在备注维护 `sha256=<64 位十六进制摘要>`。只有使用 `reference_audio` 的镜头才要求该样音通过验收。

### 生视频与视频审查

视频请求 JSON 写在各镜分镜 Markdown 的 `## 请求 JSON` 小节，生成的视频保存在 `video/`。

- 视频沿用已验收的参考图和已确认的角色样音。接力时按任务类型处理尾帧：含参考音频的全模态参考模式把尾帧作为普通参考图；严格首帧匹配则使用 `first_frame` 且不加入参考音频。请求 `return_last_frame=true` 时，执行器把返回的尾帧转存为 `reference/frames/<镜号>-L.png`（真实 PNG）。
- 按镜头声音和接力需要选择 `generate_audio`、`return_last_frame` 等字段；只有当前 schema 支持且确有需要时才设置，不强制所有镜头开启。
- 提交后用记录的任务 ID 查询状态，直到任务结束。超时或状态未知时先查询，不重复提交；失败不自动重试，以免重复计费。
- 实际播放视频并核对分镜、对白方案、时间轴及连续性，在 `## 媒体验收` 中记录 `- 文件指纹：<64 位十六进制 SHA-256>`。只有请求或需要出接尾帧才要求尾帧 PNG 实际验收及 `- 尾帧指纹：<64 位十六进制 SHA-256>`；缺少应有的尾帧或解码/匹配失败时不通过。
- 每份生图/生视频 Markdown 只保留一份当前提示词，用户修改时原位更新。每次实际生成在 `## 生成记录` 的横向表里各占一行（时间、请求、响应、状态）；异步轮询时更新所在行。未解决的任务先按 task ID 查询至终态。

### 视频交付与后期交接

Seedance 视频只有保存到 `$项目文件夹/video/` 并通过实际媒体验收后才可交付：按镜号命名、与 Markdown 记录一致，以 Ark 实际返回并完成下载为准。后期剪辑完全由用户在自己的视频软件中操作，agent 不做剪辑、字幕、混音、调色与母版导出；agent 只交接 `video/` 素材、剧本、分镜、资产、音色台账、配乐建议和可选的文字材料（素材清单、时长统计、字幕文本）。**发布前由用户自行在成片上添加 AI 生成显式标识**（《人工智能生成合成内容标识办法》与平台要求）——生成时已按项目约定关闭平台水印，这一项在每次交付时都列为必办事项。需重新生成时先定位根因、只修相关输入，并另行确认本次调用。详见 [references/post-production.md](references/post-production.md)。

### 创作者中心与封面

为平台创作者中心准备作品信息和封面时：

- `publish/` 用于发布相关产物，目前主要是符合创作者中心上架要求的抖音、红果封面和 `publish/info.md`；操作截图、著作权登记文件等上架材料放 `evidence/`。
- `publish/info.md` 保存作品信息：名称不超过 20 字，简介不超过 200 字，输出时核对字符数。
- 封面与 info.md 同放 `publish/`：红果为 `publish/hong-guo-cover.png`，要求宽高比 7:10、最低 350×500；抖音为 `publish/dou-yin-cover.png`，要求宽高比 2:3、最低 480×720。两者文件都不超过 5MB，支持 JPG/JPEG 和 PNG，红果另支持 BMP。
- 逐项核对实际分辨率、比例、格式和文件大小，不把“接近比例”当作符合规格。封面文案和画面同样做政策与版权风险初筛。

详见 [references/deliverables.md](references/deliverables.md)。

### 常见制作流程

编剧和导演规划分镜时，视频提示词与运镜写法按实际选用的 Seedance 型号、版本及任务模式对照方舟官方指南；图片提示词按实际选用的 Seedream 型号、版本及图片任务对照方舟官方指南。各模态的生成限制以对应型号、版本和任务模式的方舟模型说明与 API 文档为准。

按选定的 Ark 视频模型和任务模式支持的生成时长拆镜，不套固定秒数；分镜头部、提示词时间轴与请求 `duration` 必须一致。详见 [分镜时长规则](references/storyboard.md)。

定稿可执行请求前，由用户从方舟已开通的清单选择实际所需模态的模型（`list` 后 `select`）；未选模型仍可写草稿，不等待其他模态。

1. 编写或返修剧本，锁定故事事实和每集时长。
2. 剧本定稿后由导演依据剧本和当前平台提示词规则、政策要求编写资产 Markdown；每个文件只写所属模型的详细描述（Seedream：character、weapons、scene、props、animals；Seedance：actions、sound、effects）。资产、分镜等文件已存在时，沿用、替换或删除须先询问用户。
3. 三条支线并行推进，都只依赖第 1、2 步，谁先完成不约束另外两条：
   - **参考图**：按 Seedream 类资产的描述，在 `reference/<类别>/<ID>.md` 写出图片提示词与请求 JSON，生成参考图并逐张验收；未通过的图片不得作为已确认基准传入视频任务。
   - **角色音色**：按资产中的角色声音设定，用 `scripts/ark_film_voice.py`（Ark TTS，模型取用户为项目选定的 TTS 调用 ID）生成固定样音 `tones/<角色名>.mp3`，用户试听确认后在 `tones/tones.md` 登记为“已确认”；清单里没有可选的语音模型时检查 Seed-Audio 1.5 备选。样音全片按镜头模式复用；仅当本镜有对白且模型和任务模式支持音色参考时才作为 `reference_audio` 传入，无对白或严格首帧镜头不加入音频项。
   - **分镜**：导演依据定稿剧本与资产编写分镜 Markdown，按约定路径引用参考图与样音；逐镜先写镜头设计表、资产分镜描述、资产绑定表和音色绑定表，再按所选 Seedance 型号、版本及任务模式的方舟官方视频提示词指南，写清主体状态、空间关系、动作因果与顺序、摄影、对白和现场声音。Seedream 指南用于图片提示词；各模态的具体能力、限制和请求字段按对应型号及任务模式核验。
4. 汇合门：仅核对本镜实际引用的文件、指纹、已确认的样音及接力关系，逐镜通过预检；无图、无样音或无接力的适用项可分别标“不适用”。
5. 离线预览请求并完成命中率预检，核对当前模型 schema、素材、连续性、时长、政策和未决项；任何硬性缺项先修复，不提交。
6. 对每次具体生成先确认，再审查真实返回媒体；按缺陷根因做最小修订，同一 Markdown 保留一份当前提示词，每次实际生成在生成记录表里各占一行。
7. 将验收通过的镜头视频交付到 `$项目文件夹/video/`，并交接剧本、分镜、资产、音色台账等资料，提醒发布前添加 AI 生成显式标识；后期剪辑由用户在自己的视频软件中完成。


## 许可与第三方材料

本仓库采用 MIT License，适用于仓库原创内容。缓存的厂商文档、政府政策文本及其他第三方资料仍受各自版权和许可条款约束。

### 标记正文与资产交接

标记用于剧情段落，标题与审校表除外；送入模型/TTS前移除标记，保留原句和必要语气。场次可拆多镜，各镜唯一编号。资产稳定ID及状态对应全部出场，正文与资产双向核对并同步受影响时长；提示词只取本镜可见的当前状态，不粘整库或混互斥状态。配乐建议独立保留，不生成主题音乐或BGM。详见 [assets.md](references/assets.md)、[screenplay.md](references/screenplay.md)。

## 引用

官方文档优先使用本地 Markdown 缓存，避免重复联网读取：本地没有对应 `.md` 时，先用 Ark CLI 文档命令或已知官方地址获取并保存为 `.md` 再引用；已有缓存时核对登记的检索日期，超过一个月的重新获取并覆盖保存。skill 内缓存保存在 `references/official/`，项目 Agent 需要的缓存保存在 `$项目文件夹/official/`，来源 URL、检索日期和文件状态登记在各自目录的 `sources.json`。

| 资源 | 描述 |
|---|---|
| [Ark CLI 文档](https://docs.volcengine.com/docs/ark/ark-cli?lang=zh) | Ark CLI 安装、认证与命令说明；离线快照：`references/official/ark-cli.md`。 |
| [Ark 对话与生成](https://docs.volcengine.com/docs/ark/chat-and-generation?lang=zh) | Ark 通用对话、生成和 CLI 调用参考；离线快照：`references/official/chat-and-generation.md`。 |
| [Seedream 5.5 文档](https://docs.volcengine.com/docs/ark/seedream-5-5?lang=en) | Seedream 模型能力与使用说明；离线快照：`references/official/seedream-5-5.md`。 |
| [图片生成 API](https://docs.volcengine.com/docs/ark/image-generation-api?lang=zh) | 图片生成请求字段与 API 约束；离线快照：`references/official/image-generation-api.md`。 |
| [Seedance 2.5 文档](https://docs.volcengine.com/docs/ark/seedance-2-5?lang=zh) | Seedance 2.5 视频生成能力、素材、任务及 Draft 模式说明（Draft 不支持 2.5 Flash）；离线快照：`references/official/seedance-2-5.md`。 |
| [Seedance 2.5 提示词指南](https://docs.volcengine.com/docs/ark/seedance-2-5-prompt-guide?lang=zh) | Seedance 视频提示词结构和创作建议；离线快照：`references/official/seedance-2-5-prompt-guide.md`。 |
| [Seedance 2.6/2.5 系列教程](https://ark.volcengine.com/region:cn-beijing/docs/seedance-2-5-and-2-6) | Seedance 2.6/2.5 任务类型规则——时长（4–30 秒）、编辑/延长/首尾帧契约、样片（Draft）模式支持；离线快照：`references/official/seedance-2-5-and-2-6.md`（2026-12-24）。 |
| [视频生成任务 API](https://docs.volcengine.com/docs/ark/create-video-generation-task-api?lang=zh) | 创建视频生成任务的 API 参数与请求结构；离线快照：`references/official/create-video-generation-task-api.md`。 |
| [角色音色台账模板](references/templates/tones.md) | 复制到每个项目的 `tones/tones.md`，登记角色、固定 `speaker_id`、`voice_spec`、样音路径和可选备注。 |
| [查询视频生成任务 API](https://docs.volcengine.com/docs/ark/get-video-generation-task-api?lang=zh) | 查询异步视频任务状态与结果；离线快照：`references/official/get-video-generation-task-api.md`。 |
| [Agent Plan 语音模型（个人版）](https://ark.volcengine.com/region:cn-beijing/docs/agent-plan-personal-voice-model)、[企业版](https://ark.volcengine.com/region:cn-beijing/docs/agent-plan-enterprise-voice-model) | `doubao-seed-tts-2.0` 语音合成（TTS）接入说明；离线快照：`references/official/agent-plan-personal-voice-model.md`、`agent-plan-enterprise-voice-model.md`（2026-12-19）。 |
| [豆包语音合成模型 2.0 音色列表](https://docs.volcengine.com/docs/DoubaoVoice/Tonelist-1?lang=zh) | 官方音色 ID 与试听；该页不在 arkcli 文档目录内，未缓存，选择音色时在线查阅。 |
| [Seed-Audio-1.5 教程](https://ark.volcengine.com/region:cn-beijing/docs/seed-audio-1-5) | 方舟音频生成模型（文生音频、引用固定音色），作为没有 Agent Plan 时的样音备选来源；离线快照：`references/official/seed-audio-1-5.md`（2026-12-19）。 |
| [图片提示词模板](references/templates/reference-image.md)、[分镜模板](references/templates/storyboard-shot.md) | `reference/<类别>/<ID>.md` 与 `storyboard/<集>-<场>-<镜号>.md` 的骨架。 |
| [Seedream 提示词手册](https://jimeng.jianying.com/tutorials/seedream-5-5/) | Seedream 图像提示词与生成效果建议；离线副本：`references/official/seedream-prompt-manual.html`。 |
| [微短剧管理办法（2026）](https://www.nrta.gov.cn/art/2026/7/31/art_1588_73827.html) | 微短剧管理与发行相关要求；离线副本：`references/official/policies/policy-microdrama-2026.html`。 |
| [人工智能生成合成内容标识办法](https://www.nrta.gov.cn/art/2025/3/14/art_113_70340.html) | AI 生成合成内容标识要求；离线副本：`references/official/policies/policy-ai-label-2025.html`。 |
| [网络短视频内容审核标准细则（2021）](https://www.nrta.gov.cn/art/2021/12/15/art_110_59299.html) | 短视频内容审核参考；离线副本：`references/official/policies/policy-shortvideo-2021.html`。 |
| [抖音短剧小程序运营规范](https://partner.open-douyin.com/docs/resource/zh-CN/mini-app/operation/industry-norm/1/short-drama-app-operation) | 适用于抖音短剧小程序的运营规范；离线副本：`references/official/policies/douyin-miniapp-short-drama.html`。 |
| [zenstory-ai/drama-skills（GitHub）](https://github.com/zenstory-ai/drama-skills) | 编剧、拆解、审读与分镜方法的参考项目；本 skill 对方法作了改写。许可记录和缓存文件清单见 `references/official/drama-skills-sources.md`、`references/official/drama-skills-LICENSE.txt`。 |

Ark 与政策离线资料检索日期为 **2026-12-16**（语音模型相关文档为 2026-12-19，Seedance 2.6/2.5 系列教程为 2026-12-24）；使用前请核对官方现行版本。第三方资料仍受其各自许可与版权条款约束；本仓库 MIT License 仅适用于仓库中适用该许可的内容。
