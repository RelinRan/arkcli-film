# 请求 JSON 与通用执行器

官方文档正文快照（逐文件检索日期见 `references/official/sources.json`）缓存在 references/official/；快照仅代表检索时内容，不保证当前仍有效：ark-cli.md、chat-and-generation.md、seedream-5-5.md、image-generation-api.md、seedance-2-5.md、seedance-2-5-prompt-guide.md、create-video-generation-task-api.md、get-video-generation-task-api.md、ark-document-skills.md，以及语音模型相关的 agent-plan-personal-voice-model.md、agent-plan-enterprise-voice-model.md、seed-audio-1-5.md（角色样音见 [tts.md](tts.md)）。

## 官方文档的本地缓存与更新

需要官方规则、参数或政策原文时按“本地 .md 优先”处理，避免重复联网读取：

1. **本地已有对应 .md**：先查 `references/official/sources.json`（项目内为 `$项目文件夹/official/sources.json`）登记的检索日期。自检索日期起未超过一个月的直接读本地文件，并在产出中标注快照日期。
2. **检索日期超过一个月**：用 Ark CLI 文档命令或 sources.json 中登记的原地址重新获取，覆盖保存为 .md 并更新检索日期；过期快照不得当作现行规则引用。
3. **本地没有对应 .md**：先用 Ark CLI 文档命令或已知官方地址获取并保存为 .md，再引用；只有确实无法落盘时才临时联网查阅，并在交付说明中标注“未缓存、未落盘”。

保存位置：skill 自用的官方文档保存在 `references/official/`；项目 Agent 需要的官方文档保存在 `$项目文件夹/official/`。两处都用 `sources.json` 登记文件名、来源 URL、检索日期和状态。政策页面等只能取得 HTML 的，保留原始 HTML 并在 sources.json 登记，工作要点摘录进 `references/policy.md`。缓存只用于检索和引用，不改变“以当期官方文档和 CLI schema 为准”的规则；缓存与 CLI schema 冲突时按本文件“生成前的命中率预检”重新核验。

官方文档中的推荐提示词长度与 API schema 的硬性字段/取值限制分开处理；不得把建议长度当作 API 参数或据此机械截断。提示词过长时先去重、压缩表达，保留剧情因果、主体/素材绑定、连续性和必要约束；最终请求字段以当前具体模型的 schema 为准。

## 生成前的命中率预检

生成次数不能代替设计验收。每张图、每个镜头在提交前先做一次独立预检并修复可预见的歧义；预检记录为“通过 / 待修 / 不适用”，不以提示词检查代替真实媒体验收。

