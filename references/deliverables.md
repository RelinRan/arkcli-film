# 项目与创作者中心交付

路径和 EP 编号仅为通用示例；项目 AGENTS.md 或用户给出的现行规范优先，不得把通用示例路径套用于已有项目。
新项目目录建议为 novel/、screenplay/、settings/、storyboard/、assets/、参考图/{character,costume,scene,props,weapons,machines,animals,relay}/、video/、creator-center/、evidence/、editing/、scripts/、tones/。

assets/ 存放资产的文字描述 md：character.md、costume.md、scene.md、props.md、weapons.md、machines.md、animals.md、actions.md、effects.md、sound.md，内容与规则见 [assets.md](assets.md)。参考图/ 的七类静态资产子目录与同名资产 md 对应；relay/ 只放接力帧，actions、effects、sound 没有参考图子目录。使用早期类别目录名（scenes/、items/、machinery/ 等）的已有项目，按项目 AGENTS.md 处理，未经确认不改名或迁移。

creator-center/作品信息.md：名称≤20字，简介≤200字；输出时核字符数。

封面：
- 红果：宽高比7:10，最低350×500，≤5MB，JPG/JPEG/PNG/BMP。
- 抖音：宽高比2:3，最低480×720，≤5MB，JPG/JPEG/PNG。
分别核验分辨率、比例、格式、文件大小；不可将接近比例说成一致规格。封面文案及画面也做政策与版权风险初筛。

首尾/关键帧：EP001-S001-F.png、EP001-S001-L.png、EP001-S001-K.png；有拆镜时如EP001-S001-001-F.png。文件名中的集数与场次沿用剧本场景标题的编号。必须检查真实PNG编码，不能仅改扩展名。下一镜接力只引用实际生成、验收的上一镜尾帧。


## 分镜文件

分镜位于 `$项目文件夹/storyboard/`，每个拆分镜独立命名为 `EP001-S001-001.md`（集-场-三位镜号），后续镜号递增。内容优先采用 Markdown 表格，包含镜头设计、Seedance 中文参数说明表和生成结果表。请求参数表列名为“中文参数名｜API 字段｜值｜说明”，只列当前所选模型 schema 支持且本镜需要的字段；文档解释不写入请求 JSON。生成结果表记录模型、请求/任务 ID、状态、输出路径、帧路径、响应记录和验收结果；未执行则标“待生成”。具体字段以当前 CLI schema 和官方资料为准。

## 图片提示词文件

图片主目录为 `$项目目录/参考图/`，按 character、costume、scene、props、weapons、machines、animals 分类；接力图放 relay/。每张目标图在对应子目录保存同基名 Markdown，例如 `EP001-S001-K.md` 对应 `EP001-S001-K.png`。Markdown 包含中文说明的 Seedream 原生请求参数表（中文参数名、API 字段、值、说明）及生成结果记录表；只写当前所选模型 schema 支持且相关的参数。请求记录和检查信息保存在 Markdown/response 文件，不混入 API body。

接力帧和用户单独生成的首帧、尾帧、关键帧统一使用 `EP001-S001-F.png`、`EP001-S001-L.png`、`EP001-S001-K.png`；拆镜时使用 `EP001-S001-001-F.png` 等镜号后缀格式。F=First、L=Last、K=关键帧。只登记实际生成或用户提供的图，检查真实文件编码；如来源为 JPEG 尾帧，解码后重编码成 PNG，不可只改扩展名。
