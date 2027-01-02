# 改一条关系时，从哪里开始？

假设反例 E 否定命题 Q。作者预检 E 之后，另一位合作者把 Q 的范围从所有次数改为二次。E 的计算可能依然正确，但读者需要知道它针对哪一版 Q。登记时应提醒作者核对 Q；已经登记的证明则保留原来的核验范围。仅调整相关阅读的顺序，不需要另立版本。

## 先分清要比较的对象

| 问题 | 依据 | 实现 |
|---|---|---|
| 还是那份证明吗？ | 数学陈述、原件及定位、证明前提及其版本、声明与核验范围 | [内容与绑定](../plugins/math-research-workflow/scripts/research_kernel.py) |
| 引用的还是原来的目标吗？ | 关系种类、所指条目、目标陈述和相关题面。目标、待证条件和实例都保留角色 | [题面与关系版本](../plugins/math-research-workflow/scripts/research_routes.py) |
| 这次会交付哪些材料？ | 选定稿、要携带或沿用的前提、附件、附录归属、综述节、目标版本及账号 | [批次选择](../plugins/math-research-workflow/scripts/flow_materials.py)和[交付计划](../plugins/math-research-workflow/scripts/stage_receipt.py) |

旧版 `binding` 是已发布的格式。保留原来的字段、顺序与字节规则。只在比较语义时规范化无序的阅读关系和条件列表，保留重数、完整陈述和每条关系的属性。相同的内容编号不能代替前提版本核对。

## 从输入到登记

- 桌面选择、Markdown 和单条 JSON 共用 `result_record.register`。`research_kernel.parse_record` 读取单篇与集中清单中的同一种条目。`result_form.checkpoint` 是私稿，不是可引用成果。
- 在 `research_kernel.RELATIONS` 定义关系语义。只有 `needs` 和分项所需的 `paper_needs` 进入证明材料闭包。后者不增加主定理的调用。反例、修订及阅读关系均不自动成为前提。
- `route_pages` 与 `route_context` 沿用已有格式。新增的 `relation_versions` 按关系种类与目标编号保存所指版本。历史条目不要求重绑；增量补入新反例或修订关系时保留原锚点。若私稿只随同证明的历史记录往返，核对原件与版本后才还原关系。
- 读者看到的核验等级来自实际登记和原有回执。适用范围变化不应抹去一篇证明，也不能沿用已经不适用的反例结论。

## 从计划到 Git

`flow_materials.select` 决定单篇与合稿的范围。列表只显示候选，预览才组装实际文件。ZIP 带上对方需要的前提；向主线提 PR 时可以沿用主线的同版前提。两者共享选择规则，文件清单不必相同。

有可信工作区时，每个项目可保留最近一份计划，最多 8 MB，内容限于派生文字与核对信息。确认时重新读取项目和授权信息；如果暂存槽被其他预览替换，则从原件重新组装。即使复用计划，也要从指定基线新建隔离检出，检查公开范围、Git 索引中原件的实际字节及候选检查结果。计划文件不授予合并权限。没有工作区时命令行仍可用。

## 给新行为补一对反例

先看 [test_kernel.py](../tests/test_kernel.py)。为新关系各给出一个“应该拒绝”和一个“应该接受”的输入：同一 ID 换了数学陈述要核对；只调整无序阅读关系时仍能往返。再看它是否改变 [交付](../tests/test_flow.py)、[增量检查](../tests/test_research_check.py)和[桌面登记](../desktop/tests/test_desk.py)。需要由 GitHub 检查的新模块，记得在 `start_project.ci_files` 中列入可信阅读器。仓库检查器只读候选数据，不执行来稿。
