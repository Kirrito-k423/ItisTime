# ItisTime 价格观察站

[打开价格看板](https://kirrito-k423.github.io/ItisTime/) · [GitHub 开源与平台接口调研](docs/github-research.md)

跟踪中国大陆的高端消费电子报价。手机优先收录折叠屏，首批有荣耀 Magic V6、华为 Mate XT 2、三星 Galaxy Z Fold8，以及 RTX 5070、RTX 5070 Ti、PICO Space Pro 和 Apple Vision Pro M5。

## 报价口径

- 目录记录带证据的首发价、官方定价或系列起价。只有适用于固定 SKU 的基准参与破发判断。RTX 报价必须提供具体板卡规格。
- 普通新品到手价使用有货、普通买家可用的人民币总价，含必付运费。同一 SKU 的新机日线取当天已录报价的最低值。促销邀请、限量、会员、区域、分期、国补和换新等条件单独记录。
- 二手挂牌按 SKU 和品相汇总，当日价格用去重后样本的中位数并提供样本量。转转等授权成交区间提供上下界和期次，走势图以区间中点为标记。
- 涨跌节点用同一来源连续两个自然日的新品报价计算。活动力度用已确认的比较基准计算。至少记录同一来源的同名活动三次才显示观测间隔。

## 每日更新

GitHub Actions 在北京时间 08:17 和 20:17 运行，也支持手动执行。有效观测写回 `data/observations.json`，同一轮发布到 GitHub Pages。请求失败保留已有历史和缺测日。

人工补录放入 `data/manual.json`。变更人工记录后运行 `python3 scripts/collect.py`，再用 `python3 scripts/collect.py --check` 核对目录、人工数据和发布包。

自动接入使用仓库 Actions secrets 中的 `ITISTIME_FEED_URL` 和可选 `ITISTIME_FEED_TOKEN`。授权服务提供 UTF-8 HTTPS JSON，根对象有 `points` 和可选 `checks`。参考 [初始观察样本](data/manual.json)和[输入校验](scripts/collect.py)。报价的一组标识是北京时间日期、目录商品、渠道、价格类型、规格和二手品相。金额单位为人民币分。报价 URL 指向对应平台的公开证据。只有公开、可转发的价格、活动条件和摘要可进入公开仓库。

录入凭据后，在 `Price monitor and Pages` 工作流选择 `verify`，从实际采集环境检查 HTTPS、鉴权、数据结构和有报价的商品。日志只显示渠道、商品代号、价格类型和记录数。验证通过后将仓库 Actions Variable `ITISTIME_FEED_ENABLED` 设为 `true`，即可使用 `collect` 或定时调用导入有效报价。

### 转转成交行情与挂牌价

转转持续查询三星 Galaxy Z Fold8 和荣耀 Magic V6 的 12 GB + 256 GB 成交行情，以及 RTX 5070、RTX 5070 Ti、Apple Vision Pro M5 256 GB 和 PICO Space Pro 256 GB 的成交与在售报价。官方成交区间与挂牌价分别展示。显卡挂牌按具体板卡和成色汇总固定首屏样本，显示去重后的样本数。头显只接收符合跟踪型号、代际和容量的结果。

将有效的转转开发者 Token 保存为 Actions Secret `ZZ_MCP_TOKEN`，选择工作流的 `verify-zhuanzhuan` 检查凭据和返回规格。确认平台允许公开留存相应数据后，将 Actions Variable `ITISTIME_ZZ_ENABLED` 设为 `true` 即可让日常采集使用该凭据。

成交记录使用官方最新一期区间，上下限按人民币分保存。横轴使用查询日期。成交接口当前没有返回成交起止日期、样本数或成色细分。

## 本地运行

```sh
python3 scripts/collect.py --check
python3 -m http.server --bind 127.0.0.1 8784
```

用浏览器打开 [本地预览](http://127.0.0.1:8784/)。项目页发布包由 [Pages 工作流](.github/workflows/pages.yml)构建。
