# 结果与比较口径

分数来自原已保存的`outcome.json`、官方评分和最终汇总。本次不进行新的Actor、交接模型或Judge调用。`catalog/jobs/`区分是否有outcome或方法失败记录；存在文件不自动表示所有协议、语义和最终效果都已通过。

主要指标为原切点之后的后缀PS：每条链内部对后缀Session计算PS，每任务内链等权，再对四任务等权。不能以混池Session正确率替代原macro。Travel SPS和Shopping reward另列，不能与PS混为同一数值。

原40条旧版27B单方去噪宏PS为42.232142857%；配对原V5.1b-meeting为47.940476190%。这组方法共享来源前缀和初始T，对应报告为`175-handoff-v51b-summary-only-cohort10/delta-ablation-comparison.json`。原self对照在该报告保留为背景，不作为本次新增方法。

Raw包含两个方向、原批次和后续复测；V2b包含plain/card两个版本及181重放。不要从这些目录各取最高分拼成一个“Raw”或“meeting”结果。相同题号不保证同一来源native SHA，跨机/批次/缓存和恢复记录也限制因果解释。

V2b的一些方法生成失败没有后缀分数，必须保留完整eligible分母并单列失败。缺失结果不补0；只看已完成子集时注明范围。引用对应原`teachback-comparison.json`和`final-status.json`，不把目录命名中的cohort10解释为全部条件成功。

181多切点tradeoff是独立研究快照，其原manifest包含名义点、实际独立条件及复用关系；本次不将其与旧175的固定50%切点混算。停止/失败状态和未完成条件保留，不能当作完整终态成绩。

原报告的“Summary”名称作为历史文件内容保留；本仓库新说明使用去噪。统计差异并不认证机制语义正确，也不代表多次重复采样后的稳定结论。
