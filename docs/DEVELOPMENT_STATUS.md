# C3 桌面候选
C1/C2 已推送并打基线标签。此前确认远端 development/c3 为 4c0657bea8eb91b76669687ff7e359b77678b596。当前候选的精确提交以该次 Actions 的 head_sha 为准。
Linux 通过 72 项基线测试、合成交易与三组回放、浏览器交互、公开行情、Qt WebEngine 窗口和 PyInstaller 启停。迁移覆盖活动局压缩存档。首次 Windows 运行 49317282028 的本机回环测试已修正。下一步核对新 Windows 构建与人工托盘验收。参阅 HANDOFF.md。
Windows 49317544303 已通过 Python 集成、PyInstaller、Qt、服务启停，托盘可用。tar.exe 打包返回非零，改用 UTF-8 ZIP 并增加解压后再启动和安装后再启动测试。
