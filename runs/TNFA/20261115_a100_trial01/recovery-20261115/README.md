# 2026-11-15 产物恢复核验

## 已验证
- CLI 和服务端均为 v0.43.1，trisol doctor healthy=true。
- 下载已有 poreva-open-2026-placeholder:1 成功：2 文件、0 失败。这是连接测试，不是设计产物。
- 原任务历史日志已保存为 history.log。
- 平台 gpu_mem_used 曲线已保存为 platform-gpu-memory.json：132 点，查询步长30秒，采样峰值37398 MiB。此曲线不是任务原始5秒采样CSV。
- 原始输出仍能列出，但没有可下载检查点，也没有输出模型版本。
- 最小目录扫描（trial-artifacts/designs/Trajectory 下 Clashing，atomic，深度1）已结束失败：checkpoint scan failed; contact platform support if the problem persists。
- 旧任务无 Running pod，exec 无法进入，不是本地连接失败。
- 本轮没有启动计算任务。

## 官方参考
- https://dptechnology.feishu.cn/wiki/Om06wat7FiD0hNkJijWc2BFtnkd （训练任务失败后，产物怎么办？ revision 5）
- https://dptechnology.feishu.cn/wiki/SgRDwwQN3iFq8sk2uWZcdcTpnCd （2.6 训练 revision 79）
- https://dptechnology.feishu.cn/wiki/BEbgwRpjriWMXPkEptqcbvMdnzf （日志与 Web Shell revision 18）

官方支持子目录重扫归档后下载；整包手工恢复可请平台介入。重扫不会延长保留期限。
当前结论：现有凭据下的自助归档恢复失败，需要平台修复扫描/读取链路，或按文档路线C恢复为可下载版本。
