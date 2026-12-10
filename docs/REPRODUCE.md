# 复现与核验

## 静态核验（不需要GPU或凭据）

```bash
python -m pip install -r requirements-audit.txt
python tools/unpack_snapshot.py
python tools/verify_archive.py --output provenance/validation.json
python tools/replay_handoffs.py --output provenance/handoff-replay.json
```

完整科学快照以压缩归档保留，先解包再核验。tiktoken首次使用还需要准备`o200k_base`编码资产（按其内容hash缓存）；此后可离线重建。文件核验逐份检查来源SHA、条件身份及凭据模式；交接重放按run分进程载入其原协议，逐份核对保存的请求和返回，重建T＋Delta、去掉Delta的T、V2b plain/card实际工作上下文。它不重新调用任何模型、Judge或任务工具。

首批20条V5.1b的该run只保存已物化T/Delta，`result.calls=[]`，因此本地核验范围为原产物到Actor上下文的精确投影；不能宣称在该目录重放了不存在的付费阶段记录。对应原呈现函数从配对Summary-only运行保留的原代码读取。其余有阶段记录的条件逐份核请求/响应。原3份V2b生成失败也按同一协议重建，另外2份tradeoff生成失败保留原证据，本次不做新的完整tradeoff阶段重放。

## 重新进行完整实验

1. 使用Linux新工作目录。保留仓库中的原始快照，复制后才做路径适配；不要直接启动快照里的旧controller、supervisor或watchdog。
2. 按各run的`manifest.json`、`service-cohort.json`、`model-provenance.json`和`official-alignment/requirements/`准备原软件、模型、模板和官方环境。原MemoryArena源码在`runs/181-official-validation-20261108/upstream/`；商品/旅行数据库、索引和模型权重不随Git分发。
3. 把`/data1/TY/new-model-old-habits`及旧181/175挂载别名映射到新的项目路径，`/data3/...`映射到新模型与runtime目录；将服务地址/端口改为自己的隔离资源。原路径、旧PID、model-gate和passed记录都不是新执行环境的准入证据。
4. 在仓库外配置自己的Judge凭据。原`judge_env_file`只保留文件路径，实际env文件不收录。不要把凭据写入Git。
5. 明确新实验的范围，重建新manifest/state并默认暂停。只纳入`catalog/jobs/`实际选取的条件；原manifest中的非请求self或旧paper Summary不能误派发。
6. 冻结完整数据、依赖、原生模板及新配置，运行原数据排除/样本/首输入/1与8-token硬预算/服务路由等门禁。旧门禁只能作为原历史证据。
7. 获取专属计算资源并明确启动后，按原`official-entry.py`、handoff-only和task runner路径执行，再通过原官方评分和独立审计。不要修改评分、按成绩重抽、丢弃生成失败或把未知费用记0。

本仓库不提供一键自动启动服务器任务的命令。完整原样重放还依赖原存储中的大批API请求/响应、环境数据库和缓存资产；它们不在Git，不能宣称只clone仓库就能逐token重现历史分数。现有归档可以离线核对已保存的交接及指标，并为新隔离实验提供原实现、Prompt、样本、配置和版本依据。

## 保持方法身份

- V5.1b：27B初始T，4B来源回答，27B最终Delta；4B→27B。
- 旧版27B单方去噪：复用上述T，移除Delta；新增交接调用为0，原T成本仍需计入。
- V2b plain/card：27B→4B，完整Raw＋来源指导；零问题是合法分支。
- Raw：无额外交接模型阶段；no-swap来源不算Raw。

不同硬件、服务版本、数值缓存、原生历史或调度都可能影响复现；如更换，单独记录为新运行，不能覆盖原产物。
