"""Turn verified, fixed-spec Zhuanzhuan market ranges into observations."""

import re
import unicodedata
from decimal import Decimal

from zz_mcp import MCPError, ZhuanzhuanMCP


MARKET_MODELS = (
    ("samsung-fold8", "三星 Galaxy Z Fold8 12GB+256GB"),
    ("honor-magic-v6", "荣耀 Magic V6 12GB+256GB"),
)
SOURCE = "zhuanzhuan"
FIELDS = {"modelDesc", "dealMinPrice", "dealMaxPrice", "jumpUrl"}
MARKET_LINK = re.compile(r"https://zz3\.cn/[A-Za-z0-9]{4,25}")
YUAN = re.compile(r"[0-9]{1,8}(?:\.[0-9]{1,2})?")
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


def cents(value):
    numeric_text = str(value)
    if not YUAN.fullmatch(numeric_text):
        raise ValueError("行情区间缺失或金额格式无效。")
    return int(Decimal(numeric_text) * 100)


def observation(result, product, model, now):
    fields = market_fields(result)
    actual = fields.get("modelDesc")
    if not isinstance(actual, str) or model_key(actual) != model_key(model):
        raise ValueError("转转返回的型号或容量与跟踪规格不符。")
    low = cents(fields.get("dealMinPrice"))
    high = cents(fields.get("dealMaxPrice"))
    if not 0 < low <= high:
        raise ValueError("转转未返回有效的成交上下限。")
    url = fields.get("jumpUrl")
    if not isinstance(url, str) or not MARKET_LINK.fullmatch(url):
        raise ValueError("转转未返回可核实的行情链接。")

    return {
        "date": now.date().isoformat(),
        "product": product,
        "source": SOURCE,
        "kind": "sold",
        "cents": (low + high + 1) // 2,
        "lowCents": low,
        "highCents": high,
        "url": url,
        "checkedAt": now.isoformat(timespec="seconds"),
        "note": NOTE,
    }


def collect_market(token, now):
    points = []
    checks = []
    unavailable = None
    try:
        client = ZhuanzhuanMCP(token)
    except MCPError as error:
        unavailable = str(error)

    for product, model in MARKET_MODELS:
        check = {"source": SOURCE, "product": product, "checkedAt": now.isoformat(timespec="seconds")}
        if unavailable:
            check.update(status="unavailable", note=unavailable)
            checks.append(check)
            continue
        try:
            result = client.market_price({
                "keyword": model,
                "filterCriteria": "256G",
                "userIntent": f"查{model}最新一期人民币成交区间",
            })
            points.append(observation(result, product, model, now))
        except MCPError as error:
            check.update(status="unavailable", note=str(error))
            if error.http_status in {401, 403}:
                unavailable = str(error)
        except ValueError as error:
            check.update(status="unavailable", note=str(error))
        else:
            check.update(status="ok", note="已取得固定规格的二手成交区间。")
        checks.append(check)
    return {"points": points, "checks": checks}
