"""Turn verified, fixed-spec Zhuanzhuan market ranges into observations."""

import re
import unicodedata
from dataclasses import dataclass

from zz_listings import OFFER_LINK, listing_observations, price_cents
from zz_mcp import MCPError, ZhuanzhuanMCP


@dataclass(frozen=True)
class MarketTarget:
    product: str
    model: str
    filters: str
    aliases: tuple[str, ...] = ()
    market_variant: str = ""
    listing_keyword: str = ""


MARKET_MODELS = (
    MarketTarget("samsung-fold8", "三星 Galaxy Z Fold8 12GB+256GB", "256G"),
    MarketTarget("honor-magic-v6", "荣耀 Magic V6 12GB+256GB", "256G"),
    MarketTarget(
        "rtx-5070", "RTX 5070 12GB", "12G",
        aliases=("GeForce RTX 5070 12GB", "NVIDIA GeForce RTX 5070 12GB"),
        market_variant="系列成交区间 · 12 GB", listing_keyword="RTX 5070",
    ),
    MarketTarget(
        "rtx-5070-ti", "RTX 5070 Ti 16GB", "16G",
        aliases=("GeForce RTX 5070 Ti 16GB", "NVIDIA GeForce RTX 5070 Ti 16GB"),
        market_variant="系列成交区间 · 16 GB", listing_keyword="RTX 5070 Ti",
    ),
    MarketTarget(
        "vision-pro", "Apple Vision Pro M5 256GB", "M5,256G",
        aliases=("苹果 Vision Pro M5 256GB", "Apple Vision Pro (M5) 256GB"),
        listing_keyword="Apple Vision Pro",
    ),
    MarketTarget(
        "pico-space-pro", "PICO Space Pro 256GB", "256G",
        aliases=("PICO Space Pro 16GB+256GB", "PICO Space Pro 256GB 主机"),
        listing_keyword="PICO Space Pro",
    ),
)
SOURCE = "zhuanzhuan"
FIELDS = {"modelDesc", "dealMinPrice", "dealMaxPrice", "jumpUrl"}
NOTE = "转转最新一期二手成交区间。记录日为查询日，接口未披露成交起止日期及样本数。"


def market_fields(result):
    structured = result.get("structuredContent")
    if isinstance(structured, dict):
        fields = structured.get("data", structured)
        if isinstance(fields, dict) and FIELDS <= fields.keys():
            return fields

    contents = result.get("content")
    if not isinstance(contents, list):
        raise ValueError("转转行情没有可读价格字段。")
    observations = []
    for content in contents:
        if not isinstance(content, dict) or content.get("type") != "text":
            continue
        phrase = content.get("text")
        if not isinstance(phrase, str):
            continue
        values = {}
        for line in phrase.splitlines():
            key, sep, value = line.strip().partition("=")
            if sep and key in FIELDS:
                if key in values:
                    raise ValueError("行情响应的字段重复。")
                values[key] = value.strip()
        if values:
            observations.append(values)
    if len(observations) != 1 or observations[0].keys() != FIELDS:
        raise ValueError("转转行情没有返回唯一、完整的价格记录。")
    return observations[0]


def model_key(name):
    compact = "".join(unicodedata.normalize("NFKC", name).casefold().split())
    return re.sub(r"(?<=[0-9])gb\b", "g", compact)


def observation(result, target, now):
    fields = market_fields(result)
    actual = fields.get("modelDesc")
    allowed = {model_key(model) for model in (target.model, *target.aliases)}
    if not isinstance(actual, str) or model_key(actual) not in allowed:
        raise ValueError("转转成交行情返回了不同型号、代际或容量。")
    low = price_cents(fields.get("dealMinPrice"))
    high = price_cents(fields.get("dealMaxPrice"))
    if low > high:
        raise ValueError("转转未返回有效的成交上下限。")
    url = fields.get("jumpUrl")
    if not isinstance(url, str) or not OFFER_LINK.fullmatch(url):
        raise ValueError("转转未返回可核实的行情链接。")

    point = {
        "date": now.date().isoformat(),
        "product": target.product,
        "source": SOURCE,
        "kind": "sold",
        "cents": (low + high + 1) // 2,
        "lowCents": low,
        "highCents": high,
        "url": url,
        "checkedAt": now.isoformat(timespec="seconds"),
        "note": NOTE,
    }
    if target.market_variant:
        point["variant"] = target.market_variant
        point["note"] += "该系列区间没有按板卡型号细分。"
    return point


def collect_market(token, now):
    points = []
    checks = []
    unavailable = None
    try:
        client = ZhuanzhuanMCP(token)
    except MCPError as error:
        unavailable = str(error)

    for target in MARKET_MODELS:
        check = {"source": SOURCE, "product": target.product, "checkedAt": now.isoformat(timespec="seconds")}
        if unavailable:
            check.update(status="unavailable", note=unavailable)
            checks.append(check)
            continue
        quotes = []
        notes = []
        try:
            result = client.market_price({
                "keyword": target.model,
                "filterCriteria": target.filters,
                "userIntent": f"查{target.model}最新一期人民币成交区间",
            })
            quotes.append(observation(result, target, now))
        except (MCPError, ValueError) as error:
            notes.append(str(error))
            if isinstance(error, MCPError) and error.http_status in {401, 403, 429}:
                unavailable = str(error)
        else:
            notes.append("已取得匹配规格的二手成交区间。")

        if target.listing_keyword and not unavailable:
            try:
                result = client.search({
                    "keyword": target.listing_keyword,
                    "filterCriteria": target.filters,
                    "priceOrder": 0,
                })
                listings = listing_observations(result, target.product, now)
            except (MCPError, ValueError) as error:
                notes.append(str(error))
                if isinstance(error, MCPError) and error.http_status in {401, 403, 429}:
                    unavailable = str(error)
            else:
                quotes.extend(listings)
                notes.append("已记录同规格在售挂牌价。" if listings else "本次在售搜索未找到匹配规格的商品。")
        points.extend(quotes)
        check.update(status="ok" if quotes else "unavailable", note=" ".join(notes))
        checks.append(check)
    return {"points": points, "checks": checks}
