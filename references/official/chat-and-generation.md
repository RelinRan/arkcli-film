数据面工作流与它们的记录管理：对话、生成、多模态理解三条 `+` 工作流，以及对应会话/任务记录的事后查询。

* 开放式对话走 `+chat`，明确产出形态的理解任务走 `+understand`，生成任务走 `+gen`；

* `chat` / `gen` 是数据面产物的事后管理域（`get` / `list` / `delete`），本身不发起新的调用；

* 三条工作流的常规 Responses / 生成路径支持临时 API Key / Base URL / Endpoint 免配置执行，脚本与 CI 场景可复现；原生 ASR / Agent Plan TTS 的凭证边界见各专节。

## +chat

通过 Responses API 实现多模态对话、多轮对话、流式输出，支持临时 API Key、Base Url、Endpoint 免配置执行。

```Bash
arkcli +chat <prompt>
```

示例：

```Bash
arkcli +chat "用三句话介绍你自己"
```

|Flag |类型 |说明 |
|---|---|---|
|`--model` |string |模型名称或 Endpoint ID。不传时，默认使用当前 Profile 中的文本模型默认资源。 |
|`--input` |string_slice |输入素材引用，例如 `@photo.jpg`。传入多个文件时，可重复使用该参数。 |
|`--stream` |bool |开启流式输出。 |
|`--previous-response-id` |string |基于上一轮响应 ID 继续对话。 |
|`--instructions` |string |在提示词前追加系统级指令。 |
|`--temperature` |string |设置采样温度，例如 `0.7`。 |
|`--top-p` |string |设置核采样参数 `top_p`，例如 `0.9`。 |
|`--max-output-tokens` |int |设置模型回复的最大输出 token 数。 |
|`--store` |bool |保存本次响应，以便后续通过 `--previous-response-id` 继续对话。 |
|`--reasoning-effort` |string |推理深度：minimal \| low \| medium \| high |
|`--tools` |string_slice |按类型快速指定工具，例如 \-\-tools web_search；多个可重复。function 工具请用 \-\-tools\-file。 |
|`--tools-file` |string |存放 tools 数组的 JSON 文件路径（完整 SDK 结构）。在 \-\-tools 条目之后合并。 |
|`--tool-choice` |string |工具调用策略：auto \| required \| none |
|`--max-tool-calls` |int |每轮最多允许的工具调用次数 |
|`--caching` |string |服务端提示词缓存：enabled \| disabled |
|`--cache-prefix` |bool |开启 prefix\-cache 模式（仅在 \-\-caching 开启时有意义） |
|`--thinking` |string |内部推理：auto \| enabled \| disabled |
|`--expire-at` |int |已保存响应的回收时间戳（epoch 秒；仅在 \-\-store 时有意义） |
|`--include-events` |bool |仅流式模式：把每个 SDK 事件以一行 NDJSON 输出到 stdout，替代人类可读文本 |
|`--text-format` |string |输出格式：text \| json_object \| json_schema |
|`--text-schema` |string |JSON Schema 文件路径（\-\-text\-format=json_schema 时必填） |
|`--text-schema-name` |string |附加到 JSON schema 的名称（默认：arkcli_response） |
|`--text-strict` |bool |强制严格遵循 schema（仅在 \-\-text\-format=json_schema 时有效） |
|`--no-progress` |bool |关闭非流式调用期间周期性打印到 stderr 的心跳 |

## +gen

根据提示词生成素材。图片和音频同步返回；视频任务立即返回任务 ID，加 \-\-wait 可阻塞到任务完成。Seed Audio 通过 `--modality audio` 提供音频生成、音频分轨与视频翻配。

```Bash
arkcli +gen <prompt>
```

