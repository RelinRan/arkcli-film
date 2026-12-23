# 模型清单与选择

视频、图片、语音（TTS）各用哪个模型，不由 skill 预设。每个项目在第一次生成前，先只读查询 Ark 官方目录与当前身份的开通状态，把清单交给用户选择，再把选择记录到项目；执行器和预检只放行记录过的模型。skill 内没有内置默认模型，`list` 的结果也不替用户挑：清单只是证据，选择由用户做。

## 三个命令

脚本 `scripts/ark_film_models.py` 需要与 `ark_film_generate.py` 放在同一目录（项目内为 `scripts/`，保持原文件名），无额外 Python 包依赖。

| 命令 | 行为 |
|---|---|
| `list` | 只读查询，按视频 / 图片 / 语音分组列出模型；`--modality` 可重复，只查其中几类；`--json` 输出完整 JSON 报告。全部查询成功退出码为 0，有一步失败为 2 |
| `select` | 用同一套实时证据核对用户的选择，全部通过才写入 `<项目>/settings/models.json`；任一项被拒绝就什么都不写，退出码为 1 |
| `show` | 离线打印项目已记录的选择；尚未选择时退出码为 1 |

```bash
python scripts/ark_film_models.py list
python scripts/ark_film_models.py list --modality video --modality image
python scripts/ark_film_models.py select --video <调用 ID> [--video <调用 ID> ...] [--image ...] [--tts ...] --project-root <项目根目录>
python scripts/ark_film_models.py show --project-root <项目根目录>
```

流程固定为三步：agent 运行 `list` 并把清单原样交给用户 → 用户点名本阶段实际需要的调用 ID → agent 用这些 ID 运行 `select`。清单里没有用户想要的模型时，如实报告它在哪一组、缺什么证据，不拿别的模型顶替。

## list 查什么

全部是只读 arkcli 查询：不生成媒体、不开通模型、不部署接入点、不改 profile 或 Key；profile 只读取名称和类型，任何密钥都不进入输出。

| 证据 | arkcli 命令 | 说明什么 |
|---|---|---|
| 官方目录 | `models search --modality <video\|image\|audio> --include-deprecated --refresh-cache --format json` | Ark 官方目录里的模型、版本和生命周期（Published / Retiring / Shutdown）；带 `--include-deprecated` 是为了让下线中的模型出现在它该在的分组，而不是凭空消失 |
| 账号权益 | `api model.list_model_charge_items`（按 `TotalCount` 翻页） | 每个模型服务对当前账号是 `Available` 还是 `Unavailable`，以及欠费、下线中、开通受限等标记。每个 platform profile 单独显式查询，失败范围分别报告；不拿 A 的权益给 B 的接入点背书 |
| 可调用资源 | `resources list --modality <video\|image>`，platform 与 Agent Plan profile 分别查 | 当前身份下的接入点 `ep-*` 和套餐模型；audio 不支持这条命令 |
| 接入点绑定 | `resources resolve <ep-id> --profile <名称>` | 接入点的状态（Running / Stopped）、绑定的模型、版本与模态 |
| 语音调用名 | `+gen --modality audio --model <模型> --dry-run` | 本机 arkcli 的音频分支是否接受这个模型；客户端预览，零网络 |

- 一次完整 `list` 约十几步查询；`--refresh-cache` 在一轮的第一次目录查询时同步刷新，约 20 秒。
- 任一步失败都不会中断清单：失败记在报告开头的失败列表里，依赖它的模型归入“未核实”。
- 目录里会混入不属于该模态的条目，只有输出模态含该模态的模型才进入清单；语音再限定为接收文本、返回音频的合成模型家族（`doubao-seed-tts-`、`ve-tts`、`doubao-seed-audio-`，新家族出现时在脚本的 `TTS_FAMILIES` 中补充）。
- 清单是查询那一刻的状态，只对查询时的账号、profile 和 arkcli 版本成立。

## 分组

| 分组 | 进入条件 | 能否 `select` |
|---|---|---|
| 可选 | 目录 Published，且该 profile 的模型权益为 `Available`；接入点还须状态 Running、实际版本及输出模态匹配。Agent Plan 图片或视频须由该 profile 的资源清单标为可调用 | 能 |
| 手工 | 语音：权益 `Available`，但本机 arkcli 的音频分支不能调用（如 Seed-Audio 1.5） | 不能；由用户按 [tts.md](tts.md) 的“备选来源”在 skill 之外生成样音 |
| 未开通或未配置 | 目录 Published、权益 `Unavailable`；或语音被 arkcli 接受，但当前没有 Agent Plan profile | 不能 |
| 下线中 / 已下线 | 目录 Retiring / Shutdown | 不能 |
| 未核实 | 证据不足：未登录、权益或套餐资源查询失败、权益列表里没有该模型、目录未标注生命周期、同名模型权益状态冲突、接入点解析失败或对不上目录当前版本、只有预览和套餐配置但没有同身份语音权益证据 | 不能 |

“未核实”既不是已开通，也不是未开通，报告中必须原样保留，不能并入任何一组得出“其余均已开通”之类的结论。一个模型同时出现在模型 ID 和接入点两种形态时，两者各自可选：请求 JSON 的 `model` 填哪个就按哪个调用；已停止的接入点只写在该模型的备注里，不进入可选。

