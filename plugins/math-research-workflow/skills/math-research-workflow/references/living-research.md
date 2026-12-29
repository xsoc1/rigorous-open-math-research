# 长期研究: 只在结论发生变化时更新

Choose the mathematics freely. On first real reading, write a reader's survey.
When a result, obstacle or source changes the argument, edit just the affected
sections and record the new frontier. Combine useful arguments into complete
proofs. The JSON below is optional for exploration; use it for MathDesk delivery.

## 先给读者一篇文章

开题查到实质内容后从 `docs/living-survey.md` 开始. [模块化协作](topic-pr.md)时新节独立存放, 仅整合人统一生成阅读版. Git 仓库的 README 链到[生成的阅读版](#github).
已有项目从现有数学原件整合, 不把任务历史或开题检索记录改名充数.
首行 `# 题目`, 以下按数学逻辑安排互不重名的 `## 节标题`. 篇首可作摘要.
以原题、最强已知结论和本文贡献区分文献与本项目, 解释关键论证和未解障碍.
专题的完整证明另存原件. 在使用处链接, 例如:

```md
# 环图上的谱隙

对 $n\ge 3$ 的无权环图, 谱隙随 $n$ 趋于无穷而趋于零.

## 精确公式

取组合拉普拉斯算子 [$L$](#sym-L). 由[离散 Fourier 模态](#claim-L1)
构成特征基, 可从全部频率选出最小的正特征值. 计算见[谱隙公式](#topic-cycle).
正交性的依据见[单位根求和](#ref-modes).
```

命题链接用真实 ID. 符号首次出现就解释, 附录 A 统一定义、参数依赖、范围和不同文献的约定.
附录 B 按实际 `#ref-` 引用列出题录. 原文要给作者、题名、版本、定理号或页节, 代码给固定提交和位置.
短文没有相应条目就省略该附录. 不引入额外证明结论; 新桥接引理和合并后的较强命题另写证明、随即核验.

## 保存时只传变化

在插件根运行, 或把 `python scripts/math_harness.py` 换成便携版的 `mathdesk.cmd`:

```sh
python scripts/math_harness.py brief --project P
python scripts/math_harness.py research --project P --show
python scripts/math_harness.py research --project P --input change.json
```

省略 --input 直接读 UTF-8 标准输入. 下例假定已登记对应命题及原件:

```json
{
  "main":["T1","C1"],
  "frontier":["Q2"],
  "topics":{"cycle":{"title":"谱隙的精确值","claims":["T1","L1"],"path":"proofs/spectrum.md"}},
  "symbols":{"L":{"name":"$L$","meaning":"组合拉普拉斯矩阵 $D-A$, 不作归一化."}},
  "sources":{"modes":{"title":"单位根求和","path":"proofs/modes.md","claims":["L1"],"impact":"仅用于正交性.","status":"read","version":"内置阅读示例","locator":"正交性计算"}},
  "sync":"*"
}
```

- `main` 与 `frontier` 分别替换整份选择. 主线含其前提, 前沿标记仍缺的具体命题;
  用 state/claims.json 的 text、gap、needs、links 表达数学内容. 重要旁支保留在全部视图.
  路线与反例[随命题登记](topic-pr.md#可核验的拆题), 不抄进研究索引. 在实际论证处链接路线或反例本身, 同步该节后也会跟踪对应目标、条件与实例的版本.
  不标完成比例. 没有选择时全图仍可用.
- 其余三组按键替换整条, 不传的保留. 可传 `base` 对照 research 的 revision.
  传 null 移除误选的索引项, 不删原件; 有依赖的引文保留. 路径相对项目根.
  专题以完整陈述和论证起首, 链接所用引理、保留原稿. 失败路线只记值得保存的障碍,
  在对应专题同时给 `obstacle` 和 `revisit` (重访条件). 旁支结论不必强行串入主线.
- 本地来源可用已有材料的 `path` 带出标题、关联和用途; 新路径随保存关联.
  网络原件用 `url`, 可并附阅读笔记的 path. 资料关联不产生证明依赖.
- 首次通读后 `"sync":"*"`. 日常改完并核对某节只传 `{"sync":["精确公式"]}`.
  不要自动全量确认. 正文、所引命题及其前提、证明文件、记号、资料修订或风险会触发
  `brief.research.revisit` 和阅读页提示. 调整主线或前沿时复查篇首. 本地文件用大小和修改
  时间兼容旧留稿; 新同步节按原件内容比对. 变化提醒不是数学验收. 没有锚点的散文需作者自己复查.
- 当前正文与 `state/research.json` 一同随项目交付. 局部编校会留下当时的全文及附录,
  不替换原证明或继承验收. 本机历史在 `.research-state/surveys/`, 跨机保留需另备份或使用 Git.
  读旧版时不把最新证明冒充历史证据.

## GitHub

**落盘时分流, 不等发布再清仓.** 命题、证明、必要的复现输入、复核依据、可公开的
文献导读、索引与综述一起维护. 临时计算、整包副本、个人日志和不可转发的原文留在
`research/work/local/` 或仓外. 公开索引引用可分享的导读及原文出处, 不填本机缓存路径.
已有的证据绑定保持原位, 不能搬走唯一原件或把私有证据删掉来消除告警.

- Git 项目开题和 `research` 保存自动维护根目录的 .gitignore, 只补专用本机目录.
  其他确定私有的未跟踪文件随存随补, 如
  `python scripts/math_harness.py research --project P --local-only "cache/run 1.log"`.
  不传目录或通配符. 已跟踪的私密内容另行处置, 不自动撤销跟踪. 不按后缀、年代或
  大目录忽略可能有用的稿件、Lean 源码和回执.
- 正常同步即从同一份正文和索引生成 `docs/survey-github.md`. 命题和专题指向原件,
  记号及实引文献链接到文末. 首次生成后把 README 的综述入口指向它. 只改源文和索引.
  看 `research.github`: `current` 表示本地已生成, `no_survey` 还没有正文.
  `revisit` 只复查受影响节; `blocked` 先处理提示的本机、忽略或失效路径.
  两者都保留旧版, 暂不交付. `compare` 表示已有手写页, 在 .research-state/ 留下
  按 docs/ 相对路径生成的候选. 先对照合并人工内容到源文或导航并保留旧版, 再用候选接管.
  只重建阅读版用 `python scripts/math_harness.py research --project P --github`, 不会确认任何节.
- **获准提交或推送时**才检查 `git status --short -uall` 与暂存差异. 按路径选择,
  核实分享权限及脱敏, 从独立检出或暂存树验证 README、综述及命题所需原件和复核范围.
  可在本机生成不表示目标文件都已入 Git. 不整库暂存, 不自动提交、推送或改变复核等级.

## 外部进展

遇到新问题、接续长任务、关键障碍、重大成果或用户线索时, 对照已有调查补盲.
同时看旧库的新提交、勘误、反例以及可能迁移的邻域方法. 方法不限于本地匹配.
没有日报时直接按现有调研渠道查原文. 不把敏感题目发给第三方.

```sh
python scripts/math_harness.py intake --project P --project Q --feed stories.js --since 2026-12-01
python scripts/math_harness.py intake --project P --feed digest.sqlite3 --query "spectral gap" --save
```

MathDesk 单文件版内置公开 math-frontier-digest, 仅供 Agent 本机匹配. brief 自动匹配近三日,
intake 默认查本机全库. 指定 `--query` 时，`leads` 返回标题或正文含该短语的未收录线索，`related` 单列项目推荐；`--save` 不保存推荐项。 显式 --feed 优先于 MATH_RESEARCH_FEED, 再用内置或更新后的公开副本.
获准联网调研时用 intake --project P --refresh, 必要时更新一次固定公开地址的副本 (缓存一天).
查询和项目不出机. 更新失败看 warning, 仍可查已有副本. 有显式来源或环境覆盖时不请求网络.
独立插件没有副本时仍用 --feed. 候选不进入读者页面, 核实后再登记正式引用.

只传获准互查的项目. 支持数学日报公开 stories.js (按 JSON 读, 不运行)、可信本机日报
digest.sqlite3 (报道、候选及资料池) 或 JSON 数组, 每项有 date、title、url, 可附 text、version.
从目标、主线、未解步骤、方法和旧障碍提取中英文词组, 按词组重合找候选. 相似不保证相关.
来源日期只是收录线索. 可在宿主**进程**设置 `MATH_RESEARCH_FEED`, 使 CLI brief 只读匹配近三日,
不由项目指定外部路径. 跨越较长停顿用 --since 覆盖缺失日期. 没有定时器, 不加 --refresh 时不联网.

默认只读. --save 把新线索放在各自的 .research-state/intake.json, 不写入引文及证明;
按地址和版本或档期键去重. 复查后向 sources 写入该项 `lead` (取候选 key) 和判断:
lead 待核, read 已读, used 已用, disputed 有争议, dismissed 不采纳.
核实原文后说明假设及适用边界、改变哪一步. 仅在实际使用时将直接使用者列入 `depends`
(须在 claims 中). 若误用或撤回, 先记 disputed, 沿 depends 与直接前提追查 affected,
暂停相关引用并独立复核. 其他只作启发的关联不传播. 版本替换另存新键, 不抹除旧版.
新文献若已解题, 报告精确覆盖和剩余差距. 不擅自扩大目标, 不把搜索命中当作外引公理资格.
