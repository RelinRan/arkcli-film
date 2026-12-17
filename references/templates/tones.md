# 角色音色台账

项目生成角色样音后，将本模板复制到 `$项目文件/tones/tones.md` 并维护。`tone_path` 使用相对项目根目录的路径。`voice_spec` 是提示词中必须逐字复用的稳定音色描述。

| character | speaker_id | voice_spec | tone_path |
|---|---|---|---|
| 林云舟 | `<固定 TTS speaker ID>` | 30岁男性，中低音，略带沙哑，语速偏慢 | `tones/林云舟.mp3` |

如有经确认的情绪状态变体，在 `character` 中写清角色和状态（例如 `林云舟（激动）`），并为它分配稳定文件和 `voice_spec`。变体按相同状态的镜头复用，不按镜头重新生成。不要把示例 speaker ID 当作真实平台 ID。
