# 从阶段报告到完整证明: 一次盲接管

2026-12-12 · workflow 2.2.0 与 rigorous 2.1.1 · [使用方法](../plugins/math-research-workflow/README.md#交给另一位研究者) · [当前流程](pipeline-full-flow.md)

读者只拿到一份离散 Hardy 不等式的阶段材料, 没有历史对话. 他需要找出原问题、
核对可复用结论、定位缺口并实际往前做. 这是交付方式的测试, 不作数学新颖性判断.

## 亲自试一次

在 [workflow 插件目录](../plugins/math-research-workflow/) 运行第一条命令, 从
`partial/report.pdf` 开始. 想先自己研究时, 不要预读第二份材料. 输出路径需要尚不存在.
需要 Python 3.10+、XeLaTeX、ctex 与 Fandol. 不编译时去掉 `--pdf`, 直接读 TeX.

```text
python scripts/deliver.py --project assets/handoff --brief brief.json --out partial --pdf
python scripts/deliver.py --project assets/handoff --brief solved.json --out proved --pdf
```

[阶段选材](../plugins/math-research-workflow/assets/handoff/brief.json) 和
[成稿选材](../plugins/math-research-workflow/assets/handoff/solved.json) 引用
[同一原题](../plugins/math-research-workflow/assets/handoff/question.tex).
每个包都有独立入口、依赖图和可以再次作为项目输入的 `evidence/`.
生成器只读取显式选择, 不扫描全库. 既有 Blueprint 由协调者通过当前 gateway
查验后选材, 不是一次自动导入. 生成器检查结构而不裁定真伪.

## 新读者接到了什么

- **数学范围.** 正确区分全体长度的统一最优常数与某个有限长度取等. 找到
  [上界证明](../plugins/math-research-workflow/assets/handoff/upper.tex)、
  [直接截断的障碍](../plugins/math-research-workflow/assets/handoff/endpoint.tex)
  和有限样本. 没把样本当成最优性依据.
- **下一步.** 读者自行把试探序列换成 $x_j=j^{-1/2}-(n+1)^{-1/2}$.
  平移保持差分且满足端点, 从而得到[匹配下界](../plugins/math-research-workflow/assets/handoff/sharp.tex).
  他还补出了[余项恒等式](../plugins/math-research-workflow/assets/handoff/remainder.tex),
  说明非零有限序列不能取等. 这些不在最初收到的包内.
- **读者指出的歧义.** 原图把失败构造与数学前提都画成通往目标的虚线.
  现用 `related` 明标“参考”, 而 `needs` 保留真正的推导关系.
  盲接管发生在改图之前. 改图后两份阶段 TeX 内容不变.
- **成稿复核.** 新会话只读原题、正文与简报, 核对量词、端点、平方和、
  正分母和极限. 首读通过, 建议把机械的依赖编号改成数学连接.
  修订后另一新会话审读定稿通过. 两次均为模型非形式化审读, 没有转为
  Lean、人工或 Blueprint 验收.

## 轻量化的实际边界

两个日常入口从 2,192 + 2,233 变为 1,843 + 1,500 字节. 下面六次均为
GPT-6.3 Astra, xhigh, 新上下文. 指定本地隔离安装版或只给独立材料.

| 任务 | 观察 | 单轮秒数 |
| --- | --- | ---: |
| 临时提问 | 只读取 workflow 入口, 用 $2x-1$ 给出反例 | 12.533 |
| 阶段材料盲接管 | 恢复原题、缺口并补证 | 67.983 |
| 整稿初读 | 数学通过, 指出衔接问题 | 46.216 |
| 定稿复核 | 新上下文, 未发现数学缺陷 | 19.328 |
| 单项交付, 初版 | 读入口、交付指引、扩展格式、样例与生成器, 共 20,966 字节 | 36.994 |
| 单项交付, 短示例版 | 读入口与交付指引, 共 4,059 字节, 另查 CLI 帮助 | 39.482 |

最后两次使用相同的逐参数尾估计题面和移动尖峰反例, 只要求交源码. 都正确选择
否定结论, 直接引用两个原始 TeX 文件, 交出可读的正文与地图. 插件文件字节按
`Get-Content` 实际读取对象统计, 不含数学输入、命令帮助、系统上下文或输出.
时间来自线程 `durationMs`. 单次观察支持减轻读入负担, 不支持稳定提速或用量降幅.

## 设计依据

[OpenAI 单位距离论文第 3 页](https://cdn.openai.com/pdf/74c24085-19b0-4534-9c90-465b8e29ad73/unit-distance-proof.pdf#page=3)
启发精确保留题面和结题条件. [Danus `2.7](https://arxiv.org/html/2607.06447v2#S2.SS7)
与[报告写作规则](https://github.com/frenzymath/Danus/blob/6d92e8d415933ca2ef52fd1a4da73fdfcd418f1c/agents/skills/human-summary/REPORT_WRITER_PROMPT.md)
启发分开交付进度与正文, 复核重排后的证明. 这里采用局部选材与按需渲染,
不增加常驻服务、强制多代理循环或另一套事实存储.
