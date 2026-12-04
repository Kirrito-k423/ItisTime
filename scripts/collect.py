#!/usr/bin/env python3
"""Merge sourced CNY price observations and check the data published by Pages."""

import argparse
import json
import os
import re
import sys
import tempfile
from collections import Counter
from datetime import date, datetime
from http.client import HTTPException
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener
from zoneinfo import ZoneInfo


DATA_DIR = Path(__file__).resolve().parents[1] / "data"
SHANGHAI = ZoneInfo("Asia/Shanghai")
KINDS = {"official", "new", "used", "conditional", "sold"}
CHECK_STATUSES = {"ok", "unavailable"}
FEED_LIMIT = 2_000_000
ID_PATTERN = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
SOURCE_DOMAINS = {
    "apple": ("apple.com.cn",),
    "honor": ("honor.com",),
    "huawei": ("huawei.com", "vmall.com"),
    "jd": ("jd.com",),
    "nvidia": ("nvidia.cn", "nvidia.com"),
    "pdd": ("pinduoduo.com", "yangkeduo.com"),
    "pico": ("picoxr.com",),
    "samsung": ("samsung.com.cn",),
    "taobao": ("taobao.com", "tmall.com"),
    "xianyu": ("goofish.com", "2.taobao.com"),
    "zhuanzhuan": ("zhuanzhuan.com", "zz3.cn"),
}


class DataValidationError(ValueError):
    pass


def fail(location, message):
    raise DataValidationError(f"{location} {message}")


def object_at(value, location):
    if not isinstance(value, dict):
        fail(location, "应为对象。")
    return value


def array_at(value, location):
    if not isinstance(value, list):
        fail(location, "应为数组。")
    return value


def text_at(value, location):
    if not isinstance(value, str) or not value.strip():
        fail(location, "应为非空文本。")
    return value


def url_at(value, location):
    value = text_at(value, location)
    url = urlsplit(value)
    if url.scheme != "https" or not url.hostname or url.username or url.password:
        fail(location, "应为无内嵌凭据的 HTTPS 网址。")
    return value


def date_at(value, location):
    value = text_at(value, location)
    try:
        parsed = date.fromisoformat(value)
    except ValueError:
        fail(location, "应为 YYYY-MM-DD。")
    if parsed.isoformat() != value:
        fail(location, "应为 YYYY-MM-DD。")
    return parsed


def timestamp_at(value, location):
    value = text_at(value, location)
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        fail(location, "应为带时区的 ISO 时间。")
    if parsed.utcoffset() is None:
        fail(location, "应为带时区的 ISO 时间。")


def positive_int_at(value, location):
    if type(value) is not int or not 0 < value <= 9_007_199_254_740_991:
        fail(location, "应为 JavaScript 可精确表示的正整数。")


def enum_at(value, choices, location):
    if not isinstance(value, str) or value not in choices:
        fail(location, "包含未识别的值。")


def keys_at(value, choices, location):
    if set(value).difference(choices):
        fail(location, "包含未定义字段。")


def catalog_ids(catalog):
    catalog = object_at(catalog, "catalog")
    groups = {}
    for group in ("products", "sources"):
        items = {}
        for index, item in enumerate(array_at(catalog.get(group), f"catalog.{group}")):
            location = f"catalog.{group}[{index}]"
            item = object_at(item, location)
            item_id = text_at(item.get("id"), f"{location}.id")
            if not ID_PATTERN.fullmatch(item_id) or item_id in items:
                fail(f"{location}.id", "格式无效或重复。")
            items[item_id] = item
            text_at(item.get("name"), f"{location}.name")
            if "variantRequired" in item and type(item["variantRequired"]) is not bool:
                fail(f"{location}.variantRequired", "应为布尔值。")
            if group == "products" and item.get("reference") is not None:
                ref = object_at(item["reference"], f"{location}.reference")
                positive_int_at(ref.get("cents"), f"{location}.reference.cents")
                text_at(ref.get("label"), f"{location}.reference.label")
                url_at(ref.get("url"), f"{location}.reference.url")
                if "date" in ref:
                    date_at(ref["date"], f"{location}.reference.date")
        groups[group] = items
    return groups["products"], groups["sources"]


