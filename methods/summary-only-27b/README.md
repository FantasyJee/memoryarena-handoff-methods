# 接手者单方去噪（旧版27B / Summary-only）

精确历史标识为`summary_only_v51`，运行目录为`175-handoff-v51b-summary-only-cohort10`。方向为4B→27B；去噪初稿由27B生成。

可直接浏览[原消融实现](original/main/summary_only_runtime.py)、[原上下文呈现](original/main/v51_runtime.py)和[原27B去噪Prompt/schema](original/main/v5_handoff_protocol.py)。

本消融复用原V5.1b-meeting的初始去噪轨迹T，**只移除末尾`V5.1 HANDOFF DELTA`，其余实际输入保持配对**。它没有重新生成T，也没有Q/A或Delta推理。原T的生成成本属于方法准备成本，不能因为此次复用而记作方法总成本0。

完整40条任务链、132个后缀Session。Math/Physics/Travel/Shopping各10条，原最终审计核过40个实际首后缀输入、来源前缀和T一致性。

关键文件：

- `official-alignment/src/summary_only_runtime.py`：从配对原产物重建并移除终端Delta。
- `official-alignment/src/summary_only_cohort.py`、`summary_only_audit.py`：汇总与审计。
- 同目录`v51_runtime.py`及`v5_handoff_protocol.py`：继承的T布局、原去噪Prompt/schema。
- `receiver-edit/{source-context,summary,working-context,result,patch-validation}.json`：每条实际交接证据。
- `delta-ablation-comparison.json`及`reports/175-summary-only-cohort10-20261118/`：结果与原最终核验。

这里的旧版27B单方去噪不同于2026-12当前的`denoise_receiver`，也不同于新建的4B初稿单方去噪实验。本次不把这些后续版本纳入本方法。
