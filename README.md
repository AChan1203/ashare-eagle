# 鹰眼 A 股看盘 · 智能选股

一个 A 股看盘 / 选股小工具，提供 **Windows 桌面版** 和 **Android 版（安卓 9 及以上）**：实时行情 + 全市场技术面扫描 + 主力行为识别 + 潜在机会/风险提示 + 龙虎榜席位明细。
后端是纯 Python（标准库 HTTP 服务 + numpy），前端用原生 JS + ECharts，两个版本共用同一套代码。桌面版是双击即用的 `.exe`；安卓版把 Python 运行时打包进 APK，**手机独立运行，不需要电脑**。

> ⚠️ **免责声明**：本项目仅供学习与技术研究使用。所有评分、信号、回测数据均基于公开行情的技术指标统计，**不构成任何投资建议**。股市有风险，投资需谨慎。

![总览](docs/screenshots/home.png)

## 功能

| 页面 | 内容 |
| --- | --- |
| **总览** | 四大指数实时卡片与分时、两市成交额（对比昨日同时刻、预估全天）、涨跌分布、指数放量“主力信号”监控、板块冷热 TOP、推荐排行 |
| **推荐买入 / 卖出预警** | 全市场约 5400 只个股的综合评分（趋势 / 动量 / 量能资金 / K 线形态 / 位置空间），可按主力阶段筛选 |
| **ETF 精选** | 约 600 只 ETF 的偏多 / 偏空榜单（可设成交额门槛） |
| **潜在机会** | 处于**低位**（120 日区间位置 < 35% 或较年内高点回撤 > 35%），且出现止跌企稳、波动收敛、转折信号的标的 |
| **潜在风险** | 处于**高位**且涨幅透支（偏离 60 日线 / 60 日涨幅过大），并出现顶部反转信号的标的 |
| **龙虎榜** | 近期龙虎榜、净买额、上榜原因，并叠加本工具评分；点击任一行查看**上榜详情**（见下） |
| **板块** | 行业 / 概念板块涨幅与成分股 |
| **个股详情** | 分时、日 / 周 / 月 K、5–60 分钟 K，支撑压力位、五档盘口、评分拆解与信号明细 |

其他：主力阶段识别（吸筹 / 介入 / 接力 / 拉升 / 派筹 / 离场）、放量提醒弹窗、代码 / 名称 / 拼音搜索、ST 与新股过滤、评分权重可调、交易时段自动刷新、收盘后自动暂停。

| 潜在机会 | 潜在风险 |
| --- | --- |
| ![潜在机会](docs/screenshots/opportunity.png) | ![潜在风险](docs/screenshots/risk.png) |

| 个股详情 | 龙虎榜 |
| --- | --- |
| ![个股详情](docs/screenshots/detail.png) | ![龙虎榜](docs/screenshots/lhb.png) |

### 龙虎榜上榜详情（v1.2 新增）

点击龙虎榜任一行打开详情（桌面 / 安卓同步）：

- **按上榜原因分组**：同一天因多个原因上榜（如“日涨幅偏离 7%”与“连续三日偏离 20%”）分别展示，各自的统计口径不同
- **买入 / 卖出金额最大的前 5 名席位**：每个席位的买入额、卖出额、净额，并标注类型——`机构`（机构专用）、`北向`（沪 / 深股通专用）、`营业部`
- 汇总：前五席位合计净买、机构净买、北向净买、营业部净买、机构买 / 卖席位数
- 当日收盘价、涨跌幅、换手率、成交额、龙虎榜净买占比，及数据源给出的解读
- **近半年上榜记录**：每次上榜的原因、涨跌幅、净买额，以及上榜后次日 / 5 日 / 10 日的涨跌幅（最近几天的“后续表现”尚未产生，显示为 `--`）
- 可一键跳转到该股 K 线与本工具评分

> 只标注数据源明确给出的席位类型，不对营业部做“游资”身份猜测。席位数据来自东方财富数据中心公开接口。

![龙虎榜详情](docs/screenshots/lhb_detail.png)

## Android 版

| 手机竖屏 | 手机 · 龙虎榜详情 | 平板竖屏 |
| --- | --- | --- |
| ![手机](docs/screenshots/android_phone.png) | ![手机龙虎榜详情](docs/screenshots/android_lhb.png) | ![平板竖屏](docs/screenshots/android_tablet_portrait.png) |

平板横屏：

![平板横屏](docs/screenshots/android_tablet.png)

- 系统要求：**Android 9（API 28）及以上**；支持 arm64-v8a / armeabi-v7a / x86_64
- 到 [Releases](../../releases) 下载 `AShareEagle-v*-android.apk` 安装（需允许“安装未知来源应用”）
- 手机固定竖屏；平板（最短边 ≥ 600dp）支持横竖屏自由切换，界面随宽度自适应（桌面多栏 → 平板双栏 → 手机单栏 / 底部抽屉）
- 返回键逐层关闭弹窗 / 详情，回到首页后再按返回键退到后台（不退出进程，切回来即可继续查看）
- **首次启动较慢**：需要下载全市场约 6000 只代码及约 250 个交易日的日 K（1–3 分钟，取决于网络），之后按日缓存
- APK 内含 Python 3.11 运行时与 numpy，体积约 55 MB；数据只保存在应用私有目录，卸载即清除
- 数据只在应用处于前台时刷新，不做后台常驻与通知推送
- 兼容 Android 9 出厂的老版 WebView（Chrome 69）：前端代码限定为 ES2018，并对 flex `gap` 等新特性做了降级处理
- 只需要“网络”权限；本地服务仅监听 `127.0.0.1`，明文 HTTP 只允许访问本机