当前只读证据可确认客户端接受的语音调用名，不能由此证实具体套餐身份的语音权益。已有配置也不等于已开通；证据不足时报告“未核实”，不为验证合成。可按 [样音备选流程](tts.md#备选来源方舟音频生成模型) 使用用户已确认的方舟样音，或仅阻塞确实需要样音的镜头。

## select 与 settings/models.json

- 每个类别可以重复传多个调用 ID：第一个是默认值，其余是允许值。本次没传的类别沿用之前的记录（输出里注明“本次未重新核验”）。
- `select` 会重新执行一遍 `list` 的查询再核对，所以被拒绝的选择不会写进项目；清单里没有的 `ep-*` 也须通过相同的状态、模态、精确绑定版本和同身份权益核验。相同调用 ID 涉及多个身份或无法排除歧义时，`select` 须加 `--profile <名称>`；不静默改绑。不同类别使用不同身份时分别执行 `select`。
- 调用 ID 必须照抄清单“可选”组里的原文：模型 ID、接入点 `ep-*`，或语音的 arkcli 调用名（如 `doubao-seed-tts-2.0`）。展示名、模型族名、目录名（如 `doubao-seed-tts-2-0`）都不能替代。
- 写入前把已有的 `settings/models.json` 备份到 `back/settings/`。文件只含调用 ID、可核实的精确底层模型 `resolved_model_id`、profile 名称与类型、核验时间、CLI 版本和当时的失败范围，不含密钥；它属于 `settings/`，不是交付物。
- 每个选择都绑定核验它时所在的 profile：模型 ID 绑定读取权益的 profile，接入点绑定它所属的 profile，套餐模型绑定列出它的套餐 profile。执行器调用时自动带上 `--profile <该 profile>`，只作用于这一次调用，不改默认 profile；显式传入别的 `--profile` 会被拒绝，避免请求落到另一个账号或另一种计费上。

## 执行时如何生效

| 环节 | 规则 |
|---|---|
| `ark_film_generate.py` | 离线预览、`--dry-run`、`--confirm` 都先核对请求 JSON 的 `model` 是否在该类别的允许值里；不在就不调用 arkcli、不写生成记录 |
| `ark_film_preflight.py` | `--shot` 检查以 `model_selection` 报告未选择的视频模型，该镜不通过预检 |
| `ark_film_voice.py` | 用 `--model` 指定，省略时用记录的语音默认值；两者都必须在记录的允许值里 |
| 旧任务续查、接续、关闭 | 不经过这一步：它们操作的是生成记录里已有的任务，沿用记录的 profile |

- 请求 JSON 的 `model` 默认填记录的默认值；用户要求换用允许值里的其他调用 ID 时直接改这一字段。
- 项目还没有 `settings/models.json`，或文件损坏、类别为空时，以上三个环节全部拒绝并提示先 `list` 再 `select`；没有任何回退到“某个常用模型”的路径。
- 视频分镜的输出时长按实际选择和任务模式核验，切换型号或接入点绑定版本后重查，不沿用旧范围；旧接入点记录没有精确版本时按用户选择重新 `select`，不从模型族名推测；见 [分镜时长规则](storyboard.md)。
- 模型变了，生成契约也要跟着核对：`references/official/` 的快照按 Seedance 2.5、Seedream 5.5、豆包语音合成 2.0 整理。Seedance 视频提示词与运镜写法按所选 Seedance 型号和任务模式查官方指南；Seedream 图片提示词按所选 Seedream 型号和图片任务查官方指南。选定型号后，仍须核验该型号和任务模式的生成能力、提示词长度、任务类型、素材 role、时长、比例、音频、像素上限及 API 字段，再编写请求 JSON；缺少对应限制证据时标注未核验，不套用其他版本的限制。

## 何时重新查询

- 新项目第一次生成前；更换账号、profile、arkcli 版本后；用户想换模型时。
- 某个模型不再可选（被下线、权益变化、接入点停止）时：调用会以 Ark 的错误失败，修正前先重新 `list`，再按用户的新选择 `select`。
- 清单里没有需要的模型时，开通模型服务、购买套餐、部署接入点都是写操作，只在用户明确要求时进行，完成后重新 `list`；agent 不为了“凑齐可选”而自行开通或切换身份。

## arkcli 1.0.50 实测记录

以下为 2026-12-22 对本机 1.0.50 的只读观察（`--help`、各查询的 JSON 输出和零网络的 `--dry-run`），CLI 升级后重新核对：

- `models search` 返回的条目带 `name`、`primary_version`、`display_name`、`lifecycle_status`、`input_modalities`、`output_modalities`；语音模型多数没有生命周期标记，只有明确的 Retiring / Shutdown 才算负面证据。
- `model.list_model_charge_items` 的条目带 `FoundationModelName`、`State`（`Available` / `Unavailable`）、`IsDeprecated`、`IsRetiring`、`IsOverdue`、`SubServices[].IsLimitedActivation`。`ActiveTips` 里的 `balance` 在已开通的模型上也会出现，不能当作开通提示；权益列表里缺席的模型是“未核实”。
- `+gen --modality audio` 只接受 `doubao-seed-tts-2.0`（别名 `seed-tts-2.0`）；`doubao-seed-tts-2-0`、`doubao-seed-tts-3.0`、`doubao-seed-audio-1-5-261128` 等在客户端校验阶段即被拒绝，请求不会发出。该命令面向 Agent Plan 个人版/企业版。
- `resources list` 返回的 `invocable: true` 不代表接入点在运行（已停止的接入点也是 `true`），接入点状态以 `resources resolve` 的 `endpoint_status` 为准。
- Windows 上 JSON `--params` 必须直接交给 shim 背后的 `arkcli-windows-*.exe`，脚本已按 [ark-cli.md](ark-cli.md) 的约定处理。
