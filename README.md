# AutoTrade

Windows 10/11 x64 中文虚拟交易研究工作台。基于 [Self-Evolving_Trader](https://github.com/rosemarycox5334-debug/Self-Evolving_Trader/tree/e0e77cf0e5dd73d013dfba61a26d80399ae4a174)，沿用原交易引擎、提示词和种子知识，增加独立成本账本、隔离经验库、历史任务与 A/B/C 实验。没有实盘下单接口。模型由用户选择，可能收费。

- [桌面快速上手](docs/QUICKSTART.md) · [限制](KNOWN_LIMITATIONS.md) · [许可](docs/NOTICES.md)
- [进度](docs/DEVELOPMENT_STATUS.md) · [开发交接](docs/HANDOFF.md) · [历史版本](CHANGELOG.md)
- C1 和 C2 标签保存历史源码。离线安装包的 wheels 不入库。旧版中文 BAT 与 8777 浏览器操作仅适用于 C1 / C2 完整离线包。
- **用户** 下载桌面便携包后完整解压，打开 AutoTrade.exe。安装版使用普通用户目录。不要运行源码包中的旧版启动器。
- **Windows 构建者** 安装 CPython 3.11 x64，可选 Inno Setup 6，双击 build_windows.bat 或运行 build_windows.ps1。构建在 .venv 内进行，输出到 release。源码调试入口为 AutoTrade.py。qa/run.py 在临时目录运行模拟模型测试，smoke.ps1 验证打包后的程序。详见 .github/workflows/windows.yml。
- 按 AGPLv3 发布，保留上游声明。不要提交运行记录、备份、用户地址、凭据和缓存。
