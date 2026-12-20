# 单张A100产物下载最小验证

任务：2121945849859674112，状态 succeeded。只运行文件I/O测试，没有执行正式设计。

## 结果
- 自动输出模型 poreva-artifact-transport-probe:1：下载成功，根目录 root-summary.json 与原件 SHA-256 一致。
- 自动输出模型没有包含 checkpoint-0001/ 的六个文件。最初“输出模型应包含全部输出”的断言失败，记录保留在 verification.json，不能把自动输出模型视为完整输出备份。
- 检查点 2121949110280916992：6/6文件下载成功，大小和SHA-256全部与原件一致，包括模拟optimizer.pt、二进制及嵌套状态JSON。
- 将同一检查点注册为模型 poreva-artifact-transport-probe:2：6/6文件下载成功，与原件及检查点直下载逐字节一致。
- 自动输出模型v1与检查点下载合并后，全部7个原始文件均可恢复，SHA-256一致。

## 验证范围
本次证明新任务的输出模型和自定义检查点下载链路可用；不证明旧失败任务已可恢复，不证明实际计算程序能从状态文件续跑。
模拟optimizer.pt只是确定性测试字节，不是真实优化器状态。

## 文件
- producer.py、expected/、expected-manifest.json：测试脚本与原件。
- download-model/：自动输出模型v1。
- download-checkpoint/：检查点直下载。
- download-checkpoint-model/：检查点注册为模型v2后的下载。
- verification.json：原始校验及自动输出遗漏checkpoint目录的证据。
- checkpoint-model-verification.json：同一检查点两条下载路径的一致性校验。
- summary.json、job-final.json：汇总与任务终态。

## 启动开销
镜像13,786,724,160字节，平台事件记录拉取耗时6分59.429秒。
测试脚本写完文件后仅等待60秒以供平台发现检查点；此任务不衡量GPU计算性能。
