# 项目与创作者中心交付

路径和 EP 编号仅为通用示例；项目 AGENTS.md 或用户给出的现行规范优先，不得把通用示例路径套用于已有项目。
新项目目录建议为 novel/、screenplay/、settings/、storyboard/、assets/、reference/{characters,scenes,weapons,props,animals,frames}/、video/、publish/、evidence/、editing/、official/、back/、record/、music/、scripts/、tones/。已有项目若使用 `参考图/`、`creator-center/`、`reference-images/` 等旧目录名，同样遵循项目规范。scripts/ 存放项目代理运行逻辑的全部辅助代码（python、shell、html 等脚本），不放进 assets/、storyboard/ 或 reference/ 等内容目录。settings/ 存放用户自己的平台凭证与配置，主要为 JSON 格式（如 Ark API Key、CLI profile、其他平台凭证或运行参数），由用户提供和维护。其中 `settings/models.json` 是例外：由 `scripts/ark_film_models.py select` 按用户选定的视频、图片、TTS 模型写入，只含调用 ID 与 profile 名称、类型，不含密钥，是执行器放行模型的依据（见 [models.md](models.md)）。agent 只读取本次需要的配置项，不把密钥明文写进对话、Markdown 记录、提示词、请求 JSON 或 record/ 日志（日志只记配置文件名或字段名），不复制到 assets/、storyboard/ 等内容目录，也不纳入交付物；提交或同步仓库前确认凭证文件未进入版本控制，必要时在项目 .gitignore 中忽略 settings/ 下的凭证文件。music/ 存放用户自己的音乐相关文件，方便后续视频剪辑使用。该目录由用户维护，agent 不生成、不修改其中的音乐；这些文件不写入 Seedream/Seedance 提示词或请求 JSON，生成视频仍不加主题音乐和 BGM，配乐只在 sound.md 的“配乐建议（不进入生成）”小节或后期资料中记录，音乐版权与使用授权由用户自行确认。back/ 只作备份：覆盖、替换或删除已有文件前，先把原文件复制到 back/（文件名带时间戳或版本标记，不覆盖既有备份）；备份不参与生成和交付，恢复时说明来源与时间。record/ 记录操作过程，便于溯源和快速定位问题：每次生成提交、资产/分镜/请求变更、文件替换或删除、验收结论都在 record/ 追加一条，写明时间、操作者、涉及文件、请求或任务 ID、结果与原因；这些记录是项目资料，不写入 Ark 请求字段。项目内缓存的官方文档统一放在 official/，并在 official/sources.json 登记来源 URL、检索日期与文件状态。tones/ 存放角色固定样音 mp3 与音色台账 tones.md（见 [tts.md](tts.md)）。editing/ 留给用户自己的剪辑工程文件（剪辑软件工程、代理文件、导出设置等），agent 不写入、不修改；agent 的交付止于 `video/` 中已验收的镜头视频和交接材料。

assets/ 存放资产的文字描述 md：character.md、scene.md、weapons.md、props.md、animals.md、actions.md、effects.md、sound.md（服装与机械归入 props.md，不单独设文件），内容与规则见 [assets.md](assets.md)。reference/ 的子目录与五类 Seedream 资产 md（characters、scenes、weapons、props、animals）对应；服装与机械的参考图统一放 props/；frames/ 放各镜关键帧（开始帧 F、中间帧 M、结尾帧 L）和接力尾帧；actions、effects、sound 没有参考图子目录。使用早期类别目录名（如 `参考图/`、`reference-images/`、`creator-center/`，或 `scene/`、`item/`、`machinery/` 等单数、旧名）的已有项目，按项目 AGENTS.md 处理，未经确认不改名或迁移。画幅与分辨率默认横屏 16:9（竖屏 9:16），参考图和关键帧默认 1.5K 档位（总像素不超过 261 万像素的默认上限），视频 720p；项目或用户可指定平台支持的其他规格，并让参考图、分镜、封面与成片导出保持同一画幅。

evidence/ 由用户自行存放上架所需的证明材料，例如操作截图、软件著作权登记证书或申请材料、授权书、备案与资质文件等。这些文件由用户提供和维护，agent 不代为生成、修改或伪造，也不判断其真伪；交付时只核对清单是否齐全、文件能否打开，并提示缺失项，供后续上架使用。

