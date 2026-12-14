# C3 桌面候选
C1/C2 已推送并打基线标签。此前确认远端 development/c3 为 4c0657bea8eb91b76669687ff7e359b77678b596。当前候选的精确提交以该次 Actions 的 head_sha 为准。
Linux 通过 72 项基线测试、合成交易与三组回放、浏览器交互、公开行情、Qt WebEngine 窗口和 PyInstaller 启停。迁移覆盖活动局压缩存档。首次 Windows 运行 49317282028 的本机回环测试已修正。下一步核对新 Windows 构建与人工托盘验收。参阅 HANDOFF.md。
Windows 49317544303 已通过 Python 集成、PyInstaller、Qt、服务启停，托盘可用。tar.exe 打包返回非零，改用 UTF-8 ZIP 并增加解压后再启动和安装后再启动测试。

## 原生构建通过
远端候选 e08a5fa924d39a68a2764300f75c56d925d8f341。Windows 2022 构建 49318214868 的 build 作业 151753918762 通过全部脚本。原目录、安装版安装后和便携 ZIP 解压后均返回 ui、worker、lock、shutdown、backend、tray_available 为 true。安装交互与后台长稳仍待人工检查。产物 16767353565。首次预发布作业未找到嵌套目录中的 SHA256SUMS，改为查找清单并重新校验原构建产物，不重编二进制。

## 下载方式
远端 740b558aa77422f80ce9b193fb21afde98042ec3 已确认。c3-rc-3 为测试候选标签。工作流校验成功，但创建 Release 返回 403。采用只读仓库权限的 Actions Artifacts 分发，拆分便携 ZIP、安装程序和测试证据。未授予正式验收。下载后根据 SHA256SUMS 校验内层文件。
