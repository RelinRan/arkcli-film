# C01 林云舟 · 三视图板

> 模板说明：复制为 `reference/<类别>/<ID>[-视图].md`，与图片同基名（本文件对应 `reference/characters/C01.png`）；替换全部方括号占位内容，并删除本行。变体图在基名后加后缀，如 `C01-表情.md` ↔ `C01-表情.png`。

- 资产来源：`assets/character.md` / [C01]；服装：`assets/props.md` / [P010]
- 用途：[Seedance reference_image（角色外观基准）]
- 布局：[16:9 角色三视图板：正面 | 侧面 | 背面，三栏等高、脚踩同一水平线]，分辨率 [1.5K]，水印关闭
- 视觉基准：[项目 AGENTS.md 中已确认的画风说明，原样取用]

## 提示词

[SEEDREAM]提示词：[完整 Seedream 提示词正文：主体身份和固定面貌、当前服装、姿态、景别视角、构图、光线、背景及保持不变的特征；多视图的排版与间隔要求]

## 请求 JSON

```json
{
  "model": "[当期可调用的 Seedream 模型 ID 或接入点 ID]",
  "prompt": "[与上方提示词正文逐字一致，不带字段前缀]",
  "size": "1.5K",
  "output_format": "png",
  "watermark": false
}
```

## 验收

- 状态：[待生成 / 待返修 / 已验收]
- 结论：[对照 assets 条目与 media-review.md 的图片验收项]

## Ark 生成记录

尚无生成记录。
