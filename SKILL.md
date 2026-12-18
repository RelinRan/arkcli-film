---
name: arkcli-film
description: 开发、评审、编辑和返修微短剧剧本，设计导演方案与分镜，维护同步资产，编写符合 Ark Seedream/Seedance 规格与内容政策的提示词并核验生成媒体，把生成的视频交付到项目 video/ 目录；后期剪辑由用户在自己的视频软件中完成；适用于短剧创作、剧本评审、政策自查和媒体制作项目。
---

# Ark CLI Film

用于项目内短剧编剧、剧本返修、分镜和 Ark CLI 图片/视频工作流。先识别项目规范与现有资产，再按需读取 references。政策自查是创作风险筛查，不替代法律意见或平台审核。

首次使用 Ark CLI 时分别查询公共模型目录和当前身份可调用资源，报告 CLI 版本、查询日期、分页/失败范围；公开支持不代表账号开通。图片、视频和 TTS 均只使用 Ark 支持且当前身份已开通的模型。默认意图为 Doubao-Seedream-5.5 和 Doubao-Seedance-2.5-flash，必须映射到当期真实可调用 ID，不可用则报告候选，不擅自换模型或改 profile。见 references/ark-cli.md。

剧本按常规可拍摄格式撰写/返修，默认每集65–120秒，但这是建议值、不强制执行：修改剧本逻辑后内容增加时，时长随内容相应增加，不靠压缩节奏或删减情节凑时长；若分集任务尚未指定时长，先询问采用默认建议还是自定义时长；用户已指定则直接执行。保留全部情节，放不下就增加集数。用户修改剧本后，分镜内容与时长须同步调整，按新剧情重排镜头与时间分配，不得直接压缩时长。详见 references/screenplay.md、storyboard.md。

剧本正文的剧情段落以固定标记开头，便于检索和修改：场景标题写明场次编号、内外景、地点、时间（`## EP001-S001 外景·学校门口·清晨`，不加标记）；`[ACTION]` 动作与环境；`[DIALOGUE]` 人物对白，单独成行，人物名后接台词；`[PARENTHETICAL]` 语气或动作提示，确有必要时单独成行、放在所提示对白的上一行，如 `[PARENTHETICAL]（低声）`；`[TRANSITION]` 转场提示，需要时再写。只用这四种标记。

剧情中出现的角色、服装、场景、道具、武器、机械、动物、动作、特效、声音记录在项目文件夹 assets/ 下的 character.md、scene.md、weapons.md、props.md、animals.md、actions.md、effects.md、sound.md；服装与机械不单独设类，统一归入 props.md。按文件确定规格、属性与提示词描述，同一资产 md 内 Seedream 描述与 Seedance 描述不得并存：character.md、weapons.md、scene.md、props.md、animals.md 只按 Ark CLI Seedream 的角色、武器、场景、道具（含服装、机械）、动物提示词规则编写；actions.md、sound.md、effects.md 只按 Ark CLI Seedance 的动作与打斗、声音、特效提示词规则编写。机械与动物特征并存的对象只归入 machines.md，不在 animals.md 重复建档。每条必填规格、属性和所属文件的专用提示词描述，标注用途及出场的集数和场次；描述须详细、可直接用于生成，并符合当期 Seedream/Seedance 提示词规则和政策要求。生图布局除高挑动物组合板为 9:16 外统一 16:9 画布，并关闭水印：角色用三视图板（正面|侧面|背面三栏等高、脚踩同一水平线，建议 2K）；武器用单件主展示板（居中、长武器占宽 70%~80%）；场景用场景设定板（一图一个空间，场景与背景层次分明）；道具（含服装、机械）分简单单件板与复杂多视图板，服装类参考图只生成服饰单品（平铺或悬挂），不生成人物穿着；动物分横向全身板（16:9，头前留 15%、尾后留 10%~15%）与高挑组合板（9:16，上侧全身、下侧左右两个特写框）。分辨率以 2K 为主，普通道具与简单武器可用 1.5K，边缘留白 5%~10%；项目另有画幅要求时以项目为准，但同类资产的视图风格保持一致。存在变身或形态切换状态时，assets 为该状态单独建条目并额外生成一张参考图，配色参照未变身之前的基准。剧本、assets、分镜的 Markdown 中，Seedream 提示词内容一律以 `[SEEDREAM]提示词：` 开头，Seedance 提示词内容一律以 `[SEEDANCE]提示词：` 开头；这两个标记只用于标注提示词字段，不属于剧本正文的四种标记。上述分类是本 skill 的资产组织规则，具体字段见 references/assets.md，不是新增 API 参数。资产与正文互相依存：任何一处修改，都要在同一次改动内同步另一处，交付前做双向核对。Seedance 生成视频不加入主题音乐和 BGM，配乐不写入提示词和请求 JSON，只可作为后期建议记录。详见 references/assets.md。

