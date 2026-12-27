# TTS 评测集构建 Skill

`tts-dataset-builder` 将业务需求转为经过校验的 TTS 文本评测集，交付覆盖计划、评测样本、可编辑审核页、Excel/CSV 及平台导入材料。

## 本地复现

Python 3.10+，从仓库根目录运行。质检、重复检查和单元测试仅使用标准库，无需模型账号。

```sh
python -B -m unittest discover -s tts-dataset-builder/tests
python tts-dataset-builder/scripts/dataset_contract.py check examples/home-60/dataset-frozen.json
```

## 建立新题集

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
| 自动回归 | 原有 11 项与新增 10 项分区检查测试通过 |

验证以文本题集及兼容性为范围。接入实际线上平台、模型合成及评分以各批次具体运行记录为准。

```text
python -B -m unittest discover -s tts-dataset-builder/tests -v
```

具体规则和工具命令见 [SKILL.md](tts-dataset-builder/SKILL.md)。


## 评测前检查训练集与测试集重叠

同一句话可以换音色做配对实验。若把这些记录随机拆到不同集合，就可能高估对新文本的泛化能力。工具先调用既有数据契约，只有冻结后的清单才进入跨集比对。

```sh
python tts-dataset-builder/scripts/audit_splits.py train=train.json dev=dev.json test=test.json
```

以“8:00”和“八点整”为例。若前一条的实际合成输入是“八点整”，即使两条原文和 ID 不同，仍会报告命中。程序把原文、可用的标准读法、实际合成文本放进同一个索引。只做 Unicode NFC 和空白折叠，保留小数点、正负号、大小写与标点。审计不会推断数字读法，也不判断同义改写、相似模板、参考音频或说话人是否泄漏。

**复现一次有意重叠的对照**。把同一份公开示例分别指定为开发集和测试集。

```sh
python tts-dataset-builder/scripts/audit_splits.py dev=examples/home-60/dataset-frozen.json test=examples/home-60/dataset-frozen.json
```

预期退出码 1，双方各有 60 条受影响的记录。共享文本键数与受影响记录数分开统计，一条记录的多个字段可以同时匹配。原有哈希校验覆盖原文和实际合成输入。standardized 模式另要求标准读法与合成输入逐字一致，raw 模式要求原文与实际输入一致。未声明策略的历史清单仍需人工确认读法。报告列出分区、样本 ID、字段和摘要，正文不写入报告。短文本摘要仍有被猜出的风险，含业务数据的报告只在获授权的环境内保存。

| 退出码 | 含义 | 处理 |
|---|---|---|
| 0 | 未发现精确交叉重复 | 另查语义、模板及音频来源 |
| 1 | 有共享文本键 | 按原始文本组重新划分，复核各场景配额。刻意复用的回归样本单列 |
| 2 | 清单不合法、哈希不符、仍在草稿或参数非法 | 修正输入，以相同命令重跑 |
