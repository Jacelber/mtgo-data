# W48 与亚洲薪传冠军赛验证及正式接入准备

Owner 已授权先验证最新 W48 和薪传大赛，再正式接入。
当前处于新分类边界集中审阅；不是等待技术提交、合并或发布的再次许可。
S01 至 S09 尚未获确认，不得把本目录的建议当作已批准预期。

## 审阅入口

- [集中审阅与全部 15 份主备牌](https://chatgpt.com/space/page_0d21c870b9688191b594ae070a85ca74)
- [摩登既有规则变化 95 份](https://chatgpt.com/space/page_187ce51a7680819181fec2033e0c4452)
- [先驱既有规则变化 1 份](https://chatgpt.com/space/page_b5045b5e918481919e29638e354fe673)
- [纯铁既有规则变化 16 份](https://chatgpt.com/space/page_fd4c7407af588191bfc558cf6741827c)
- [薪传既有规则变化 93 份](https://chatgpt.com/space/page_f11ddf3941788191931721f30037312b)

已读回核对 220 个牌表标题及 440 个主备牌代码块；原始记录只有 14 张备牌的如实保留，
不补造旅伴或其他单卡。页面渲染未另行用浏览器检视。

## 输入与结果

基线是主分支 `efe9446df70a615ebfaea9b088e55b7377ce67a9`，
包括最新 W48 数据及已完成的双语 Landing/Feature 维护。
策略和用途决定来自已确认沙盒 `afae307a`，叠加当前主分支已有决定。

W48 的 40 场、1,263 份牌表与现有接纳记录的赛事集合、分类主体和审阅摘要完全一致。
薪传大赛选 2026-11-28 至 29 日亚洲冠军赛 484136：700 位参赛者、694 份可用牌表，
6 位无可用牌表；694 份留存分类可完整重现。没有以较早、规模更大的北美大赛代替最新赛事。

本轮有两种独立验证，不能把它们的结果混称为已完成正式接入：

1. 在冻结的已确认身份上运行候选分类层：共 207 份字段差异，包含层级、父类名和指示，
   其中 S01 两份待审，其余 205 份沿历史已确认决定。
2. 仅合并共享支付引擎与薪传既有家族用途，重跑实际分类入口：1,953 份身份不变，
   4 份变化为 S06 至 S08。修复白黑死税旧内部标识映射后，没有新增 Unknown；原 Unknown 1 份保持。

人工复核另提出 9 份建议，对应 S02 至 S05、S09，目前仍保留原分类。
合计 9 组、15 份待审，详见 [pending-decisions.json](pending-decisions.json)。
计数与逐来源哈希见 [verification.json](verification.json)。41 个赛事输入文件保持不变。

## 已完成的兼容修复

- 共享支付语义保留当前先驱 `pioneer-scapeshift-memorial-v1`，没有用旧沙盒覆盖它。
- W48 已确认的备牌 Six 怨灵例外和单张 North Wind Avatar 班特变境例外保持。
- 约哥继续不分子类，保留当前 `Yawgmoth Combo` 英文；删除沙盒纯改名残留。
- 白黑死税的既有类别使用旧内部 ID；统一到实际已登记身份，避免产生 Unknown。
- 分类引擎标记为 `1.3.0-color-integration-draft`，不冒用旧版本的接纳摘要。

机制检查：原 13 项沙盒保护加当前 2 项 Memorial 检查通过；另 1 项约哥纯改名保护通过。
这 16 项不是最新全库无漂移证明。没有改写旧已确认预期以掩盖差异。
`trial-implementation-hashes.json` 固定此次草稿实现；版本标记变化不影响逐牌表分类语义。

## 可复算入口

`tools/classifier_color_validation/capture.py --source-root BASELINE --output-dir OUT`
从未修改的基线工作树捕获 W48 及 484136，拒绝与接纳记录不一致的基线。

`tools/classifier_color_validation/evaluate.py --source-root CANDIDATE --output-dir OUT`
读取已捕获输入，用候选工作树的牌面事实、当期指示登记和已确认沙盒映射复算候选分类层。

`tools/classifier_color_validation/check_engine.py --source-root CANDIDATE --output-dir OUT`
读取同一捕获输入，检查实际分类入口的共享支付变更。

三者均不写正式赛事、分类覆盖层、周接纳或 Feature。捕获输入及逐条结果保留于本次
`/workspace/scratch/classifier-colors-unified/w48-legacy-validation-20261202/`；
以上源码和基线提交可用于重建，不以该临时目录作为运行时依赖。

## 确认后继续的接入工作

- 把获确认的新边界落到同一通用规则，不能以赛事、选手或记录 ID 制造例外。
- 将观察用途、策略路由和已确认家族映射迁入正式运行路径；目前工具中的候选层尚未接到生产分类入口。
- 合并现有完整分类目录、名称及指示，不覆盖 W48 近期新增父类、策略子类和专用例外。
- 补齐调用方的证据、摘要与输出目录，使 MO 和 Melee 消费同一结果；禁止依赖 scratch 或绝对工作区路径。
- 在最新完整输入上做同输入漂移核对，复用旧 50,822 份及已确认预期作为历史依据，解释新差异。
- 完成适用的接纳和消费者更新、PR、合并及发布确认，保留现有 Landing 和 Feature 的人工选择与文案。

本分支目前没有正式接入、没有发布，也没有改动既有周维护数据。