|Flag |类型 |说明 |
|---|---|---|
|`--model` |string |生成模型名称或 Endpoint ID（省略时取当前 profile 的 Resources..Default） |
|`--modality` |string |可选的模态断言：image \| video \| audio；所选模型/契约决定执行后端。未传时从 Endpoint 绑定模型及 output_modalities 解析；模型也未提供时才默认 image |
|`--input` |string_slice |引用素材；多个可重复传入。可用 @ 前缀的本地路径、speaker:// 音色 ID，或 http(s)/file/tos URL。可选角色前缀 first:/last:/ref:/none:；音频任务还支持 separate:（音频分轨）与 dubbing:（视频翻配） |
|`--name` |string |可选的任务名覆盖 |
|`--version` |string |模型版本覆盖 |
|`--size` |string |图片输出尺寸 |
|`--image-count` |int |生成图片数量（图片任务；大于 1 会启用顺序自动生成） |
|`--n` |int |\-\-image\-count 的别名（图片任务）；两者同时设置时以本参数为准 |
|`--resolution` |string |素材分辨率 |
|`--duration` |int |视频时长（秒） |
|`--frames` |int |视频帧数（在支持的模型上会覆盖 duration） |
|`--seed` |int |确定性生成的随机种子 |
|`--watermark` |bool |是否添加水印；Seed Audio 中为可听水印（仅国内 Volc 支持） |
|`--show-url` |bool |在 human/table 输出中打印完整预签名 URL；默认缩短为?…，JSON 始终保留完整 URL |
|`--generate-audio` |bool |是否生成同步音频 |
|`--guidance-scale` |string |无分类器引导系数（图片任务；浮点数，例如 7.5） |
|`--optimize-prompt` |bool |是否启用服务端提示词优化（图片任务） |
|`--output-format` |string |图片：jpeg \| png；Seed Audio：wav（默认）\| mp3 \| pcm \| ogg_opus；Agent Plan TTS：mp3（默认）\| pcm \| ogg_opus（CLI 不接受 wav） |
|`--response-format` |string |图片响应格式：url \| b64_json（图片任务；服务端默认 url） |
|`--prompt-thinking` |string |提示词优化思考模式：auto \| enabled \| disabled（图片任务；仅在设置 \-\-optimize\-prompt 时生效） |
|`--prompt-mode` |string |提示词优化模式：standard \| fast（图片任务） |
|`--sequential` |string |顺序生成图片：auto \| disabled。留空则保持 arkcli 的自动 auto 模式（\-\-image\-count \> 1 时）；传 disabled 可强制单图生成，即使 \-\-image\-count \> 1 |
|`--ratio` |string |覆盖输出宽高比，如 16:9 / 9:16 / 1:1（视频任务） |
|`--camera-fixed` |bool |锁定虚拟相机（视频任务） |
|`--return-last-frame` |bool |在返回最终视频的同时返回最后一帧 URL（视频任务） |
|`--draft` |bool |草稿模式：更快更便宜，质量更低（视频任务） |
|`--service-tier` |string |服务等级覆盖（视频任务） |
|`--safety-id` |string |调用方提供的安全标识（视频任务） |
|`--execution-expires-after` |int |服务端任务存活时间（秒，视频任务） |
|`--priority` |int |调度优先级 0\-9，越大越早（视频任务；受各模型 supported_params 限制） |
|`--callback-url` |string |接收任务生命周期事件 POST 的 URL（视频任务；created/running/succeeded/failed） |
|`--wait` |bool |阻塞直到异步生成任务结束再返回（默认 false：立即提交并返回 task id，之后用 'arkcli gen get' 异步轮询）；超时后服务端任务继续运行 |
|`--timeout` |string |接受 Go duration（如 20m、1h）。视频配合 \-\-wait 使用（默认 10m）；音频合成默认 2m |
|`--extra-body` |string |前向兼容的 JSON 对象，其键会合并进顶层请求体，例如 \-\-extra\-body '{"new_field":"value"}'（视频任务） |
|`--tools` |string_slice |启用工具；目前支持 web_search。可重复。 |
|`--stream` |bool |以 NDJSON 流式输出图片生成帧（仅图片任务）；每行是一个 image_generation.\* 事件 JSON |
|`--save-to` |string |本地保存生成素材的目录（默认：当前目录；传 \-\-save\-to="" 关闭）（默认 .） |
|`--param` |string_slice |以 key=value 传入生成文档中定义的 wire 参数，可重复；使用 v2 Generation Contract 入口并执行契约校验，\-\-force 可跳过契约校验 |
|`--inline-local` |bool |将本地 \-\-input 图片以 base64 data URL 内联而非上传 TOS，供 TOS 不可用或明确不希望上传时使用；仅图片，视频/音频内联会被数据面以 HTTP 400 拒绝 |
|`--force` |bool |跳过 Generation Contract 参数校验并按原样提交，服务端拥有最终判定权（模型目录过期时的逃生口） |
|`--open` |bool |下载完成后用系统默认应用打开生成的素材。默认 auto：仅当 stdout 是交互终端（人手动执行）时打开，agent/管道/CI 下保持安静。传 \-\-open 强制开启，\-\-no\-open 强制关闭。 |
|`--no-open` |bool |即使在交互终端下也不自动打开生成的素材（覆盖 auto/\-\-open 默认行为）。 |
|`--no-gallery` |bool |不把生成的图片复制归档进本地 gallery（也可用环境变量 ARKCLI_NO_GALLERY 控制） |

