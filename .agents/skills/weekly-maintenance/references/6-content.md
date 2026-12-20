# 6 输入与实际页面

输入：5的对象与缺项；用户Feature有无、对象、类别、四张不同主备牌、逐条Feature中文、Landing中文。Feature四张牌独立于第4步已确认的共用两张牌；环境代表牌直接沿用，仅实际新增／改变时补差异。自然语言在对话累计，机器整理SOURCE，不要求重填表。
按[定稿转换和双语审核 C/D](article.md)读取本周 PDF 或后续亲改稿，直接衔接英文和网页。用 `inspect` 核对机械缺项。只问真实歧义和事实冲突。中文定稿与明确选择直接是决定，保留原消息引用；建议项随实际网页展示验收。牌名通过共享目录规范化。无关英文不重译。
SOURCE保留all_top8、可选tabletop及bindings不动。仅填写review.top_copy.items：`[{order:1,text:{zh:原文,en:英文草稿}}]`；review.features为`{explicit_empty:false,items:[...]}`，每项包含destination_id（已有token）、parent_id/subtype_id（从all_top8或tabletop.decks取）、category（new_deck/new_technology）、source_order（用户选择顺序）、featured_cards（4个标准牌名）、positioning（zh/en）、supporting_facts（candidate_evidence中对应reasons，无则[]）。明确不选用explicit_empty:true及items:[]。套牌引用使用不带外围方括号的`deck:<20位ID>`，中英文对应同一对象。用户不需要填写此结构。
实体Feature沿用同样的四牌、中文、英文和实际页面审阅，正式内容保留来源、赛事名及瑞士轮成绩；链接展开本条完整牌表，不套用MTGO平均牌表或把实体成绩混入环境统计。
`python tools/weekly_maintenance.py prepare --root ROOT --source SOURCE --facts FACTS --base-site BASE_SITE --output NEW_DIR` 准备私有实际页面。FACTS是5的已接纳固定事实，含既有review_facts；BASE_SITE使用现有确定站点。工具复用事实生成material_digest，不重跑分类。
prepare 复用 `copy_links.prepare_copy`，从基站共享双语牌名目录给正文中的明确单卡补链接，并去掉旧 skill 误加的套牌标记外围方括号；展示文字、段落、选牌和引用对象不改。已有单卡标记保留，普通套牌名称不会拆成单卡；玩家昵称等同名非单卡短语记录在 `review.top_copy.non_card_phrases`，保留原文不加链接。中文重名先查固定牌表与目录，确有不能消除的歧义才询问；普通英文单词不凭匹配猜成牌名。结果见 `copy-links.json`，本次遗漏链接不能只靠手工补页面。
有本次明确的环境代表牌决定时，加 `--visuals CHOICES_JSON`，内容为`{"类别稳定ID":["英文牌名1","英文牌名2"]}`。机器从已有双语目录忠实转换；实际歧义才问。工具同时更新候选环境、受影响代表图配置及私有visuals.yaml，保留其它赛制和条目。用户无需填写JSON。
必要资源缺失时，在已获准正常内容制作中加 `--fetch-missing-resources`，只查当前选中牌名和补缺图，复用有效缓存。隔离重放使用提供的`--resource-fixture FIXTURE`有限响应，禁止转到真实网络。资源失败保留NEW_DIR，从 `resources --preparation NEW_DIR --fetch-missing-resources`（隔离时换fixture参数）续作；已有preview.json即是固定快照，禁止原地修改，需新修订。不是重新抓取赛事输入。
prepare/resources返回新的source、facts和visual_config位置；后续使用这些确定输出，不沿用修改前的事实。完整资源明细在result.json，正常回复只需缺项和计数。
`python tools/weekly_maintenance.py check-preview --site NEW_DIR/site --format FORMAT --output CHECK_DIR --node NODE` 先核对正文已完成牌名链接转换，再按实际中英文消费者检查选中资源；HTTP浏览器核对每段单卡链接的显示文字和目标、套牌链接对象及外围无多余方括号，并滚动检查实际图片。Playwright通过环境变量WEEKLY_PLAYWRIGHT指定现有安装，不重复安装。单项Feature变更且其余页面证明适用时加 `--only-feature TOKEN`，只检查受影响区域，未变化证明继续复用。
`python tools/weekly_maintenance.py serve --directory NEW_DIR/site --port PORT` 用HTTP预览。先核对本次中英文实际选中资源、图片、顺序和相关交互；已有证明复用。实际页面与待确认英文／展示齐备立即提交。
小修改仅改SOURCE对应项，以原site为base写新快照；其余文字和决定复用。原快照不得覆盖。用户确认范围可合并，不能把只确认英文当全页。
默认逐赛制处理时，下一赛制的BASE_SITE沿用上一个已确认候选的site，使后续快照保留此前页面；最后一个site自然包含本批已完成页面。无需到7再重新生成四页。已有独立候选时仅组合已确认的实际文件及依赖，无法证明无冲突的部分保留技术缺口，不重新取得业务决定。
准备后执行 `page-delta --before-site OLD_SITE --after-site NEW_SITE --format FORMAT --output DELTA_JSON`，结果feature_cards_only才可复用其余页面并只检查改变Feature。用户实际确认后执行 `accept-page --packet PREVIEW_JSON --check CHECK_DIR/result.json --evidence MESSAGE_REF --accepted-on DATE --entrypoint HTTP_URL --output NEW_ACCEPTANCE`。区域确认加 `--previous OLD_ACCEPTANCE --delta DELTA_JSON`；程序核对原页面确认、差异和本次检查绑定，不再打开浏览器重复检查。更广差异按实际范围提交，不冒充只改卡牌。
原始中文和选择通过 `record-input --packet PACKET --values VALUES --evidence MESSAGE_REF --accepted-on DATE --output NEW_RECORD` 记录；VALUES只含对应的features、copy.zh、feature.TOKEN.zh维度实际值。已有决定加 `--previous ENVELOPE`，英文和页面使用现有review_submission决定入口，不把原始输入冒充页面确认。
旧缓存缺图时，page-delta 返回 evidence_required；已有固定页面记录可加 `--before-packet OLD_PREVIEW_OR_ACCEPTANCE`，工具核对其原始页面绑定后直接使用已保存的资源证据。不用重新取得旧图或让模型手工推断旧图内容；缺少这份证据仍是技术待查，不能宣称未变区域已证明。
输出：原始输入出处、实际内容及页面对象、适用确认，供7复用。无业务变化的技术错误机器修，缺映射不重问。禁止重新筛选、采集、无关翻译、生产发布。
实际整页确认成立后，`finalize-source --root ROOT --source SOURCE --facts FACTS --site SITE --acceptance PAGE_ACCEPTANCE --output ACCEPTED_SOURCE_JSON`把已确认页面机械对应到既有1.3内容记录，保留material_digest及接纳范围依据；只写新的私有结果，不重跑分类或页面。随后 `adopt-content --root ISOLATED_ROOT --source ACCEPTED_SOURCE_JSON --preparation NEW_DIR --output ADOPTION_JSON` 将已确认环境条目的选牌、显示绑定、原图片和内容一起回存并交给既有导入校验；拒绝远端连接的生产checkout，不覆盖历史submitted快照。这两个技术动作都不产生新用户确认。

回存后按ADOPTION_JSON中的retained_representative_files将必要文件一并纳入本次主项目改动，保留无关条目；从干净副本验证后续候选仍可显示。临时site或发布包中存在图片，不代表主项目已经保存。交付时同时检查仍在展示的旧Landing代表牌，不能只检查当前统计窗口。
