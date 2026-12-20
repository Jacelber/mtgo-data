# 5 完整待定材料

输入：第4步确定数据及共用代表牌、既定MTGO内容范围、现有周输入及实际已展示页面。共用代表牌已在数据上线前按1／4／12周图表确认，Landing直接复用两张；这里主要等待Feature选择及其独立的四张展示牌、中文。历史任务先补第4步遗留的真实缺项，不把旧的待补清单当成本周应重新确认的清单。
已有绑定当前数据的内容事实时复用；只有缺失时执行 `python tools/weekly_maintenance.py facts --root ROOT --format FORMAT --week WEEK --output FACTS_DIR`，得到 SOURCE 和 FACTS。ROOT须包含第4步已交付接纳范围和metadata；入口只处理该范围及既定历史窗口，沿用landing/review下known状态，晚到未接纳赛事单列pending_event_ids。它不重新验证整包或更新线上Landing。随后执行 `python tools/weekly_maintenance.py inspect --root ROOT --source SOURCE --facts FACTS --displayed-page DISPLAYED_JSON --output NEW_DIR`。
SOURCE用现有周内容JSON/YAML（format、week、all_top8、bindings、review），允许部分review缺项；机器忠实整理，不让用户写JSON。修订加 `--previous PREVIOUS_INVENTORY` 保留编号，删除不复用。实际对象和事实变化使用新引用。
本次范围包含指定实体大赛选稿时，在已有SOURCE／FACTS上执行 `python tools/weekly_maintenance.py tabletop --root ROOT --source SOURCE --facts FACTS --event EVENT_ID --output NEW_DIR`（多场重复`--event`），后续使用其新source.json／facts.json。只读取本周同赛制已保留、分类与输入摘要一致的指定赛事；不重新采集或分类。独立tabletop目录保留成绩明确、完整可用且已分类的八强牌表；扩展候选须完成全场瑞士轮（含官方轮空／正式免赛），积分不低于八强晋级者最低瑞士轮积分减3分。同分达标者全部纳入，双日合计，淘汰赛不计入；使用积分处理和局，不设固定负场上限。每场显示八强最低分、候选门槛和入选数。八强名单、轮数或积分不明确时只保留可验证八强并明示无法扩展，不猜门槛。无明确成绩、Unknown及不可用牌表单列缺口；新条件仅用于新候选，已确认旧Feature按原快照继续解析，不重选、不改文案或既定统计方法。MTGO八强与环境统计保持原范围。inspect沿用原F编号，实体牌表追加编号，并显示赛事、名次、瑞士轮成绩及`melee:赛事编号:最终名次`引用。名单不是程序推荐或Owner已选稿。
已提供双语目录或目录位于有效站点缓存时，inspect加 `--localization CATALOG`；页面沿用已有中文牌名并保留英文定位，不为显示牌名重新查询或翻译。
用户已明确不选Feature时直接加`--no-feature`，工具保存带此决定的私有source副本。正常入口输出已包含缺项与位置，不全量打印source/facts；只在确有业务需要时展开对象。已展示摘要应覆盖已知历史展示事实，不能把“上周没有”自动解释为“从未展示”；已有具体展示决定可直接补入当前事实，无须重审历史。
工具按[审阅介质](review-presentation.md)输出只读Web、完整牌表、环境事实与待定项；沿用既有环境表格、候选分块和牌表目录／弹窗。首次明确是否出现未展示新类型；旧已展示配置按政策复用，不追历史收据。确定性颜色、已定名称不问；缺Feature选择与中文提醒，后续依赖只列依赖。
完整材料齐备即提供，保留全量检索和牌表弹窗。常规维护另按[写作步骤 B](article.md)给出有依据的选稿和中文初稿，不给所有机械候选配图。此时缺中文、选稿和展示牌属于待写作事项，不向作者索取逐项批准。候选为空不等于作者决定无 Feature。
作者已有定稿时直接进入 C/D。限定只提交材料的任务遵守原范围，未委托时不代写。
