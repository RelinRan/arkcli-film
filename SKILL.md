---
name: arkcli-film
description: 开发、评审、编辑和返修微短剧剧本；由导演依据剧本和平台提示词规则编写资产 Markdown，并据此并行制作参考图、角色音色（TTS）和分镜；编写符合 Ark Seedream/Seedance 规格与内容政策的提示词并核验生成媒体，把生成的视频交付到项目 video/ 目录；后期剪辑由用户在自己的视频软件中完成；适用于短剧创作、剧本评审、政策自查和媒体制作项目。
---

# Ark CLI Film

用于项目内短剧编剧、剧本返修、资产、分镜、角色音色和 Ark CLI 图片/视频工作流。先识别项目规范与现有资产，再按需读取 references。政策自查是创作风险筛查，不替代法律意见或平台审核。

## 制作流程

完整制作按阶段门推进；第 3 步的三条支线并行，其余阶段不越级。进入第 3 步前先完成模型选择（见“模型与工具”）：视频、图片、TTS 三类模型由用户从 Ark 官方支持且当前身份已开通的清单中选定，记录在项目 `settings/models.json`，此后三条支线的请求 JSON 和样音脚本只用记录过的模型：

编剧、导演流程可参考[火山方舟 Gallery 创作实践](https://ark.volcengine.com/region:cn-beijing/docs/create-videos-with-literary-copyright)，但不把案例或样片审核当作官方剧本评定标准。

1. **剧本定稿**：编剧完成并锁定 `screenplay/`——集/场编号、故事事实、对白、动作和时长。
2. **资产 Markdown**：导演依据定稿剧本和当期平台提示词规则、政策要求，生成所需的 `assets/*.md`。每条资产写明用途与出场场次，并按所在文件的模型写详细、可直接用于生成的专用描述（Seedream 类：character、weapons、scene、props、animals；Seedance 类：actions、sound、effects），同一文件不混写两类描述；专用描述由条目的用途、规格、属性、反锁、变化与备注和参考图融合而成，Seedream 类按“主体 + 行为 + 环境（按需补充风格、色彩、光影、构图）”、Seedance 类按“素材指代 → 一句话概述 → 具体情节描述 → 结尾”的官方推荐格式书写。
3. **三条支线并行**：都只依赖第 1、2 步，彼此不互为前提，谁先完成不约束另外两条。
   - **参考图**：按 Seedream 类资产的描述，在 `reference/<类别>/<ID>.md` 写出图片提示词与请求 JSON（模板 `references/templates/reference-image.md`），生成并逐张验收。
   - **角色音色**：按资产中的角色声音设定，用用户为项目选定的 Ark TTS 模型为每个有台词的角色生成固定样音 `tones/<角色名>.mp3`，并在 `tones/tones.md` 登记角色与音色的绑定；清单里没有可选的语音模型时（例如当前身份没有 Agent Plan 语音套餐）检查 Seed-Audio 1.5 备选。脚本与规则见 `references/tts.md`。
   - **分镜**：依据剧本和 `assets/` 编写 `storyboard/EP001-S001-001.md`（模板 `references/templates/storyboard-shot.md`），先核对用户选定的视频模型及任务模式支持的生成时长，按剧情节拍拆镜；分镜头部秒数、提示词时间轴与请求 `duration` 同步。每镜依次写全镜头设计表、资产分镜描述、资产绑定表和音色绑定表，再把它们融合成视频提示词（`## 视频提示词`，按实际所选 Seedance 型号与任务模式的官方指南组织）和请求 JSON，按资产 ID 与约定路径引用参考图和样音；编写分镜时不要求参考图、样音已经生成。
4. **汇合门**：参考图、音色绑定、分镜三项全部完成并通过预检后，才用分镜 Markdown 提交视频生成；逐镜核对清单见 `references/storyboard.md` 的“汇合门”。
5. **验收与交付**：按 `references/media-review.md` 验收视频，通过后保存到 `$项目文件夹/video/` 即完成交付。后期剪辑完全由用户在自己的视频软件中操作，agent 不做剪辑、字幕、混音与母版导出。

任何阶段发现上游事实或资产需要变更，先更新其权威文件，再复核所有受影响的下游产物并重新通过对应阶段门。上游未完成时列明缺项并停止依赖它的后续生成；用户仅委托其中一阶段时，不强制生成无关资产或媒体。资产、分镜、tones.md 等文件已存在时，沿用原文件、替换或删除都必须先询问用户，确认后再执行；未确认前只读取、比对和报告差异。剧本、资产、参考图、tones.md、分镜及生成记录必须使用同一角色/场景/资产 ID，并在交接时核对版本与状态。

## 模型与工具

视频、图片、TTS 用哪个模型没有内置默认值，一律按“Ark 官方支持且当前身份已开通，由用户选择”执行。每个项目第一次生成前运行 `python scripts/ark_film_models.py list`（只读查询：官方目录、账号权益、可调用资源和接入点状态，报告 CLI 版本、查询时间和失败范围；公开支持不代表账号开通），把清单交给用户，再按用户点名的调用 ID 运行 `select`，记录到项目 `settings/models.json`。请求 JSON 的 model 只能填记录过的调用 ID：执行器、预检和样音脚本只放行它们，并固定在核验所选的 profile 上调用；项目尚未选择模型时不做离线预览、`--dry-run` 或提交。清单里没有想要的模型时，如实报告它在哪一组、缺什么证据，不替用户挑模型，不擅自换模型、开通服务或改 profile。角色样音走 `arkcli +gen --modality audio`，该命令面向 Agent Plan 个人版/企业版；清单的语音一栏没有可选模型时，检查 Seed-Audio 1.5 备选，并按 references/tts.md 的备选来源由用户在 skill 之外制作；两条路径都不可用才列为阻塞项并报告，不猜模型 ID、不回退外部语音服务。见 references/models.md、references/ark-cli.md、references/tts.md。

官方文档以本地 Markdown 缓存优先，避免每次联网重读：需要官方规则、参数或政策原文时先读本地 .md。本地没有对应 .md 时，先用 Ark CLI 文档命令或已知官方地址获取并保存为 .md，再引用；本地已有 .md 时查看其登记的检索日期，超过一个月的重新获取并覆盖保存、更新检索日期，一个月内的直接使用并标注快照日期。skill 自用的官方文档保存在 references/official/（逐文件的检索日期与来源见其中的 sources.json、INDEX.md；主体为 2026-12-16，语音模型相关文档为 2026-12-19）；项目 Agent 需要的官方文档保存在 $项目文件夹/official/，并在该目录登记来源 URL 与检索日期。缓存便于离线查阅，但不保证始终是最新版本；首次使用、CLI/schema 与缓存不一致、模型或规则可能变化、以及政策发布前，仍按 references/generation.md 核验当期官方资料；无法联网时明确标注快照日期，不声称已确认当前规则。

## 剧本

剧本按常规可拍摄格式撰写/返修，默认每集65–120秒，但这是建议值、不强制执行：修改剧本逻辑后内容增加时，时长随内容相应增加，不靠压缩节奏或删减情节凑时长；若分集任务尚未指定时长，先询问采用默认建议还是自定义时长；用户已指定则直接执行。保留全部情节，放不下就增加集数。用户修改剧本后，分镜内容与时长须同步调整，按新剧情重排镜头与时间分配，不得直接压缩时长。详见 references/screenplay.md、storyboard.md；评审使用 [技能自定义标准](references/review.md)，不是方舟官方评分表。所有剧本用通用标准，科幻、玄幻、奇幻等设定类作品在同一张结论表里追加设定类要求。

剧本正文的剧情段落以固定标记开头，便于检索和修改：场景标题写明场次编号、内外景、地点、时间（`## EP001-S001 外景·学校门口·清晨`，不加标记）；`[ACTION]` 动作与环境；`[DIALOGUE]` 人物对白，单独成行，人物名后接台词；`[PARENTHETICAL]` 语气或动作提示，确有必要时单独成行、放在所提示对白的上一行，如 `[PARENTHETICAL]（低声）`；`[TRANSITION]` 转场提示，需要时再写。只用这四种标记。标记只作用于剧情段落，标题与审校表除外；送入生成提示词或 TTS 前移除标记，保留原句与语气。

## 资产

剧情中出现的角色、服装、场景、道具、武器、机械、动物、动作、特效、声音记录在项目文件夹 assets/ 下的 character.md、scene.md、weapons.md、props.md、animals.md、actions.md、effects.md、sound.md；服装与机械不单独设类，统一归入 props.md。按文件确定规格、属性与提示词描述，同一资产 md 内 Seedream 描述与 Seedance 描述不得并存：character.md、weapons.md、scene.md、props.md、animals.md 只按 Ark CLI Seedream 的角色、武器、场景、道具（含服装、机械）、动物提示词规则编写；actions.md、sound.md、effects.md 只按 Ark CLI Seedance 的动作与打斗、声音、特效提示词规则编写。机械与动物特征并存的对象只归入 props.md 的机械类，不在 animals.md 重复建档。每条必填用途、出场场次、规格、属性、反锁（不得出现或不得改变的内容）、参考图、变化与备注和所属文件的专用提示词描述；专用提示词融合这些字段写成，排在描述字段的最后，须详细、可直接用于生成，并符合当期 Seedream/Seedance 提示词规则和政策要求。要生成参考图的条目依次以 `[SEEDREAM]提示词` → `媒体状态` → `生成记录` 表结尾：`[SEEDREAM]提示词` 紧挨在媒体状态上方，媒体状态之后是“时间 | 请求 | 响应 | 状态”的横向生成记录表，每执行一次生成多一行，由执行器写入；不生成参考图的条目不写这三项。actions.md、sound.md、effects.md 的 `[SEEDANCE]提示词` 特殊处理：不单独提交生成，只为后续分镜提示词提供部分参考。角色条目写明稳定的声音设定（性别、年龄感、音色、语速等），它是生成角色样音的依据。

生图布局除高挑动物组合板为 9:16 外统一 16:9 画布，并关闭水印：角色用三视图板（正面|侧面|背面三栏等高、脚踩同一水平线）；武器用单件主展示板（居中、长武器占宽 70%~80%）；场景用场景设定板（一图一个空间，场景与背景层次分明）；道具（含服装、机械）分简单单件板与复杂多视图板，服装类参考图只生成服饰单品（平铺或悬挂），不生成人物穿着；动物分横向全身板（16:9，头前留 15%、尾后留 10%~15%）与高挑组合板（9:16，上侧全身、下侧左右两个特写框）。分辨率默认 1.5K（16:9 约 2048×1152，约 236 万像素，在 261 万像素的默认上限之内），简单道具与简单武器可用 1K；2K（16:9 约 2816×1584，约 446 万像素）超出默认像素上限，仅在用户或项目明确上调后使用。边缘留白 5%~10%；项目另有画幅要求时以项目为准，但同类资产的视图风格保持一致。存在变身或形态切换状态时，assets 为该状态单独建条目并额外生成一张参考图，配色参照未变身之前的基准。剧本、assets、分镜的 Markdown 中，Seedream 提示词内容一律以 `[SEEDREAM]提示词：` 开头，Seedance 提示词内容一律以 `[SEEDANCE]提示词：` 开头；这两个标记只用于标注提示词字段，不属于剧本正文的四种标记。上述分类是本 skill 的资产组织规则，具体字段见 references/assets.md，不是新增 API 参数。影响剧情事实、资产出场、状态或动作地点的资产与正文修改，须同步另一侧并在交付前双向核对；仅优化提示词措辞时，复核是否改变了事实或可见特征，不要求为纯措辞调整改写剧本。Seedance 生成视频不加入主题音乐和 BGM，配乐不写入提示词和请求 JSON，只可作为后期建议记录。详见 references/assets.md。

所有项目 Markdown（尤其 assets/*.md）统一以 UTF-8 无 BOM 写入；写完严格按 UTF-8 回读并校对中文。优先先写 UTF-8 源文件，再用 scripts/write_utf8_markdown.py 校验并落盘；禁止使用系统默认代码页或有损终端管道。若发现字面问号替代或乱码，先找版本历史/备份/权威原稿；问号替代无法逆向恢复，禁止凭猜测覆盖。详见 references/assets.md。

## 分镜与提示词

分镜详见 references/storyboard.md。分镜与参考图、角色音色并行编写，只依赖剧本与 assets/：先读本场次涉及的资产条目，每镜在镜头设计表、资产分镜描述、资产绑定表和音色绑定表中写清本镜可见/可听的具体描述、资产来源与本镜素材，不能只列名称、ID 或链接；视频提示词融合这些表格；提示词结构、运镜写法和生成限制按实际所选 Seedance 型号、版本与本镜任务模式对照方舟官方文档（2.5 系列示例见 references/storyboard.md），不跨型号套用；外观类的 `[SEEDREAM]提示词` 是外观基准；动作、声音、特效的 `[SEEDANCE]提示词` 只作部分参考，分镜取用与本镜有关的部分并按本镜改写（素材重新编号、时间轴按本镜时间窗），本镜的姿态、运动、拿取、交互和首尾状态由分镜补全。素材按约定路径引用：角色图 `@reference/characters/<ID>.png`、需要音色参考时使用 `@tones/<角色名>.mp3`；无对白镜头、严格首帧或首尾帧模式不加入音频参考项；接力帧 `@reference/relay/<上一镜镜号>-L.png` 在上一镜验收后才存在，分镜里先写明接力关系，提交本镜前再回填路径。每次写角色图片提示词，先读 references/seedream-character-image-guide.md；图片和视频提示词完成后按 references/policy.md 自检，并在交付前修正不符合项。

## 项目目录

项目目录约定、封面规格见 references/deliverables.md。新项目建议使用 novel/、screenplay/、settings/、storyboard/、assets/、reference/{characters,scenes,weapons,props,animals,relay}/、video/、publish/、evidence/、editing/、official/、back/、record/、music/、scripts/、tones/。reference/ 的子目录与五类 Seedream 资产 md 对应（characters、scenes、weapons、props、animals），服装与机械的参考图统一放 props/，relay/ 存放接力帧。tones/ 存放角色固定样音 mp3 与音色台账 tones.md。music/ 存放用户自己的音乐文件，供后期剪辑使用；这些文件不进入 Seedream/Seedance 提示词或请求 JSON，配乐建议仍只记录在 sound.md 的“配乐建议（不进入生成）”小节，版权与授权由用户自行确认。editing/ 留给用户自己的剪辑工程文件，agent 不写入。settings/ 存放用户自己的平台凭证与配置，主要为 JSON（如 Ark API Key、CLI profile 或其他平台凭证），由用户提供和维护；agent 只读取本次需要的配置项，不输出、不复制密钥明文到对话、Markdown 记录、提示词、请求 JSON 或 record/ 日志，记录里只写使用了哪个配置文件或字段名，也不把该目录纳入交付物；其中 `settings/models.json` 是例外，由 `scripts/ark_film_models.py select` 按用户选定的视频、图片、TTS 模型写入，只含调用 ID 与 profile 名称、类型，不含密钥，是执行器放行模型的依据；提交或同步仓库前确认凭证文件未进入版本控制。evidence/ 由用户自行存放上架所需的证明材料（操作截图、软件著作权登记文件、授权书、备案材料等），agent 不代为生成、修改或伪造，交付时只核对清单与可读性并提示缺项。项目代理运行逻辑的辅助代码（python、shell、html 等脚本）统一保存在 $项目文件夹/scripts/，不散落在 assets/、storyboard/、reference/ 等内容目录；本 skill 自带脚本位于 scripts/，复制到项目时放入该目录并保持原文件名。此处目录及 EP 命名是通用示例；先读取项目 AGENTS.md 和用户当前要求，按其指定路径、编号和现存资产工作，不覆盖旧稿或擅自迁移。

## 生成记录

分镜文档按 EP001-S001-001.md 命名；图片提示词文档与图片同名，放在 reference/ 对应子目录（`reference/characters/C01.md` 对应 `C01.png`）。图片/视频 Markdown 的提示词区始终只有一份当前版本；用户修改提示词时原位更新，不累积提示词历史。请求 JSON 以 `json` 代码块保存在该 Markdown 的 `## 请求 JSON` 小节下，执行器直接以该 Markdown 路径为输入；其他 JSON（素材内容项说明、示例）不放在标题含“请求”的小节下，避免被当成请求。每个图片/视频 Markdown 的 `## 生成记录` 是一张横向表，表头“时间 | 请求 | 响应 | 状态”，每执行一次生成多一行：时间、该次完整的 Ark 请求与响应 JSON、状态（request hash、task ID、错误与落盘路径在“查看状态 JSON”里）；JSON 在单元格内按原样呈现，不概述、不改写；同一异步任务轮询只更新所在行，不覆盖其他行。参考图生成后，执行器按图片 Markdown 选定的实际归属资产，将主图和变体图的记录汇总抄回对应 `assets/*.md` 条目；抄本只供查看，恢复与防重复提交以各图片提示词 Markdown 为准，匹配变体记录损坏时保留原抄本并警告。

记录的状态决定下一步：`completed` 已完成并落盘；`failed`、`cancelled` 为 Ark 明确失败；`not_submitted` 表示执行器证明请求没有发到 Ark（本地校验未过、命令行超长、CLI 参数校验失败等），修正后可直接重提；`unknown_or_running` 表示提交结果无法证明（网络中断、CLI 异常退出或仍在运行），必须先查清，不得重复提交——用 `--resume-task <task-id> --confirm` 续查已记录的任务，用 `arkcli gen list` 查到任务后以 `--attach-task <record-id> --task-id <task-id> --confirm` 接续，确认 Ark 上没有任务后以 `--abandon-record <record-id> --confirm` 关闭记录。中文参数说明留在 Markdown；API body 只含当前模型 schema 支持的原生字段，唯一例外是素材内容项的 `url` 可写 `@项目相对路径`（如 `@reference/characters/C01.png`、`@tones/林云舟.mp3`），由执行器在提交时经 arkcli +gen 上传并换成可访问地址；其余字段不得加入本地路径、speaker_id/voice_id、审核状态等非 API 参数。每个有台词的角色在项目 tones/ 固定一段经确认的样音。仅在有对白且模型和任务模式支持音色参考的镜头中复用同一文件，不按镜头重生成；Seedance 源视频不得生成或烧录字幕及其他叠加文字，字幕留待后期单独制作。详见 references/storyboard.md、references/assets.md。视频统一写在项目根目录的 video/，接力帧写在 reference/relay/；覆盖已有文件前，执行器先把原文件复制到 $项目文件夹/back/。EP001-S001.mp4、EP001-S001-F/L/K.png 仅为通用示例，编号沿用剧本场景标题，L 只在生成后存在。不另存同基名 `.response.json` 或 `.execution.json`。

## 执行器

项目级只读预检使用 `python scripts/ark_film_preflight.py .`，准备提交单镜时加 `--shot storyboard/EP001-S001-001.md`。新视频提交前执行器自动检查当前分镜的资产 ID、剧本场次、参考图验收、音色绑定、资产绑定表与音色绑定表、视频提示词、请求和接力依赖，缺项时不提交、不写记录；请求的视频模型还必须是用户为项目选过的调用 ID，否则以 `model_selection` 不通过。三条支线仍可并行，普通预览与旧任务恢复不受此阶段门限制。安装、自定义目录和人工核验边界见 [references/preflight.md](references/preflight.md)。

唯一通用图片/视频执行器 `scripts/ark_film_generate.py`（与 `ark_film_voice.py`、`ark_film_preflight.py`、`ark_film_models.py` 一起复制到项目 `scripts/`，保持原文件名）。请求 JSON 的 `model` 只能是项目 `settings/models.json` 记录的允许值（见 references/models.md），否则离线预览、`--dry-run`、`--confirm` 都不调用 arkcli。本地素材路径会先解析符号链接并限制在项目根目录内；项目外路径在进入上传计划前拒绝。用法：`python scripts/ark_film_generate.py <图片或分镜 Markdown> --kind image|video`。不带开关只做离线校验和路由预览（走 raw API 还是经 `arkcli +gen` 上传本地素材、命令行长度、将上传的文件），零网络、不写记录；加 `--dry-run` 为 arkcli 客户端预览，同样零网络、不写记录；只有取得用户对该次生成的明确确认后才加 `--confirm`，它同时授权把请求引用的本地素材上传到账号的 TOS。执行器原样传递编辑后的完整 JSON，不静默丢字段：不含本地素材的请求走 raw Action；含本地素材的请求走 `arkcli +gen`，视频的其余顶层字段经 `--extra-body` 原样合并，图片只映射有专用 flag 的字段，映射不了的字段直接拒绝提交而不是丢弃。失败不自动重试；相同请求已完成时需显式 `--regenerate` 才会再次付费生成。Windows 上执行器直接调用 shim 背后的 arkcli 可执行文件（`.cmd` shim 会破坏 JSON 引号），找不到时用环境变量 `ARKCLI_FILM_CLI` 指向它。详见 references/generation.md。

角色样音使用 `scripts/ark_film_voice.py`：`--character <角色名> --speaker <官方音色ID> --text "<样音>"`，默认离线预览，`--dry-run` 为客户端预览，`--confirm` 才真实合成，并把样音存为 `tones/<角色名>.mp3`、在 `tones/tones.md` 登记（覆盖前备份）。TTS 模型取用户为项目选定的调用 ID：用 `--model` 指定，省略时用 `settings/models.json` 记录的语音默认值，两者都必须在记录的允许值里，没有内置默认模型（见 references/models.md）；不猜模型 ID、不回退外部服务。语音/TTS 生成必须取得针对该次音频生成的明确授权；图片/视频执行器的 `--confirm` 不等于 TTS 授权。提示词编写授权不等于媒体生成授权。不得为技能验证提交生成任务。

其他细则见 references/generation.md：执行前先核对本机 CLI Action/schema、当前模型 supported_params、帧连续性、台词/声音及预计时长；官方契约不支持的字段不得写入 JSON 或声称已生效。视频生成字段按镜头目标选择：只在确实需要下一镜接力帧时请求 `return_last_frame=true`；按剧情是否需要声音设置 `generate_audio`，禁止执行器强加字段。画幅与分辨率默认横屏 16:9（竖屏 9:16），图片与视频统一横屏，图片总像素不超过 261 万像素（对应 1.5K 档位）、视频 720p；用户或项目可改用平台支持的其他比例与分辨率，改动前按当期模型文档与 CLI schema 核验。图片和视频请求都必须关闭水印：请求 JSON 显式写入 `"watermark": false`，不依赖模型默认值（图片接口默认开启水印，视频接口默认关闭但仍显式写 false）；只有用户明确要求水印时才改为 true 并在记录中注明。

## 工作模式与规则优先级

检查 drama/短剧项目时，检查项目内相关剧本、设定、资产、分镜、提示词/请求文档及生成记录的编剧、导演、平台提示词规格和政策风险；发现可确定的问题，在授权项目范围内直接增删改并复核，不只列建议；但目标文件已存在时，沿用原文件、替换或删除须先询问用户，确认后再执行；替换或删除前先把原文件复制到 $项目文件夹/back/ 留存。按请求进入编剧/返修、剧本评审、资产建库、图片提示词/JSON、角色音色、导演分镜、视频提示词/JSON、视频交付模式，分别读取 references/screenplay.md、review.md、assets.md、seedream-character-image-guide.md、tts.md、storyboard.md、generation.md、post-production.md；生成后读取 references/media-review.md 核验实际媒体；写分镜和提示词前先读取本场次涉及的资产条目；涉及发布合规时读取 policy.md，交付路径和封面时读取 deliverables.md。先读取项目 AGENTS.md、现行角色基准和资产状态。项目规则与用户当前要求优先于本技能默认值。

离线时可先用 references/official/ 文档作为工作底稿；它们不是当前契约。首次使用、CLI/schema 与快照不一致、模型或规则可能变化，以及音频/视频限制需要确认时，必须按 references/generation.md 核验当期官方资料和本机 CLI schema；无法取得实时资料就明确标注未核验，不把快照数值当作现行限制。Seedream 按 image-generation-api.md 的模型参数、输入限制和提示词长度要求；Seedance 按实际选定型号及任务模式查对应官方提示词指南、模型说明及创建视频任务 API；2.5 的本地文档只作相应型号的快照，不作为其他型号的依据。优化建议不是 API 规范，须核对它仍匹配真实参考素材、剧情、人物连续性、项目音频约束及当前模型 schema。不得把提示词建议、工作流备注或本地路径写成 API 字段（素材 `url` 的 `@项目相对路径` 写法除外，见“生成记录”）。

政策自查要定位具体文本/镜头/素材、说明依据和风险、提出最小修订并复查；只报告文本初筛结果和待人工/平台核验事项，不承诺合规审批、备案、许可或发布通过。实际图片、视频或 Ark 语音/TTS 生成必须针对本次任务另获明确授权。生成时按项目约定关闭水印不等于免除标识义务：对外发布前须由用户按《人工智能生成合成内容标识办法》和平台要求，在成片上自行添加 AI 生成的显式标识，交付时必须把这一项列为必办事项提醒用户（见 references/post-production.md）。