实现方式：[Chaquopy](https://chaquo.com/chaquopy/) 在 APK 内运行与桌面版**完全相同**的 `app/` Python 后端，`WebView` 加载本机页面（见 `android/`）。

#### 构建 APK

需要 JDK 17+、Android SDK（platform 35 / build-tools 35）、构建机上的 Python 3.11：

```bash
cd android
# 可选：签名信息（不要提交到仓库）
#   keystore.properties: storeFile=... storePassword=... keyAlias=... keyPassword=...
set CHAQUOPY_BUILD_PYTHON=C:\path\to\python3.11.exe
gradlew assembleRelease        # 输出 app/build/outputs/apk/release/app-release.apk
```

没有 `keystore.properties` 时使用 debug 签名。网络访问 chaquo.com 较慢时，可先把 wheel 下载到本地目录，再设置 `CHAQUOPY_WHEELS=目录1;目录2` 离线安装。图标由 `python tools/make_android_icons.py` 生成。

## 快速开始

### 直接使用（推荐）

到 [Releases](../../releases) 下载 `AShareEagle-v*-win64.zip`，解压后双击 `鹰眼A股看盘.exe` 即可（安卓版见上文）。

- 系统：Windows 10 / 11（需要 Microsoft Edge WebView2，Win11 自带）
- 首次启动会下载约 250 个交易日的日 K 历史（1–3 分钟），之后按日缓存，启动后约 40 秒完成全市场分析
- 数据与日志位于 `%LOCALAPPDATA%\AShareEagle`

### 从源码运行

```bash
pip install -r requirements.txt
python app/main.py
```

窗口优先使用 pywebview（WebView2）；若不可用，自动退回 Edge `--app` 模式，再退回默认浏览器。

只启动后端服务（调试用，浏览器访问 `http://127.0.0.1:18765/`）：

```bash
python tools/run_headless.py 18765
```

### 打包

```bash
python build.py
```

会自动生成图标并调用 PyInstaller，输出到 `dist/鹰眼A股看盘/`（one-folder 模式，启动更快）。

## 项目结构

```
app/
  main.py          程序入口：启动服务、打开窗口（pywebview → Edge --app → 浏览器）
  server.py        本地 HTTP 服务（仅监听 127.0.0.1）与 API
  hub.py           数据中枢：定时扫描、缓存、榜单、放量监控、设置
  sources.py       行情数据源（新浪 / 东方财富公开接口）
  analysis.py      技术指标与综合评分、主力阶段识别
  potential.py     潜在机会 / 潜在风险评分及回测校准表
  calendar_cn.py   A 股交易日历与交易时段
  paths.py         数据目录
  android_main.py  安卓入口（由 Chaquopy 调用，启动同一个后端）
  web/             前端（index.html / app.js / style.css / echarts），桌面与安卓共用
android/           Android 工程（Gradle + Chaquopy + WebView 壳）
tools/
  bt_pot.py        个股潜在机会 / 风险 walk-forward 回测
  bt_etf.py        ETF 回测
  run_headless.py  无窗口启动后端
  make_android_icons.py  生成安卓自适应图标
  cdpshot.mjs      多尺寸布局截图（无头 Edge，调试用）
docs/
  backtest_result.txt  回测原始输出
  screenshots/
build.py           图标生成 + PyInstaller 打包
```

## 关于“潜在机会 / 风险”的回测

用本地日 K 缓存做 walk-forward 回测（每 3 个交易日评估一次，约 20 万个股样本 + 2.5 万 ETF 样本），统计**未来 20 个交易日相对同期全市场平均的超额收益**：

| 潜在风险分 | 未来 20 日跑输同期 | 平均超额 |
| --- | --- | --- |
| 30–40 | 80.9% | −13.6% |
| 40–50 | 85.4% | −18.6% |
| 50–60 | 91.2% | −23.0% |
| ≥ 60 | 86.6% | −22.0% |

| 潜在机会分 | 未来 20 日跑赢同期 | 平均超额 |
| --- | --- | --- |
| 50–60 | 61.1% | +3.8% |
| 60–70 | 70.2% | +5.5% |
| ≥ 70 | 71.0% | +5.5% |

如何理解这些数字（请务必看完）：

- **风险分的区分度明显更强**：高位透支 + 反转信号的标的，事后大概率跑输。
- **机会分只是“温和优势”**：把样本按时间分成前后两半后，后半段的机会分优势明显缩小（50–60 分段跑赢率约 50%，60–70 分段约 58%），说明它对市场环境较敏感。
- 回测只覆盖约一年（约 250 个交易日）的数据，样本期偏短，且统计的是**相对**收益，不是绝对收益。
- 回测未计入交易成本、滑点、停牌与涨跌停无法成交等因素。

完整输出见 [docs/backtest_result.txt](docs/backtest_result.txt)，可用 `python tools/bt_pot.py` 自行复现（需先运行过程序生成本地缓存）。

## 安全说明

本地服务只监听 `127.0.0.1`，并做了以下防护：

- 校验 `Host` 头（防 DNS 重绑定）；POST 请求校验 `Origin` 并要求 `application/json`（防 CSRF）
- 请求体大小限制、参数白名单校验（证券代码、K 线周期、板块 ID 等）
- 静态文件路径限制在 `web/` 目录内
- 前端对所有外部数据做 HTML 转义，并设置了 CSP / `X-Frame-Options` / `nosniff`

## 数据来源

行情数据来自新浪财经、东方财富等公开网页接口，仅用于个人学习研究。接口可能随时变更或限流，请勿高频请求或用于商业用途。

## License

[MIT](LICENSE)