def point_key(point):
    return (
        point["date"], point["product"], point["source"], point["kind"],
        point.get("variant", ""), point.get("condition", ""),
    )


def check_key(check):
    return check["source"], check.get("product", "")


def validated_dataset(dataset, products, sources, location):
    dataset = object_at(dataset, location)
    keys_at(dataset, {"points", "checks"}, location)
    points = array_at(dataset.get("points"), f"{location}.points")
    checks = array_at(dataset.get("checks", []), f"{location}.checks")
    point_keys = set()
    for index, point in enumerate(points):
        row = f"{location}.points[{index}]"
        point = object_at(point, row)
        keys_at(point, {"date", "product", "source", "kind", "cents", "url", "variant", "condition",
                        "checkedAt", "samples", "lowCents", "highCents", "promotion", "note"}, row)
        date_at(point.get("date"), f"{row}.date")
        enum_at(point.get("product"), products, f"{row}.product")
        enum_at(point.get("source"), sources, f"{row}.source")
        enum_at(point.get("kind"), KINDS, f"{row}.kind")
        positive_int_at(point.get("cents"), f"{row}.cents")
        url_at(point.get("url"), f"{row}.url")
        if "variant" in point or products[point["product"]].get("variantRequired"):
            text_at(point.get("variant"), f"{row}.variant")
        if "condition" in point:
            text_at(point["condition"], f"{row}.condition")
            if point["kind"] not in {"used", "sold"}:
                fail(f"{row}.condition", "品相仅用于二手挂牌或成交行情。")
        if "note" in point:
            text_at(point["note"], f"{row}.note")
        if "checkedAt" in point:
            timestamp_at(point["checkedAt"], f"{row}.checkedAt")
        if "samples" in point:
            positive_int_at(point["samples"], f"{row}.samples")
        if "lowCents" in point or "highCents" in point:
            low = point.get("lowCents")
            high = point.get("highCents")
            positive_int_at(low, f"{row}.lowCents")
            positive_int_at(high, f"{row}.highCents")
            if point["kind"] != "sold" or not low <= point["cents"] <= high:
                fail(row, "价格区间仅用于成交行情，代表值须落在区间内。")
        if "promotion" in point:
            promotion = object_at(point["promotion"], f"{row}.promotion")
            keys_at(promotion, {"name", "start", "end", "regularCents", "conditions"}, f"{row}.promotion")
            text_at(promotion.get("name"), f"{row}.promotion.name")
            start = date_at(promotion.get("start"), f"{row}.promotion.start")
            end = date_at(promotion.get("end"), f"{row}.promotion.end")
            if end < start:
                fail(f"{row}.promotion", "结束日期早于开始日期。")
            if "regularCents" in promotion:
                positive_int_at(promotion["regularCents"], f"{row}.promotion.regularCents")
            if "conditions" in promotion:
                text_at(promotion["conditions"], f"{row}.promotion.conditions")
        key = point_key(point)
        if key in point_keys:
            fail(row, "同日、同商品、同来源、同口径、同规格、同品相的观测重复。")
        point_keys.add(key)
    check_keys = set()
    for index, check in enumerate(checks):
        row = f"{location}.checks[{index}]"
        check = object_at(check, row)
        keys_at(check, {"source", "product", "status", "checkedAt", "note"}, row)
        enum_at(check.get("source"), sources, f"{row}.source")
        enum_at(check.get("status"), CHECK_STATUSES, f"{row}.status")
        if "product" in check:
            enum_at(check["product"], products, f"{row}.product")
        if "note" in check:
            text_at(check["note"], f"{row}.note")
        timestamp_at(check.get("checkedAt"), f"{row}.checkedAt")
        key = check_key(check)
        if key in check_keys:
            fail(row, "同来源、同商品的检查重复。")
        check_keys.add(key)
    return {"points": points, "checks": checks}


