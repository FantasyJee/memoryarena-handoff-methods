# V2b-meeting：Raw上的来源指导

方向为Qwen3.5-27B→Qwen3.5-4B。4B接手者从原前缀提出最多3个问题，27B来源模型根据同一前缀回答；不接触未来任务、隐藏答案、Judge或额外任务工具。允许零问题，此时合法路径可保持完整Raw。

可直接浏览[pilot原Prompt与协议](original/pilot/teachback_protocol.py)、[扩展批原Prompt与协议](original/extension/teachback_protocol.py)、[运行与核验](original/extension/teachback_runtime.py)和[生成失败证据规则](original/extension/teachback_failures.py)。

两种协议分别保留：

- `understanding_v2_plain_meeting`：解释版。接手输入为完整Raw＋带原文引用的来源回答指导。
- `understanding_v2_card_meeting`：执行卡＋一次复述确认版。27B草拟执行卡，4B复述应用，27B核查并生成最终卡；Actor只收到Raw＋最终指导。

二者阶段数与总调用成本不同。执行卡/引文格式通过只证明结构及出处，不证明语义正确。

原运行`175-raw-teachback-v2b-pilot`为4条链；`175-raw-teachback-v2b-cohort10-extension`增加36条。各run自己的`teachback_protocol.py`保存实际Prompt/schema与确定性呈现，`teachback_runtime.py`保存重建逻辑；`teachback_failures.py`和最终报告保存合法生成失败，不补零或按成绩重抽。

原manifest还包含两个self对照。本次选取meeting、来源和Raw；self条件未作为本仓库核心分支导出，但原完整manifest、代码及汇总报告保留其历史背景。

`181-v2b-plain-meeting-replay-20261125`是在181复测解释版的38条批次。历史恢复有未返回调用/成本与重启限制，见原`execution-deviations.json`及`paired-server-comparison.json`，不可视为原175结果的无差别复制。
