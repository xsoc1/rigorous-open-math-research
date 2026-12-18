# 研究提示: 从疑点找入口

[中文版](../plugins/math-research-workflow/skills/math-research-workflow/references/research-hints.zh.md) · [English](../plugins/math-research-workflow/skills/math-research-workflow/references/research-hints.md) · [命令与离线面板](../plugins/math-research-workflow/skills/math-research-workflow/references/harness.md)

新项目的 `AGENTS.md` 只留一段入口, 引用仓库里的 `research_hints.md`. 没有技能、MCP 或面板也能读. 已有项目不必初始化或重写约定. 例如在工作流插件目录执行 `python scripts/math_harness.py hint reuse --lang zh`, 只取一条复用提示. 人可从离线手记打开“研究提示”.

| 当下的问题 | 选哪一节 |
| --- | --- |
| 还没论文, 从哪里找首发或质疑? | `survey`: 从[数学日报](https://xsoc1.github.io/math-frontier-digest/)或[仓库](https://github.com/xsoc1/math-frontier-digest)找人和原链, 回到相应版本. |
| 旧引理能直接搬来吗? | `reuse`: 找原证和失败记录, 区分逐点常数与统一界. |
| 半正定能推出这里的严格界吗? | `proof`: 试约束子空间中的非零核向量. |
| 间隙会不会被误差吞掉? | `compute`: 比较严格界、误差和未覆盖区域. |
| 两版为何冲突? | `correct`: 定位首个变动的前提和受影响的结论. |
| 形式化登记证明的是原题吗? | `lean`: 从实际声明追到闭包与复核依据. |
| 没有回信要重跑吗? | `resume`: 用原请求查产物和回执, 从缺的一步继续. |
| 接手人先看什么? | `handoff`: 结论、依据、核到的位置与关键分歧. |

这些问题不是八道关卡. 提示按需取用, 不改变项目的证据标准. 先留下能复核的结论, 仅对可能改变判断的疑点继续调查.

## 从试验到采用

此前的只读对照使用较长的固定清单. 新版改为短入口和按需查阅, 不是原对照的被测文本. 2026-12-16 在两个新仓用 Step 5 和 GPT-6.3 Astra 做本地检索与交接试验. 两者在同一份日报索引中定位到同一固定提交, 都写出五行交接, 未把索引当作已验证证明. 此次明确要求使用指引, 只检验可用性, 不估计自发采用率或研究增益.
