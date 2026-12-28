# Figma 组件治理工作流

本文档是执行 AW Figma Component Governance 时优先读取的文本工作流，也是 `workflow.svg` 的语义事实源。SVG 是与本文档同步的可视化投影。

## 输入与产物

- 输入：待治理的 Figma Component 或 Component Set，以及用户明确的治理范围。
- 产物：经过窄范围治理与回读验证的组件、固定格式的人工值排序说明和结构化 JSON 审计。

## 执行步骤

1. 读取组件集名称、属性、Variant、直接子层、内部层、尺寸和 `componentPropertyDefinitions`。
2. 判断每个变化应使用 Variant、Boolean Property、Instance Swap Property 还是 Slot，避免 Variant 爆炸。
3. 按下方「设计属性与状态」确定属性语义、依赖和目标顺序，记录当前缺省行为；保留未要求重设的视觉样式和外部实例内部结构。
4. 加载必要字体，使用稳定 node ID 做小步写入，每次关键写入后立即回读。
5. 核对属性顺序、每个 `variantOptions` 的当前与目标顺序，以及排序前后的缺省行为。
   - API 可安全完成的名称排序：执行并验证。
   - API 无法安全重排现有值时保留组件身份。仅在能保留缺省行为时建议人工拖动，否则列出当前顺序、目标顺序和暂缓原因。
6. 输出固定的 `Manual Value Reordering` 章节；没有缺口时也使用规定的无操作文本。
7. 生成 `component-governance-audit.json`，确保重命名、建模决策、排序缺口、验证结果和风险与 Markdown 一致。

## 设计属性与状态

### 属性顺序

Variant 和其他设计属性共用以下顺序。只排列已有或需求明确指定的属性，未列出的属性按职责归组。

1. 类型与基础样式（`type → style → variant`）
2. 尺寸与布局（`size → orientation → compact`）
3. 内容与结构（`leading → trailing → content → icon`）
4. 反馈状态（`status`）
5. 交互状态（`state → selected → expanded`）
6. 行为与配置（`interactive → draggable → dismissible`）

依赖优先于上述顺序。先排父轴，再排子轴，尽量让同一依赖链连续。例如只有开启 `interactive` 才可配置 `state` 时，将 `interactive` 放在 `state` 前并尽量相邻。

### 状态语义与取值

- `status` 表达反馈。固定顺序为 `default → loading → success → warning → error → unavailable`。按实际支持的子集过滤，禁止为补齐序列新增值。排序不改变缺省行为，即使首项与缺省值不同也保留原缺省值。
- `default` 表示常规，`loading` 表示处理中，`success` 表示成功，`error` 表示错误。已有独立的 `loading` 布尔属性可保留，无需迁移或重复建模。
- `warning` 使用警告配色，本身不表示禁用或业务失败，也不强制更换图标或补充业务说明。`unavailable` 表示资源失效，可淡化并加删除线。
- `state` 表达交互或展示状态，如 `default → normal → hover → activate → active`。`disabled` 控制可操作性，`selected` 表达是否选中。旧模型若把反馈或禁用混入 `state`，单独指出语义问题，排序时保留原值，未经授权不拆轴或迁移。
- `xxxStatus`（如 `deliveryStatus`、`replyStatus`）表达业务生命周期，按业务阶段先后排序。反馈顺序仅适用于 `status`。遇到无法归类的旧值或未知生命周期时，保留并记录待确认项。

### 一致性检查

TypeScript、Gallery Playground、Properties、比较示例、MCP 和 Figma 中的设计属性及 `status` 选项采用同一目标顺序。只核对授权范围内可见的内容，记录差异及未核对项。若调整会改变缺省行为，保留原状并在审计中说明风险，避免直接要求拖动。

## 停止条件

- 目标组件或 Component Set 身份不明确时停止确认。
- 变更需要重建组件集、破坏发布身份或影响实例，且用户未明确接受风险时停止。
- 字体未加载或回读结果与写入预期不一致时，不继续批量写入。
- 公共 Plugin API 无法安全重排值时，不用重建规避，转为人工操作。

## 最终交付

交付治理结果、固定人工排序章节和结构化审计文件，并列出所有未解决的人工操作与风险。
