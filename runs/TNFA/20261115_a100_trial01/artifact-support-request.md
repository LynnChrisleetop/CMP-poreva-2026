# 待用户发送：失败任务现有输出无法归档下载

任务ID：2121911823786577920
团队：pygmalion；集群：w1

请优先修复此任务的 checkpoint 扫描/归档，并保留源输出。无需重新运行计算。
CLI和服务端均为v0.43.1，doctor健康；已有模型下载成功，可排除开发机一般下载不通。
原输出可通过 train output ls 列出。完整 trial-artifacts（COMPLETE marker）、designs 子目录（atomic），以及最小 Clashing 单文件目录（atomic）均扫描失败。
最新规则：scan-path=trial-artifacts/designs/Trajectory，prefix=Clashing，scan-depth=1，atomic。
最终状态：checkpoint_rescan_pending=false；checkpoint scan failed; contact platform support if the problem persists。检查点数=0。

希望恢复全部 trial-artifacts 文件，包括原始结果、图、CSV、日志及manifest。若自助归档无法修复，请按官方《训练任务失败后，产物怎么办？》路线C协助手工导出；目标模型/版本与血缘要求可在实施前确认。
https://dptechnology.feishu.cn/wiki/Om06wat7FiD0hNkJijWc2BFtnkd

平台报告普通保留期限：北京时间2026-11-22 19:32:20。
平台报告紧急清理时间：北京时间2026-11-16 19:32:20。请优先保留数据；重扫不会延长期限。

本草稿尚未发送。