publish/ 用于发布相关产物，目前主要是为创作者中心上架准备的作品信息和平台封面：`publish/info.md` 与封面图。封面由 agent 按平台规格生成并验收；其他上架材料（操作截图、著作权登记文件等）放 evidence/，不放进 publish/。

publish/info.md：作品信息，名称≤20字，简介≤200字；输出时核字符数。

封面与 info.md 同放 publish/：
- 红果：`publish/hong-guo-cover.png`，宽高比7:10，最低350×500，≤5MB，JPG/JPEG/PNG/BMP。
- 抖音：`publish/dou-yin-cover.png`，宽高比2:3，最低480×720，≤5MB，JPG/JPEG/PNG。
分别核验分辨率、比例、格式、文件大小；不可将接近比例说成一致规格。封面文案及画面也做政策与版权风险初筛。

完整制作按以下阶段门推进；第 3 步的三条支线并行，其余阶段不越级：

1. **剧本定稿**：编剧完成剧本，锁定集/场编号、故事事实、对白、动作和时长；完成剧本自身的连续性与时长检查。
2. **资产 Markdown**：导演依据定稿剧本、实际选用的 Seedream 图片提示词指南和 Seedance 视频提示词指南，以及政策要求编制 `assets/*.md`；具体型号能力和请求限制按实际选型核验。每项列出用途和出场场次，并按文件所属模型写详细描述：character、weapons、scene、props、animals 写 `[SEEDREAM]提示词`，actions、sound、effects 写 `[SEEDANCE]提示词`，同一 md 内两类描述不得并存。资产或分镜文件已存在时，沿用、替换或删除须先询问用户。完成剧本与资产的双向核对，并记录尚未确定的事项。
3. **三条支线并行**：都只依赖第 1、2 步，彼此不互为前提，任何一条未完成都不影响另外两条继续制作。
   - **参考图**：按 character、scene、weapons、props、animals 资产中的 Seedream 描述，在 `reference/<类别>/<ID>.md` 写出图片提示词与请求 JSON 并生成对应参考图；逐张检查是否符合资产身份、状态和政策要求，验收通过后登记为可用于后续视频的基准。未通过或尚未生成的图不得标成已验收。
   - **角色音色**：依据资产中的角色声音设定，用 Ark 支持且当前身份已开通的 TTS/语音模型生成固定样音 MP3（`tones/<角色名>.mp3`）；试听确认后在 `tones/tones.md` 绑定角色、speaker（若适用）、`voice_spec` 和 `tone_path`，并在备注记录来源、版本及确认状态。缺失或未确认的角色音色保持待办状态。
   - **分镜 Markdown**：导演依据定稿剧本与资产编写逐镜分镜。每镜绑定所用资产及状态，并按约定路径引用参考图（`@reference/<类别>/<ID>.png`）和角色音色（`@tones/<角色名>.mp3`），编写时不要求这些文件已经生成；Seedance 提示词按当期规则和政策要求，具体描述主体、空间、动作因果和时间顺序、摄影、对白归属、现场声音及首尾状态，并通过分镜预检。
