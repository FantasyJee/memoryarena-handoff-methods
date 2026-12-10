# MemoryArena：四套交接方法与历史实验归档

整理范围为 **181、175 与原188共享存储上的 Qwen3.5 实验**，收录 V5.1b-meeting、Raw、V2b-meeting，以及接手者单方去噪（旧版27B，原标识 `Summary-only`）。导出日期为2026-12-10。原188存储现通过192.168.2.88访问；181和175的历史路径是同一存储的别名，不是三个独立结果副本。

这是一份保留来源、版本及结果证据的静态归档。代码、Prompt、schema、配置和科学产物保留原字节；不会因整理而重新运行模型或Judge，也不会自动恢复服务器实验。

## 四套方法

- [V5.1b-meeting](methods/v51b-meeting/README.md)：4B→27B。27B生成初始去噪轨迹T，再经提问、4B来源回答和27B最终Delta修订；接手输入为T＋Delta。
- [Raw](methods/raw/README.md)：在固定交接边界传递原生历史，保留原始消息与工具观测，不增加去噪或会议指导；分别保存两个方向和服务器复测批次。
- [V2b-meeting](methods/v2b-meeting/README.md)：27B→4B。在完整Raw上追加指导，包含解释版plain meeting和执行卡＋复述版card meeting；两者必须分别识别。
- [旧版27B单方去噪](methods/summary-only-27b/README.md)：4B→27B。精确复用对应V5.1b的27B初始T，只移除终端Delta，不新增去噪、Q/A或Delta调用。

`summary`等历史字段、原Prompt标题和文件名保留，以便核对原记录；面向用户的方法说明统一使用“去噪”。这里的名称不表示语义错误已经全部清除。

## 使用

```bash
git clone https://github.com/FantasyJee/memoryarena-handoff-methods.git
cd memoryarena-handoff-methods
python -m pip install -r requirements-audit.txt
python tools/unpack_snapshot.py
python tools/verify_archive.py
python tools/replay_handoffs.py
```

完整约2.2万份科学文件存放于`archives/`的SHA校验压缩归档，解包后为下面的`snapshot/`结构；约1.6GB未压缩内容没有逐文件重复写进Git。四套方法的关键原代码在`methods/*/original/`可直接浏览。`verify_archive.py`校验导出文件SHA和凭据模式；`replay_handoffs.py`使用各运行自己的原协议函数，重放保存的交接请求/响应并重建Actor实际上下文，**不连接模型、不重新评分**。方法生成失败会单独重建核验，不能补0或伪造成功。

重新进行完整模型实验，还需要原模型、官方任务环境/数据库、软件锁、自己的Judge凭据与重新生成的环境门禁，见[复现说明](docs/REPRODUCE.md)。静态重建通过不等于完整任务重新跑过，也不认证指导内容的语义真伪。

## 导航

- [运行清单](catalog/runs.json)：原manifest条件数、实际收录条件及结果覆盖。
- `catalog/jobs/`：逐任务链、方向、切点、transfer、结果路径。**原manifest保留完整内容；本次实际导出范围以该目录为准**。
- `snapshot/project/official-alignment/`：共享入口、原生历史与推理预算、官方环境及排除规则。
- `snapshot/project/runs/<run-id>/official-alignment/`：每个历史运行自己的生效代码，不以共享最新版替换旧版。
- `snapshot/project/runs/<run-id>/branches/`：所选条件的配置、任务输入、结果/协议检查、首次后缀输入与`receiver-edit`交接证据。
- `reports/`：已保存的汇总、成本、配对及最终核验报告，保留批次含义。
- [服务器与路径](docs/SOURCES.md)、[结果口径](docs/RESULTS.md)、[外部资产与许可](THIRD_PARTY.md)。
- [来源文件SHA](provenance/source-manifest.json)、[导出报告](provenance/export-report.json)、`provenance/validation.json`及`provenance/handoff-replay.json`。

未将权重、虚拟环境、数据库、缓存、凭据、批量Actor/Judge HTTP轨迹、重复逐Session历史和运行日志放入Git。已保存的交接阶段请求/响应、实际输入、汇总结果与失败证据按目录保留；因此这不是全量服务器磁盘备份。

不同批次的同一题号不一定使用同一来源轨迹；175/181硬件和缓存也不完全相同。比较时按来源native SHA、样本、切点、版本和预算配对，不能把所有历史结果合并为一次严格消融。