1. **锁定目标**：用一句话写清本次输出的唯一用途和必须读到的视觉/叙事结果。区分必需项、可选项和明确排除项。一个短镜头只安排一个主要动作、一个主要摄影机运动；超出可读时长的事件拆镜。
2. **锁定输入**：逐一核对参考图/视频/音频真实存在、清晰、方向正确且符合政策；按上传顺序列出素材编号、角色/场景/动作等职责和保持不变的特征。只传对本镜有贡献的少量素材，避免相似角色图、互斥服装状态、重复或相互冲突的风格参考。不得只靠参考图中的文字标签映射身份。按实际模型和输入方式核验 Ark 对真人脸参考素材、素材来源和肖像权的现行准入规则；离线指南中的限制须先由当前官方资料确认，不得当作所有模型和输入方式均适用的规则，也不得尝试绕过审核。
3. **锁定连续性**：对照剧本、资产 ID/状态和相邻镜的实际验收帧，核对人物数、位置、朝向、持物手、服装/伤情、光线、时间和镜头轴线。Seedance 图生视频首帧/首尾帧与包含音频参考的全模态参考是互斥任务；需同时提供音色与尾帧时，只能把尾帧作为普通参考图并在提示词指定“首帧为图片N”，接受其一致性弱于 `first_frame`，或改用 `first_frame` 并把配音移至后期。不得混用互斥 role。
4. **锁定动作与时间**：按时间顺序写可观察的起始姿势、触发、动作路径、接触/反应、结束姿势；注明角色和物件相对画面或固定地标的位置。对白绑定唯一说话人、原句和时间窗；先按实际所选模型与任务模式确认生成时长范围，再按 [分镜时长规则](storyboard.md) 拆镜。动作、台词、运镜、停顿须落在本镜选定时长内，顺序事件不能写成同时发生；普通生成的 `duration` 必须是与分镜头部和提示词时间轴一致的整数秒。
5. **锁定摄影和声音**：开场构图、一个主运镜及终点构图相互可执行；注明主体保持在画面的位置、焦点目标和必要光线。需音色参考时逐一对照 `tones/tones.md`，按 `content` 顺序登记音频编号、角色映射和逐句台词归属；多人对话不得依赖模型猜测。提示词的 `voice_spec` 与台账一致，并写明只参考对应音频的音色、不参考内容和台词。声音只写该镜头需要的对白、现场环境声和动作声；无对白镜头不可凭空加语音。是否提交音频项、`generate_audio`、`return_last_frame` 等字段由镜头用途与当前 schema 决定，不以默认强制字段替代判断。
6. **排除冲突**：删去重复形容词、不可见心理、没有参照物的相对指令、互相矛盾的景别/方向/动作，以及冗长的“不要”列表。负向约束只保留针对该镜头高概率失误且模型支持的项目；把“不要变形”改成可执行的正向动作、位置和状态描述。
7. **核对请求与政策**：按当前模型任务类型逐项校验 model、必填字段、素材数量/大小/role、duration、ratio、resolution、`watermark`、音频和输出选项；若用参考音频，核对其时长、格式、数量和大小上限，并检查全模态参考与首帧/首尾帧 role 是否冲突。提示词做政策初筛，引用权利/肖像素材具备授权依据。区分内容风险初筛与 Ark 平台实际审核结果。

预检表应至少记录：镜头 ID、剧情目的、必需结果、输入素材职责、起止状态、动作时间轴、摄影路径、声音、模型/任务类型、schema 核验时间、政策检查和未决项。任一必需素材缺失、状态冲突、时间超限或 schema 未确认时先修计划，不提交请求。预检结束时逐项标记“通过 / 待修 / 不适用”，并把最终提示词和请求值冻结到唯一 Markdown 记录；存在任一“待修”时不得提交。所有生成都需在当次明确授权范围内，预检通过不等于生成授权。

### 失败归因与单变量修订

媒体未达标后先按验收项分类：身份/状态漂移、构图遗漏、动作顺序/手部交互错误、空间或运镜错误、对白/声音错误、技术解码问题、政策拒绝。记录“预期 → 实际 → 最可能原因 → 最小修订”，只更改与根因对应的提示词、参考素材、任务模式或原生 API 字段；不要同时改多个无关变量。若问题来自镜头承载过多或时长不够，先重分镜，不靠堆提示词补救。新的远端调用需符合当次授权范围，执行器不得自动重试。

## 画幅与分辨率默认规格

默认横屏 16:9，竖屏 9:16；图片与视频统一横屏比例（竖屏项目统一 9:16），参考图默认以约 **1.5K 画面规格**为目标（不是所有模型的档位参数），视频分辨率 720p。参考图默认按 16:9 板式生成；竖屏项目为 9:16 时需先确认参考图是否改为 9:16 板式，避免 Seedance 裁剪、拉伸或变形。

本 skill 的默认验收口径是图片总像素不超过 261 万像素。Seedream 5.5 的档位在 16:9 下约为：1K = 1424×800（约 114 万像素）、1.5K = 2048×1152（约 236 万像素）、2K = 2816×1584（约 446 万像素）。因此：

- 显式填写所选型号支持的 `size`。Seedream 5.5 可用 `"1.5K"`（简单道具、简单武器可用 `"1K"`），省略则默认 2K。Seedream 4.0 不支持 `"1.5K"` 档位，横屏可按当前契约用 `"2048x1152"`，竖屏用 `"1152x2048"`，并省略该型号不支持的 `output_format`。使用实际生成文件的格式和扩展名。
- 2K 超出 261 万像素的默认上限，只在用户或项目明确上调后使用，并在该次预检里记录“像素上限已由用户调整为…”。
- 261 万像素不是平台限制，是本 skill 的默认值；以上档位像素来自 2026-12-16 的官方快照，使用前按当期文档与实际返回核对。

