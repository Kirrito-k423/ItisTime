# GitHub 开源价格监控调研

2026 年 12 月 3 日，北京时间。结论来自 GitHub 仓库、许可证、实现代码和平台官方文档。评价覆盖可复用性与数据口径，平台实价、账号权限和长期采集可用性仍待用真实 SKU 验收。

## 优先候选

| 项目 | 许可与维护信号 | 可复用的部分 | 能得到的价格 |
| --- | --- | --- | --- |
| [changedetection.io](https://github.com/dgtlmoon/changedetection.io) | Apache-2.0，[0.71.1](https://github.com/dgtlmoon/changedetection.io/releases/tag/0.71.1) | 通用商品页监控、库存和价格状态、按百分比触发、变更快照 API。适合把不需要账号的厂商商品页作为候选。 | 目标网页可读的报价与库存。要生成日线，仍需在自有库为每个成功采集日落盘。参见 [API 规范](https://github.com/dgtlmoon/changedetection.io/blob/master/docs/api-spec.yaml)。 |
| [PriceBuddy](https://github.com/jez500/pricebuddy) | GPL-3.0，[v1.1.2](https://github.com/jez500/pricebuddy/releases/tag/v1.1.2) | 同商品多门店、价格图与历史表、目标价和库存状态。适合单独自托管，或借鉴图表与数据模型。 | 由每条商品 URL 的解析策略决定。仓库介绍未给出本项目这些中国平台和具体 SKU 的可用性证明。参见[历史图表实现](https://github.com/jez500/pricebuddy/blob/main/app/Filament/Resources/ProductResource/Widgets/PriceHistoryChart.php)。 |
| [PriceLens](https://github.com/wuliao00/PriceLens) | MIT，[v2.9.1](https://github.com/wuliao00/PriceLens/releases/tag/v2.9.1) | 京东、淘宝、拼多多等消费端的页面识别方案，以及报价来源、置信度、过期状态、活动曲线和异常优惠提示。Android 与桌面功能有差异。 | 本机页面价与带条件的优惠证据，历史依赖本机观察和第三方历史数据，后者覆盖受凭据和源可用性影响。参见[价格证据和来源健康模型](https://github.com/wuliao00/PriceLens/blob/main/app/src/main/java/com/pricelens/accuracy/AccuracyModels.kt)。 |
| [YbPriceTracker](https://github.com/yuanbao15/YbPriceTracker) | MIT，最近推送为 2026-10-09 | Chrome 扩展与本地 Node 服务。代码按京东、淘宝/天猫、拼多多域名识别商品页，并提供本机历史存储。可参考轻量的人工确认后记录方案。 | 浏览器页面上识别到的单个价格及慢慢买导入价。主价格启发式会排除一些促销、分期和以旧换新文本，慢慢买历史脚本有登录提示，适合做补充证据。参见[页面解析](https://github.com/yuanbao15/YbPriceTracker/blob/main/extension/content/content.js)、[历史导入](https://github.com/yuanbao15/YbPriceTracker/blob/main/extension/content/manmanbuy.js)和[历史模型](https://github.com/yuanbao15/YbPriceTracker/blob/main/server/src/models/PriceHistory.js)。 |
| [ai-goofish-monitor](https://github.com/Usagi-org/ai-goofish-monitor) | MIT，[2.5](https://github.com/Usagi-org/ai-goofish-monitor/releases/tag/2.5)，最近推送为 2026-12-01 | 闲鱼定时监控、关键词和地区筛选、SQLite 快照。日汇总实现按商品 ID 取最新值，并计算样本数、均值、中位数、最低和最高。 | 源字段是列表商品的当前售价，可用于同类挂牌分布。参见[价格快照和日聚合代码](https://github.com/Usagi-org/ai-goofish-monitor/blob/master/src/services/price_history_service.py)。 |
| [SecondPick](https://github.com/appodd/SecondPick) | MIT，最近推送为 2026-12-02 | 可复用二手挂牌报价的解析与清洗思路。只接受明确的单一现金标价，保留来源时间，记录同款可比样本和去重依据。 | 本地候选池的闲鱼挂牌价。官方 README 明确标注京东、淘宝、转转的完整搜索和详情采集尚未实现。参见[挂牌价解析](https://github.com/appodd/SecondPick/blob/main/src/shopping_agent/asking_prices.py)、[行情基线](https://github.com/appodd/SecondPick/blob/main/src/shopping_agent/market_baseline.py)及[平台支持说明](https://github.com/appodd/SecondPick#平台支持范围)。 |

轻量的闲鱼备选是 [Goofish Monitor Lite](https://github.com/DouglaxYuan/goofish-monitor-lite)，MIT。它按关键词和目标价查找候选，规则可过滤定金、配件、故障件和低价引流，适合借鉴候选筛选。最近推送为 2026-07-18，北京时间。参见[采集实现](https://github.com/DouglaxYuan/goofish-monitor-lite/blob/main/goofish_monitor.py)。

## 先核验官方渠道

| 来源 | 适合记录 | 接入依据 |
| --- | --- | --- |
| 厂商中国官网与发布公告 | 官方现价、发售价、对应配置及币种。显卡公版或系列起售价单独标注，具体 AIB 型号以自身资料作基准。 | 厂商页面为基准证据，通用工具负责定时观察可读页面。 |
| 京东与淘宝/天猫 | 固定 SKU 的公开价、可核实的推广价和券条件。 | 京东开放文档列有商品和优惠券查询，京东联盟有独立开放平台。淘宝开放文档列有联盟商品检索、详情及推广券，商品范围和 AppKey 权限依具体接口。参见[京东接口](https://jos.jd.com/jdunion)、[京东联盟开放平台](https://union.jd.com/openplatform)、[淘宝开放平台](https://developer.alibaba.com/docs/api.htm?apiId=35263)和[权限说明](https://developer.alibaba.com/docs/doc.htm?articleId=118971&docType=1&treeId=713)。 |
| 拼多多 | 标价、拼团价、百亿补贴、账号专属券或短时券分别入账。 | [拼多多开放平台商品查询](https://open.pinduoduo.com/application/document/api?id=pdd.ddk.goods.search)供接入核验，[SDK 的商品详情代码](https://github.com/dtapps/pinduoduo/blob/master/pdd.ddk.goods.detail.go)提供字段线索。官方接口页面未取得可读正文，具体可见字段、SKU 与资格仍待授权测试。 |
| 转转 | 官方验在售报价、指定型号的成交区间，分别保留来源快照。 | [转转开放平台](https://developer.zhuanzhuan.com/)公开列出 `search`、`market_price` 与 `product_detail`。其中 `market_price` 描述为明确型号的**最新一期**成交区间。数据访问需要手机号验证取得 Token，并取决于工具授权。套餐、成色和目标型号的覆盖待确认。参见 [MCP 接入](https://open.zhuanzhuan.com/mcp)。 |
| 闲鱼 | 同型号、成色和地区的挂牌价格分布，展示样本数与去重后的中位数。 | 以上开源项目证明存在本地挂牌采集实现。自行验收账号访问、展示权限与覆盖，再决定是否向本站输出脱敏聚合数据。 |

## 其他项目的适用范围

- [PriceRadar](https://github.com/E-R-Butch/PriceRadar)覆盖四个平台的设计很接近，但授权仅允许非商业个人使用原版。集成或修改需要书面授权。参见[许可证](https://github.com/E-R-Butch/PriceRadar/blob/main/LICENSE)。
- [jd_price_monitor](https://github.com/DracoYus/jd_price_monitor)文档清楚描述登录页显示到手价与公开价兜底的差异，但所查仓库未发现明确许可，也没有验证非官方价格端点的持续可用性。可参考业务描述。
- [GPU-Radar](https://github.com/l-zariqi/gpu-radar)的地区清单没有中国，显卡清单包含 RTX 5070，未列 RTX 5070 Ti。可参考库存监控界面。

## 对 ItisTime 的落地建议

- 先用确认匹配的厂商中国基准价、可公开核对的新机 SKU 和人工确认的报价验证端到端。采集记录带上商品与规格、来源、时间、可购状态、运费、店铺或报价资格，登录券和国补等条件单独记。
- 闲鱼先积累过滤、去重后的挂牌曲线，并标注每日样本数。转转官方成交区间在取得授权与型号样本后叠加为区间带。两条曲线的价格类型始终可见。
- 京东、淘宝和拼多多先做少量固定 SKU 的覆盖验收。采集失败、登录失效、地区不支持和缺货显示独立状态。仅在核对到相同规格、可比券口径后触发进场事件。
- GitHub Pages 发布聚合后的曲线、事件和公开原始来源链接。采集与凭据保留在授权运行环境，二手原始卖家资料留在本地核验范围。
