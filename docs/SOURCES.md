# 服务器与来源

2026-12-10清点时分别连接了181、175及原188存储主机，读取了挂载和项目目录信息。原188现地址为192.168.2.88，主机名fineserver，项目物理路径为`/data1/TY/new-model-old-habits`。计算主机上的路径是存储别名。

- 181：历史`/home/server/TY-storage188-data1`和`data3`仍显示旧NFS地址。新`/home/server/TY-storage88-data1`、`data3`及`/workspace/TY`为SSHFS。整理时不沿旧NFS读取。
- 175：历史`/workspace/TY/nmoh-storage188-data1`和`data3`显示旧NFS地址。为避免新增阻塞，本次直接从88的物理路径导出共享科学文件。
- 188/88：作为文件物理来源读取各run自己的代码、配置和结果。科学文件和结果不修改；临时导出文件写到该主机`/tmp`。

导出器逐组件解析历史symlink，把旧挂载前缀映射到物理`/data1`或`/data3`。导出到归档时保留逻辑run路径，`provenance/source-manifest.json`同时记录逻辑source_path、实际resolved_source_path、字节数和SHA256。一个导入分支的真实文件可能来自更早的run，这些来源不能抹去。

归档保留原绝对路径作为历史证据；这些路径不表示当前都可直接使用。仓库不包含SSH密钥、服务器登录凭据、Judge env文件或模型服务认证资料。

本次仅整理用户指定的四套旧方法，不启动、停止、恢复或干预其他正在准备/运行的实验。新4B单方去噪、V6.3、SWE、远程API模型实验均不作为本次方法范围。
