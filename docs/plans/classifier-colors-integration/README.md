# 已确认颜色规则的正式接入

Owner 已授权完成 W48、最新薪传大赛验证后正式接入。2026-12-02 已确认 S01–S09；
S05以最新回复为准：亚洲赛298、496归蓝黑霍佳葛，357保留黑绿霍佳葛。
代码已接到共享分类入口，目前在隔离候选中验证统计、既有内容和发布链；尚未发布。

## 已实施范围

- 五赛制共享支付证据、已确认策略识别与家族映射。MO、Melee和历史沙盒工具调用同一实现；
  正式运行不依赖临时目录或赛事／选手／记录编号。
- 只有已批准家族分支才改变类别；不分子类的家族、用途例外与内部记色保持。
  未登记颜色分支保留识别身份及审阅提示，不造名称、不变成Unknown。
- 保留现主分支的 Memorial、备牌Six、North Wind Avatar及薪传家族用途等近期决定。
- 四色复制猫保持独立父类、组合技识别优先；纯蓝重塑形体归重塑形体父类下纯蓝子类，
  同时登记S02蓝白子类。统一使用“重塑形体”字样。
- 霍佳葛的完整蓝黑节奏计划优先于宽泛Supplier规则；支持Mockingbird及Manipulator路线。
  排除Altar、Bridge、Vengevine及Faithless Looting墓地计划，357不因红色改为勇德。
  全库另修复MO 12856624:24、12858936:7两份相同边界的漏识别。
- 五份艾斯波云移跨家族路由统一到已经存在的esper子类标识；不改变名称与策略判断。
- 保留当前“吟颂控制”父类中文，撤销沙盒仅删“控制”的名称残留，遵守不得纯改名的原则。
- R07已明确“纯绿妖精由父类承接，不新建子类”。统计层新增显式直属成员支持，仅在该
  已批准家族开启；直属成员与子类合计守恒，对局保留父类叶节点，不新增分类或显示色名。
  其他家族仍适用原有不得遗漏子类的规则。
- 内部用色与边界证据进入周审和Melee覆盖层，不拼入公开套牌名；生成缓存绑定政策实现和元数据。

## 独立验证

基线为最新主分支 `efe9446df70a615ebfaea9b088e55b7377ce67a9`。
旧确认政策来自沙盒 `afae307a`；14,160项已确认预期原样保留，未从新输出刷新答案。

| 赛制 | 全量同输入牌表 | 父类或子类标识变化 | 原Unknown |
| --- | ---: | ---: | ---: |
| 摩登 | 21,785 | 3,215 | 23 |
| 标准 | 10,421 | 42 | 13 |
| 先驱 | 6,369 | 0 | 0 |
| 纯铁 | 7,045 | 728 | 2 |
| 薪传 | 7,850 | 251 | 1 |
| 合计 | 53,470 | 4,236 | 39 |

以上变化主要是已审颜色层级迁移，并非4,236份策略错误。输入逐份一致，分类状态零变化、
没有新增Unknown；14,160项历史检查全部通过。完整分组见[full-audit.json](full-audit.json)。
26份本轮／一致性样本由独立字面预期覆盖；S05三份、纯蓝和蓝白重塑形体均核对，另全量检查9份复制猫。
20项共享执行机制检查、19项政策与本轮保护检查、2项直属成员统计检查通过；核心类型及有限静态检查通过。

W48范围仍是40场1,263份；最新大赛是11月28–29日亚洲薪传冠军赛484136，
700位参赛者、694份可用牌表、6份不可用。早期[verification.json](verification.json)、
[pending-decisions.json](pending-decisions.json)及实现哈希保留为首次审阅历史，
当前决定以[confirmed-decisions.json](confirmed-decisions.json)及本说明为准。

## 可复算入口

- `capture_full.py --source-root BASELINE --output-dir OUT/baseline --format FORMAT`
- `capture_full.py --source-root CANDIDATE --output-dir OUT/runtime --format FORMAT`
- `verify_full.py --source-root CANDIDATE --output-dir OUT`

这些脚本位于`tools/classifier_color_validation/`，不写赛事或接纳数据。
验证器核对输入、状态、完整成员与独立历史判断。专项样本在
`tests/fixtures/classifier_color_s_confirmed.json`；记录编号只绑定测试证据，分类器不读取它们。

## 审阅材料

- [S01–S09及15份完整主备牌](https://chatgpt.com/space/page_0d21c870b9688191b594ae070a85ca74)
- [摩登95份既有规则变化](https://chatgpt.com/space/page_187ce51a7680819181fec2033e0c4452)
- [先驱1份](https://chatgpt.com/space/page_b5045b5e918481919e29638e354fe673)
- [纯铁16份](https://chatgpt.com/space/page_fd4c7407af588191bfc558cf6741827c)
- [薪传93份](https://chatgpt.com/space/page_f11ddf3941788191931721f30037312b)

剩余技术收尾：核对完整候选、当前周接纳及已有Feature内容绑定，完成PR、合并与适用发布。
沿已经批准的分类决定同步标签，不重新选择Feature或重写正文。真正新增的内容判断另行明确。
