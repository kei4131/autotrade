# EXT-01-C1 ｜ Self-Evolving Trader Windows 研究版

适用 Windows 10/11 x64 和 CPython 3.11 x64。首次使用请先看 [使用说明](使用说明.md)。完整解压，在普通用户可写目录依次双击「安装依赖.bat」「启动模拟盘.bat」。打开 http://127.0.0.1:8777/ ，在设置中先锁定虚拟资金，再保存并测试自选模型，点击顶部 AI 继续。测试也可能产生模型费用。停止时双击「停止模拟盘.bat」。

版本基准为 rosemarycox5334-debug/Self-Evolving_Trader，提交 e0e77cf0e5dd73d013dfba61a26d80399ae4a174。本派生版于 2026-12-14 修改，遵循原 GNU AGPL v3 许可证，附完整研究版源码及上游许可证。未复用作者模型服务、密钥或个人卡库。图表组件保留 TradingView Lightweight Charts v4.2.3 版权和归属，见 APACHE-2.0.txt。离线依赖的授权及声明在各 wheel 内的 dist-info 目录，版本及哈希见 requirements.txt。

**验收范围**　Linux CPython 3.11 下完成了真实公开行情访问、Web 服务与 Chromium 界面检查，以及模拟模型、合成交易和独立核算测试。未在 Windows 启动过，未调用真实模型，未实测长期稳定性。未使用交易账户。本次构建新增费用 0 元。联网后的模型费用由所选服务决定。

请同时阅读 [修改说明](CHANGELOG.md)、[安全边界](SECURITY_FIXES.md)、[测试记录](TEST_RESULTS.md) 和 [限制](KNOWN_LIMITATIONS.md)。原软件的 R 与虚拟账户收益分列。不能据此判断策略盈利性。
