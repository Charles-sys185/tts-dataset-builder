---
name: tts-dataset-builder
description: 根据业务场景、语种、难度和专项考点生成、审查、补齐并导出 TTS 文本评测集，适用于从一句建集需求开始或审修已有样本表，交付可编辑检测页、覆盖报告和平台文本导入材料。
---

# TTS 评测集构建

从用户当前拥有的需求或样本开始，交付经过校验的文本题集。本阶段的模型负责写题与语义审查，标准库脚本负责覆盖、身份、读法与导出。后续语音合成和评测可从交付数据独立开始。

## 工作步骤

1. 按 [设计方法](references/design.md) 解析评测目的、总条数、场景、难度、语种及指定考点。用户已给定的配额优先，否则提出合理分配并说明假设。填写 `assets/requirements-example.json` 的结构，用 `plan` 展开真实的场景×难度等组合和稳定编号。若已有数据集，先核对原范围并使用对应覆盖计划。
2. 阅读生成的 `draft-template.json`，按每条槽位写出自然的、独立完整的实际台词；用一句话描述评分重点。根据 [读法与审题](references/design.md) 确认标准读法、实际输入、来源和长度。需要保留原始待测数字或符号时使用 `raw` 配置。有特意共用文本的跨模型实验，生成一次题集供各模型复用。不要把音频条数或主观评价结果填成独立文本数。
3. 用与初次写题不同的一遍审查逐条核对难度、场景、考点、标准读法和语义重复。只有实际审过的样本填写 `review_status=pass`、审查来源；复杂或不确定读法留待确认，不能为了导出强行通过。运行 `inspect` 查看硬性问题、覆盖缺口和近似重复候选。只修问题编号，重新核验；原稿、修订稿和生成要求留在项目目录。
4. 在无需联网的检测页检查覆盖、筛选、编辑及下载修订草稿。未校验的浏览器编辑必须重新执行 `inspect` 或 `check`。对于真实问题仅接受有依据的修正；相近文本若确有不同专项考点，可在 `risk_acknowledgements` 中说明具体原因。
5. 检核通过后执行 `finalize`，交付同一版本的冻结 JSON、可编辑 Excel 或 CSV、覆盖及质检报告、预载检测页。标准化输入模式符合当前具身平台文本导入契约时同时给 `dataset.csv`；原文直入和标准读法不同时仍可交付题库，待接收方确认双字段口径后再生成平台导入包。仅导出本地文件，提交飞书或其他平台遵循用户授权。

## 命令

工作目录应为本次独立项目，路径换成真实文件。Python 3.10+，基本功能仅使用标准库；可选 `--xlsx` 需要 openpyxl。

```text
python scripts/builder.py plan REQUIREMENTS.json --out PLAN_DIR
python scripts/builder.py check DATASET.json --plan PLAN_DIR/plan.json
python scripts/builder.py inspect DATASET.json --plan PLAN_DIR/plan.json --out REVIEW_DIR
python scripts/builder.py finalize DATASET.json --plan PLAN_DIR/plan.json --out FINAL_DIR --xlsx
```

详细字段见 [数据契约](references/schema.md)。`inspect` 会保留检查报告和预载当前数据的 HTML，即使存在错误。`check` 退出 0 表示满足冻结条件；2 表示需要修订或审核。`finalize` 拒绝覆盖已有目录和未通过的题集。交付时说明最终文本条数、覆盖缺口、审核方式，以及是否已验证真实平台导入。
