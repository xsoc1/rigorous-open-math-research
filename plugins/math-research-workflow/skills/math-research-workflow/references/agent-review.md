# MathDesk Review v1 · 委托任意工具审稿

提交只需[核验说明](result-record.md#verification-note)。下列操作仅用于主动发起的复审。

**给审稿人**: 新开一个不含作者聊天记录的只读会话. 把审阅包交给它, 让它先读 `REVIEW.md`, 交回单个 UTF-8 `report.json`. 不支持附件的工具可用“复制送审内容”. 不用安装插件、Desk 或 MCP. 不在有写权限的环境运行来稿. 需要查询的原文、独立上下文或核验环境无法取得时, 给出已核范围和缺项.

**给协调者**: 在 Desk → 委托审阅 → 准备送审中选择实际命题、标准, 先展开原件名单. 默认只在本机组包. 需要 PR 时先选对应提交的本地项目, 填 GitHub PR 完整地址并读取版本. 给审稿人的材料可能包含私有证明及未发表来源, 选择获准的宿主. 每个版本保存首次退修和后续意见. 无人负责执行时保持待审, 不自动接管正在运行的 Agent.

**离线核对引文.** 先看本次命题及其前提引用的原文. Desk 和 `agent_review.py pack` 的 `link_only` 会提示只登记网址的来源. 能转发时, 给来源登记 `path` 指向有出处、版本和许可的必要片段, 保留 `url`. 不能转发时交给有权查阅者核对. 这个提示不下载资料, 也不改变送审标准.

**复看意见.** 审阅记录随当前项目刷新, 已打开的报告不会换成另一份. 对照送审版本与当前原件, 先读理由和下一步. 原件相符只说明同版, 见证、复核等级与公理范围仍分别核对. 导入的待补证或退修只在本机提示, 不更改命题. 已登记项目的本机 `brief --claim ID` 可读同版意见.

## 不用界面的接入

在 workflow 插件根目录运行. Desk 自带脚本在 `plugins/math-research-workflow/scripts`; 可用 Desk 的 `runtime/python.exe`. 所有输出路径均须为新文件.

```text
python scripts/agent_review.py pack --project PROJECT --claim T1 --goal research --out task.zip
python scripts/agent_review.py prompt --packet task.zip
python scripts/agent_review.py receive --packet task.zip --report reply.json --out verified-report.json
python scripts/agent_review.py check --packet task.zip --report reply.json --project PROJECT
```

`--claim` 可重复. `prompt` 的标准输出可交给任意宿主, `receive` 省略 `--report` 即从标准输入读原始 JSON, 不接受 Markdown 代码围栏. `receive` 只核对格式与覆盖, 不授予信任. `check` 省略项目时也只校验包内一致性. 建议使用 UTF-8 文件避免旧终端改变字节. 在 Desk 可直接导入原始 JSON, 选同一组命题、顺序和用途, 或从“审阅记录”打开对应委托.

可选 stdio: 使用装有 `mcp>=1.12,<2` 的独立 Python 环境运行
`python scripts/agent_review.py mcp --packet task.zip --out reply.json`.
只有 `review_task()`, `review_read(path,offset=0)` (snapshot 路径, 每次至多 32000 个字符) 和一次性 `review_submit(report)` (原始 JSON 字符串). 无全仓搜索、命令执行、GitHub 或修改原件的工具. 二进制附件用 ZIP 原件.

## 协议与验收

`manifest.json` 的 schema 为 `mathdesk/review-v1`. `selected` 是待审命题, `claims.json` 还包括 `context:true` 的直接及传递前提. 每项给出陈述、原文位置、依赖、引文键及范围. `inputs` 以项目原路径为键, 给出包内 snapshot 和字节摘要. 包附带填好标识的报告模板, 不携带作者对话、先前审稿意见或令牌. 一次最多 500 个原件, 单件 8 MB, 合计 50 MB. 先检查材料本身是否夹带敏感信息.

- 复制模板的 `packet_sha256`. 逐项填 `claim_results` 的 `id`, `verdict`, 数学理由 `reason` 和实际核对的 `citations` 键. `checked_paths` 填已读原路径, 不是包内路径. 不确定时不代填.
- `APPROVED` 要求全部通过、没有遗留问题, 覆盖全部输入和直接引文. 明确错误用 `CHANGES_REQUIRED`, 在 `findings` 列位置、缺陷、修复条件. 无法判断用 `INCOMPLETE`, 在 `limitations` 说明缺项. 类型盲读还须 `readback` 全文.
- 版本不符不套用. 作者身份要在初次绑定前登记 `author_ids`. 可信协调者独立核对原始派发、非作者的新会话和完成记录后再登记见证. CLI 用独立 `--witness witness.json`, 包含 `attested:true`, `reviewer`, `reference`, `packet_sha256`, `report_sha256` (前次 check 输出的 packet 与 reportId). 不得从审稿人自报生成见证.
- 见证只说明协调者核实了来源, 不是服务端签名. 完整自然语言意见可另存, 在[结果记录](result-record.md)中以 review 角色绑定并回查证据. 不改已绑定旧记录. 只有相应证据满足要求才更新等级. 研究稿 `research` 需要本次独立完整复核, 正式成果 `formal` 另需整项 Lean 封装, `strict` 还要求无额外公理. 未达标仅建议评论. 原始报告不解封纠错、不授予正式接收.

## 正式盲读与比对

退回缺证或错误时保留原意见. 对解释性语句, 先判断后续证明是否真正使用了这个断言. 可选的 `editorial` 字符串数组只放措辞和排版建议. 它不能覆盖 `findings`、`limitations` 或任何未通过的裁决.

通过两次独立核对后, 用 [register 和 receive](result-flow.md#从封装到接收) 另存正式版并回传, 不手工复制文件和登记.

协调者先看本机 CLI 的 `brief.prepare_reviews`. 打开交接清单核对当前账号、PR 两端提交和授权, 在隔离副本中按[整稿准备](harness.md#从作者核验到独审)继续. 它是给协调者的资料, 不发给盲读者. 草稿的 GitHub 邀请只是在确认后给指定合作者留言, 不请求合并审批.

用可信工具生成 `packet.json` 后, 在 Desk → 审阅与讨论 → 专项复审 中选该文件. 每次只交给审阅人当前 ZIP 或当前队列, 不共享上层目录或作者对话. 先盲读, 原接收器核对后再从同版材料生成比对任务, 另请不同的独立会话. 用[外部会话凭据](../../../../manage-math-research-program/skills/manage-math-research-program/references/v2-review.md#external-session-adapter)时, 由协调者核对真实宿主记录, 不让审阅者自行见证.

对 manage 或 Lean 已冻结的任务, 不重新从项目选题. 用
`python scripts/agent_review.py export-frozen --packet PATH/packet.json --out blind.zip`.
保留原包摘要, 盲读只传声明、定义和环境. 另开独立会话比对. 由可信宿主按 manage 的 `references/v2-review.md` 保存真实派发和完成记录, 用原接收器逐次验收. 仅有 ZIP 或返回 JSON 不等于通过封装.

## GitHub 边界

Desk 不保存令牌. 用已登录的 GitHub CLI; 无 CLI 仅能请求公开资料、准备正文. 正文预览后单次确认才写入所示 PR. 提交前复查账号、仓库、基线、最新提交和输入, 按指定 commit 提交并读回. 草稿或身份不可用时只预览. 作者账号只能评论, 不能自批或请求自己修改. 只有纯已选证明文件范围、能核实必需检查均通过的变化可建议整条批准. 额外变更、超过 100 个文件或检查不可确认则转为评论. 非文本或本地版本不匹配时停止发布. 不确定是否发送成功时先读回, 不自动重发. 审阅工具不合并 PR, 不因审阅结果自动关闭议题.

审阅历史在工作区 `agent-reviews` 下按项目位置与版本保存, 不写入研究仓库; 同一报告重复导入去重. 历史意见不会因为打开旧任务而重新生效. 重新使用时再次核对版本及见证.


## Work

给一条 PR 做复审时, 在 Desk 的“议题与 PR → 审阅任务”复制队列路径. 这是本机目录, 不要把目录或工作区共享到 GitHub. 不在这台机器的协作者直接接收独立 ZIP, 照上文返回 JSON.

```text
python scripts/agent_review.py work --queue QUEUE
python scripts/agent_review.py work --queue QUEUE -- ABSOLUTE_ADAPTER_PATH
```

第一条只查状态. 第二条仅供已获授权的外部宿主显式调用一次: 在空临时工作目录中启动指定可执行文件, 经 stdin 送入 UTF-8 任务, stdout 只接受单个原始 JSON. 参数可以跟在绝对路径后. 例如用 Python 适配器时传 Python 解释器绝对路径, 再传适配器的绝对路径. 不通过 shell, 不接受 PR 指定程序. 空目录不是沙箱; 由操作者保证新会话、只读隔离以及不向审稿模型提供 GitHub 凭据. 一次只运行一个接收者. 不常驻、不调用默认模型、不赋予发布权限.

- Desk 只在协作页同步时对已授权的 PR 更新队列. 草稿只可单次预检. 同一基线下只复审陈述、原件、引文或前提有变的条目, 包括实际导入的辅助源码与同稿分项所用证据. 只改题名无需重审. 合并时按所选命题核实原报告, 缺失、退修或已失效的报告须重新处理. 以目标分支的当前提交为准, 即使 PR 记录未变. 基线前进后旧确认失效, 跟随的任务按已选范围重新组包. 新增范围须重新选择. 通过 GitHub 每批读最多 48 个原件, 一次至多 480 个. 送审和核对复核等级按原件限额读取完整文本 (单件 8 MB, 合计 50 MB); 普通差异预览单件 2 MB, 合计 8 MB. 超出范围时按独立命题分批送审, 不截短复核原件.
- `IDLE` 表示当前没有要领取的包, `PENDING` 给出包和返回地址, `RETURNED` 表示已有报告, 再次调用不会重复审阅. 任务改变或取消时, 迟到结果为 `HISTORICAL`, 只留在旧版目录. 停止委托不强制中断正在运行的外部会话. 实际发生费用的调用由外部宿主决定, 先检查宿主原记录再恢复中断.
- 只有在相同提交和原件的本地项目中才可转入“委托审阅”核对原始报告. 远端自报、作者回帖、CI 通过均不升级数学复核状态. 宿主没有返回完整报告时保留未完成状态. 另行复核要保留真实来源, 不用旧结论补写回执.


## Integration

合并后只从目标仓实际提交回读. PR 的 head、合入提交和今天的主线可能是三个版本. Desk 的“本地与 GitHub”只读. 从已合并 PR 点“查看合入的结果”, 在“文件差异”和“命题复用”分别核对版本与研究依据. 目录、分支、提交及工作区状况须重查, 复制的 Agent 任务不是写入授权.

1. 在隔离副本核对共同起点和双方改动. 获准整合时才执行 Git 操作. 不覆盖暂存区或推送机器状态. 只把外部树当数据, 不运行其中提供的脚本.
2. [独立成果目录](topic-pr.md)直接用 Git 整合, 运行 modules 核对聚合视图, 不写总表. 仅旧清单发生并行追加时, 从可信插件 scripts 目录运行下面第一条命令. BASE、LEFT、RIGHT 是三个独立的项目目录. 输出是候选清单, 不写磁盘. 只合并稳定编号、完整绑定的新增研究稿及同一材料的阅读对象. 原件也要按原路径带入. 同编号异文、同路径异物、用途改变、撤回或缺前提停止自动整合. 另立修订并保留旧版, 不拼队列、批次或主线修订号.
3. 在整合副本检查候选清单及实际证明. 逐项核对使用条件和直接前提, 由整合人合并所需主题、引文、记号与依赖, 只同步已读的综述节. 合并综述正文与索引后[重建 GitHub 阅读版](living-research.md#github), 不手工拼接两份导出稿. README 只在结论、边界或入口变化时更新. 有权限才提 PR、合并或同步本地. 不在用户工作区自动执行.
4. 合入后在实际主线重新运行后两条命令, 确认原件、依赖、下游、复核附录和综述提示. 局部结果不提升为整项. 外部假设随用途传递. 更正、反驳、争议或依据失效先暂停下游引用. 研究稿可用于探索, 不冒充正式依据. 需要时按现有资产索引收录, 不从 GitHub 合并推断独审、Lean 或正式入库.

```text
python merged_results.py --combine BASE LEFT RIGHT
python merged_results.py --project MAIN --search 关键词
python merged_results.py --project MAIN --claim ID
```
