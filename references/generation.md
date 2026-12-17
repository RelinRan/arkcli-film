# 请求 JSON 与通用执行器

官方文档正文快照（检索日期见 `references/official/sources.json`）缓存在 references/official/；快照仅代表检索时内容，不保证当前仍有效：ark-cli.md、chat-and-generation.md、seedream-5-5.md、image-generation-api.md、seedance-2-5.md、seedance-2-5-prompt-guide.md、create-video-generation-task-api.md、ark-document-skills.md。日常先查离线材料；政策/参数有变或当地 CLI 不一致时再联网确认，并记录查询日期。

官方文档中的推荐提示词长度与 API schema 的硬性字段/取值限制分开处理；不得把建议长度当作 API 参数或据此机械截断。提示词过长时先去重、压缩表达，保留剧情因果、主体/素材绑定、连续性和必要约束；最终请求字段以当前具体模型的 schema 为准。

JSON 是目标接口的原生请求 body，只放官方文档和当前 model supported_params 支持的字段。图片提示词 Markdown 与图片同基名，放在 `参考图/` 对应分类目录；视频 Markdown 为对应分镜文档，视频文件按项目约定放在 `video/`。图片和视频 Markdown 的生成留痕都固定按“对应的全部提示词内容 → Ark 请求内容记录表 → Ark 响应内容记录表”排列：第一部分逐字完整保留本次实际提交的所有提示词文本；请求记录表按字段逐项记录实际发送的完整原生请求值，列为“中文描述｜API 字段｜实际请求值｜说明”；响应记录表按字段逐项记录 Ark 实际返回值，列为“中文描述｜Ark 响应字段｜实际返回值｜说明”。不得概述、删减或编造实际提示词、请求值或响应值。尚未执行时请求值及响应值写“待生成”。中文描述只作文档说明，不进入 API body。完整 response JSON 另存，包含 CLI 完整输出、退出码、请求 hash 和时间，并在响应记录表中写明路径。视频提交后用已记录 task ID 查询直到终态，不能因超时重提。成功后下载 video_url；读取 last_frame_url 并转存接力目录，官方尾帧为 JPEG，须用 Pillow 等解码后重新编码成真实 PNG。图片按 data[].url 或 data[].b64_json 落盘。失败不自动重试，以免重复扣费。保存响应但不可将本地元数据塞入 API 请求体。

执行前对本机CLI核对：版本、Action注册、公开schema。不得预设或照搬 raw Action 名称。实际执行前必须从本机 `arkcli api --list` 和 `arkcli docs apis spec`（以当前 `--help` 确认的语法为准）定位图片/视频 Action 的准确名称、输入结构和返回结构；无法确认时停止，不猜测。保留整个payload原样传递；Runner不将字段映射到不完整的+gen flags。

将 scripts/ark_film_generate.py 复制至项目 scripts/。
离线预览：python scripts/ark_film_generate.py request.json --kind image|video
真实API：仅用户明确授权本次生成后，加 --confirm。先确认模型ID、费用/数量、引用素材、prompt、输出位置及JSON字段。视频超时或提交状态未知时查询任务，不重提。

成功回传与本地输出下载可能是不同步骤。以 Ark 返回实际结果为准；PNG/JPG、视频和return-last-frame下载须按媒体类型核验并保存到规定目录。失败不伪称已生成。


> `--project-root` 指向项目根目录时，成片写入 `video/`；这是本地输出路径，不是 API JSON 字段。其他项目按其 AGENTS.md 和用户指定路径执行。

## 正文与资产的请求转换

正文四类标签是检索标记，提交前提取动作、完整原句、必要语气与转场后移除标签。资产ID、状态、场次对应、校验与修改记录留在项目Markdown，不增加API字段。只选择当前场次实际可见的基准特征与匹配状态。主题音乐和BGM建议不进入生成请求；保留对白、可定位环境与动作声。静态图和动态镜头分别组装，不把资产文字已适配称作媒体已验收。
