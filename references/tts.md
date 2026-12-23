# 角色样音（TTS 与音色绑定）

每个有台词的角色在项目 `tones/` 下固定一段经确认的样音（`tones/林云舟.mp3`），供全片在适用镜头中复用。只有当所选 Seedance 模型和任务模式支持 `reference_audio`，且本镜确实需要音色参考时，才在分镜请求 JSON 中以 `@tones/林云舟.mp3` 引用；无对白镜头、或与严格首帧模式冲突的镜头不加入音频项。角色、音色来源、稳定音色描述、样音路径与确认状态登记在 `tones/tones.md`。样音只是音色参考，不是成片配音；严格首帧任务若不含音频参考，成片对白需另行安排配音或后期处理。

## 在流程中的位置

角色样音与参考图、分镜是三条并行支线，只依赖 `assets/character.md` 中该角色的声音设定（性别、年龄感、音色、语速等）。分镜按约定路径 `tones/<角色名>.mp3` 引用样音，所以编写分镜时不需要等样音生成；三条支线的产物到提交视频前的“汇合门”一起核验（见 [storyboard.md](storyboard.md#汇合门提交视频前)）。

## 前置条件

- **身份**：`arkcli +gen --modality audio` 面向 Agent Plan 个人版/企业版（profile `agent-plan` / `agent-plan-team`）。动手前按 [models.md](models.md) 只读核对当前 profile 与套餐证据；配置存在和客户端预览都不是语音权益证据；需要用另一个 profile 时用脚本的 `--profile`，它只作用于本次调用，不改默认 profile 或 Key。资源查询失败不能宣称开通或未开通，也不得通过购买、开通或切换默认 profile 来“查清”。
- **模型**：没有内置默认值。先生成模型清单（`python scripts/ark_film_models.py list`），由用户在“可选”的语音模型中选定，再用 `select` 记录到项目 `settings/models.json`（见 [models.md](models.md)）。`ark_film_voice.py` 用 `--model` 指定，省略时用记录的语音默认值，两者都必须是记录过的调用 ID；arkcli 1.0.50 的 `+gen --modality audio` 只接受 `doubao-seed-tts-2.0`（官方文档中资源 ID 为 `seed-tts-2.0`）。清单里没有可选模型时如实报告，不猜模型 ID。
- **授权**：语音/TTS 生成必须取得用户对这次音频生成的明确授权。图片/视频执行器的 `--confirm` 不等于 TTS 授权，编写提示词的授权也不等于媒体生成授权。
- **都没有时**：清单的语音一栏没有可选模型时（未开通或未配置、手工两组），先看下文“备选来源”；两条路径都不可用就列为阻塞项并报告，不回退到外部语音服务，不伪造样音。

## 选择音色

1. 在官方音色列表“豆包语音合成模型 2.0 音色列表”（<https://docs.volcengine.com/docs/DoubaoVoice/Tonelist-1?lang=zh>，该页不在 arkcli 文档目录内，需在线查阅并记下查阅日期）中，按角色的声音设定挑 2–3 个候选 speaker ID。
2. 把候选的性别、年龄感、音色特点与官方试听感受列给用户，由用户确认；确认后全片固定使用这一个 ID，换音色须用户再次确认。
3. speaker ID 必须逐字取自音色列表；本 skill 各处示例里的 ID 只作格式示例，不代表当前可用。
4. `voice_spec`（提示词中逐字复用的稳定音色描述）与 `assets/character.md` 的声音设定一致，例如“30岁男性，中低音，略带沙哑，语速偏慢”。

## 样音文本

样音会被 Seedance 整段参考，内容也可能被带进生成，所以只用不承载剧情的短句：

- 角色以自己的口吻说的一两句中性短句，约 20–60 个汉字；默认语速下约 5–13 秒（脚本按每秒约 4.5 个汉字粗估）。
- 不含剧情信息、人名地名等专有名词和剧透，不写背景音乐、音效或环境声。
- 情绪与该角色多数台词的基调一致（通常是中性、平静）；语气变化大的角色可另做按状态复用的变体。
- 尽量覆盖该角色台词中出现的多音字或易错读音；拿不准的读音先向用户确认。
- 不带 `[ACTION]`、`[DIALOGUE]` 等剧本标记和括号语气提示（脚本会去掉标记，但括号内容会被朗读）；不能含竖线 `|`（`tones.md` 是 Markdown 表格）。

## 时长

Seedance 2.5 的单段参考音频为 [2, 30] 秒、所有参考音频总时长不超过 30 秒（官方快照 `references/official/create-video-generation-task-api.md`，使用前按当期文档复核）。样音以 5–15 秒为宜。脚本在合成后解析 MP3 帧头得到实际时长，超出 [2, 30] 秒时打印 WARNING 并在结果里标 `duration_ok: false`，文件仍会保存；这种样音不能通过汇合门，需改短或改长样音文本后重新生成。

## 生成脚本 `scripts/ark_film_voice.py`

脚本内部调用 `arkcli +gen --modality audio`，需要与 `ark_film_generate.py` 放在同一目录（项目内为 `scripts/`，保持原文件名）；调用归因环境变量由脚本自动带上。三种模式：

| 模式 | 命令 | 行为 |
|---|---|---|
| 离线预览（默认） | 不加开关 | 校验参数、去掉剧本标记、估算样音时长并提示越界、打印计划摘要（模型、音色、文本字数、估算时长、落盘路径）；不调用 CLI、零网络 |
| 客户端预览 | `--dry-run` | 由 arkcli 校验参数并返回 `preview.v1`（`dry_run: true`）；零网络、不写文件、不改 `tones.md` |
| 真实合成 | `--confirm` | 合成样音，保存为 `tones/<角色名>.mp3`，并在 `tones/tones.md` 新增或替换该角色的一行；覆盖前把旧样音与旧台账备份到 `back/tones/` |

```bash
# 1. 离线预览
python scripts/ark_film_voice.py --character 林云舟 --speaker <官方音色ID> \
  --voice-spec "30岁男性，中低音，略带沙哑，语速偏慢" \
  --text "这件事我得先想清楚，明天再给你答复。" --project-root <项目根目录>

# 2. arkcli 客户端预览（零网络）
python scripts/ark_film_voice.py ... --dry-run

# 3. 取得用户对这次合成的明确授权后
python scripts/ark_film_voice.py ... --confirm
```

| 参数 | 说明 |
|---|---|
| `--character`（必填） | 角色名，与分镜、`tones.md` 中一致；决定默认文件名 `tones/<角色名>.mp3` |
| `--speaker` | 官方音色 ID；离线预览可省略，`--dry-run` 和 `--confirm` 必填 |
| `--text` / `--text-file`（二选一必填） | 样音文本，或保存它的 UTF-8 文件 |
| `--voice-spec` | 写入 `tones.md` 的稳定音色描述；省略时沿用该角色已有的描述，没有则写入占位提示，试听确认前必须补齐 |
| `--out-name` | 样音文件基名与角色名不同时使用，如 `--out-name 林云舟-激动` |
| `--project-root` | 项目根目录；省略时从当前目录向上探测（含 `assets/`、`screenplay/`、`storyboard/` 等的目录） |
| `--profile` | 本次调用使用的 arkcli profile（`agent-plan` 或 `agent-plan-team`）；记录的语音选择已绑定 profile 时自动沿用，传入别的名称会被拒绝 |
| `--model` | TTS 模型的调用 ID；省略时用 `settings/models.json` 记录的语音默认值。两者都必须是记录过的允许值 |
| `--speech-rate` / `--loudness-rate` | 语速、音量，取值 -50～100 |
| `--emotion` / `--additions` | 情绪及透传给 TTS 的其他参数（JSON 对象）；取值以当期 CLI 帮助和官方文档为准 |
| `--sample-rate` | 采样率，默认 24000 |
| `--no-ledger` | 配合 `--confirm`：只保存到未被台账绑定且尚不存在的新路径，不改 `tones.md`（随后按模板手工登记，原音色绑定不变） |
| `--note` | 追加到 `tones.md` 备注列的说明 |

`--confirm` 的结果是一段 JSON 摘要（`tone_path`、`duration_s`、`duration_ok`、`version`、`tones_md_updated`、`sha256`、`backups`、`log_id`、`usage` 等）和一行提示。合成前先验证台账和目标路径。若 Ark 已产生样音、但本地无法安装或登记，新文件另存 `back/tones/` 并报告路径；复制失败则保留暂存路径，优先本地恢复，不重复合成。CLI 报错但已有完整 MP3 时可照常保存并报告警告；不可解析的 MP3 不绑定，只留作人工核查。没有可恢复样音时不自动重试，再次合成仍须另获授权。

## 试听与台账状态

1. 新样音在 `tones.md` 的备注中记为“待试听”。
2. 请用户试听：音色是否符合角色声音设定、多音字读音是否正确、有无电噪或截断、内容是否中性。agent 不能代替用户试听，也不能凭文件存在宣称音色合格。
3. 用户确认后，把该行备注中的“待试听”改为“已确认”。保留同一备注中的 `sha256=<64 位十六进制>`；只有试听已确认、指纹与实际文件一致的样音才能通过汇合门。旧台账和手工样音须实际试听后登记当前文件指纹，不沿用旧文件状态。
4. 重新生成同一角色时版本号递增（v2、v3……），旧样音与旧台账在 `back/tones/`；换音色、改 `voice_spec` 后，复核所有引用该角色的分镜提示词。
5. 台账格式、手工维护与情绪变体写法见 [templates/tones.md](templates/tones.md)。`speaker_id` 只记录样音的 TTS 来源，不是 Ark API 字段；分镜请求 JSON 用 `@tones/<角色名>.mp3` 引用样音文件。

## 备选来源：方舟音频生成模型

模型清单（`ark_film_models.py list`）把方舟的音频生成模型（如 Seed-Audio 1.5，模型 ID `doubao-seed-audio-1-5-261128`）列在“手工”组时，说明账号已开通、但本机 arkcli 不能调用，可由用户按下面的方式制作样音（官方快照 `references/official/seed-audio-1-5.md`）；列在“未开通或未配置”组时先不可用，是否开通由用户决定：

- **文生音频**：提示词写明说话人的性别、年龄感、音色、情绪、语速和台词原文；或
- **引用固定音色**：在多模态参考生音频任务中以 `speaker://<SPEAKER_ID>` 引用预置音色，音色列表与 TTS 相同。
- 请求里 `output_format` 设为 `mp3`，`watermark` 保持默认 `false`；生成的音频地址 24 小时内有效，需及时转存。

这条路径走方舟平台的内容生成接口（`POST /api/v3/contents/generations`，平台 API Key），不属于 Agent Plan。本机 arkcli 1.0.50 的 `+gen --modality audio` 只接受 `doubao-seed-tts-2.0`，Action 注册表里也没有对应入口，`ark_film_voice.py` 不支持它：使用前先用 `arkcli api --list` 核对当期版本是否已有入口；没有时由用户在控制台或自行调用 API 生成，把 MP3 放到 `tones/<角色名>.mp3`，再按 [templates/tones.md](templates/tones.md) 手工登记，`speaker_id` 写实际使用的预置音色 ID 或在备注写明来源，不捏造 ID。

## arkcli 1.0.50 实测限制

以下为 2026-12-19 对本机 1.0.50 `+gen --help` 与 `--dry-run` 的观察（模型调用名于 2026-12-22 复核），CLI 升级后重新核对：

- 模型：`--model` 只接受 `doubao-seed-tts-2.0`（别名 `seed-tts-2.0`）；`doubao-seed-tts-2-0`、`doubao-seed-tts-3.0`、`doubao-seed-audio-1-5-261128` 在客户端校验阶段即被拒绝（exit 2，`type: validation`），请求不会发出。

- 调用形式：`arkcli +gen --modality audio "<文本>" --speaker <ID> --save-to <目录> --no-open --format json`；`--` 之后的参数都是位置参数，flag 必须放在它前面。
- 输出：默认 mp3、24000 Hz，`--output-format` 只有 mp3 / pcm / ogg_opus，没有 wav；可调 `--speech-rate`、`--loudness-rate`、`--emotion`、`--emotion-scale`、`--additions`、`--sample-rate`、`--bit-rate`、`--timeout`；没有 `--pitch-rate`。
- 结果字段：`local_path`、`audio_bytes`、`log_id`、`usage`；文件以唯一的 `voice-*.mp3` 名称保存到 `--save-to` 目录，脚本再改名为角色名。
- 真实合成与计费未在本次修复中实测（只允许预览）；首次真实使用时先为 1 个角色生成一段样音，核对结果后再批量制作。

## 验收

样音的检查项见 [media-review.md](media-review.md#样音)。提示词、台账和时长自检不能代替试听。

## 来源

- [Agent Plan 个人版语音模型](https://ark.volcengine.com/region:cn-beijing/docs/agent-plan-personal-voice-model)、[企业版语音模型](https://ark.volcengine.com/region:cn-beijing/docs/agent-plan-enterprise-voice-model)：本地缓存 `references/official/agent-plan-personal-voice-model.md`、`agent-plan-enterprise-voice-model.md`（2026-12-19）。
- [Seed-Audio-1.5 教程](https://ark.volcengine.com/region:cn-beijing/docs/seed-audio-1-5)：本地缓存 `references/official/seed-audio-1-5.md`（2026-12-19）。
- 豆包语音合成模型 2.0 音色列表：<https://docs.volcengine.com/docs/DoubaoVoice/Tonelist-1?lang=zh>（未缓存，在线查阅）。
- Seedance 参考音频限制：`references/official/create-video-generation-task-api.md`（2026-12-16 快照）。