class DirectFeedOnly(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def read_feed(url, token):
    headers = {"Accept": "application/json", "User-Agent": "ItisTime/1.0"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    request = Request(url_at(url, "ITISTIME_FEED_URL"), headers=headers)
    with build_opener(DirectFeedOnly()).open(request, timeout=20) as response:
        if response.headers.get_content_type() != "application/json":
            fail("报价源", "响应不是 application/json。")
        raw = response.read(FEED_LIMIT + 1)
    if len(raw) > FEED_LIMIT:
        fail("报价源", "响应超过 2 MB。")
    return json.loads(raw.decode("utf-8"))


def verify_feed_sources(feed, current_day):
    for point in feed["points"]:
        host = urlsplit(point["url"]).hostname
        domains = SOURCE_DOMAINS.get(point["source"], ())
        if not any(host == domain or host.endswith(f".{domain}") for domain in domains):
            fail("报价源", "公开证据网址与来源平台不一致。")
        if point["date"] > current_day:
            fail("报价源", "不能发布未来的价格观测。")


def authorized_feed(url, token, products, sources, current_day):
    incoming = read_feed(url, token)
    feed = validated_dataset(incoming, products, sources, "报价源")
    verify_feed_sources(feed, current_day)
    return feed


def feed_settings():
    return os.environ.get("ITISTIME_FEED_URL", "").strip(), os.environ.get("ITISTIME_FEED_TOKEN", "").strip()


def probe_feed(products, sources, now):
    url, token = feed_settings()
    if not url:
        fail("报价源", "缺少 Actions Secret ITISTIME_FEED_URL。")
    current_day = now.date().isoformat()
    try:
        feed = authorized_feed(url, token, products, sources, current_day)
    except HTTPError as error:
        detail = "。请核对凭据、接口权限和过期时间。" if error.code in {401, 403} else "。"
        fail("报价源", f"返回 HTTP {error.code}{detail}")
    except (HTTPException, OSError):
        fail("报价源", "连接失败。请确认 GitHub Actions 能通过 HTTPS 访问该地址。")
    except DataValidationError:
        raise
    except (UnicodeError, ValueError):
        fail("报价源", "未收到有效的 UTF-8 JSON 或网址格式无效。")

    if not feed["points"]:
        fail("报价源", "响应结构通过，但没有可验收的报价。请返回至少一个跟踪规格的价格点。")
    show_probe_results(feed["points"], current_day)


def show_probe_results(points, current_day):
    by_series = Counter((point["source"], point["product"], point["kind"]) for point in points)
    today_total = sum(point["date"] == current_day for point in points)
    print(f"验证通过。共 {len(points)} 条报价，{today_total} 条为北京时间当日。")
    for (source, product, kind), count in sorted(by_series.items()):
        print(f"{source} / {product} / {kind}: {count}")
    print("本次验证未写入历史或发布网页。")


def zhuanzhuan_feed(token, products, sources, now):
    from zz_prices import MARKET_MODELS, collect_market

    enabled_products = {target.product for target in MARKET_MODELS}
    if "zhuanzhuan" not in sources or not enabled_products <= products.keys():
        fail("转转", "目录缺少已绑定的渠道或固定规格。")
    data = collect_market(token, now)
    validated = validated_dataset(data, products, sources, "转转")
    verify_feed_sources(validated, now.date().isoformat())
    return validated


def probe_zhuanzhuan(token, products, sources, now):
    if not token:
        fail("转转", "缺少 Actions Secret ZZ_MCP_TOKEN。")
    feed = zhuanzhuan_feed(token, products, sources, now)
    for check in feed["checks"]:
        print(f"{check['product']}: {check['note']}")
    if not feed["points"]:
        fail("转转", "没有通过型号和金额核对的报价。")
    show_probe_results(feed["points"], now.date().isoformat())


def collect_feed(products, sources, now):
    url, token = feed_settings()
    feed = {"points": [], "checks": []}
    current_day = now.date().isoformat()
    failure = "尚未配置获授权的自动报价入口。"
    if url:
        try:
            feed = authorized_feed(url, token, products, sources, current_day)
            failure = "本次报价入口没有返回该渠道的当日数据。"
        except (OSError, HTTPException, ValueError):
            failure = "本次报价入口请求失败或数据格式无效，已保留历史报价。"
            print(failure, file=sys.stderr)

    current_sources = {point["source"] for point in feed["points"] if point["date"] == current_day}
    remote_checks = {check_key(check): check for check in feed["checks"]}
    checked_at = now.isoformat(timespec="seconds")
    current_checks = []
    for source in sorted(sources):
        default = {"source": source, "checkedAt": checked_at}
        if source in current_sources:
            default.update(status="ok", note="已取得获授权报价。")
        else:
            default.update(status="unavailable", note=failure)
        current_checks.append(remote_checks.pop((source, ""), default))
    return {"points": feed["points"], "checks": current_checks + list(remote_checks.values())}


def merge_datasets(*datasets):
    points = {point_key(point): point for dataset in datasets for point in dataset["points"]}
    checks = {}
    for dataset in datasets:
        for check in dataset["checks"]:
            key = check_key(check)
            last = checks.get(key)
            timestamp = datetime.fromisoformat(check["checkedAt"].replace("Z", "+00:00"))
            if last is None or timestamp >= last[0]:
                checks[key] = timestamp, check
    return {
        "points": [points[key] for key in sorted(points)],
        "checks": [checks[key][1] for key in sorted(checks)],
    }


def read_json(path):
    with path.open(encoding="utf-8") as file:
        return json.load(file)


def publish(path, dataset):
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=path.parent, delete=False) as file:
        temporary = Path(file.name)
        try:
            json.dump(dataset, file, ensure_ascii=False, indent=2)
            file.write("\n")
            file.close()
            temporary.chmod(0o644)
            temporary.replace(path)
        finally:
            temporary.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true", help="离线验证目录、人工录入和已发布数据。")
    mode.add_argument("--probe-feed", action="store_true", help="从当前运行环境验证报价源，无写入。")
    mode.add_argument("--probe-zhuanzhuan", action="store_true", help="验证转转固定规格成交价，无写入。")
    parser.add_argument("--data-dir", type=Path, default=DATA_DIR)
    args = parser.parse_args()
    try:
        products, sources = catalog_ids(read_json(args.data_dir / "catalog.json"))
        now = datetime.now(SHANGHAI)
        zz_token = os.environ.get("ZZ_MCP_TOKEN", "").strip()
        if args.probe_feed:
            probe_feed(products, sources, now)
            return 0
        if args.probe_zhuanzhuan:
            probe_zhuanzhuan(zz_token, products, sources, now)
            return 0
        output = args.data_dir / "observations.json"
        manual = validated_dataset(read_json(args.data_dir / "manual.json"), products, sources, "manual")
        historical = validated_dataset(read_json(output), products, sources, "observations")
        if args.check:
            print(f"数据校验通过，{len(products)} 件商品，{len(historical['points'])} 条已发布观测。")
            return 0
        fresh = collect_feed(products, sources, now)
        if zz_token and "zhuanzhuan" in sources:
            try:
                zz_feed = zhuanzhuan_feed(zz_token, products, sources, now)
            except DataValidationError as error:
                print(f"转转数据未写入：{error}", file=sys.stderr)
                zz_feed = {"points": [], "checks": [{
                    "source": "zhuanzhuan", "status": "unavailable",
                    "checkedAt": now.isoformat(timespec="seconds"), "note": "转转响应未通过目录或价格校验。",
                }]}
            fresh = merge_datasets(fresh, zz_feed)
        merged = merge_datasets(historical, manual, fresh)
        if merged != historical:
            publish(output, merged)
        print(f"已整理 {len(merged['points'])} 条价格观测，{len(fresh['points'])} 条来自本次自动接入。")
        return 0
    except (OSError, ValueError) as error:
        print(f"数据校验失败。{error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
