# 完整科学快照

`snapshot.tar.zst`含11个运行及相关共享/固定源码的精选科学文件，未压缩约1.6GB；`terminal-failures.tar.gz`补齐5份原终态失败记录。每个文件和每个压缩归档均有SHA256，见本目录manifest及`provenance/`。

使用`python tools/unpack_snapshot.py`解包为`snapshot/`，再运行文件核验和原协议离线重建。压缩只改变Git存储方式，不改科学文件字节。模型权重、数据库、虚拟环境、缓存和批量API轨迹不包含在内，范围见根README及导出报告。
