# 研究提示: 从疑点找入口

只看能改变当前判断的一节. 这些是线索, 不是任务清单或研究证据. 先交付已有依据的结论, 不为补齐渠道推迟交付.

## survey · 搜不到原题, 或消息比论文新?

试题号、中英文别名、英文结论片段、符号变体或失败的特例. [数学日报](https://xsoc1.github.io/math-frontier-digest/)和[公开仓库](https://github.com/xsoc1/math-frontier-digest)可跨期找人和原链. 网页打不开时在[静态索引](https://raw.githubusercontent.com/xsoc1/math-frontier-digest/main/stories.js)内按词查, 只读文本, 不执行. 看历史判断要用当时的版本.

论文有改动? 比较 [arXiv](https://arxiv.org/archive/math) 版本、评论、期刊勘误、作者主页、报告与 [Zenodo](https://zenodo.org/). 从 [zbMATH](https://zbmath.org/) 反查引文. 看被改动的命题和证明段, 不只看日期.

没论文? 在 [GitHub](https://github.com/search?type=repositories) 用主题、方法和结论搜库名、描述和 README, 既看新库, 也看旧库新提交. 从 Release、Issue 和 PR 找修订或反证, 回到固定提交的源文件.

谁有异议? 从 [MathOverflow](https://mathoverflow.net/)、[Lean Zulip](https://leanprover.zulipchat.com/#narrow/channel/579630-Project-announcements)、mathlib PR、其他证明社区、作者博客与公开讨论追到质疑及答复. 形式化登记可能只覆盖旧界, 见 lean.

只有新闻? 从学会、研究所、会议或团队公告, 如中国数学会、IAS、Axiom Math、OpenAI、Anthropic、Google DeepMind, 以及 [Hexagon](https://hexagonmath.org/)、[AI Proof Watch](https://aiproofwatch.com/) 和 [AI Proved What?](https://aiprovedwhat.com/) 找原件. 多篇转载可能只是同一主张. 写明读到哪一版哪一处, 查不到不等于没有.

## reuse · 旧结果能直接用吗?

用结论和关键假设查本项目的替换表、失败记录、资产索引和跨项目目录, 不只搜标题. 回到原证明和当前有效版本, 对齐对象、量词、归一化和依赖. 名称相同可能只是一条类比.

例如逐点存在常数不保证有统一界. 若缺的正是这一步, 单列桥接引理, 看旧反例是否已命中; 不把目录命中当成验收.

## proof · 哪一步真的显然?

把最可疑的推论单独写出, 试边界值、等号、低维例或交换两个角色. 半正定不自动给出严格正性: 约束子空间里有非零核向量吗?

找不到反例不构成证明. 找到时指出它否定的具体推论, 区分证明路线失败与原命题失败.

## compute · 计算离证明还差什么?

比较严格间隙与误差上界. 近零残差未必有真解, 有限网格也可能漏掉边界. 看有理数消元、区间外包或可复演证书能否覆盖缺失的区域.

留下可重跑的输入、命令和适用域. 指出从离散对象到原命题还需要的桥, 例如根的存在、唯一性或编号.

## correct · 两个结论为何冲突?

从两份原件往回找第一处定义、假设、版本或依赖分歧. 顺着引用查哪些结论受影响, 先暂停这些引用, 保留不受影响的部分与首次退回理由.

把修正和旧版互相指向. 重新核对受影响的推论, 修改过的内容不继承旧签收; 恢复使用要看针对新版的独立复核.

## lean · 机器到底证明了什么?

按原文写预期类型, 保留结果时立即运行 Lean, 核对声明和公理, 优先复用的前提. 工具或数学受阻就保存原目标、理由与恢复条件, 可继续独立或明确条件性的探索. 不把缺口当作已证.

从 [Formal Conjectures](https://github.com/google-deepmind/formal-conjectures)、[Palomar](https://palomar-registry.org/) 和实际项目找目标与对应提交. 对照定义、展开后的完整类型、证明体、构建回执与 #print axioms. 题面占位、特例、另一条证明和原路线形式化不是一回事.

先查可调用的库定理. 只有经外部确认且无等价可调用库结果的引用才能列为具名外引公理, 不能拿本地缺口替代. 提交时逐项对应定理, 让独立复核者盲读类型并核对原文、查库和覆盖范围.

## resume · 中断了, 是否需要重跑?

用原请求 ID 对照任务记录、工作树、落盘产物和完成回执. 没有回信不表示失败. 状态未知时先核对原请求, 不重复派发; 不相依的工作可继续.

若文件存在却没有核验回执, 从缺失的核验继续, 不必重做推导. 有回执也要看它对应的版本.

## handoff · 下一位读者需要什么?

保存有用材料时, 按具体问题或命题合并到 `state/materials.json`. 例:
`{"schema":"mathdesk/materials-v1","items":[{"path":"literature/survey.md","claims":["Q1"],"group":"文献","title":"端点条件对照","usage":"第 2 节仅涵盖正则端点."}]}`.
同一路径只追加编号. 类别选文献、工具卡、复核、计算、实验数据、笔记、手稿、历史与实验. 失效或隔离材料只留历史, 不作证明前提.

在读者会打开的位置留下有条件的结论、原件位置和自己核到哪一步. 分清作者声称、手证、实编与独审. 结论改变时同步首页, 依赖改变时更新研究地图.

未决时留下能改变判断的分歧和下一步, 例如“原文只给半正定, 先查约束空间与核的交集”. 已解决就收束, 不凑待办.
