"""Validate and aggregate exact-spec Zhuanzhuan asking prices."""

import json
import re
import unicodedata
from collections import defaultdict
from decimal import Decimal


OFFER_LINK = re.compile(r"https://zz3\.cn/[A-Za-z0-9]{4,25}")
YUAN = re.compile(r"[0-9]{1,8}(?:\.[0-9]{1,2})?")
CONDITION = re.compile(r"[0-9]{1,3}[A-Z]?")
OFFER_ID = re.compile(r"[0-9]{1,25}")
GRADE_PREFIX = re.compile(r"^[0-9]{1,3}[A-Z]?(?=\s|[\u3400-\u9fff])\s*")
CAPACITY = re.compile(r"(?<![a-z0-9])([0-9]+)\s*G(?:B)?(?![a-z0-9])", re.IGNORECASE)
GPU_CAPACITY = re.compile(r"(?<![a-z0-9])O?([0-9]+)\s*G(?:B)?(?![a-z0-9])", re.IGNORECASE)
GPU_CORE = re.compile(r"(?<![a-z0-9])(?:GEFORCE\s+)?RTX\s*([0-9]{4})(?:\s*(TI))?(?![a-z0-9])", re.IGNORECASE)
GPU_MODELS = {"rtx-5070": (False, 12), "rtx-5070-ti": (True, 16)}
GPU_SUFFIX = re.compile(
    r"(?:(?:\s*)(?:OC|PLUS|SFF|WHITE|BLACK|V[2-9]|[23]X|PRO|MAX|D7|"
    r"豪华版|旗舰版|白色版|白色|雪白版|黑金版|黑色|超频版|限量版))*"
)
GPU_BRANDS = (
    ("华硕", r"华硕|ASUS", r"PRIME(?:\s+O(?:12|16)G)?|TUF(?:\s+GAMING)?|ROG\s+(?:STRIX|ASTRAL)|DUAL|PROART|ATS(?:\s+O(?:12|16)G)?(?:\s+巨齿鲨)?"),
    ("微星", r"微星|MSI", r"GAMING\s+(?:DUKE|(?:X\s+)?TRIO|SLIM)|VENTUS|SHADOW|INSPIRE|VANGUARD|SUPRIM|魔龙|万图师"),
    ("映众", r"映众|INNO3D", r"曜夜|冰龙|ICHILL|TWIN\s+X2|X3"),
    ("耕升", r"耕升|GAINWARD", r"追风|踏雪|炫光|PHOENIX|PANTHER|GHOST"),
    ("技嘉", r"技嘉|GIGABYTE", r"EAGLE|GAMING|WINDFORCE|AERO|AORUS\s+(?:MASTER|ELITE)"),
    ("七彩虹", r"七彩虹|COLORFUL", r"战斧|(?:IGAME\s+)?(?:ULTRA|VULCAN|ADVANCED|NEPTUNE)(?:\s+W)?"),
    ("影驰", r"影驰|GALAX", r"金属大师|星曜|名人堂|大将|黑将|HOF|EX\s+GAMER"),
    ("索泰", r"索泰|ZOTAC", r"SOLID(?:\s+CORE)?|AMP(?:\s+EXTREME)?|TRINITY|天启|毁灭者|月白"),
    ("铭瑄", r"铭瑄|MAXSUN", r"电竞之心|ICRAFT|TURBO"),
    ("万丽", r"万丽|MANLI", r"雪狐|GALLARDO"),
)
GPU_EDITIONS = tuple(
    (brand, re.compile(rf"^(?:{aliases})(?![a-z0-9])\s*", re.IGNORECASE), re.compile(rf"(?:{editions}){GPU_SUFFIX.pattern}"))
    for brand, aliases, editions in GPU_BRANDS
)
ACCESSORY = re.compile(
    r"配件|定金|订金|预订|租赁|回收|空盒|包装盒|外壳|展示机|模型|风扇|散热器|"
    r"保护套|保护壳|收纳包|配件包|便携包|挂架|线缆|转接|手柄|电池|头带|遮光罩|镜片|底座|"
    r"充电器|充电宝|追踪器|键盘|面罩|(?:accessor(?:y|ies)|case|repair|strap|lens|controller)\b",
    re.IGNORECASE,
)
NOT_DESKTOP_GPU = re.compile(
    r"笔记本|游戏本|移动版|整机|主机|台式机|工作站|准系统|显卡坞|矿机|"
    r"\b(?:super|laptop|mobile|desktop|lhr|workstation)\b",
    re.IGNORECASE,
)
APPLE_VISION = re.compile(r"^(?:Apple|苹果)\s*Vision\s*Pro(?![a-z0-9])", re.IGNORECASE)
PICO_SPACE = re.compile(r"^PICO\s*Space\s*Pro(?![a-z0-9])", re.IGNORECASE)
APPLE_CHIP = re.compile(r"(?<![a-z0-9])M([0-9]+)(?![a-z0-9])", re.IGNORECASE)
OTHER_HEADSET_EDITION = re.compile(r"\b(?:max|ultra|plus)\b|二代|2代", re.IGNORECASE)


