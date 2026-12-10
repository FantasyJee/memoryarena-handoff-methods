# Raw：原生历史交接

Raw保留交接边界之前的原生消息、reasoning及工具观测，接手模型继续相同链的后缀；不运行去噪或会议阶段。no-swap（`transfer=none`）是来源参考，不能将其当作Raw交接。

可直接浏览[原生历史协议](original/181-repeat/paper_v5_protocol.py)、[任务交接hook](original/181-repeat/paper_v5_hook.py)和[Raw批次汇总](original/181-repeat/raw_cohort.py)。完整原执行入口和数据依赖在归档中。

主要历史运行：

- `181-paper-swap50-v5-cohort5`与`181-paper-swap50-v5-cohort10-extension`：原两个方向的Raw及对应no-swap来源，合并各任务10条。
- `181-raw27b-to4b-repeat-cohort10-20261122`：反向27B→4B的181复测。
- `175-raw27b-to4b-repeat-matched38-20261124`：与已完成解释版meeting匹配的38条，127个后缀Session；保留恢复和失败偏差记录。
- `175-raw-teachback-v2b-*`里的Raw是引用181的历史基线，**不是又在175生成一份Raw**。
- `181-forward-v51b-raw-tradeoff-20261125`包含多切点正向Raw，须按具体切点识别。

原实现由`paper_v5_protocol.py`、`paper_v5_hook.py`、`paper_gateway.py`等共同控制，正式入口和官方评分脚本保留在共享及各run自己的`official-alignment/`。预算、Memory隔离、工具路由和模板必须按该批冻结配置处理。

Raw跨服务器复测分数不同并不直接证明会议方法或硬件造成差异；先核来源、首后缀输入、缓存、实际返回与恢复记录。导出保留`native-first-suffix-input.json`、`outcome.json`和协议检查；大批HTTP轨迹留在原存储，不进入本仓库。
