# 通用检查点与下载校验（2026-11-15）

只运行了本地确定性数值测试，并重新下载了已经就绪的检查点。没有提交新任务，没有运行蛋白设计。

- `resume-test-report.json`：`all_passed=true`。覆盖基线、跨进程恢复、写检查点时终止、损坏文件、不兼容配置、不重复已完成阶段。
- `existing-checkpoint-verification.json`：旧检查点下载与清单一致。
- `existing-model-verification.json`：自动输出模型不是完整输出树，校验失败被保留。
- `redownload-checkpoint/` 与 `redownload-checkpoint-verification.json`：检查点 `2121949110280916992` 再次下载，6 个文件 SHA-256 全部一致。
- 操作说明：`docs/reliability/阶段保存与断点续跑.md`。

结束时没有活跃训练任务。探测任务 `2121945849859674112` 的 `total_cost_minor` 为 200。旧任务 `2121911823786577920` 的检查点扫描仍然失败。