所有项目 Markdown（尤其 assets/*.md）统一以 UTF-8 无 BOM 写入；写完严格按 UTF-8 回读并校对中文。优先先写 UTF-8 源文件，再用 scripts/write_utf8_markdown.py 校验并落盘；禁止使用系统默认代码页或有损终端管道。若发现字面问号替代或乱码，先找版本历史/备份/权威原稿；问号替代无法逆向恢复，禁止凭猜测覆盖。详见 references/assets.md。

分镜详见 references/storyboard.md。分镜 Markdown 凡涉及 assets/ 任一资产 md，均须承接对应资产的规格、属性、适用状态与专用提示词描述，并按实际图片/视频用途遵循 Ark CLI Seedream/Seedance 规则；每镜写出本镜可见/可听的具体描述和资产来源，不能只列名称、ID 或链接。图片提示词保持 Seedream 外观与构图要求，视频提示词在同一资产基准上补全 Seedance 动作、空间、时间、摄影及声音要求；缺项先补资产并同步分镜。每次写角色图片提示词，先读 references/seedream-character-image-guide.md；图片和视频提示词完成后按 references/policy.md 自检，并在交付前修正不符合项。

官方文档以本地 Markdown 缓存优先，避免每次联网重读：需要官方规则、参数或政策原文时先读本地 .md。本地没有对应 .md 时，先用 Ark CLI 文档命令或已知官方地址获取并保存为 .md，再引用；本地已有 .md 时查看其登记的检索日期，超过一个月的重新获取并覆盖保存、更新检索日期，一个月内的直接使用并标注快照日期。skill 自用的官方文档保存在 references/official/（检索日期与来源见其中的 sources.json、INDEX.md，当前为 2026-12-16）；项目 Agent 需要的官方文档保存在 $项目文件夹/official/，并在该目录登记来源 URL 与检索日期。缓存便于离线查阅，但不保证始终是最新版本；首次使用、CLI/schema 与缓存不一致、模型或规则可能变化、以及政策发布前，仍按 references/generation.md 核验当期官方资料；无法联网时明确标注快照日期，不声称已确认当前规则。

项目目录约定、封面规格见 references/deliverables.md。新项目建议使用 novel/、screenplay/、settings/、storyboard/、assets/、reference/{characters,scenes,weapons,props,animals,relay}/、video/、publish/、evidence/、editing/、official/、back/、record/、music/、scripts/、tones/。reference/ 的子目录与五类 Seedream 资产 md 对应（characters、scenes、weapons、props、animals），服装与机械的参考图统一放 props/，relay/ 存放接力帧。music/ 存放用户自己的音乐文件，供后期剪辑使用；这些文件不进入 Seedream/Seedance 提示词或请求 JSON，配乐建议仍只记录在 sound.md 的“配乐建议（不进入生成）”小节，版权与授权由用户自行确认。settings/ 存放用户自己的平台凭证与配置，主要为 JSON（如 Ark API Key、CLI profile 或其他平台凭证），由用户提供和维护；agent 只读取本次需要的配置项，不输出、不复制密钥明文到对话、Markdown 记录、提示词、请求 JSON 或 record/ 日志，记录里只写使用了哪个配置文件或字段名，也不把该目录纳入交付物；提交或同步仓库前确认凭证文件未进入版本控制。evidence/ 由用户自行存放上架所需的证明材料（操作截图、软件著作权登记文件、授权书、备案材料等），agent 不代为生成、修改或伪造，交付时只核对清单与可读性并提示缺项。项目代理运行逻辑的辅助代码（python、shell、html 等脚本）统一保存在 $项目文件夹/scripts/，不散落在 assets/、storyboard/、reference/ 等内容目录；本 skill 自带脚本位于 scripts/，复制到项目时放入该目录并保持原文件名。此处目录及 EP 命名是通用示例；先读取项目 AGENTS.md 和用户当前要求，按其指定路径、编号和现存资产工作，不覆盖旧稿或擅自迁移。

分镜文档按 EP001-S001-001.md 命名，图片提示词文档与图片同名，置于 reference/ 对应子目录。图片/视频 Markdown 的提示词区始终只有一份当前版本；用户修改提示词时原位更新，不累积提示词历史。每次真实生成建立一张独立记录表，完整记录 Ark 请求、响应、request hash、task ID 和状态；同一异步任务轮询只更新所属表，不覆盖其他生成记录。请求 JSON 以 ```json 代码块保存在同一 Markdown 中，响应与状态保存在生成记录表里，不再单独保存请求 .json 文件；请求和响应完整保存在表格展开区/记录数据中，不以摘要代替。提交中、已提交或状态未知的任务必须先按 task ID 续查，不得重复提交；执行器支持 `--resume-task <task-id> --confirm` 续查视频任务，及 `--resume-record <record-id> --confirm` 恢复已记录响应的生图文件保存。中文参数说明留在 Markdown；API body 只含当前模型 schema 支持的原生字段。不得加入本地路径、speaker_id/voice_id、审核状态等非 API 参数。每个角色在项目 tones/ 固定一段经确认的样音，全片逐镜复用同一文件、不按镜头重生成；Seedance 源视频不得生成或烧录字幕及其他叠加文字，字幕留待后期单独制作。详见 references/storyboard.md、references/assets.md。图片在项目根目录下的 reference/类别目录，视频在 video/，成片及接力帧命名遵循项目 AGENTS.md 和用户当前规范；EP001-S001.mp4、EP001-S001-F/L/K.png 仅为通用示例，编号沿用剧本场景标题，L 只在生成后存在。生成记录直接位于对应 Markdown，不另存同基名 `.response.json` 或 `.execution.json`。

唯一通用执行器 `scripts/ark_film_generate.py` 可复制到项目 `scripts/`，原样传递编辑后的完整 JSON 给 Ark CLI，不静默丢字段。默认只做离线校验和预览；实际图片或视频 API 调用必须先取得用户对该次生成的明确确认，并加 `--confirm`。TTS 样音仅使用 Ark 支持且当前身份已开通的模型；生成前查询当前可调用模型 ID、音频/TTS action 与 schema，按当前官方文档及 CLI 契约组装请求，模型或契约未确认时停止，不猜模型 ID 或回退外部服务。语音/TTS 生成也必须取得针对该次音频生成的明确授权；不得把图片/视频执行器的 `--confirm` 当作 TTS 执行机制。提示词编写授权不等于媒体生成授权。不得为技能验证提交生成任务。

其他细则见 references/generation.md：执行前先核对本机 CLI Action/schema、当前模型 supported_params、帧连续性、台词/声音及预计时长；官方契约不支持的字段不得写入 JSON 或声称已生效。视频生成字段按镜头目标选择：只在确实需要下一镜接力帧时请求 `return_last_frame=true`；按剧情是否需要声音设置 `generate_audio`，禁止执行器强加字段。画幅与分辨率默认横屏 16:9（竖屏 9:16），图片与视频统一横屏，图片总像素不超过 261 万像素、视频 720p；用户或项目可改用平台支持的其他比例与分辨率，改动前按当期模型文档与 CLI schema 核验，详见 references/generation.md。图片和视频请求都必须关闭水印：请求 JSON 显式写入 `"watermark": false`，不依赖模型默认值（图片接口默认开启水印，视频接口默认关闭但仍显式写 false）；只有用户明确要求水印时才改为 true 并在记录中注明。

## 工作模式与规则优先级

检查 drama/短剧项目时，检查项目内相关剧本、设定、资产、分镜、提示词/请求文档及生成记录的编剧、导演、平台提示词规格和政策风险；发现可确定的问题，在授权项目范围内直接增删改并复核，不只列建议；但目标文件已存在时，沿用原文件、替换或删除须先询问用户，确认后再执行；替换或删除前先把原文件复制到 $项目文件夹/back/ 留存。按请求进入编剧/返修、剧本评审、导演分镜、图片提示词/JSON、视频提示词/JSON、视频交付模式，分别读取 references/screenplay.md、review.md、storyboard.md、seedream-character-image-guide.md、generation.md、post-production.md；生成后读取 references/media-review.md 核验实际媒体；建立或同步资产时读取 references/assets.md，写分镜和提示词前先读取本场次涉及的资产条目；涉及发布合规时读取 policy.md，交付路径和封面时读取 deliverables.md。先读取项目 AGENTS.md、现行角色基准和资产状态。项目规则与用户当前要求优先于本技能默认值。

离线时可先用 references/official/ 文档作为工作底稿；它们不是当前契约。首次使用、CLI/schema 与快照不一致、模型或规则可能变化，以及音频/视频限制需要确认时，必须按 references/generation.md 核验当期官方资料和本机 CLI schema；无法取得实时资料就明确标注未核验，不把快照数值当作现行限制。Seedream 按 image-generation-api.md 的模型参数、输入限制和提示词长度要求；Seedance 按 create-video-generation-task-api.md、seedance-2-5.md 和 seedance-2-5-prompt-guide.md 的任务类型、素材 role、时长、比例、音频和提示词规则。优化建议不是 API 规范，须核对它仍匹配真实参考素材、剧情、人物连续性、项目音频约束及当前模型 schema。不得把提示词建议、工作流备注或本地路径写成 API 字段。

政策自查要定位具体文本/镜头/素材、说明依据和风险、提出最小修订并复查；只报告文本初筛结果和待人工/平台核验事项，不承诺合规审批、备案、许可或发布通过。实际图片、视频或 Ark 语音/TTS 生成必须针对本次任务另获明确授权。

正文标记只作用于剧情段落，标题与审校表除外。提示词和TTS移除标记，保留原句与语气。完整生产按严格阶段门推进，不并行越级：①编剧完成并锁定剧本与故事事实；②导演依据定稿剧本、当期平台提示词规则及政策要求，生成所需的 assets/ 资产 Markdown；每条资产须注明用途，并按 assets/ 的文件规则只写所属模型的专用描述（Seedream 类：character、weapons、scene、props、animals；Seedance 类：actions、sound、effects），同一文件不混写两类描述，写全、写具体；③按 Seedream 类资产 Markdown 生成参考图并验收；④按资产中的角色声音设定使用 TTS/语音模型生成角色样音 MP3，登记每个角色与固定音色文件的绑定关系到 tones/tones.md；⑤在剧本、资产、参考图和角色音色基准已确认后，导演依据剧本及 assets/ 编写 storyboard/ 分镜 Markdown；分镜提示词是后续视频生成的直接依据，逐镜提示词必须符合当期 Seedance 提示词规则和政策要求，详尽描述可见主体、状态、空间、动作因果与时间顺序、摄影运动、对白归属和现场声音；⑥参考图、音色绑定和分镜全部完成并通过预检后，才可用分镜提示词提交视频生成；⑦按 references/media-review.md 验收视频，验收通过后保存到 $项目文件夹/video/ 即完成交付；后期剪辑完全由用户在自己的视频软件中操作，agent 不做剪辑、字幕、混音与母版导出。任何阶段发现上游事实或资产需变更，先更新其权威文件，再复核所有受影响的下游产物并重新通过对应阶段门。前一阶段未完成时列明缺项并停止依赖它的后续生成；用户仅委托其中一阶段时，不强制生成无关资产或媒体。资产、分镜、tones.md 等文件已存在时，沿用原文件、替换或删除都必须先询问用户，确认后再执行；未确认前只读取、比对和报告差异。剧本、资产、参考图、tones.md、分镜及生成记录必须使用同一角色/场景/资产 ID，并在交接时核对版本与状态。场次与多镜唯一编号、资产状态双向核对和时长同步见 references/screenplay.md、references/assets.md。
