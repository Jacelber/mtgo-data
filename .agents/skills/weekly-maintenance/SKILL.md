---
name: weekly-maintenance
description: 执行或续作本项目周维护：联合 MTGO／指定 Melee 分类、统一数据交付、Feature 与 Landing 内容及页面交付。查询或讨论只回答，不启动维护；遵守用户本次范围和终点。
---

# 周维护

独立指定 Melee 赛事的白名单至上线使用 [melee-event-delivery](../melee-event-delivery/SKILL.md)；本技能在本次确属周维护时处理联合来源，其技术交付入口可由独立赛事流程复用。

恢复本次范围、当前赛制、终点与已有进度，只读取下一动作必需事实。沿实际依赖接续，条件齐备直接继续。当前实施／隔离验证不授权生产维护。
发生故障先保留成果并修复正式入口，再由同一入口续作。修复涉及检查、预期、保护清单或规范时，先按 docs/GOVERNANCE.md「失败不撤销授权」对照修改前标准和已有决定；技术修复自主完成，确实缺少标准变更决定才提问。

## 当前步骤

仅打开当前一份参考，结束后按实际缺口接续；不每轮读完整基准或源码找参数。

| 动作 | 参考 |
| --- | --- |
| 开始／接续范围 | [1-start.md](references/1-start.md) |
| 固定分类材料 | [2-classification.md](references/2-classification.md) |
| 分类意见落实 | [3-rules.md](references/3-rules.md) |
| 共用代表牌确认／统一数据交付 | [4-data.md](references/4-data.md) |
| Feature／环境栏及缺项 | [5-content-options.md](references/5-content-options.md) |
| 用户输入、英文和实际页面 | [6-content.md](references/6-content.md) |
| 组合及确认复用 | [7-preview.md](references/7-preview.md) |
| 发布和完成 | [8-delivery.md](references/8-delivery.md) |

## 边界

- 用户决定分类含义、Feature有无／对象／类别／展示牌、逐条Feature中文、Landing中文。缺项一次提醒，随后只提醒剩余项；无委托不建议／代写。
- 分类沿用 Owner 已确认的只列异议方式：实际提交完整材料后，用户开始审阅某赛制并列出修改时，未提条目同意现有分类；按当次赛制、周次和固定快照记录，不扩到其他赛制或后来变化，后续无需重复声明。
- 沿用原表格与弹窗，按第 2 步给 Unknown、分类冲突和颜色不符附上机器建议分类。只展示建议名称，正常多规则命中不提示。把 Unknown 和颜色不符并列优先提交，适用于 MTGO 和指定 Melee。分类修改后复核两份清单及新增差异，按[第 2 步](references/2-classification.md)解释用色。
- 分类内容按[第 3 步](references/3-rules.md)比较原正式分类器与最终候选分类器。不得新增或运行历史牌表固定分类预期测试。仅在执行机制改变时检查对应机制。
- 已展示且沿用的环境配置默认接受；仅有配置不等于已展示。用户明确选择和中文定稿忠实转换不原样重复确认，英文及实际未决展示正常提交。
- 共用代表牌在数据上线前按1／4／12周图表的实际类别并集确认两张及顺序：统计图用第一张，Landing用两张。Feature的四张牌在选稿后另定；第5步复用共用代表牌，仅处理真实新增差异。
- 第6步展示实际页面，第7步默认复用确认。技术证据缺口由机器处理；复用判定不变成全面检查。
- MTGO／指定Melee同赛制联合分类，来源、统计、完成记录保持分开。统一交付覆盖自动入口；Feature可按本次范围加入已确认指定Melee的高分牌表，见第5步；环境统计仍用既定MTGO来源。
- 固定快照不覆盖，保留输入及原操作续作。未知不冒充通过；失败不清零。完成后结束，不自动追加历史修复、优化或下一周。
- 审核介质沿用既有周审阅界面的可读性：分类与内容都使用紧凑总览、检索、直接定位和完整主备牌弹窗。生成或修复后，提交前按[审阅介质](references/review-presentation.md)核对实际页面的滚动范围与交互；格式退化先修复介质，再续作人工判断。

工具：仓库根目录 `python tools/weekly_maintenance.py`，使用任务已确认的Python。子命令及参数见当前参考，正常路径直接执行。准备入口只写私有输出，不采集赛事、不发布、不自动接受决定；所选缺图按第6步补齐。pending齐备立即提交；真实故障才针对性读实现。

设计／验收才按标题定位 `docs/plans/weekly-maintenance-skill/BEHAVIOR_BASELINE.md`，运行时不通读。
