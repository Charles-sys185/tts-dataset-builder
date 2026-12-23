# TTS 评测集构建 Skill

`tts-dataset-builder` 将业务需求转为经过校验的 TTS 文本评测集，交付覆盖计划、评测样本、可编辑审核页、Excel/CSV 及平台导入材料。

## 快速使用

1. 克隆或下载本仓库，将完整的 [`tts-dataset-builder`](tts-dataset-builder/) 目录复制到 Codex 的 Skill 目录。需要 Python 3.10 或更高版本，基础校验和导出使用标准库。Excel 导出可选安装 `openpyxl`。
2. 在新会话中调用 `$tts-dataset-builder`，说明评测用途、文本数量、目标场景及指定考点。难度、语种、长度等配额可按任务填写。
3. 确认覆盖计划后，生成文本、核对标准读法、运行质检并打开检测页。可编辑、重新确认、下载修订稿；重新检核通过后导出。

示例输入：

```text
$tts-dataset-builder 生成 60 条家庭机器人普通话 TTS 评测文本，六类场景各十条。
覆盖日常闲聊、情绪陪伴、学习问答、故事播报、日程提醒和指令互动。
按考点安排低中高难度，采用标准读法展开后的实际合成输入，交付检测页、Excel、平台导入 CSV 和质检报告。
```

## 流程

```mermaid
flowchart LR
  A[需求与覆盖计划] --> B[按组合生成文本]
  B --> C[内容审核与程序质检]
  C -->|修订| B
  C -->|通过| D[冻结与导出]
```

从已有数据开始时，可以直接使用检查、编辑或导出环节。原文、标准读法和实际合成输入在题集中分别记录。语音合成及主客观评价属于下游环节。

## 60 条示例

六个家庭业务场景各 10 条，低、中、高难度分别为 18、30、12 条，均为本轮原创演示文本。样本经过 AI 二次内容审查和自动质检。

![建集工作台预览](docs/workbench-preview.png)

- [审核工作簿](examples/home-60/样本清单.xlsx) · [平台导入 CSV](examples/home-60/dataset.csv)
- [冻结题集](examples/home-60/dataset-frozen.json) · [质检报告](examples/home-60/check-report.json)
- 下载仓库后打开 `examples/home-60/dataset.inspector.html`，可体验筛选、查看、编辑、审核及下载。

## 验证范围

| 验收环节 | 结果 |
|---|---|
| 60 条新题集 | 18 个组合配额全部满足，自动检查零阻断、零待复核风险 |
| 独立前向试用 | 12 条新样本，三种错配/重复/缺少指定词负例均拦截 |
| 数据导出 | 60 条 Excel、实际平台历史前端解析器与后端文本确认函数隔离验证一致 |
| 工作台 | 桌面与手机端离线浏览器验证通过，支持筛选、编辑、确认、下载 |
| 自动回归 | 11 项全部通过 |

验证以文本题集及兼容性为范围。接入实际线上平台、模型合成及评分以各批次具体运行记录为准。

```text
python -B -m unittest discover -s tts-dataset-builder/tests -v
```

具体规则和工具命令见 [SKILL.md](tts-dataset-builder/SKILL.md)。
