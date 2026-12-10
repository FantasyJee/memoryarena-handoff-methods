# V5.1b-meeting：27B初稿的双方去噪

方向为Qwen3.5-4B→Qwen3.5-27B，边界为原实验的`floor(N/2)`。27B读取保留前缀生成逐Session初始去噪轨迹T；27B接手者提出问题、4B来源模型回答，27B最终形成依赖/状态Delta。接手Actor使用T＋Delta，完整Raw留作审计。

主代码在下面两套运行各自的`official-alignment/src/`：

可直接浏览[首批去噪Prompt/schema](original/first/v5_handoff_protocol.py)、[首批阶段逻辑](original/first/v5_handoff_state.py)和[新增批次的原上下文呈现](original/extension/v51_runtime.py)；完整依赖和逐分支证据解包后查看。

- `175-handoff-v5-summary-delta-v51b-cohort5`：四任务各5条，20条。
- `175-handoff-v5-summary-delta-v51b-extension-cohort5`：新增各5条，20条。

两个批次合并为原40条V5.1b参考。原字段`transfer=meeting_delta_v51`不因目录名有`v51b`而更名。关键文件为`v5_handoff_protocol.py`（Prompt/schema）、`v5_handoff_state.py`（阶段重建）、`v51_runtime.py`（T＋Delta呈现和核验），以及`v51_cohort.py`和原调度/评分入口。

每个分支的`receiver-edit/`保留source-context、T、full-proposal、working-context、原阶段请求/响应及结果账目；问答可能来自合法的精确复用阶段，不能把导入调用算成新推理或成本0。

另收录`181-forward-v51b-raw-tradeoff-20261125`：同一方法在181的多切点实验。该批重新生成来源轨迹，不能仅凭相同题号把它与旧175的40条当作完全同源对照；完成/未完成条件以本次快照为准。

旧版27B单方去噪是移除本方法终端Delta的配对消融，见[说明](../summary-only-27b/README.md)。这里不将后来的4B初稿V6.3或来源优先版本混作原V5.1b。