4. **汇合门与视频生成**：逐镜核对实际依赖。只要求本镜实际引用的参考图、关键帧、样音和接力帧通过对应验收，未用到的支线填“不适用”。分镜提示词、请求版本、模型/模式限制、实际素材及本次生成授权仍须核对（清单见 [storyboard.md](storyboard.md#汇合门提交视频前)）。
5. **媒体验收与视频交付**：按 [media-review.md](media-review.md) 验收生成的视频；验收通过的视频保存到 `$项目文件夹/video/` 即完成生成交付。后期剪辑完全由用户在自己的视频软件中操作，agent 不做剪辑、字幕、混音与母版导出；交接内容与可提供的文字材料见 [post-production.md](post-production.md)。

上游阶段未完成或验收未通过时，不进入依赖它的后续阶段；并行支线之间以“汇合门”为唯一汇合点。若上游事实或资产发生变化，更新权威文件并重新核验所有受影响的参考图、音色绑定、分镜和视频，不沿用已失效的验收状态。

关键帧：每镜的开始帧、中间帧、结尾帧按 [关键帧生成规则](storyboard.md#关键帧生成规则) 保存在 `reference/frames/`，命名为 `EP001-S001-001-F.png`、`EP001-S001-001-M.png`、`EP001-S001-001-L.png`（镜号沿用分镜文件名）。文件编码以实际返回为准，不能只改扩展名冒充 PNG。下一镜接力只引用实际生成、验收的上一镜尾帧：执行器把请求返回的尾帧转存为 `reference/frames/EP001-S001-001-L.png`，分镜以 `@reference/frames/EP001-S001-001-L.png` 引用。


## 分镜文件

分镜位于 `$项目文件夹/storyboard/`，每个拆分镜独立命名为 `EP001-S001-001.md`（集-场-三位镜号），后续镜号递增，骨架见 [templates/storyboard-shot.md](templates/storyboard-shot.md)，写法见 [storyboard.md](storyboard.md)。内容以 Markdown 表格记录镜头设计表、资产分镜描述、资产绑定表和音色绑定表，`## 视频提示词` 小节是融合这些表格写成的当前视频提示词；`## 请求 JSON` 小节下的 `json` 代码块就是该镜的视频请求，执行器直接以该 Markdown 为输入。每份图片/视频 Markdown 的提示词区始终只保留一份当前提示词，用户修改时原位更新。每次实际生成在 `## 生成记录` 的横向表里各占一行（时间、请求、响应、状态），记录完整请求、实际响应、request hash、task ID 和状态；异步状态更新写回该行，不覆盖其他行。不同生成轮次各占一行；同一生成也只占一行。不另存同基名 `.response.json` 或 `.execution.json`。生成日期、输出文件路径、帧路径和验收结果写在 `## 媒体验收` 小节，不伪装成 Ark 响应字段。仍在运行或状态未知的任务先查询到终态，不能覆盖任务记录或重提（见 [generation.md](generation.md#状态与恢复)）。字段以当前 CLI schema 和官方资料为准。

## 图片提示词文件

图片主目录为 `$项目目录/reference/`，按 characters、scenes、weapons、props、animals 分类（服装与机械的参考图放 props/）；frames/ 放各镜关键帧和接力尾帧。props/ 下的文件一律按 `PXXX` 格式命名（如 `P001-正面.png`、`P002-多视图.png`），不区分机械、服饰等子类，不使用 COS、M 等前缀，统一按道具编号。每张目标图在对应子目录保存同基名 Markdown：参考图为 `reference/characters/C01.md` 对应 `C01.png`（骨架见 [templates/reference-image.md](templates/reference-image.md)），关键帧为 `reference/frames/EP001-S001-001-F.md` 对应 `EP001-S001-001-F.png`。请求 JSON 以 `json` 代码块写在该 Markdown 的 `## 请求 JSON` 小节下，不再单独保存请求 .json 文件。图片 Markdown 中提示词始终只有一份当前版本，用户修改时原位更新。每次实际生成在 `## 生成记录` 的横向表里各占一行（时间、请求、响应、状态），该行记录完整 Ark 请求、Ark 实际响应、request hash、task ID 和状态；执行器同时把这些行抄回该资产条目在 `assets/*.md` 的“生成记录”表。不得概述或虚构；实际 API body 只含当前模型 schema 支持的原生字段。请求、响应及状态记录在 Markdown，不另存同基名 `.response.json` 或 `.execution.json`。图片落盘路径由执行器写入记录；媒体验收结果另写在 `## 验收` 小节，不混作 Ark 响应字段。

关键帧统一使用 `<镜号>-F.png`（开始帧 First）、`<镜号>-M.png`（中间帧 Middle）、`<镜号>-L.png`（结尾帧 Last），如 `EP001-S001-001-F.png`，保存在 `reference/frames/`，参考关系见 [storyboard.md](storyboard.md#关键帧生成规则)。Seedance 返回的尾帧由执行器转存到同一目录的 `reference/frames/EP001-S001-001-L.png`。只登记实际生成或用户提供的图，检查真实文件编码；如来源为 JPEG 尾帧，解码后重编码成 PNG，不可只改扩展名。