### Agent Plan TTS

语音合成（`--modality audio`）专用参数，仅火山 Agent Plan 个人版/企业版支持；传给图片/视频会报错：

|Flag |类型 |说明 |
|---|---|---|
|`--speaker` |string_slice |音色（默认 zh_female_vv_uranus_bigtts）；可重复 |
|`--audio-protocol` |string |音频协议：http（默认）\| ws\-unidirectional \| ws\-bidirectional |
|`--text-stream` |bool |从 stdin 增量发送文本；需 ws\-bidirectional 且提示词为 \- |
|`--sample-rate` |int |采样率（默认 24000） |
|`--speech-rate` |int |语速调整：\-50 到 100（0 为正常语速） |
|`--loudness-rate` |int |音量调整：\-50 到 100（0 为正常音量） |
|`--pitch-rate` |int |音调调整；写入 TTS additions.post_process.pitch |
|`--emotion` |string |情感标签 |
|`--emotion-scale` |int |情绪强度 1\-5；需同时指定 \-\-emotion |
|`--additions` |string |附加参数 JSON（如 '{"context_texts":["用平静温柔的语气朗读"]}'） |
|`--bit-rate` |int |MP3 比特率（bps）；低于 64000 时自动启用低码率参数 |
|`--enable-subtitle` |bool |同时生成字幕 |
|`--subtitle-format` |string |字幕格式：srt（默认）\| vtt \| json；需开启 \-\-enable\-subtitle |

```Bash
arkcli +gen --modality audio "你好，欢迎使用语音合成。" \
  --speaker zh_female_vv_uranus_bigtts \
  --save-to ./audio \
  --no-open
```

### Seed Audio

`--modality audio` 选择 Seed Audio 时，必须使用文档列出的 Seed Audio 模型或绑定该模型的 Endpoint。支持文生音频、多模态参考生音频、`--input separate:` 音频分轨和 `--input dubbing:` 视频翻配；任务类型互斥。音频同步返回 request_id 与产物，不是异步 task ID，因此不使用 gen get/list/delete 查询。

|Flag |类型 |说明 |
|---|---|---|
|`--speaker` |string_slice |参考音频或音色 ID；支持 speaker://，可重复，数量限制以模型契约为准 |
|`--sample-rate` |int |采样率；mp3/wav/pcm 默认 44100，ogg_opus 默认且仅支持 48000 |
|`--speech-rate` |int |语速调整，范围 \-50 到 100，默认 0；音频分轨和视频翻配不支持 |
|`--loudness-rate` |int |响度调整，范围 \-50 到 100，默认 0；音频分轨和视频翻配不支持 |
|`--pitch-rate` |int |音调调整，范围 \-12 到 12，默认 0；音频分轨和视频翻配不支持 |
|`--target-language` |string |视频翻配目标语言，如 zh、en、ja；完整枚举见 gen describe \-\-modality audio |
|`--glossary` |string_slice |视频翻配术语或热词，可重复；与 \-\-custom\-subtitle 互斥 |
|`--dialogue-enhancement` |string |视频翻配人声增强：off（默认）\| low \| medium \| high |
|`--custom-subtitle` |string |视频翻配外部 SRT 字幕的 HTTP(S) URL 或 TOS URI；与 \-\-glossary 互斥 |
|`--include` |string_slice |额外产物，如 video_url、subtitles.srt、subtitles.jsonl；可重复 |

```Bash
arkcli +gen --modality audio \
  --model <seed-audio-model-or-endpoint> \
  --output-format mp3 \
  --save-to ./audio \
  "你好，欢迎使用 Seed Audio。"
```

