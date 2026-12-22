# Ark CLI 离线用法

技能创建时本机 Ark CLI 为 1.0.50（2026-12-19 复核仍为该版本）；后续先查 `arkcli --version`、`--help`、`+gen --help`。Ark CLI 提供两类入口：产品命令 `+gen` 与 raw Action（`arkcli api <action> --params '<JSON>'`）。本 skill 的执行器按请求自动选择（见 [generation.md](generation.md#本地素材如何进入请求)）：

| 入口 | 适用请求 | 执行器的用法 |
|---|---|---|
| raw Action：图片 `arkruntime.generate_images`、视频 `arkruntime.create_content_generation_task`、查询 `arkruntime.get_content_generation_task` | 素材全部是 HTTPS / data URL | 请求体作为一个 `--params` 字符串原样传入，不增删字段；整份请求必须放得进命令行 |
| `arkcli +gen` | 请求引用了项目内文件（`@reference/…`、`@tones/…`） | 素材作为 `--input <role>:@文件` 交给 CLI 上传；视频的其余字段经 `--extra-body` 原样合并，图片经专用 flag 传入 |

两条路径都不把请求字段改写成“差不多的” flag：`+gen` 没有对应 flag 的图片字段会被执行器拒绝而不是丢弃。不能从 Action 注册推断模型开通或账号权限。

## 首次使用

按 arkcli-shared 的认证规则进行只读 `arkcli auth status`；然后查询公共模型目录和当前身份 resources，分别核对图片、视频与语音，记录版本、日期、分页和查询范围。资源查询失败不能宣称开通或未开通。不得通过启用、购买、部署、profile 切换来“查清”。

模型没有内置默认值：视频、图片、TTS 都由用户从“Ark 官方支持且当前身份已开通”的清单中选择，用 `scripts/ark_film_models.py list` 生成清单、`select` 记录到项目（见 [models.md](models.md)）。请求只使用清单“可选”组里的真实完整模型 ID、接入点 ID 或 TTS 调用 ID。展示名、模型族、调用 ID 不能互相替代；公共模型存在不等于本账号有权限。模型不可用时报告清单，未经用户决定不换模型。

## `+gen` 的素材与参数（1.0.50 实测）

- 素材用 `--input`（可重复）：本地文件写 `<role>:@路径`，已托管素材写 `<role>:https://…`。role 用完整名 `first_frame:`、`last_frame:`、`reference_image:`、`reference_video:`、`reference_audio:`。CLI 按扩展名把文件分到图片/视频/音频通道，不认识的扩展名会被静默丢弃，所以素材文件的扩展名必须与它的类型一致。
- 本地文件先上传到账号的 TOS 再提交；账号未开通 TOS 时命令在上传前失败（`tos_not_activated`）。`--inline-local` 只对图片有效。
- `--` 之后的参数全部是位置参数（提示词），flag 必须放在 `--` 之前。
- 视频的其他顶层字段用 `--extra-body '<JSON>'` 合并；图片任务会忽略 `--extra-body`，只认 `--size`、`--output-format`、`--response-format`、`--seed`、`--guidance-scale`、`--watermark` 等 flag。
- `--save-to=<目录>` 指定下载目录，`--save-to=""` 关闭自动下载；agent 调用一律加 `--no-open`。
- `--model`：Agent Plan profile 用套餐内的模型 ID 或别名；Platform / Coding Plan profile 用开通后的模型 ID 或已部署的 `ep-*` 接入点 ID（1.0.50 的客户端预览两种都接受）。取值必须是项目 `settings/models.json` 记录的允许值。`--dry-run` 是客户端预览（零网络），不校验模型与账号权限。

## 语音合成（TTS）

`arkcli +gen --modality audio "<文本>" --speaker <音色ID> --save-to <目录> --no-open --format json` 面向 Agent Plan 个人版/企业版（profile `agent-plan` / `agent-plan-team`）。1.0.50 只接受模型 `doubao-seed-tts-2.0`（别名 `seed-tts-2.0`），用哪个模型仍由用户从清单中选择并记录；输出 mp3 / 24000 Hz；`--output-format` 只有 mp3、pcm、ogg_opus。本 skill 用 `scripts/ark_film_voice.py` 包装这条命令生成角色样音并登记 `tones/tones.md`，规则见 [tts.md](tts.md)。当前身份没有 Agent Plan 时的备选来源（方舟音频生成模型 Seed-Audio 1.5）也见该文件。

## Windows

`.cmd` shim 会把参数交给 cmd.exe，丢失 JSON 双引号并重新解析 `| < > &`。执行器与样音脚本因此直接调用 shim 背后的 `arkcli-windows-*.exe`（通常在 `node_modules/@volcengine/ark-cli/bin/`）；自动查找失败时把环境变量 `ARKCLI_FILM_CLI` 指向该可执行文件。手工调用 arkcli 传 JSON 时同样直接调用该 exe，不经 shim。

## 调用约定

CLI 快速入门、认证和 Agent 生成见 official/ark-cli.md、official/chat-and-generation.md，Agent Plan 语音模型见 official/agent-plan-personal-voice-model.md 与 official/agent-plan-enterprise-voice-model.md。每个 CLI 命令遵循 arkcli-shared 的 caller 环境变量（`ARKCLI_CALLER_TYPE=ai_agent`、`ARKCLI_CALLER_NAME`、`ARKCLI_SKILL_NAME=arkcli-film`）、密钥保护及认证闸门；密钥不写入对话、Markdown、提示词、请求 JSON 或日志。实际图片、视频、语音生成一律逐次明确确认；`--dry-run` 不联网也不生成。

快照版本只作历史观察：references/official/sources.json 记录了检索日期与当时观察到的 CLI 版本。每次首次实际使用及 CLI 升级后，都以本机 `--version`、`--help`、Action 注册表（`arkcli api --list`）和当前账号资源查询为准；官方文档示例中的模型 ID 不代表当前账号已开通，也不应未经核验直接复制。查询失败时明确写出失败范围，不推断模型可用或不可用。