以上是本 skill 的默认值，不是平台唯一允许的规格。用户或项目可指定其他比例与分辨率，只要当前图片/视频模型和当次 CLI schema 支持即可；执行前按当前模型文档与 `supported_params` 核验，不支持的组合先报告并请用户改选，不静默替换成别的规格。以像素值方式请求图片时，须同时满足模型的总像素与宽高比两条限制（离线快照中 Seedream 5.5 为总像素 [921600, 8294400]、宽高比 [1/16,16]，使用前按当期文档核验），不能只满足其一。竖屏项目在开工时确认 9:16，并同步参考图、封面、字幕安全区和成片导出规格。

## 水印默认关闭

图片和视频生成都必须关闭水印：请求 JSON 显式写入 `"watermark": false`，不依赖模型默认值。Ark 图片生成接口的 `watermark` 默认值为 `true`，不显式关闭会在右下角加“AI 生成”水印；视频生成接口默认 `false`，但仍显式写 `false`，返回尾帧是否带水印同样由该参数决定。执行器在离线预览和提交前检查该字段，缺失或为 `true` 时给出警告，修正请求后再提交。只有用户明确要求水印时才改为 `true`，并在生成记录中注明原因；经 `arkcli +gen` 提交时执行器传 `--watermark=false`，同样不用 CLI 默认值替代。

关闭水印不等于免除标识义务：按《人工智能生成合成内容标识办法》和平台要求，对外发布前须由用户在成片上自行添加 AI 生成的显式标识，交付时把这一项列为必办事项（见 [post-production.md](post-production.md)）。

当目标模型和当前 API schema 明确支持 Seedance 2.5 Draft 模式、且用户已同意这一步的额外生成时，可对动作复杂、构图风险高或前镜衔接敏感的镜头先做 480p Draft 预览，先检查动作、调度与提示词意图，再用该 Draft 任务 ID 生成正式片；样片（Draft）模式仅 Seedance 2.5 标准版（`doubao-seedance-2-5-260628`）支持，Seedance 2.5 Flash、2.6 和 2.6 Flash 均不支持，Draft 预览按官方说明计费，故只用于一次完整生成的风险明显高于预览成本的镜头。Draft 与正式片的参数自动复用/禁止重复传入规则、有效期、分辨率和计费按当前官方文档核对。Draft 不作为强制步骤，也不自动生成；若不支持或用户未选此路径，使用增强预检后的正式请求。

## 请求 JSON 与生成记录的位置

JSON 是目标接口的原生请求 body，只放官方文档和当前 model supported_params 支持的字段。唯一的例外是素材内容项的 `url` 可写 `@项目相对路径`（见下文“本地素材如何进入请求”），由执行器在提交时换成可访问地址。

