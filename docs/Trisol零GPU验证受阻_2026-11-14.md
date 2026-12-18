# Trisol 零 GPU 验证受阻

任务 2121555786806075392，名称 poreva-image-cpu-audit-20261114。提交明确设置 --gpu-count 0 --gpus-per-node 0 --nodes 1；预检接受，但提交响应 resources.gpu_count=1，GPU 型号 A100。发现后立即停止，最终状态 canceled，没有记录 Pod，未执行 CPU 自检或凭据路径审计。不能据此判断新镜像安全或运行正常。

提交参数、审计脚本及取消状态保存在 reports/trisol_cpu_validation/2026-11-14/。审计脚本不读取或打印凭据内容，只报告已知配置路径存在性和文件数量。

当前 Trisol 提交入口不得作为 CPU-only 入口再次尝试。玻尔 lbg CLI 未配置账号，无法查询 CPU 规格或提交 CPU 任务。镜像仓库匿名访问也被拒绝。后续需使用玻尔已确认的 CPU 节点/任务验证该镜像，或先由平台确认真正的 CPU-only 提交方式。
