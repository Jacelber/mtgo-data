# 2 固定分类材料

输入：本批固定赛事、有效保留输入、同赛制classifier。MTGO全量至最多32名，指定Melee全部可用牌表。分别列来源、范围、主备数量、直接链接、缺失与已知发布阻塞；unavailable不等于Unknown，可审不等于可发布。
已有双语牌名目录用`--localization CATALOG`（省略时使用ROOT/assets/card-localization/cards.json）；页面显示日期、类别、主备分区总数、逐牌中英文与固定定位。未收录名称保留英文，分区缺失不补成0张。
动作：`python tools/weekly_maintenance.py classification --root ROOT --format FORMAT --week WEEK --melee EVENT_ID --output NEW_DIR`，每个明确纳入的Melee赛事重复一个--melee；没有则省略。复用现有分类器和保留数据生成只读完整材料，Melee覆盖全部可用牌表；材料按来源产生独立submission，统一对话可以一起确认，但不能写进同一MTGO完成记录。缺口保留在blocked及本批范围内，partial不等于完整确认。只需既有MTGO专用页面时仍可用 `python tools/build_weekly_review_web.py --scope FORMAT=WEEK --output NEW_DIR --localization CATALOG`。
禁止：在本步编辑规则、比较改动影响、接纳发布、制作内容或为够新重抓。

## W2 后台建议

沿用原表格、弹窗、固定引用和对话方式。仅 Unknown、分类冲突、颜色不符逐副附一项“建议分类　中文类别”，颜色不符可以建议保留原类。正常优先级已决出的多规则命中及覆盖不提示。保留真正冲突、资料缺口和不可用记录。不给用户增加分组、计时、逐项确认、依据或置信度。

提交前由 Codex 在后台检查生成的 `suggestions`，将空值和不合适的初选补正，不能把未完成的初稿交给用户。以完整主备牌为准，重点核准明显漏判的已有类别（A）。保留新构筑拟名（B）、同周与前 12 周同赛制可比牌表对照（C）、已分类近似牌表反查（D）。正常已分类牌表只作内部对照，不另加提示。缺失分区不猜测，60 主牌零备牌的既定保留情形沿用原处理。没有当周决定证据时，不把后来批量调整算作当周漏检。

需要补正时，用本次私有 `materials.json`（联合）或 `review-data.json`（MTGO 专用）作为 INPUT。Codex 自行写入私有 JSON，形如 `{"sha256":"INPUT 文件的小写 SHA-256","labels":{"原 reference":"建议类别"}}`。执行 `python tools/weekly_maintenance.py render --kind classification --input INPUT --suggestions JSON --localization CATALOG --output NEW_DIR`，仅交付补全的页面，保留原入口和提交包。逐赛制核对三类覆盖及原始分类未变。建议不写入正式分类、确认记录或统计，不以未提异议自动采纳建议。
输出：按[审阅介质](review-presentation.md)提供不可覆盖Web快照及完整范围，修订只重算受影响部分。局部决定不冒充全表确认，未齐对象保留；查看和沉默不是确认。用户意见进入3。

## 颜色不符审阅

MTGO 和 Melee 分来源列出 Unknown、颜色不符及两者合计，提交完整分类表。另列资料不足、无牌表、冲突和无效记录。对每副已分类的牌表，用现行颜色规则的最终计算用色（含已确认的用途及部族例外）核对最终分类登记色标。有子类只取该子类，直属父类才取父类。逐副核对，不依赖名称、五色地张数或既有机器提示。

颜色集合与登记值不同，且没有落入该赛制该类别已确认的其他完整颜色组合时，列入颜色不符。颜色资料缺失或计算未决单列，不能当作无色或相符。允许范围沿用同一色标配置里的 `review_alternatives`，只记录用户明确允许的组合，保留实际计算结果。不得以类别叫“多色”、已有专属策略或曾审过某份牌表为由整体跳过。

Unknown 与颜色不符按同等优先级审阅。提供类别、登记和计算用色、具体差异牌名、数量、主备牌位置和完整牌表。只缺登记颜色时说明哪种颜色没有用色依据，不虚构对应牌。区分类别误判、用色计算错误和允许的构筑差异，禁止自动改类、扩充允许范围或覆盖用色。沿用完整提交后的只列异议方式，仅处理当前快照和新增差异。