def price_cents(value):
    """Convert a positive yuan price with at most two fractional digits."""
    if not isinstance(value, (str, int, float, Decimal)):
        raise ValueError("金额缺失或格式无效。")
    amount = str(value)
    if not YUAN.fullmatch(amount):
        raise ValueError("金额缺失或格式无效。")
    cents = int(Decimal(amount) * 100)
    if not cents:
        raise ValueError("金额必须为正数。")
    return cents


def result_items(result):
    def items_of(payload):
        if not isinstance(payload, dict):
            return None
        body = payload.get("data", payload)
        if (isinstance(body, dict) and isinstance(body.get("items"), list)
                and type(body.get("pageNo")) is int and body["pageNo"] == 1
                and type(body.get("hasNext")) is bool):
            return body["items"]
        return None

    if not isinstance(result, dict) or result.get("isError") is True:
        raise ValueError("转转未返回可读的在售结果。")
    items = items_of(result.get("structuredContent"))
    if items is not None:
        return items
    content = result.get("content")
    if isinstance(content, list) and content and isinstance(content[0], dict):
        block = content[0]
        if block.get("type") == "text" and isinstance(block.get("text"), str):
            try:
                items = items_of(json.loads(block["text"]))
            except (ValueError, RecursionError):
                pass
            if items is not None:
                return items
    raise ValueError("转转未返回可读的在售结果。")


def gpu_variant(title, product):
    core = list(GPU_CORE.finditer(title))
    if len(core) != 1 or NOT_DESKTOP_GPU.search(title):
        return None
    match = core[0]
    ti, vram = GPU_MODELS[product]
    if match[1] != "5070" or bool(match[2]) != ti:
        return None
    if any(int(capacity) != vram for capacity in GPU_CAPACITY.findall(title)):
        return None
    board = title[:match.start()] + " " + title[match.end():]
    board = " ".join(CAPACITY.sub(" ", re.sub(r"显卡\s*$", "", board)).upper().split())
    for brand, brand_prefix, edition in GPU_EDITIONS:
        match = brand_prefix.match(board)
        if match:
            spec = board[match.end():]
            if edition.fullmatch(spec):
                core_name = "RTX 5070 Ti" if ti else "RTX 5070"
                return f"{brand} {core_name} {spec}"
            return None
    return None


def headset_matches(title, product):
    if OTHER_HEADSET_EDITION.search(title):
        return False
    capacities = CAPACITY.findall(title)
    if product == "vision-pro":
        return capacities == ["256"] and bool(APPLE_VISION.match(title)) and APPLE_CHIP.findall(title) == ["5"] and not re.search(
            r"iPad|iPhone|MacBook|Mac\s+mini|PICO", title, re.IGNORECASE,
        )
    return sorted(capacities) in (["256"], ["16", "256"]) and bool(PICO_SPACE.match(title)) and not re.search(
        r"PICO\s*4|Apple|苹果|Vision\s*Pro", title, re.IGNORECASE,
    )


def listing_observations(result, product, now):
    if product not in GPU_MODELS and product not in {"vision-pro", "pico-space-pro"}:
        raise ValueError("该商品尚无转转在售匹配规则。")
    groups = defaultdict(list)
    seen = set()
    for item in result_items(result):
        if not isinstance(item, dict) or item.get("businessType") != "CONSUMER_ELECTRONICS":
            continue
        offer_id, title, grade, url = (item.get(key) for key in ("infoId", "title", "chengSe", "jumpUrl"))
        if not all(isinstance(value, str) for value in (offer_id, title, grade, url)):
            continue
        if offer_id in seen or not OFFER_ID.fullmatch(offer_id) or not OFFER_LINK.fullmatch(url):
            continue
        condition = grade.strip().upper()
        if not CONDITION.fullmatch(condition):
            continue
        title = GRADE_PREFIX.sub("", " ".join(unicodedata.normalize("NFKC", title).split()))
        if not title or len(title) > 160 or ACCESSORY.search(title):
            continue
        variant = ""
        if product in GPU_MODELS:
            variant = gpu_variant(title, product)
            if not variant:
                continue
        elif not headset_matches(title, product):
            continue
        try:
            cents = price_cents(item.get("price"))
        except ValueError:
            continue
        seen.add(offer_id)
        groups[(variant, condition)].append((cents, url))

    points = []
    for (variant, condition), offers in sorted(groups.items()):
        offers.sort()
        count = len(offers)
        lower, upper = offers[(count - 1) // 2], offers[count // 2]
        point = {
            "date": now.date().isoformat(),
            "product": product,
            "source": "zhuanzhuan",
            "kind": "used",
            "cents": (lower[0] + upper[0] + 1) // 2,
            "url": lower[1],
            "condition": condition,
            "checkedAt": now.isoformat(timespec="seconds"),
            "samples": count,
            "note": "转转本次检索的同规格、同品相在售挂牌价中位数。链接为一条挂牌样本。",
        }
        if variant:
            point["variant"] = variant
        points.append(point)
    return points