更完整的音频字段与模型支持矩阵可通过 `arkcli gen describe --modality audio` 查看，也可用 \-\-param 传入契约中已有但本表未展开的字段。

## +understand

多模态理解（图片 / 文档 / 视频 / 音频 ASR）：由 Responses API 上的子技能或原生语音识别路径实现；省略子技能时按 \-\-input 的模态自动路由

```Bash
arkcli +understand <sub-skill|prompt> [prompt]
```

|Flag |类型 |说明 |
|---|---|---|
|`--input` |string_slice |输入素材，例如 @photo.jpg；可重复传入。本地图片 / 视频 / 文档 / 音频会自动上传。 |
|`--model` |string |覆盖子技能默认模型（名称或 Endpoint ID） |
|`--stream` |bool |增量流式输出响应 |
|`--system-prompt-override` |string |完全替换子技能内置的 system 提示词 |
|`--system-prompt-append` |string |在子技能内置 system 提示词之后追加额外指令 |
|`--temperature` |string |采样温度（浮点数，如 0.7） |
|`--top-p` |string |核采样 top_p（浮点数，如 0.9） |
|`--max-output-tokens` |int |回复的最大输出 Token 数 |
|`--reasoning-effort` |string |推理深度：minimal \| low \| medium \| high |
|`--thinking` |string |内部推理：auto \| enabled \| disabled |
|`--store` |bool |持久化该响应，便于之后取回 |
|`--no-progress` |bool |关闭非流式调用期间周期性打印到 stderr 的心跳 |
|`--timeout` |string |本地文件准备与推理的最长耗时（例如 2m 或 10m） |

### 语音识别（ASR）

Volc 原生 ASR 路径支持 `asr` 语音识别与 `asr-align` 对齐字幕，需要绑定个人版或企业版 Agent Plan profile；不支持临时 \-\-api\-key / \-\-base\-url 覆盖。`--input` 必须且只能传一个音频；\-\-subtitle\-format 仅 asr\-align 可用，支持 srt/vtt。

```Bash
arkcli +understand asr --input @audio.wav --save-to ./transcript
arkcli +understand asr-align --input @audio.wav --subtitle-format srt
```

|Flag |类型 |说明 |
|---|---|---|
|`--audio-protocol` |string |responses（默认）\| ws\-bidirectional \| ws\-unidirectional；显式选择原生 ASR 模型且未传此参数时使用 ws\-bidirectional |
|`--audio-format` |string |wav \| pcm \| mp3 \| ogg；默认从路径推断 |
|`--audio-channels` |string |PCM 声道数 1（默认）\| 2；WAV 使用文件头，采样率固定 16000 Hz |
|`--asr-language` |string |识别语种，如 zh\-CN / en\-US / ja\-JP；仅 ws\-unidirectional 支持 |
|`--asr-options` |string |ASR 请求参数 JSON 对象，如 enable_itn / enable_punc / corpus |
|`--save-to` |string |保存文本或字幕的目录；默认不写文件 |
|`--subtitle-format` |string |asr\-align 字幕格式：srt（默认）\| vtt |

## chat

对话会话记录管理：`chat get` 查看历史会话、`chat delete` 删除、`chat list-input-items` 列出会话输入项。

* 数据面产物：记录由 `+chat` 等 Responses API 调用产生，本域负责事后查询与清理；

* 只读为主，删除操作有确认闸门。

### chat delete

按 ID 删除已保存的响应

```Bash
arkcli chat delete <response-id>
```

### chat get

按 ID 获取已保存的响应

```Bash
arkcli chat get <response-id>
```

|Flag |类型 |说明 |
|---|---|---|
|`--include` |string_slice |include 提示（image_url\|audio_url\|encrypted_content）；多个可重复传入。若服务端返回 `Invalid value for 'include'`，说明当前账号或模型可能不支持这些取值——去掉该参数重试即可 |

### chat list\-input\-items

分页列出某个已保存响应的输入项

```Bash
arkcli chat list-input-items <response-id>
```