- **图片**：图片提示词 Markdown 与图片同基名，放在 `reference/` 对应分类目录（`reference/characters/C01.md` ↔ `C01.png`）；分镜关键帧放在 `reference/frames/`（`EP001-S001-001-F.md` ↔ `EP001-S001-001-F.png`），请求 JSON 以 `json` 代码块保存在该 Markdown 的 `## 请求 JSON` 小节下；不再单独保存请求 .json 文件。
- **视频**：分镜 Markdown 就是对应的记录文档，请求 JSON 同样写在它的 `## 请求 JSON` 小节下；视频文件保存在项目根目录的 `video/`。
- 每份 Markdown 的提示词部分始终只保留一份当前文本，修改即原位更新。执行器只读取唯一的 `## 请求 JSON`（英文 `## Request JSON`）；该小节必须只有一个围栏 `json` 块。缺失、重复、语法错误或与 `--kind` 不符都停止，不从示例或历史记录回退。
- **生成记录**：图片提示词 Markdown 与分镜 Markdown 都有 `## 生成记录` 小节，是一张横向列表，表头“时间 | 请求 | 响应 | 状态”，每执行一次生成多一行。每行完整保存该次的 Ark 请求、Ark 实际响应、状态与错误信息，JSON 在单元格内按 JSON 原样呈现；路由、CLI 参数、上传的本地素材清单、落盘路径、备份路径、request hash 和 task ID 随该行一并记录，其中 request hash、task ID、状态、错误、落盘路径及 `saved_file_sha256` 显示在“查看状态 JSON”里，其余在行内的机器数据里。不同生成轮次各占一行，不能合并；同一轮次也只占一行。多行 JSON 放不进 Markdown 管道表，生成器因此写成 HTML 表格，JSON 折叠显示。异步轮询只更新该次生成所在的行，不覆盖其他轮次的记录。
- **抄回资产条目**：参考图生成后，执行器按图片 Markdown 中选定的实际归属资产，把同一资产主图和变体图（如 `C01.md`、`C01-表情.md`）的全部记录行汇总到 `assets/*.md` 的对应“生成记录”表（见 [assets.md](assets.md#媒体状态与生成记录)）。抄本只供查看，恢复与防重复提交以各图片提示词 Markdown 为准；发现匹配变体记录损坏或抄写失败时只给出警告并保留原抄本，不影响已完成的生成。
- 项目级操作日志另记在 `$项目文件夹/record/`，按时间写明做了什么、涉及哪些文件、结果与原因，与 Markdown 内的生成记录表互补，便于溯源和快速定位问题。
- 请求与响应完整保存在记录表和同一 Markdown 内的机器可读记录中；不另存同基名 `.response.json` 或 `.execution.json`。生成日期、落盘路径和媒体验收结论另写在 `## 媒体验收` 小节，不伪装成 Ark 响应字段。

成功后执行器立即转存结果（图片、视频的地址有时效）：图片按 `data[].url` 或 `data[].b64_json` 落到该图片 Markdown 的同目录，按实际编码选扩展名。组图按返回槽位编号，第 1 项使用基名，第 2 项用 `-02`，即使前面的项失败也不补位；视频下载到 `video/<分镜基名>.mp4`（请求 mov 时为 `.mov`）；请求了尾帧时要求 `last_frame_url`，先暂存视频和尾帧，解码并转为真实 PNG 后才安装这组文件。尾帧发布到 `reference/frames/<分镜基名>-L.png`；缺 Pillow 或尾帧解码失败时不把临时文件当作正式输出。覆盖已有文件前，执行器先把原文件复制到 `$项目文件夹/back/`。`--project-root` 指向项目根目录；它是本地输出路径，不是 API JSON 字段。其他项目按其 AGENTS.md 和用户指定路径执行。

Seedance 音频/视频/图片数量、格式、单段时长、总时长、文件大小、请求体大小、任务 ID 和产物 URL 有效期会随模型、版本、任务模式和 API schema 改变。每次生成前按当前实际 model ID/endpoint 查询 Ark 官方模型文档与 `supported_params`，并核对本机 CLI schema；将核验日期、来源和实际限制写入当次预检。离线快照不能作为当前调用的唯一依据。2026-12-23 核验的生成时长示例及编辑例外见 [storyboard.md](storyboard.md)；其他素材限制和后续模型变更仍须逐次核对。

## 执行器用法

通用图片/视频执行器为 `scripts/ark_film_generate.py`，与 `ark_film_preflight.py`、`ark_film_voice.py`、`ark_film_models.py` 一起复制到项目 `scripts/`（保持原文件名）后以请求 Markdown 为输入。

请求 JSON 的 `model` 没有内置默认值：它必须是用户从 Ark 官方支持且当前身份已开通的模型中为该项目选过的调用 ID，由 `ark_film_models.py list` 列出、`select` 记录在 `settings/models.json`（见 [models.md](models.md)）。离线预览、`--dry-run` 和 `--confirm` 都先核对这一点，不在允许值里就不调用 arkcli、不写记录。

新视频提交前自动执行当前镜头的项目预检。缺项时不调用 Ark、不写记录，续查与续下载不受此检查阻挡。全项目扫描、单镜检查、自定义目录与人工核验边界见 [preflight.md](preflight.md)。

| 目的 | 命令 | 网络 | 写入 |
|---|---|---|---|
| 离线预览（默认） | `python scripts/ark_film_generate.py storyboard/EP001-S001-001.md --kind video` | 无 | 无 |
| arkcli 客户端预览 | 同上，加 `--dry-run` | 无（arkcli 自行拦截） | 无 |
| 真实生成（需用户对该次生成的明确授权） | 同上，加 `--confirm` | 有 | 记录表、媒体文件、`back/` 备份 |
| 续查、续下载已记录的视频任务 | `--record-md storyboard/EP001-S001-001.md --resume-task <task-id> --confirm` | 只查询与下载，不重新提交 | 更新该条记录 |
| 续存已返回的图片 | `--record-md reference/characters/C01.md --resume-record <record-id> --confirm` | 只下载 | 更新该条记录 |
| 把查到的任务接到卡住的记录上 | `--record-md <Markdown> --attach-task <record-id> --task-id <task-id> --confirm` | 查询与下载 | 更新该条记录 |
| 关闭确认无任务的记录 | `--record-md <Markdown> --abandon-record <record-id> --note "<原因>" --confirm` | 无 | 更新该条记录 |

- `--kind image|video`：请求类型；离线预览时可省略，由请求形状推断。`--project-root` 指定项目根目录（默认从请求文件所在位置向上探测含 `assets/`、`screenplay/`、`storyboard/` 等的目录）。
- `--dry-run` 由 arkcli 校验参数并返回客户端预览（`dry_run: true`），零网络、不写记录；它不校验模型与账号权限，通过不代表能真实提交。
- `--confirm` 同时授权：提交这一次生成、把请求引用的本地素材上传到账号的 TOS、轮询任务、下载结果到项目目录。提交前先确认模型 ID、费用/数量、引用素材、提示词、输出位置及 JSON 字段。
- `--profile <名称>` 让本次提交和后续轮询使用同一身份，不改默认 profile。模型是记录过的选择时，它固定在核验所选的 profile 上：执行器自动带上该 profile，显式传入别的名称会被拒绝，不会落到另一个账号或另一种计费上。实际使用的名称会写入生成记录，恢复任务时沿用该名称，不允许换身份。旧记录没有保存身份时，恢复前按原提交身份显式指定。
- `--inline-local`：仅图片的 `+gen` 路由可用，把本地参考图改为 base64 内联而不上传 TOS；视频和音频不能内联。
- `--regenerate`：相同请求已完成或部分成功时执行器拒绝重复提交；确需再次付费生成必须显式加该开关。
- 退出码 0 表示生成已完成、预览通过或 `--abandon-record` 成功关闭记录。退出码 1 表示执行失败，包括 Ark 失败或取消、下载失败、未提交及记录错误。退出码 2 表示任务待完成、轮询等待结束或 argparse 拒绝命令行参数，因此还须结合输出和记录状态判断。`--attach-task` 绑定后立即查询一次，按查询结果返回退出码。新任务轮询最长约 30 分钟，每 15 秒查询一次。
- 失败不自动重试。执行器在调用 CLI 前先做本地校验，校验不过的请求不留下记录。

## 本地素材如何进入请求

素材内容项的 `url` 有三种写法，执行器据此自动选择路由：

| `url` 写法 | 路由 | 说明 |
|---|---|---|
| `@reference/characters/C01.png`、`@tones/林云舟.mp3`（`@` 加项目相对路径） | `arkcli +gen`（`route=gen`） | 素材作为 `--input <role>:@文件` 交给 arkcli，由它上传到账号的 TOS 后再提交；视频的其余顶层字段经 `--extra-body` 原样合并，图片经专用 flag（`--size`、`--output-format`、`--response-format`、`--seed`、`--guidance-scale`、`--watermark`）传入 |
| `https://…` | raw API（`route=api`） | `arkcli api <action> --params '<整份 JSON>'`，请求体原样提交 |
| `data:image/png;base64,…` | raw API | 原样提交，但整份 JSON 必须放得进命令行（Windows 约 3.2 万字符）；音频和高清图通常放不下，改用上面两种 |

规则：

- `@` 路径是本 skill 引用项目内文件的写法，不是 Ark API 的取值；执行器解析符号链接后会拒绝项目根目录以外的本地文件，避免把项目外素材送入上传路线；直接调用 Ark API 时必须换成公网 URL 或 data URL。
- `+gen` 路由要求 `content` 里恰好一个 `text` 项（完整提示词），其余为 `image_url` / `video_url` / `audio_url` 项，按 `content` 中的先后顺序上传，每个素材项写明 `role`（只有单图首帧任务可省略）；提示词里的“图片N”“音频N”按同类素材在该顺序中的序号编号。
- 执行器在 `+gen` 路由上拒绝提交的情形：本地文件不存在或解析符号链接后位于项目根目录外；扩展名与素材项类型不符（`+gen` 按扩展名区分图片/视频/音频，不认识的格式会被它静默丢弃）；`@路径` 与 `data:` / `asset://` 混用；一条请求里出现两个文本项；图片请求带有 `+gen` 没有对应 flag 的字段（如 `background`）——这类请求需把参考图放到 HTTPS 地址后走 raw API，由 Ark 校验。
- 上传需要账号已开通 TOS。未开通时 arkcli 在上传前失败并返回 `tos_not_activated`，执行器记为 `not_submitted`；如实报告并停止，不改 role、不换模型、不用真实提交反复试错。
- `+gen` 的 `--model`：Agent Plan profile 使用套餐内的图片/视频模型 ID 或别名（以 `arkcli resources list --modality image|video` 的返回为准）；Platform / Coding Plan profile 使用开通后的模型 ID 或已部署的 `ep-*` 接入点 ID。两种写法都必须是项目 `settings/models.json` 记录的允许值。
- 真实上传与提交在本次修复中未实测（只允许预览）；首次真实使用时先用一个镜头核对上传、提交与落盘，再批量提交。

## 状态与恢复

执行器把每次提交的结果写成明确状态，状态决定下一步：

| 状态 | 含义 | 下一步 |
|---|---|---|
| `not_submitted` | 执行器证明请求没有发到 Ark：本地校验未过、命令行超长、arkcli 参数校验拒绝、TOS 未开通、CLI 无法启动 | 修正请求后可直接重提 |
| `submitting` | 提交过程中进程被中断，没有记录到 task ID | 同 `unknown_or_running` 的三步处理 |
| `submitted` | 已记录 task ID，尚未查到终态 | `--resume-task <task-id> --confirm` 续查与续下载 |
| `unknown_or_running` | 提交结果无法证明：网络中断、CLI 异常退出或超时，或任务仍在运行 | **不得重复提交**，按下面三步处理 |
| `succeeded` / `download_failed` | Ark 已返回结果，下载或转存未完成 | 视频 `--resume-task`、图片 `--resume-record <record-id>`，只续存不重新生成 |
| `completed` | 结果已下载并落盘 | 进入 [media-review.md](media-review.md) 的媒体验收 |
| `partial` | 组图部分返回成功；失败槽位见 `image_failed_indices` | 验收成功项，单独确认是否补做失败项；相同请求不会盲目重提 |
| `failed` / `cancelled` / `expired` | Ark 明确失败、取消或已终止超时任务 | 按“失败归因与单变量修订”修改后重新取得授权再提交 |
| `abandoned` | 人工确认 Ark 上没有需要跟踪的任务后关闭的记录 | 修正后可作为新的一次生成提交 |

处理视频的 `unknown_or_running`：

1. `arkcli gen list --format json` 查看 Ark 任务列表（只读）。
2. 找到对应任务：`python scripts/ark_film_generate.py --record-md <Markdown> --attach-task <record-id> --task-id <task-id> --confirm`，把任务 ID 绑到该记录并续查、续下载。
3. 确认没有任务被创建：`--record-md <Markdown> --abandon-record <record-id> --note "<确认依据>" --confirm` 关闭记录，再修正并重提。

同步图片也可能在 Ark 接受后丢失响应。查该账号的生成活动和使用记录；有可用结果就先保存核对，只有确认无需继续跟踪后才关闭本地记录，不使用视频任务 ID 流程来猜测图片的结果。

同一 Markdown 里存在未到终态的记录时，执行器拒绝提交新的生成。一次 CLI 调用最长 900 秒；无法证实已失败的图片和视频超时都记为 `unknown_or_running`。已保存的成功视频响应优先用来续下载；下载不成才续查刷新 URL，查询失败不会抹掉已知成功。任务提交后尽快轮询/下载，任务 ID 与媒体 URL 的有效期按提交当时的官方文档核验并及时转存。

恢复时核对记录中的 `saved_file_sha256`，不能仅凭同名文件存在就判定完成。旧记录与较新的交付冲突、文件已换版，或旧记录没有指纹且目标已存在时，恢复结果另存至 `back/recovered/<record-id>/`，不覆盖现有交付；没有可用的已记录响应时如实报告，不自动重新生成。验收绑定的是实际文件的指纹，不是请求摘要或路径。

## 运行环境与依赖

- **Python 3.9+**（仅标准库；本机 3.9.25 验证）。
- **输出编码**：脚本输出被管道或 Agent 捕获时一律用 UTF-8，中文路径、台账行和提示不会乱码；在交互式控制台里沿用控制台自己的编码。设置了 `PYTHONIOENCODING` 或 `PYTHONUTF8` 时以该设置为准。文件读写始终是 UTF-8，与系统代码页无关。
- **Pillow**：仅在视频请求 `return_last_frame=true`、需要把返回的尾帧转成 PNG 时使用；缺少 Pillow 时执行器会拒绝这类请求。
- **身份配置**由 arkcli 管理。图片/视频和样音脚本不会自动读取项目 `settings/` 里的凭证，也不会导入它们，使用既有 arkcli 身份；脚本在这个目录里只读写一个文件：`ark_film_models.py select` 写入的模型选择 `settings/models.json`（只含调用 ID 和 profile 名称、类型，不含密钥）。`settings/` 的其余内容是用户维护的资料目录。
- **arkcli**：1.0.50 实测。执行器使用的 raw Action（图片 `arkruntime.generate_images`、视频 `arkruntime.create_content_generation_task`、查询 `arkruntime.get_content_generation_task`）与 `+gen` 的 flag 都来自该版本；CLI 升级后先用 `arkcli --version`、`arkcli api --list`、`arkcli +gen --help` 和离线预览 / `--dry-run` 重新确认，名称或 flag 不一致时停止并报告，不猜测、不改用名称相近的 Action。不能从 Action 注册推断模型开通或账号权限。
- **Windows**：执行器直接调用 shim 背后的 `arkcli-windows-*.exe`（`.cmd` shim 会把参数交给 cmd.exe，丢失 JSON 引号并重新解析 `| < > &`）。自动查找失败时，把环境变量 `ARKCLI_FILM_CLI` 指向该可执行文件。
- 执行器按 arkcli-shared 协议自动带上调用归因环境变量（`ARKCLI_CALLER_TYPE=ai_agent`、`ARKCLI_CALLER_NAME`、`ARKCLI_SKILL_NAME=arkcli-film`、`ARKCLI_NO_UPDATE_NOTIFIER=1`）；在 Claude Code 之外运行时可预先设置 `ARKCLI_CALLER_NAME`（codex / opencode / openclaw / trae / cursor），否则记为 `unknown_agent`。

## 正文与资产的请求转换

正文四类标签（`[ACTION]`、`[DIALOGUE]`、`[PARENTHETICAL]`、`[TRANSITION]`）是检索标记，提交前提取动作、完整原句、必要语气与转场后移除标签；`[SEEDREAM]提示词：` 与 `[SEEDANCE]提示词：` 只是字段标记，组装请求时去掉前缀，只发送提示词正文。资产ID、状态、场次对应、校验与修改记录留在项目Markdown，不增加API字段。只选择当前场次实际可见的基准特征与匹配状态。主题音乐和BGM建议不进入生成请求；保留对白、可定位环境与动作声。静态图和动态镜头分别组装，不把资产文字已适配称作媒体已验收。
