# Ark CLI 离线用法

技能创建时本机 Ark CLI 为1.0.50；后续先查 arkcli --version、--help、+gen --help。Ark CLI 提供 +gen 快速生成，也提供 api raw Action；本技能的通用JSON runner选择 raw Action，以完整传递本机Action契约字段，实际调用前先查本机注册目录和OpenAPI schema。不能从 Action 注册推断模型开通或账号权限。

首次实际工作：按 arkcli-shared 的认证规则进行只读 auth status；然后查询公共模型目录和当前身份 resources，分别核对图片与视频，记录版本、日期、分页和查询范围。资源查询失败不能宣称开通或未开通。不得通过启用、购买、部署、profile切换来“查清”。

默认模型选择意图为Doubao-Seedream-5.5与Doubao-Seedance-2.5-flash。只使用本次查询返回的真实完整模型ID或已分配Endpoint ID。展示名、模型族、调用ID不能互相替代；公共模型存在不等于本账号有权限。模型不可用时列出当前账号候选，未经用户决定不换模型。

CLI快速入门、认证和Agent生成见 official/ark-cli.md。+gen参数见 official/chat-and-generation.md。每个CLI命令遵循 arkcli-shared 的 caller 环境变量、密钥保护及认证闸门。实际图像/视频生成一律逐次明确确认；本地 dry run 不联网也不生成。

快照版本只作历史观察：references/official/sources.json 记录了检索日期与当时观察到的 CLI 版本。每次首次实际使用及 CLI 升级后，都以本机 --version、--help、Action 注册表和当前账号资源查询为准；官方文档示例中的模型 ID 不代表当前账号已开通，也不应未经核验直接复制。查询失败时明确写出失败范围，不推断模型可用或不可用。

