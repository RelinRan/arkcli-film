# 角色音色台账

每个有台词的角色固定一段样音，在模型与任务模式支持音色参考的对白镜头中复用。无对白和严格首尾帧镜头不附加音频参考。`tone_path` 是项目相对路径，分镜请求 JSON 以 `@` 加该路径引用（如 `@tones/林云舟.mp3`）；`voice_spec` 是提示词中逐字复用的音色描述，与 `assets/character.md` 的声音设定一致；`note` 记录来源、版本、实际文件的 `sha256=<64 位十六进制>` 与试听状态（待试听 / 已确认），不拼入提示词。

| character | speaker_id | voice_spec | tone_path | note (source/version/confirmation) |
|---|---|---|---|---|
| 林云舟 | `<官方音色 ID>` | 30岁男性，中低音，略带沙哑，语速偏慢 | `tones/林云舟.mp3` | v1 · arkcli TTS doubao-seed-tts-2.0 · <生成日期> · 6.2s · sha256=<实际 MP3 指纹> · 待试听 |

使用说明（复制到项目 `tones/tones.md` 时删除本段和示例行）：

- 生成与登记：`python scripts/ark_film_voice.py --character <角色名> --speaker <官方音色ID> --text "<样音>" --voice-spec "<voice_spec>" --confirm` 会新增或替换该角色的一行，不需要手工改表；手工维护时保持表头不变。规则见 [tts.md](../tts.md)。
- 状态流转：新样音为“待试听”，用户试听通过后改为“已确认”；只有“已确认”且 `sha256` 与实际文件相符的样音才能通过汇合门；手工样音在试听验收时计算并保存当前 MP3 的指纹。换音色须用户确认；重新生成后版本号递增（v2、v3……），旧样音与旧台账备份在 `back/tones/`。
- 情绪变体：经用户确认后可为角色增加按状态复用的样音，`character` 写清角色和状态（如 `林云舟（激动）`），生成时加 `--out-name 林云舟-激动`，分镜引用 `@tones/林云舟-激动.mp3`；不按镜头生成样音。
- `speaker_id` 只在样音由 Ark TTS 生成时填写真实的官方音色 ID；样音来自其他来源时在 `note` 写明来源，不捏造 ID，也不要把示例里的值当作真实可用的音色。
