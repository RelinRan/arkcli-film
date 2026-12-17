# 项目与创作者中心交付

路径和 EP 编号仅为通用示例；项目 AGENTS.md 或用户给出的现行规范优先，不得把通用示例路径套用于已有项目。
新项目目录建议为 novel/、screenplay/、settings/、storyboard/、assets/、参考图/{character,costume,scene,props,weapons,machines,animals,relay}/、video/、creator-center/、evidence/、editing/、scripts/、tones/。

assets/ 存放资产的文字描述 md：character.md、costume.md、scene.md、props.md、weapons.md、machines.md、animals.md、actions.md、effects.md、sound.md，内容与规则见 [assets.md](assets.md)。参考图/ 的七类静态资产子目录与同名资产 md 对应；relay/ 只放接力帧，actions、effects、sound 没有参考图子目录。使用早期类别目录名（scenes/、items/、machinery/ 等）的已有项目，按项目 AGENTS.md 处理，未经确认不改名或迁移。

creator-center/作品信息.md：名称≤20字，简介≤200字；输出时核字符数。

封面：
- 红果：宽高比7:10，最低350×500，≤5MB，JPG/JPEG/PNG/BMP。
- 抖音：宽高比2:3，最低480×720，≤5MB，JPG/JPEG/PNG。
分别核验分辨率、比例、格式、文件大小；不可将接近比例说成一致规格。封面文案及画面也做政策与版权风险初筛。

逐镜素材通过媒体验收后再组装粗剪、精剪和母版；剪辑清单、声音/字幕/标识核验、导出规格检查见 [post-production.md](post-production.md)。

首尾/关键帧：EP001-S001-F.png、EP001-S001-L.png、EP001-S001-K.png；有拆镜时如EP001-S001-001-F.png。文件名中的集数与场次沿用剧本场景标题的编号。必须检查真实PNG编码，不能仅改扩展名。下一镜接力只引用实际生成、验收的上一镜尾帧。


## 分镜文件

分镜位于 `$项目文件夹/storyboard/`，每个拆分镜独立命名为 `EP001-S001-001.md`（集-场-三位镜号），后续镜号递增。内容优先采用 Markdown 表格记录镜头设计。视频生成留痕必须依次使用 `## 对应的全部提示词内容`、`## Ark 请求内容记录表`、`## Ark 响应内容记录表`、`## Ark 执行状态` 四个标题，每节仅保留一份当前版本。修改提示词并重新生成时，原位替换这四节，不追加历史或重复标题。第一部分完整记录本次实际提交的全部提示词文本，不得概述或省略；请求表使用“中文描述｜API 字段｜实际请求值｜说明”，逐项记录完整原生请求字段和值；响应表使用“中文描述｜Ark 响应字段｜实际返回值｜说明”，逐项记录本次 Ark 实际返回字段和值；执行状态表只记录当前 request hash、task ID 和状态。未执行时提示词照常完整保留，请求值和响应值标“待生成”，状态标“未提交”。Ark 实际响应字段和值记录在 Markdown 响应表中，不另存同基名 `.response.json`。生成日期、输出文件路径、帧路径和验收结果如需记录，应在这四部分之后用独立的项目记录表登记，不能伪装成 Ark 响应字段。仍在运行或状态未知的任务先查询到终态再覆盖。字段以当前 CLI schema 和官方资料为准。

## 图片提示词文件

图片主目录为 `$项目目录/参考图/`，按 character、costume、scene、props、weapons、machines、animals 分类；接力图放 relay/。每张目标图在对应子目录保存同基名 Markdown，例如 `EP001-S001-K.md` 对应 `EP001-S001-K.png`。图片 Markdown 的生成留痕必须依次使用 `## 对应的全部提示词内容`、`## Ark 请求内容记录表`、`## Ark 响应内容记录表`、`## Ark 执行状态` 四个标题，每节仅保留一份当前版本。修改提示词并重新生成时原位替换，不追加历史或重复标题。第一部分完整保留实际提交的全部提示词文本；请求表用“中文描述｜API 字段｜实际请求值｜说明”逐项记录本次完整原生请求；响应表用“中文描述｜Ark 响应字段｜实际返回值｜说明”逐项记录本次 Ark 实际返回；状态仅记录当前 request hash、task ID 和状态。不得概述或虚构；未生成时请求值和响应值写“待生成”，状态写“未提交”。Ark 实际响应字段和值记录在 Markdown 响应表中，不另存同基名 `.response.json`。若需登记图片落盘路径和媒体验收结果，在以上四部分之后另用项目记录表登记。API 请求仅含当前模型 schema 支持的原生字段，中文解释和本地元数据不进入 API body。

接力帧和用户单独生成的首帧、尾帧、关键帧统一使用 `EP001-S001-F.png`、`EP001-S001-L.png`、`EP001-S001-K.png`；拆镜时使用 `EP001-S001-001-F.png` 等镜号后缀格式。F=First、L=Last、K=关键帧。只登记实际生成或用户提供的图，检查真实文件编码；如来源为 JPEG 尾帧，解码后重编码成 PNG，不可只改扩展名。