|Flag |类型 |说明 |
|---|---|---|
|`--after` |string |游标：列出该条目 ID 之后的数据 |
|`--before` |string |游标：列出该条目 ID 之前的数据 |
|`--limit` |int |分页大小（1\-100，服务端默认 20） |
|`--order` |string |排序方向：asc \| desc（服务端默认 desc） |
|`--include` |string_slice |include 提示（image_url\|audio_url\|encrypted_content）；多个可重复传入。若服务端返回 `Invalid value for 'include'`，说明当前账号或模型可能不支持这些取值——去掉该参数重试即可 |

## gen

生成任务记录管理：`gen get` 查询任务详情与结果、`gen list` 列出历史任务、`gen delete` 删除记录。`gen describe` 查看由官方生成文档编译的 Generation Contract。

* 任务由 `+gen` 工作流产生，本域负责事后查询、取回与清理；

* 视频任务异步执行，轮询状态直到生成完成；Seed Audio / TTS 同步返回，不进入异步任务域。

### gen describe

查看由官方生成文档编译的 Generation Contract，包含模态、模型、请求字段、执行 lane 与支持矩阵。默认自动选择缓存或实时文档；`--docs-source cache` 只读缓存，`live` 强制实时来源。`--rollback` 恢复上一份 last\-known\-good contract，不能与 \-\-refresh 或 \-\-docs\-source 组合。

```Bash
arkcli gen describe
arkcli gen describe --modality audio --refresh
```

|Flag |类型 |说明 |
|---|---|---|
|`--modality` |string |只输出一个模态：image \| video \| audio |
|`--refresh` |bool |强制实时刷新官方生成文档 |
|`--docs-source` |string |文档来源：auto（默认）\| cache \| live |
|`--rollback` |bool |恢复上一份 last\-known\-good Generation Contract |

### gen delete

按 ID 删除异步内容生成任务（非交互场景必须用 \-\-yes 确认）

```Bash
arkcli gen delete <task-id>
```

|Flag |类型 |说明 |
|---|---|---|
|`--yes` |bool |跳过交互确认（适合内联执行） |

### gen get

按 ID 获取异步内容生成任务（任务成功后自动下载素材）

```Bash
arkcli gen get <task-id>
```

|Flag |类型 |说明 |
|---|---|---|
|`--save-to` |string |任务成功后本地保存素材的目录（默认：当前目录；传 \-\-save\-to="" 关闭）（默认 .） |
|`--open` |bool |用系统默认应用打开下载的素材。默认 auto：仅在交互终端下打开，agent/管道/CI 下保持安静。传 \-\-open 强制开启，\-\-no\-open 强制关闭。 |
|`--no-open` |bool |即使在交互终端下也不自动打开下载的素材（覆盖 auto/\-\-open 默认行为）。 |
|`--wait` |bool |阻塞等待任务结束；默认 false，立即返回当前快照。等待超时返回最新快照，服务端任务继续运行 |
|`--timeout` |string |配合 \-\-wait 的等待上限，接受 Go duration（如 20m、1h）；不传 \-\-wait 时忽略 |

```Bash
arkcli gen get <task-id> --wait --timeout 20m
```

等待超时可重跑同一个 gen get 继续轮询，不要重新执行 +gen 创建新任务。

### gen list

分页列出异步内容生成任务（视频 / 3D / 后续模态）

```Bash
arkcli gen list
```

|Flag |类型 |说明 |
|---|---|---|
|`--page-num` |int |页码，从 1 开始；省略时使用服务端默认值 |
|`--page-size` |int |每页条数；省略时使用服务端默认值 |
|`--status` |string |按任务状态过滤：succeeded \| failed \| running \| queued \| cancelled |
|`--model` |string |按模型名称或 Endpoint ID 过滤 |
|`--service-tier` |string |按服务等级覆盖项过滤 |
|`--task-id` |string_slice |按任务 ID 过滤；多个可重复传 |

### gen gallery

本地 gallery 管理：`+gen` 生成的图片会自动归档到产品状态目录的 gallery；本命令只操作本地状态，不访问控制面。

```Bash
arkcli gen gallery list
```

```Bash
arkcli gen gallery clean --older-than 168h --yes
```

|Flag |类型 |说明 |
|---|---|---|
|`--older-than` |duration |只清理早于该时长的文件（如 168h），与 \-\-all 二选一 |
|`--all` |bool |删除 gallery 内全部普通文件；必须与 \-\-older\-than 二选一 |
|`--yes` |bool |跳过交互确认 |
