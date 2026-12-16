`POST https://ark.cn-beijing.volces.com/api/v3/contents/generations/tasks`

本文介绍创建视频生成任务 API 的输入输出参数，供您使用接口时查阅字段含义。模型会依据传入的图片及文本信息生成视频，待生成完成后，您可以按条件查询任务并获取生成的视频。

> **说明**

> 使用必读：Seedance\-2.5 和 Seedance\-2.5\-flash（以下统称 Seedance\-2.5 系列）已全面公开，您可在火山方舟平台调用 API 及在线体验。调用模型前，**请务必仔细查阅**[**使用必读**](https://ark.volcengine.com/region:cn-beijing/docs/seedance-2-5#2.5_compatibility)**，以确保正确设置任务类型和配置参数**。

**模型开通条件**

开通 Seedance\-2.5 系列、Seedance\-2.0 系列模型前，请确保您**满足以下任一条件**：

*  **【推荐】账户余额 \> 200 元**（[前往充值](https://console.volcengine.com/finance/fund/recharge)）

*  **【推荐】购买 200 元档位及以上专属节省计划**，购买入口：[购买节省计划](https://console.volcengine.com/common-buy/AI-SavingsPlans%7C%7Cd682ppeeq1mp7kd5q0e0)。

* 已购买 Seedance\-2.5 系列、Seedance\-2.0 系列资源包且有可用余量（[前往购买](https://console.volcengine.com/common-buy/ark_bd%7C%7Cd9li7rchmjlhari755h0)）

详细规则见 [Seedance-2.5 系列与 Seedance-2.0 系列模型开通、使用与退订说明](https://ark.volcengine.com/region:cn-beijing/docs/seedance-model-activation-usage-and-refund)。

**模型能力**

* **Doubao\-Seedance\-2.5 系列new**（有声视频 / 无声视频）

   * **全模态参考生视频**：输入参考图片、参考视频、参考音频与文本提示词（可选）生成 1 个目标视频。支持仅传入音频。支持生成全新视频、编辑视频、延长视频，支持 30 秒视频连贯直出。

      * **Seedance\-2.5**：参考图片 0–30 张、参考视频 0–10 个、参考音频 0–10 段。

      * **Seedance\-2.5\-flash**：参考图片 0–10 张、参考视频 0–5 个、参考音频 0–5 段。

   * **图生视频\-首尾帧**：输入首帧图片 + 尾帧图片 + 文本提示词（可选）生成 1 个目标视频。

   * **图生视频\-首帧**：输入首帧图片 + 文本提示词（可选）生成 1 个目标视频。

   * **文生视频**：输入文本提示词生成 1 个目标视频。

* **Doubao\-Seedance\-2.0 系列**（有声视频 / 无声视频）

   * **全模态参考生视频**：输入参考图片（0\-9 张）+ 参考视频（0\-3 个）+ 参考音频（0\-3 个）+ 文本提示词（可选）生成 1 个目标视频。注意不可单独输入音频，应至少包含 1 个参考视频或图片。支持生成全新视频、编辑视频、延长视频。

   * **图生视频\-首尾帧**：输入首帧图片 + 尾帧图片 + 文本提示词（可选）生成 1 个目标视频。

   * **图生视频\-首帧**：输入首帧图片 + 文本提示词（可选）生成 1 个目标视频。

   * **文生视频**：输入文本提示词生成 1 个目标视频。

**参数传入方式说明**

> **说明**

* > 对于 `resolution`、`ratio`、`duration`、`watermark` 参数，除了在 request body 中直接传入，也支持在文本提示词后追加 `--[parameters]` 的弱校验方式传参。

* > 不同模型支持的参数与取值不同，详见 [输出视频规格](https://ark.volcengine.com/region:cn-beijing/docs/video-generation-tutorial#9fe4cce0)。

   * > **常规方式（推荐）**：在 request body 中直接传入参数。此方式为**强校验**，若参数填写错误，模型会返回错误提示。

   * > **弱校验方式**：在文本提示词后追加 `--[parameters]`。若参数填写错误，该参数将被忽略或触发报错。

**常规方式（推荐）：在 request body 中直接传入参数**

```JSON
{
    "model": "doubao-seedance-2-0-260128",
    "content": [
        {
            "type": "text",
            "text": "小猫对着镜头打哈欠"
        }
    ],
    "resolution": "720p",
    "ratio": "16:9",
    "duration": 5,
    "watermark": true
}
```

**弱校验方式：在文本提示词后追加 **  **`--[parameters]`**

```JSON
{
    "model": "doubao-seedance-2-0-260128",
    "content": [
        {
            "type": "text",
            "text": "小猫对着镜头打哈欠 --rs 720p --rt 16:9 --dur 5 --wm true"
        }
    ]
}
```

## 鉴权

本接口支持鉴权方式如下，详情请参见 [Base URL 及鉴权](https://ark.volcengine.com/region:cn-beijing/docs/base-url-and-authentication)。

* API Key 鉴权，请在 [API Key 管理](https://ark.volcengine.com/region:cn-beijing/apiKey) 页面，获取长效 API Key。

---

## 请求参数

### Body 参数

**model** `string` `必选`  |  模型 ID

您需要调用的模型的 ID（Model ID）。[开通模型服务](https://ark.volcengine.com/region:cn-beijing/openManagement?LLM=%7B%7D&OpenTokenDrawer=false) 后可 [查询 Model ID](https://ark.volcengine.com/region:cn-beijing/docs/model-list)。

您也可通过 Endpoint ID 来调用模型，获得限流、计费类型（前付费 / 后付费）、运行状态查询、监控、安全等高级能力，可参考 [获取 Endpoint ID](https://ark.volcengine.com/region:cn-beijing/docs/online-inference-standard)。

**content** `object[]` `必选`  |  输入内容列表

输入给模型生成视频的信息，支持文本、图片、音频、视频、样片任务 ID 等多种类型的元素。

支持以下几种组合：

* 纯文本

* 文本（可选）+ 图片

* 文本（可选）+ 视频

* 文本（可选）+ 音频（仅 Seedance\-2.5 系列支持单独传入音频）

* 文本（可选）+ 图片 + 音频

* 文本（可选）+ 图片 + 视频

* 文本（可选）+ 视频 + 音频

* 文本（可选）+ 图片 + 视频 + 音频

* 样片任务 ID：样片指使用 Seedance 模型成功生成的样片视频，模型可基于样片生成高质量正式视频

> **注意**

> Seedance\-2.5 系列、Seedance\-2.0 系列模型不支持直接上传含有真人人脸的参考图 / 视频。

> 为了便利创作者对肖像的使用，平台推出了以下解决方案，详情参见 [教程](https://ark.volcengine.com/region:cn-beijing/docs/seedance-2-0#5c67c9a1)。

* > 支持使用部分模型的含人脸原始产物作为输入素材

* > 支持使用预置虚拟人像作为输入素材

* > 支持使用已授权真人素材作为输入

文本信息 `object`

文本部分，作为生成内容的文本提示词。

**type** `string` `必选`  |  内容类型

`content.type`

输入内容的类型，此处固定为 `text`。

**text** `string` `必选`  |  文本提示词

`content.text`

输入给模型的文本提示词，描述期望生成的视频。

> **说明**

* > **提示词语言支持**：所有模型均支持中英文提示词；

   * > **Seedance\-2.5 系列**：额外支持西班牙语、印度尼西亚语、葡萄牙语、日语、马来语、泰语、阿拉伯语、越南语、韩语；

   * > **Seedance\-2.0 系列**：额外支持西班牙语、印度尼西亚语、葡萄牙语、日语。

* > **提示词字数建议**：中文提示词不超过 500 字，英文提示词不超过 1000 词。字数过多易导致信息分散，模型可能忽略细节、仅关注重点，进而造成视频缺失部分元素。

* > **更多使用技巧**：提示词的详细使用技巧，请参见 [Seedance 提示词指南](https://ark.volcengine.com/region:cn-beijing/docs/seedance-2-0-prompt-guide)。

图片信息 `object`

输入给模型的图片信息。

**type** `string` `必选`  |  内容类型

`content.type`

输入内容的类型，此处固定为 `image_url`。

**image_url** `object` `必选`  |  图片对象

`content.image_url`

输入给模型的图片对象。

**url** `string` `必选`  |  图片来源

`content.image_url.url`

图片 URL、图片 Base64 编码、素材 ID。

* **图片 URL**：填入图片的公网 URL。

* **Base64 编码**：将本地文件转换为 Base64 编码字符串后提交给大模型，遵循格式 `data:image/<图片格式>;base64,<Base64 编码>`，注意 `<图片格式>` 需小写，如 `data:image/png;base64,{base64_image}`。

* **素材 ID**：用于视频生成的预置素材及虚拟人像的 ID，遵循格式 `asset://<ASSET_ID>`。可从 [素材 & 虚拟人像库](https://ark.volcengine.com/region:cn-beijing/experience/gen_video?model=doubao-seedance) 获取。

> **传入单张图片要求**

* > **格式**：`jpeg`、`png`、`webp`、`bmp`、`tiff`、`gif`；Seedance\-2.0 系列及以上模型版本额外支持 `heic`、`heif`。

* > **宽高比（宽/高）**：`[0.4, 2.5]`

* > **宽高长度（px）**：`[300, 6000]`

* > **大小**：单张图片小于 30 MB。请求体大小不超过 64 MB。大文件请勿使用 Base64 编码。

* > **数量上限**：

   * > **图生视频\-首帧**：1 张

   * > **图生视频\-首尾帧**：2 张

   * > **全模态参考生视频**：

      * > **Seedance\-2.5**：30 张

      * > **Seedance\-2.5\-flash**：10 张

      * > **Seedance\-2.0 系列**：9 张

**role** `string`  |  角色/用途

`content.role`

图片的位置或用途。

图生视频\-首帧

**字段 ** **`role`** ** 取值**：需要传入 1 个 `image_url` 对象，`role` 为 `first_frame` 或不填。

图生视频\-首尾帧

**字段 ** **`role`** ** 取值**：需要传入 2 个 `image_url` 对象，且 `role` 必填。

* 首帧图片对应的 `role` 为 `first_frame`

* 尾帧图片对应的 `role` 为 `last_frame`

> **说明**

> 传入的首尾帧图片可相同。首尾帧图片的宽高比不一致时，以首帧图片为主，尾帧图片会自动裁剪适配。

图生视频\-参考图

**字段 ** **`role`** ** 取值**：必填，每张参考图对应的 `role` 均为 `reference_image`。

> **说明**

* > **图生视频\-首帧**、**图生视频\-首尾帧**、**全模态参考生视频**（包括参考图、视频、音频）为 3 种互斥场景，**不可混用**。

* > **全模态参考生视频**可通过提示词指定参考图片作为首帧 / 尾帧，间接实现「首尾帧 + 全模态参考」效果。若需严格保障首尾帧和指定图片一致，**优先使用图生视频\-首尾帧**（配置 `role` 为 `first_frame` / `last_frame`）。

视频信息 `object`

输入给模型的视频信息。

方舟平台信任 Seedance\-2.5 系列、Seedance\-2.0 系列模型生成的含人脸视频，您可使用**本账号下近 30 天内**由上述模型生成的含人脸原始视频，作为输入素材进行二次创作。

详情参见 [教程](https://ark.volcengine.com/region:cn-beijing/docs/seedance-portrait-asset-guide#trust-model-output)。

**type** `string` `必选`  |  内容类型

`content.type`

输入内容的类型，此处固定为 `video_url`。

**video_url** `object` `必选`  |  视频对象

`content.video_url`

输入给模型的视频对象。

**url** `string` `必选`  |  视频来源

`content.video_url.url`

视频 URL、素材 ID。

* **视频 URL**：填入视频的公网 URL。

* **素材 ID**：用于视频生成的预置素材及虚拟人像视频的 ID，遵循格式 `asset://<ASSET_ID>`。可从 [素材 & 虚拟人像库](https://ark.volcengine.com/region:cn-beijing/experience/gen_video?model=doubao-seedance) 获取。

> **传入单个视频要求**

* > **视频格式**：`mp4`、`mov`；支持的视频编码格式见下表。

* > **分辨率**：480p、720p、1080p、4K

* > **时长**：

   * > **Seedance\-2.5 系列**：

      * > 单段视频时长 `[2, 30]` s，所有视频总时长不超过 30 s。

      * > 在 [**视频编辑任务**](https://ark.volcengine.com/region:cn-beijing/docs/seedance-2-5#2.5_task_type_intro) 中，被模型判定为待编辑的视频时长必须为 `[4, 30]` s。

   * > **Seedance\-2.0 系列**：单个视频时长 `[2, 15]` s，所有视频总时长不超过 15 s。

* > **尺寸**：

   * > **宽高比（宽/高）**：`[0.4, 2.5]`

   * > **宽高长度（px）**：`[300, 6000]`

   * > **总像素数**：

      * > **Seedance\-2.5 系列**：`[614 × 664 = 407696, 4096 × 2160 = 8847360]`

      * > **Seedance\-2.0 系列**：`[614 × 664 = 407696, 3326 × 2494 = 8295044]`

* > **数量上限**：

   * > **Seedance\-2.5**：10 个

   * > **Seedance\-2.5\-flash**：5 个

   * > **Seedance\-2.0 系列**：3 个

* > **大小**：单个视频不超过 200 MB。

* > **帧率（FPS）**：`[24, 60]`

> **支持的视频编码格式**

> |容器格式 |常用文件扩展名 |MIME |支持编码 |
> |---|---|---|---|
> |MP4 |.mp4 |video/mp4 |视频：H.264/AVC、H.265/HEVC；音频：AAC、MP3 |
> |QuickTime |.mov |video/quicktime |视频：H.264/AVC、H.265/HEVC；音频：AAC、MP3、PCM |

**role** `string` `必选`  |  角色/用途

`content.role`

视频的位置或用途，此处固定为 `reference_video`。

音频信息 `object`

用作参考音频。

**模型支持**：

* **Seedance\-2.5 系列**：可仅传入音频，无需搭配图片 / 视频；也可配合图片 / 视频一起传入

* **Seedance\-2.0 系列**：不可单独输入音频，应至少包含 1 个参考视频或图片。

**type** `string` `必选`  |  内容类型

`content.type`

输入内容的类型，此处固定为 `audio_url`。

**audio_url** `object` `必选`  |  音频对象

`content.audio_url`

输入给模型的音频对象。

**url** `string` `必选`  |  音频来源

`content.audio_url.url`

音频 URL、音频 Base64 编码、素材 ID。

* **音频 URL**：填入音频的公网 URL。

* **Base64 编码**：将本地文件转换为 Base64 编码字符串后提交给大模型，遵循格式 `data:audio/<音频格式>;base64,<Base64 编码>`，注意 `<音频格式>` 需小写，如 `data:audio/wav;base64,{base64_audio}`。

* **素材 ID**：用于视频生成的虚拟人的音频素材 ID，遵循格式 `asset://<ASSET_ID>`。可从 [素材 & 虚拟人像库](https://ark.volcengine.com/region:cn-beijing/experience/gen_video?model=doubao-seedance) 获取。

> **传入单段音频要求**

* > **格式**：`wav`、`mp3`

* > **时长**：

   * > **Seedance\-2.5 系列**：单段音频时长 `[2, 30]` s，所有音频总时长不超过 30 s。

   * > **Seedance\-2.0 系列**：单段音频时长 `[2, 15]` s，所有音频总时长不超过 15 s。

* > **数量上限**：

   * > **Seedance\-2.5**：10 段

   * > **Seedance\-2.5\-flash**：5 段

   * > **Seedance\-2.0 系列**：3 段

* > **大小**：单段音频不超过 15 MB，请求体大小不超过 64 MB。大文件请勿使用 Base64 编码。

**role** `string` `必选`  |  角色/用途

`content.role`

音频的位置或用途，此处固定为 `reference_audio`。

样片信息 `object`

样片信息。基于样片任务 ID，生成正式视频。[阅读文档](https://ark.volcengine.com/region:cn-beijing/docs/video-generation-tutorial#5acd28c8) 获取 draft 功能的使用教程和注意事项。

**模型支持**：

* `Seedance-2.5`

**type** `string` `必选`  |  内容类型

`content.type`

输入内容的类型，此处固定为 `draft_task`。

**draft_task** `object` `必选`  |  样片任务对象

`content.draft_task`

输入给模型的样片任务对象。

**id** `string` `必选`  |  样片任务 ID

`content.draft_task.id`

样片任务 ID。

基于 Draft 视频生成正式视频时，部分参数由模型自动复用，部分参数禁止重复传入，部分参数可重新指定。详细规则参见 [Seedance-2.5 样片模式](https://ark.volcengine.com/region:cn-beijing/docs/seedance-2-5#2.5_draft_mode)。

使用分为两步：

* **Step 1**：调用本接口生成 Draft 视频。

* **Step 2**：如果确认 Draft 视频符合预期，可基于 Step 1 返回的 Draft 视频任务 ID 调用本接口生成最终视频。

> **说明**

* > Draft 视频任务 ID 存在有效期（从 `created_at` 时间戳开始计算），超时后将自动失效。

* > 2026 年 10 月 28 日 10:00（UTC+8）及之后创建的 Draft 视频任务 ID 有效期为 14 天，此前创建的 Draft 视频任务 ID 有效期仍为 7 天。超出有效期后，无法使用该 Draft 视频生成正式视频。

**omni_reference_task_typenew** `string` `默认值 auto`  |  任务类型引导

Seedance\-2.5 系列的**全模态参考生视频任务**包括参考生视频、视频编辑和视频延长 3 类子任务。不同任务类型对参数有特殊限制，为减少任务创建后异步报错的情况，可通过本参数指定子任务类型，以提前校验对应限制。

* 默认情况下，即 `omni_reference_task_type=auto`：模型根据输入素材和提示词自动判定任务类型，再校验参数取值。如果参数与实际任务类型不兼容，任务将触发 [异步报错](https://ark.volcengine.com/region:cn-beijing/docs/seedance-2-5#2.5_async_error)（错误码：[InvalidParameter.TaskTypeConstraint](https://ark.volcengine.com/region:cn-beijing/docs/error-codes)）。

* 显式指定任务类型，即 `omni_reference_task_type` 为 `reference`、`edit` 或 `extend`：接口在提交任务时提前校验对应任务的特殊参数限制。不符合要求时，接口立即报错，任务不会创建。

> **说明**

> 实际处理任务时，模型仍会进一步结合提示词判断任务类型。若实际判定的任务类型和指定的不一致，仍会触发 [异步报错](https://ark.volcengine.com/region:cn-beijing/docs/seedance-2-5#2.5_async_error)（错误码：[`InvalidParameter.TaskTypeMismatch`](https://ark.volcengine.com/region:cn-beijing/docs/error-codes)）。建议遵循各任务类型的 [提示词写法](https://ark.volcengine.com/region:cn-beijing/docs/seedance-2-5#2.5_param_constraints)，降低报错概率。

**可选值：**

* `auto`：由模型根据输入素材和提示词自动判定任务类型。

* `reference`：参考生视频任务，即基于参考图片、参考视频或参考音频生成新视频。设置 `reference` 时，`ratio` 或 `duration` 无特殊限制。

* `edit`：视频编辑任务，即对原视频的画面或音频进行编辑操作。设置 `edit` 时，`content` 中必须至少包含一个 `reference_video`，且被模型判定为待编辑的视频时长必须为 4–30 秒；`ratio` 必须为 `adaptive`；`duration` 必须为 `-1`。

* `extend`：视频延长任务，即对原视频向前或向后延长。设置 `extend` 时，`content` 中必须至少包含一个 `reference_video`；`ratio` 必须为 `adaptive`。

**模型支持**：

* `Seedance-2.5 系列`

**resolution** `string`  |  视频分辨率

视频分辨率。可选值：`480p`、`720p`、`1080p`、`4k`。

> **说明**

* > `Seedance-2.5` 输出的 1080p、4K 视频和 `Seedance-2.0` 输出的 4K 视频均采用 10bit 位深与 H.265/HEVC 编码。

   * > 相较于一般的 8bit 位深，10bit 位深能够保留更丰富的色彩层次与更平滑的渐变过渡，满足专业影视制作与 HDR 视频内容的要求。

   * > H.265/HEVC 编码在少数播放环境中可能不兼容。如遇问题，建议升级系统、更换设备，或使用 VLC、MPV、QuickTime Player 等播放器查看。播放兼容性说明详见 [10bit 位深与 H.265/HEVC 编码视频播放兼容性说明](https://ark.volcengine.com/region:cn-beijing/docs/seedance-2-0#4k_player)。

**模型支持**：

* **Seedance\-2.5**：默认值 `720p`；可选值 `480p`、`720p`、`1080p`、`4k`

* **Seedance\-2.5\-flash**：默认值 `720p`；可选值 `480p`、`720p`

* **Seedance\-2.0**：默认值 `720p`；可选值 `480p`、`720p`、`1080p`、`4k`

* **Seedance\-2.0\-fast**：默认值 `720p`；可选值 `480p`、`720p`

* **Seedance\-2.0\-mini**：默认值 `720p`；可选值 `480p`、`720p`

**ratio** `string` `默认值 adaptive`  |  视频宽高比

生成视频的宽高比例。

* 可选值：`16:9`、`4:3`、`1:1`、`3:4`、`9:16`、`21:9`、`adaptive`（根据任务类型和输入内容自动适配宽高比）。

不同模型的取值限制和 `adaptive` 适配规则

|任务类型 | |Seedance\-2.5 系列 |Seedance\-2.0 系列 |
|---|---|---|---|
|文生视频 | |支持在可选宽高比中自行设置，或由模型根据提示词在可选宽高比中自动选择<br><br>> 支持 `adaptive` 或指定宽高比 |支持在可选宽高比中自行设置，或由模型根据提示词在可选宽高比中自动选择<br><br>> 支持 `adaptive` 或指定宽高比 |
|首帧或首尾帧生视频 | |**自动保持输出视频宽高比和 ** **`first_frame`** ** 指定的首帧图片一致**<br><br>> 默认且仅支持 `adaptive` |支持在可选宽高比中自行设置，或由模型根据首帧图在可选宽高比中自动选择<br><br>> 支持 `adaptive` 或指定宽高比 |
|全模态参考生视频 |视频编辑 / 视频延长 |**模型根据提示词意图选定待编辑视频或待延长视频，并自动保持输出视频宽高比和待编辑视频或待延长视频一致，不支持另行设置**<br><br>> 默认且仅支持 `adaptive` |支持在可选宽高比中自行设置，或由模型根据待编辑视频或待延长视频在可选宽高比中自动选择<br><br>> 支持 `adaptive` 或指定宽高比 |
||参考生视频 |支持在可选宽高比中自行设置，或由模型根据提示词在可选宽高比中自动选择<br><br>> 支持 `adaptive` 或指定宽高比 |支持在可选宽高比中自行设置，或由模型根据提示词在可选宽高比中自动选择<br><br>> 支持 `adaptive` 或指定宽高比 |

不同宽高比对应的宽高像素值

图生视频，选择的宽高比与您上传的图片宽高比不一致时，方舟会对您的图片进行裁剪，裁剪时会居中裁剪，详细规则见 [图片裁剪规则](https://ark.volcengine.com/region:cn-beijing/docs/video-generation-tutorial#f76aafc8)。

|分辨率 |宽高比 |宽高像素值 Seedance\-2.5 系列 |宽高像素值 Seedance\-2.0 系列 |
|---|---|---|---|
|480p |`16:9` |854×480 |864×496 |
||`4:3` |752×560 |752×560 |
||`1:1` |640×640 |640×640 |
||`3:4` |560×752 |560×752 |
||`9:16` |480×854 |496×864 |
||`21:9` |992×432 |992×432 |
|720p |`16:9` |1280×720 |1280×720 |
||`4:3` |1112×834 |1112×834 |
||`1:1` |960×960 |960×960 |
||`3:4` |834×1112 |834×1112 |
||`9:16` |720×1280 |720×1280 |
||`21:9` |1470×630 |1470×630 |
|1080p<br><br>（Seedance\-2.5\-flash、Seedance\-2.0\-fast/mini 暂不支持） |`16:9` |1920×1080 |1920×1080 |
||`4:3` |1664×1248 |1664×1248 |
||`1:1` |1440×1440 |1440×1440 |
||`3:4` |1248×1664 |1248×1664 |
||`9:16` |1080×1920 |1080×1920 |
||`21:9` |2206×946 |2206×946 |
|4K<br><br>（Seedance\-2.5\-flash、Seedance\-2.0\-fast/mini 暂不支持） |`16:9` |3840×2160 |3840×2160 |
||`4:3` |3326×2494 |3326×2494 |
||`1:1` |2880×2880 |2880×2880 |
||`3:4` |2494×3326 |2494×3326 |
||`9:16` |2160×3840 |2160×3840 |
||`21:9` |4398×1886 |4398×1886 |

> **说明**

> Seedance\-2.5 系列模型在**视频编辑、视频延长、首帧 / 首尾帧生视频任务**（详见 [任务类型与判定条件](https://ark.volcengine.com/region:cn-beijing/docs/seedance-2-5#2.5_task_type_intro)）存在特殊限制： \* 仅支持配置`ratio`为 `adaptive`，不支持指定具体宽高比。 \* 视频编辑 / 视频延长任务中，模型根据提示词意图选定待编辑视频或待延长视频，并自动保持输出视频宽高比和待编辑视频或待延长视频一致。 \* 首帧 / 首尾帧生视频任务中，模型自动保持输出视频宽高比和 `first_frame` 指定的首帧图片一致。

**duration** `integer`  |  视频时长

生成视频时长（单位：秒）。

不同模型的 `duration = -1` 适配规则

当 `duration` 设置为 `-1` 时，实际生成视频的时长可通过 [查询视频生成任务 API](https://ark.volcengine.com/region:cn-beijing/docs/get-video-generation-task-api) 返回的 `duration` 字段获取。视频时长与计费相关，请谨慎设置。

|模型 |`duration = -1`取值规则 |
|---|---|
|Seedance\-2.0 系列 |模型在 `duration` 的有效取值范围内，自主选择合适的视频长度（整数秒）。 |
|Seedance\-2.5 系列（视频编辑任务） |模型根据提示词意图选定待编辑视频，并自动保持输出视频时长和待编辑视频基本一致，不支持另行设置。<br><br>> 输出时长可能为非整数秒<br><br>> 输出时长可能略短于待编辑视频，误差约 0.4 秒 |
|Seedance\-2.5 系列（其他任务类型） |模型在 `duration` 的有效取值范围内，自主选择合适的视频长度（整数秒）。 |

> **duration 返回值说明**

> 通过 [查询视频生成任务 API](https://ark.volcengine.com/region:cn-beijing/docs/get-video-generation-task-api) 接口返回的 `duration` 值为视频的时长约数（整数秒），与实际的视频时长可能不同。具体返回规则如下：

* > 计算公式：接口返回的 `duration` = 实际总帧数 / 24（向下取整）

* > 举例：若最终生成视频为 133 帧，视频实际时长为 133 / 24 = 5.54 秒；向下取整后，`duration` 最终返回值为 5

> **说明**

> Seedance\-2.5 系列模型在**视频编辑任务**（详见 [任务类型与判定条件](https://ark.volcengine.com/region:cn-beijing/docs/seedance-2-5#2.5_task_type_intro)）存在特殊限制：

* > 仅支持配置`duration`为 `-1`，不支持指定具体输出时长。

* > 传入的待编辑视频时长需在 `[4, 30]s` 内，否则将触发报错。

**模型支持**：

* **Seedance\-2.5 系列**：默认值 `-1`；取值范围 `[4, 30]`；或设置为 `-1`（智能选择）

* **Seedance\-2.0 系列**：取值范围 `[4, 15]`；或设置为 `-1`（智能选择）

**generate_audio** `boolean` `默认值 true`  |  生成有声视频

控制生成的视频是否包含与画面同步的声音。

* `true`：模型输出的视频包含同步音频，模型会基于文本提示词与视觉内容自动生成匹配的人声、音效及背景音乐。建议将对话部分置于双引号内以优化音频生成效果，例如：男人叫住女人说："你记住，以后不可以用手指指月亮。"

* `false`：模型输出的视频为无声视频。

> **说明**

> Seedance\-2.0 及之后版本生成的有声视频均为双声道，与传入的音频声道数无关。

**watermark** `boolean` `默认值 false`  |  视频水印

生成视频是否包含水印。

* `true`：生成视频右下角会展示 `AI 生成` 水印。

* `false`：生成视频不含水印。

**output_formatnew** `string` `默认值 mp4`  |  输出格式

输出视频的格式。

* `mp4`：通用格式，兼容性最好，采用标准色彩精度，可在网页、移动端、各类播放器及分发平台直接播放。

* `mov`：面向专业场景的高色彩精度格式，更好地保持画面色彩与亮度一致性、适用于调色、抠像、合成等对色彩还原要求高的专业后期加工。推荐在视频编辑、视频延长场景使用 mov 格式作为输入和输出。

> **mov 格式播放兼容性**

> mov 格式采用专业编码（H.264 视频编码+yuv444p 色度采样+PCM 音频编码），部分播放器可能不兼容。以下为常见的支持播放 mov 格式的播放器：

> |播放器 |macOS |Windows |
> |---|---|---|
> |IINA |● |— |
> |VLC |● |● |
> |MPV |● |● |
> |ffplay |● |● |

**模型支持**：

* `Seedance-2.5 系列`

**return_last_frame** `boolean` `默认值 false`  |  返回尾帧

是否返回生成视频的尾帧图像。

* `true`：返回生成视频的尾帧图像，可通过 [查询视频生成任务接口](https://ark.volcengine.com/region:cn-beijing/docs/get-video-generation-task-api) 获取。

* `false`：不返回生成视频的尾帧图像。

> **说明**

* > 尾帧图像的格式为 `jpeg`，宽高像素值与生成的视频保持一致。

* > 尾帧图像是否包含水印由 `watermark` 参数的取值决定：`true` 时包含水印，`false` 时不包含水印。

* > 使用该参数可实现生成多个连续视频：以上一个生成视频的尾帧作为下一个视频任务的首帧，快速生成多个连续视频，调用示例详见 [教程](https://ark.volcengine.com/region:cn-beijing/docs/video-generation-tutorial#141cf7fa)。

**draft** `boolean` `默认值 false`  |  样片模式

控制是否开启样片模式。[阅读文档](https://ark.volcengine.com/region:cn-beijing/docs/video-generation-tutorial#5acd28c8) 获取使用教程和注意事项。

* `true`：开启样片模式，生成一段预览视频，用于确认场景结构、镜头调度、主体动作与 Prompt 意图是否符合预期。

* `false`：关闭样片模式，正常生成一段视频。

> **说明**

* > 开启样片模式后，仅支持生成 480p 分辨率的 Draft 视频（使用其他分辨率会报错）。

* > Draft 视频任务 ID 存在有效期（从 `created_at` 时间戳开始计算），超时后将自动失效。2026 年 10 月 28 日 10:00（UTC+8）及之后创建的 Draft 视频任务 ID 有效期为 14 天，此前创建的 Draft 视频任务 ID 有效期仍为 7 天。超出有效期后，无法使用该 Draft 视频生成正式视频。

* > 参数限制和计费方式详见 [Seedance\-2.5 样片模式](https://ark.volcengine.com/region:cn-beijing/docs/seedance-2-5#2.5_draft_mode)。

**模型支持**：

* `Seedance-2.5`

**callback_url** `string`  |  回调地址

填写本次生成任务结果的回调通知地址。当视频生成任务有状态变化时，方舟将向此地址推送 POST 请求，请求内容结构与 [查询任务 API](https://ark.volcengine.com/region:cn-beijing/docs/get-video-generation-task-api) 的返回体一致。

> **说明**

> 回调返回的 `status` 包括以下状态：

* > `queued`：排队中

* > `running`：任务运行中

* > `succeeded`：任务成功（如发送失败，即 5 秒内未接收到成功发送的信息，会回调三次）

* > `failed`：任务失败（如发送失败，即 5 秒内未接收到成功发送的信息，会回调三次）

* > `expired`：任务超时，即任务处于「运行中或排队中」状态超过过期时间，可通过 `execution_expires_after` 字段设置过期时间

**execution_expires_after** `integer` `默认值 172800`  |  任务超时阈值

任务超时阈值。指定任务提交后的过期时间（单位：秒），从 `created_at` 时间戳开始计算，默认 48 小时。

超过该时间后任务会被自动终止，并标记为 `expired` 状态。

建议根据业务场景设置合适的超时时间。

**取值范围**：`[3600, 259200]`

**priority** `integer` `默认值 0`  |  执行优先级

设置当前请求的执行优先级，决定其在队列中的排序位置。数值越大，优先级越高。

默认情况下，请求按 FIFO（First In, First Out，先进先出）顺序执行；设置较高优先级后，该请求将插队到同 Endpoint（推理接入点）下所有低优先级请求之前。

**示例**：某 Endpoint 当前队列中有 3 个排队中（`status=queued`）任务，优先级均为 0（默认）：

```Plain Text
队列：[任务 A: priority=0] → [任务 B: priority=0] → [任务 C: priority=0]
```

此时提交一个 `priority=5` 的新请求，该请求将直接排到队首：

```Plain Text
队列：[新请求: priority=5] → [任务 A: priority=0] → [任务 B: priority=0] → [任务 C: priority=0]
```

> **说明**

* > 相同优先级的请求之间仍按 FIFO 排序。

* > 优先级仅影响排队顺序，不会中断正在执行中（`status=running`）的任务。

* > 优先级仅在同一 Endpoint 内生效，不影响其他 Endpoint。

**取值范围**：`[0, 9]`

**safety_identifier** `string`  |  用户标识

终端用户的唯一标识符，用于协助平台检测您的应用中可能违反火山方舟使用政策的用户。该标识符为英文字符串，需保证对单个用户固定且唯一，长度不超过 64 个字符。

推荐传入对用户名、用户 ID 或邮箱进行哈希处理后生成的字符串，避免泄露用户隐私信息。

**tools** `object[]`  |  工具配置

配置模型要调用的工具。

**type** `string` `必选`  |  工具类型

`tools.type`

指定使用的工具类型。

* `web_search`：联网搜索工具。开启联网搜索后，模型会根据用户的提示词自主判断是否搜索互联网内容（如商品、天气等）。可提升生成视频的时效性，但也会增加一定的时延。[阅读教程](https://ark.volcengine.com/region:cn-beijing/docs/seedance-2-0#c40ed3ef) 获取详细代码示例。

> **说明**

> 实际搜索次数可通过 [查询视频生成任务 API](https://ark.volcengine.com/region:cn-beijing/docs/get-video-generation-task-api) 返回的 `usage.tool_usage.web_search` 字段获取，如果为 0 表示未搜索。

## 响应参数

**id** `string`  |  任务 ID

视频生成任务 ID 存在有效期（从 `created_at` 时间戳开始计算），超时后将自动失效。

* **Draft 视频任务 ID**：2026 年 10 月 28 日 10:00（UTC+8）及之后创建的 Draft 视频任务 ID 有效期为 14 天，此前创建的 Draft 视频任务 ID 有效期仍为 7 天。超出有效期后，无法使用该 Draft 视频生成正式视频。

* **其他视频任务 ID**：有效期均为 7 天。

创建视频生成任务为**异步接口**，获取 ID 后需要通过 [查询视频生成任务 API](https://ark.volcengine.com/region:cn-beijing/docs/get-video-generation-task-api) 来查询任务状态。任务成功后会输出生成视频的 `video_url`。
