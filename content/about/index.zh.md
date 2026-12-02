---
title: "关于我"
description: "山东财经大学 · 金融工程"
comments: false
license: false
---

我是 Haha大王，山东财经大学金融工程专业。对机器学习、量化投资、数学建模和各类技术栈都很感兴趣。

这个博客最早只是用来放学习笔记，后来慢慢变成了一个固定的研究记录：读过的理论、复现过的研报、写过的代码、踩过的坑，都尽量整理成可以回头检查的页面。比起“展示成果”，我更希望它能说明一件事——一个结论是怎么被算出来、又被怎么验证的。

{{< title "教育背景" "blue" >}}

- **山东财经大学**
- 专业：金融工程
- 主要方向：机器学习、量化投资、数学建模、价格行为主观交易

{{< title "研究主线" "green" >}}

**多因子与因子复现。** 目前主要在做卖方多因子研报的独立复现：方正金工曹春晓团队的 15 个高频量价因子，以及华泰证券金工的 6 个大类因子（估值、动量、换手率、波动率、技术、历史分位数）。每个因子/大类都保留公式、数据口径、回测结果和与研报的差异，完整记录在[多因子研究]({{< relref "factor/_index.zh.md" >}})的「已有因子」里，代码和原始文档放在 [SellSide-Multifactor-Replication](https://github.com/jianglang740/SellSide-Multifactor-Replication)。

**数据工程。** 因子研究的第一步是把数据整理成可以直接计算的面板。我把一份 Tushare 口径的 A 股行情包重排成了 38.1 GiB 的 Hive 分区 Parquet，包含 36.5 亿行分钟线和 1,479 万行日线；保留未复权原价与逐行复权因子，并用 manifest、七项自检和回源逐值比对保证可复现。项目页在[A 股全量市场行情数据]({{< relref "projects/a股全量行情数据工程.md" >}})。

**策略与工程。** 技术栈这一块，我写完了 36 篇 Freqtrade 课程和 21 个策略（12 个自研、5 个第三方精选、4 个故意保留未来函数的反面教材），也整理过 BackTrader、CCXT、DuckDB + Parquet、MySQL、Streamlit、Docker、云服务器部署这些实际会用到的工具。比起背 API，我更关心一套策略从数据、回测到上线要跨过哪些坑。

**CTA 与交易复盘。** CTA 方向按宏观、趋势、截面动量、波动率、组合与资金管理、执行与监控六个方向维护研究框架。交易复盘则按交易日记录当天的判断、动作和情绪，这部分内容目前暂时不公开展示，但写作习惯一直保留着。

{{< title "代表项目" "indigo" >}}

- [卖方多因子研报复现]({{< relref "projects/卖方多因子研报复现.md" >}})：方正 15 个高频量价因子 + 华泰 6 大类因子，共用一套行情数据、回测框架和文档规范。
- [A 股全量市场行情数据]({{< relref "projects/a股全量行情数据工程.md" >}})：38.1 GiB、36.5 亿行分钟线的本地数据底座，含构建、校验与审计脚本。
- [个人量化研究博客]({{< relref "projects/个人量化研究博客.md" >}})：把写作、研究管理、书籍和成果展示放进同一套 Hugo 静态站点。

{{< title "技能栈" "green" >}}

- **编程语言**：Python（主力）、SQL
- **数据处理**：pandas、NumPy、PyArrow、DuckDB、Parquet
- **统计与回测**：statsmodels、SciPy、IC / RankIC、分层回测、Fama-MacBeth、GRS 检验
- **量化工具**：Freqtrade、BackTrader、CCXT、Streamlit
- **工程与部署**：MySQL、PyMySQL、Git、Docker、Linux 云服务器、GitHub Actions

{{< title "写作与内容" "orange" >}}

站点现在有 100 篇内容：73 篇技术长文、26 篇多因子研究笔记、1 篇 CTA 笔记，另有 6 本书和 3 个项目页。所有展示数字都由 Hugo 在构建时从真实页面计算，不手写“累计多少万字”；新写的正文图片尽量跟着页面包走，避免外链失效后静默变成破图。

写作上我尽量遵守两条：**公式和数据口径要能复算，结论和限制要一起写。** 所以你会看到不少“部分复现”“这个子因子没查清”“样本只有 60 个月”之类的段落——它们不是装饰，是以后回头检查时的线索。

{{< title "经历时间线" "indigo" >}}

{{< timeline >}}
{{< timeline-item date="2026" >}}整理 A 股全量行情数据：38.1 GiB Parquet、36.5 亿行分钟线，完成构建、校验与审计脚本{{< /timeline-item >}}
{{< timeline-item date="2026" >}}复现方正金工 15 个高频量价因子：12 个完整、3 个部分，记录公式、口径与差异{{< /timeline-item >}}
{{< timeline-item date="2026" >}}复现华泰证券 6 大类因子：估值、动量、换手率、波动率、技术、历史分位数{{< /timeline-item >}}
{{< timeline-item date="2026" >}}搭建个人量化研究博客：多因子/CTA 仪表盘、书籍书架、统计首页与项目页{{< /timeline-item >}}
{{< timeline-item date="2026" >}}学习 Docker 与云服务器部署，把本地项目迁移到镜像化交付流程{{< /timeline-item >}}
{{< timeline-item date="2026" >}}系统整理机器学习算法、计量经济学与数学统计基础，沉淀为系列笔记{{< /timeline-item >}}
{{< /timeline >}}

{{< title "工作之外" "orange" >}}

- 读书、摄影、运动

{{< title "联系我" "purple" >}}

- **邮箱**：2018036661@qq.com
- **GitHub**：[jianglang740](https://github.com/jianglang740)

---

博客中涉及的量化策略、金融数据分析和回测内容仅用于学习与研究，不构成任何投资建议。市场有风险，投资需谨慎。
