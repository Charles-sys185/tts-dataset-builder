# 输入、计划与交付契约

`requirements.json` 见 `assets/requirements-example.json`。`groups` 每组包含 `scene,difficulty,language,count,focus`，可选 `length`（短/中/长/不限）、`required_terms`（每条原文必含词），分组计数合计应等于 `total`。同一场景内可设置不同考点。`source_policy` 为 `new_only` 或 `reuse_or_new`，`input_policy` 为 `standardized` 或 `raw`。语种枚举 Chinese（普通话）、English、Auto（混合/待运行协议决定）；难度低、中、高。`length_limits` 可选 `short_max`,`medium_max`（默认 15/45 文本单位），长度约束由分组指定。

`plan` 导出 `plan.json` 和 `draft-template.json`，按输入分组生成唯一 ID、槽位和配额。保留原计划，不能根据已写样本反推修改要求。变更需求时另建计划。草稿的 `build_plan_sha256` 绑定计划文件的规范化 JSON 哈希，整体和分组配额均核验。

| 样本字段 | 说明 |
|---|---|
| `id`, `text_id` | 稳定唯一文本编号。草稿改写同一槽位时仍保留 ID，跨模型同文统一复用题集。 |
| `original_text` | 原始文本，保留数字、标点、公式等原貌。 |
| `standard_reading` | 审定的完整标准读法。 |
| `spoken_text` | 实际送入 TTS 的完整文本，按任务 input_policy 核对。 |
| `scene`, `difficulty`, `language` | 继承覆盖计划槽位。 |
| `focus` | 一句具体、可观察的评分重点。 |
| `source_type`, `provenance` | 原创/历史复用/公开来源及实际出处，原创说明生成方式，复用记录原编号或可追溯位置。 |
| `reading_approved`, `reading_rules_version` | 布尔值审批及真实规则版本，不确定时 false。 |
| `review_status`, `reviewer`, `review_note` | pending/pass/revise，审核者类型或真实来源及修改/风险依据。AI 自审或另一轮审查需如实标记。 |

`risk_acknowledgements` 可选，对检查报告中的 risk ID 写明认可理由，例如 `{"near:TTS-001:TTS-002":"两组相似词有意测不同变调，已核对两句真实用途"}`。编辑影响的风险认可随样本修订重新审核。

`finalize` 输出 `dataset-frozen.json`（保持原有 TTS dataset_cases 契约）、`dataset.csv`（仅当现有平台字段兼容）、`样本清单.csv`、可选 `样本清单.xlsx`、`coverage.json`、`check-report.json`、`dataset.inspector.html`。标准化输入导出的 CSV 保持 `sample_id,raw_text,spoken_text,language,scene,difficulty` 及辅助字段；原文直入专项存在不同标准读法时保留冻结 JSON 与审核表。Excel/CSV 表供人审阅，实际生成以冻结 JSON/平台导入文件为准。修改后回到草稿确认，避免 Excel 日期或公式解释改变输入。
