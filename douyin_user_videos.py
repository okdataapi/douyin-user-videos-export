#!/usr/bin/env python3
"""抖音博主作品导出：主页链接、分享文字、sec_uid 或账号名 → CSV / Excel，带点赞、评论、转发、收藏。

Export every video a Douyin account posted, newest first, to CSV or Excel: no Douyin login, no cookies, no browser.
Data comes from the okdata API (https://okdata.online/?src=gh-douyin-user-videos-export); the key goes in OKDATA_API_KEY or a .env file.
Python 3.9+, standard library only (Excel output needs `pip install openpyxl`).

    python3 douyin_user_videos.py https://www.douyin.com/user/MS4wLjABAAAA...
    python3 douyin_user_videos.py --name 瑞幸咖啡 --pages 3 --xlsx
    python3 douyin_user_videos.py "<App 里复制的主页分享文字>" --since 2026-12-01 --all
"""
from __future__ import annotations

import argparse
import csv
import http.client
import json
import os
import re
import sys
import time
import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any, Callable, Dict, Iterator, List, Optional
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

VERSION = "0.1.0"
SOURCE = "gh-douyin-user-videos-export"
SIGN_UP = f"https://okdata.online/zh/signup/?src={SOURCE}"
API = os.environ.get("OKDATA_BASE_URL", "https://api.okdata.online").rstrip("/")
VIDEOS, USER, SEARCH = "douyin.list.user_videos", "douyin.get.user", "douyin.search.users"
# Built-in prices (USD per call) for when the free catalog cannot be read; the live catalog wins.
PRICES = {VIDEOS: Decimal("0.0025"), USER: Decimal("0.0025"), SEARCH: Decimal("0.0025")}
FIELDS = ["author_name", "author_id", "video_id", "published_at_beijing", "published_at_utc", "type", "text", "hashtags",
          "views", "likes", "comments", "shares", "favorites", "url"]
SEC_UID = re.compile(r"(MS4wLjABAAAA[0-9A-Za-z_\-]{20,})")
ANY_LINK = re.compile(r"https?://[^\s，。]+")
STOP_RUN = {"unauthorized", "insufficient_balance", "key_budget_exceeded", "budget_reached"}
RETRY_STATUSES = {429, 500, 502, 503, 504}
BEIJING = timezone(timedelta(hours=8))


class ApiError(Exception):
    def __init__(self, code: str, message: str, *, charged: Optional[bool] = False, retry: str = "no",
                 retry_after: Optional[float] = None, amount: str = "0") -> None:
        super().__init__(f"{code}: {message}")
        self.code, self.charged, self.retry, self.retry_after = code, charged, retry, retry_after
        self.amount = Decimal(str(amount or "0"))


class Okdata:
    """The okdata calls this script makes: one fresh Idempotency-Key per call, safe retries, a spending cap."""

    def __init__(self, key: str, budget: Optional[Decimal] = None, sleep: Callable[[float], None] = time.sleep) -> None:
        self.key, self.budget, self.sleep = key, budget, sleep
        self.spent, self.calls, self.balance = Decimal("0"), 0, None
        self.caps = dict(PRICES)

    def headers(self, idempotency_key: Optional[str]) -> Dict[str, str]:
        h = {"Accept": "application/json", "User-Agent": f"{SOURCE}/{VERSION}"}
        if self.key:
            h["Authorization"] = f"Bearer {self.key}"
        if idempotency_key:
            h["Idempotency-Key"] = idempotency_key
        return h

    def prices(self) -> Dict[str, Decimal]:
        """Current prices from the free catalog (no key, no charge); the built-in table if it cannot be read."""
        try:
            live: Dict[str, Decimal] = {}
            for e in request_json(f"{API}/v1/catalog", self.headers(None), self.sleep)["data"]["endpoints"]:
                for name in [e["id"], *(e.get("previousIds") or [])]:
                    live[name] = Decimal(str(e["maxCharge"]))
            self.caps = {k: live.get(k, v) for k, v in PRICES.items()}
        except (ApiError, KeyError, TypeError, ValueError, ArithmeticError):
            self.caps = dict(PRICES)
        return self.caps

    def call(self, endpoint: str, **params: Any) -> Dict[str, Any]:
        cap = self.caps.get(endpoint, Decimal("0"))
        if self.budget is not None and self.spent + cap > self.budget:
            raise ApiError("budget_reached", f"再调一次最多 ${cap}，会超过 --budget ${self.budget}")
        query = urlencode({k: v for k, v in params.items() if v is not None})
        self.calls += 1
        try:
            body = request_json(f"{API}/v1/{endpoint.replace('.', '/')}?{query}", self.headers(str(uuid.uuid4())), self.sleep)
        except ApiError as err:
            if err.charged:
                self.spent += err.amount
            raise
        billing = (body.get("meta") or {}).get("billing") or {}
        self.spent += Decimal(str(billing.get("amount") or "0"))
        self.balance = billing.get("balance_after", self.balance)
        return body


def _http_error(exc: HTTPError) -> ApiError:
    try:
        body = json.loads(exc.read().decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        body = None
    if isinstance(body, dict) and "code" in body:
        return ApiError(str(body["code"]), str(body.get("message")), charged=body.get("charged", False),
                        retry=str(body.get("retry", "no")), retry_after=body.get("retry_after_seconds"),
                        amount=body.get("amount") or "0")
    return ApiError(f"http_{exc.code}", str(exc.reason), charged=None, retry="yes" if exc.code in RETRY_STATUSES else "no")


def request_json(url: str, headers: Dict[str, str], sleep: Callable[[float], None] = time.sleep) -> Dict[str, Any]:
    """GET with up to 2 retries on the same Idempotency-Key, so a lost answer is replayed rather than run twice."""
    retries, waits, ambiguous = 0, 0, False
    while True:
        try:
            with urlopen(Request(url, headers=headers), timeout=90) as resp:
                body = json.loads(resp.read().decode("utf-8"))
            if isinstance(body, dict) and body.get("code") == "ok":
                return body
            err = (ApiError(str(body.get("code")), str(body.get("message"))) if isinstance(body, dict)
                   else ApiError("bad_response", "unexpected answer", charged=None, retry="same_key"))
        except HTTPError as exc:
            err = _http_error(exc)
        except (OSError, ValueError, http.client.HTTPException) as exc:  # network, timeout, cut-off or non-JSON body
            err = ApiError("connection_error", str(exc), charged=None, retry="same_key")
        ambiguous = ambiguous or err.charged is None
        if err.code == "rate_limited" and waits < 5:
            waits += 1
            sleep(_wait(err.retry_after, 1.0))
            continue
        if err.retry not in ("yes", "same_key") or retries == 2:
            if ambiguous and err.charged is False:
                err.charged = None  # an earlier attempt may still finish on the server
            raise err
        sleep(_wait(err.retry_after, 2.0 ** retries))
        retries += 1


def _wait(value: Any, default: float) -> float:
    try:
        return min(max(float(value), 0.0), 30.0)
    except (TypeError, ValueError):
        return default


def load_key() -> str:
    """OKDATA_API_KEY from the environment, else from a .env file in this folder or the current one."""
    key = os.environ.get("OKDATA_API_KEY", "").strip()
    for env in (Path.cwd() / ".env", Path(__file__).resolve().parent / ".env"):
        if key or not env.is_file():
            continue
        for line in env.read_text(encoding="utf-8").splitlines():
            name, _, value = line.partition("=")
            if name.strip() == "OKDATA_API_KEY":
                key = value.strip().strip("'\"")
    return key


def use_utf8() -> None:
    for stream in (sys.stdin, sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace" if stream is sys.stderr else "strict")


def log(message: str) -> None:
    print(message, file=sys.stderr, flush=True)


def usd(amount: Any) -> str:
    return f"${Decimal(str(amount or '0')).normalize():f}"


def beijing(iso: Optional[str]) -> str:
    if not iso:
        return ""
    try:
        return datetime.fromisoformat(iso.replace("Z", "+00:00")).astimezone(BEIJING).strftime("%Y-%m-%d %H:%M:%S")
    except ValueError:
        return iso


def cell(value: Any) -> Any:
    """Text that starts like a spreadsheet formula gets a leading ' so Excel shows it instead of running it."""
    return "'" + value if isinstance(value, str) and value[:1] in ("=", "+", "-", "@", "\t", "\r") else value


def next_cursor(body: Dict[str, Any]) -> Optional[str]:
    return (body.get("page") or {}).get("next_cursor") or None


def needs_lookup(target: str) -> bool:
    return not SEC_UID.search(target)


def account_id(ok: Okdata, target: str) -> str:
    """A sec_uid from a sec_uid, a douyin.com/user/ link, or a share text / v.douyin.com short link (one lookup call)."""
    t = target.strip()
    found = SEC_UID.search(t)
    if found:
        return found.group(1)
    link = ANY_LINK.search(t)
    if not link:
        raise ApiError("invalid_params", f"认不出抖音主页链接或 sec_uid：{t[:60]!r}（只知道名字的话用 --name）")
    return str(ok.call(USER, url=link.group(0))["data"]["item"]["id"])


def find_account(ok: Okdata, name: str, pick: Optional[int]) -> str:
    """--name: one account search; the exact name if there is one, else the most-followed match, or --pick N."""
    items = ok.call(SEARCH, query=name)["data"]["items"]
    if not items:
        raise ApiError("not_found", f"抖音上没搜到叫“{name}”的账号")
    for i, a in enumerate(items[:5], 1):
        log(f"  {i}. {a.get('name')}  粉丝 {a.get('followers')}  作品 {a.get('posts')}  {a.get('id')}")
    if pick:
        chosen = items[min(pick, len(items)) - 1]
    else:
        exact = [a for a in items if (a.get("name") or "").strip() == name.strip()]
        chosen = max(exact or items[:5], key=lambda a: a.get("followers") or 0)
    log(f"  选了：{chosen.get('name')}（换一个用 --pick 序号）")
    return str(chosen["id"])


def row(v: Dict[str, Any]) -> Dict[str, Any]:
    author, m = v.get("author") or {}, v.get("metrics") or {}
    return {"author_name": author.get("name"), "author_id": author.get("id"), "video_id": v.get("id"),
            "published_at_beijing": beijing(v.get("published_at")), "published_at_utc": v.get("published_at"),
            "type": v.get("type"), "text": v.get("text") or v.get("title"), "hashtags": " ".join(v.get("hashtags") or []),
            "views": m.get("views"), "likes": m.get("likes"), "comments": m.get("comments"), "shares": m.get("shares"),
            "favorites": m.get("favorites"), "url": v.get("url")}


def video_rows(ok: Okdata, sec_uid: str, args: argparse.Namespace) -> Iterator[Dict[str, Any]]:
    """The account's videos page by page, each once; with --since, only videos from that day on."""
    cursor, page, seen = None, 0, set()
    while args.all or page < args.pages:
        body = ok.call(VIDEOS, id=sec_uid, sort=args.sort, cursor=cursor)
        page += 1
        items = body["data"]["items"]
        fresh = [v for v in items if str(v.get("id")) not in seen]
        seen.update(str(v.get("id")) for v in fresh)
        kept = [v for v in fresh if not args.since or (v.get("published_at") or "") >= args.since]
        log(f"  第 {page} 页：{len(items)} 条{f'，留下 {len(kept)} 条' if len(kept) < len(items) else ''}，"
            f"扣费 {usd((body.get('meta') or {}).get('billing', {}).get('amount'))}")
        for v in kept:
            yield row(v)
        cursor = next_cursor(body)
        too_old = args.since and args.sort == "latest" and fresh and not kept  # pinned old videos sit beside newer ones
        if not cursor or (items and not fresh) or too_old:
            return


def save(rows: List[Dict[str, Any]], base: Path, xlsx: bool, as_json: bool) -> List[str]:
    base.parent.mkdir(parents=True, exist_ok=True)
    files = [str(base.with_suffix(".csv"))]
    with open(files[0], "w", newline="", encoding="utf-8-sig") as f:  # BOM: Excel opens the Chinese text correctly
        writer = csv.DictWriter(f, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows({k: cell(v) for k, v in r.items()} for r in rows)
    if as_json:
        files.append(str(base.with_suffix(".jsonl")))
        with open(files[-1], "w", encoding="utf-8") as f:
            f.writelines(json.dumps(r, ensure_ascii=False) + "\n" for r in rows)
    if xlsx:
        try:
            from openpyxl import Workbook  # optional dependency
        except ImportError:
            log("  没装 openpyxl，跳过 Excel（pip install openpyxl）；CSV 用 Excel 也能直接打开")
            return files
        wb = Workbook()
        ws = wb.active
        ws.append(FIELDS)
        for r in rows:
            ws.append([r.get(k) for k in FIELDS])
            for c in ws[ws.max_row]:
                if isinstance(c.value, str):
                    c.data_type = "s"  # stored as text: a comment starting with = stays a comment
        files.append(str(base.with_suffix(".xlsx")))
        wb.save(files[-1])
    return files


def read_targets(args: argparse.Namespace) -> List[str]:
    targets = list(args.accounts)
    if args.file:
        with open(args.file, encoding="utf-8") as f:
            targets += [line.strip() for line in f if line.strip() and not line.startswith("#")]
    return targets


def parse_args(argv: Optional[List[str]]) -> argparse.Namespace:
    p = argparse.ArgumentParser(description="抖音博主作品导出成 CSV / Excel（okdata API，不用登录抖音）。Export a Douyin account's videos to CSV or Excel.")
    p.add_argument("accounts", nargs="*", help="主页链接、分享文字或 sec_uid，可以给多个 / profile links, share texts or sec_uids")
    p.add_argument("--name", help="只知道账号名时用：先搜一次账号 / search the account by name first")
    p.add_argument("--pick", type=int, help="和 --name 一起用：选搜索结果里的第几个")
    p.add_argument("--file", help="一行一个博主的文本文件 / a file with one account per line")
    p.add_argument("--pages", type=int, default=5, help="每个博主读几页，每页约 20 条（默认 5）")
    p.add_argument("--all", action="store_true", help="读到最后一页，花费受 --budget 限制")
    p.add_argument("--since", help="只要这天及以后发的（如 2026-12-01，按 UTC 日期），读到更早的就停")
    p.add_argument("--sort", choices=["latest", "most_liked"], default="latest", help="latest 从新到旧（默认），most_liked 点赞最多在前")
    p.add_argument("--out", default="out", help="输出目录（默认 out）")
    p.add_argument("--xlsx", action="store_true", help="另存 Excel（需要 openpyxl）")
    p.add_argument("--json", action="store_true", help="另存 JSON Lines")
    p.add_argument("--budget", type=Decimal, default=Decimal("0.5"), help="这次最多花多少美元（默认 0.5）")
    p.add_argument("--dry-run", action="store_true", help="只看计划和最多花多少，不调用收费接口")
    args = p.parse_args(argv)
    if args.pages < 1 or (args.pick is not None and args.pick < 1):
        p.error("--pages 和 --pick 至少是 1")
    if args.since and not re.match(r"^\d{4}-\d{2}-\d{2}$", args.since):
        p.error("--since 的格式是 YYYY-MM-DD，比如 2026-12-01")
    args.targets = read_targets(args)
    if not args.targets and not args.name:
        p.error("给至少一个主页链接、分享文字或 sec_uid，或者用 --name / --file")
    return args


def plan(args: argparse.Namespace, caps: Dict[str, Decimal]) -> Decimal:
    """Print what the run will fetch and return the most it can cost."""
    n = len(args.targets) + (1 if args.name else 0)
    lookups = sum(needs_lookup(t) for t in args.targets) + (1 if args.name else 0)
    most = caps[USER] * lookups + (Decimal("0") if args.all else caps[VIDEOS] * n * args.pages)
    pages = "读到最后一页" if args.all else f"最多 {args.pages} 页（约 {args.pages * 20} 条作品）"
    extra = f" + {lookups} 次找账号" if lookups else ""
    cost = f"花费受 --budget {usd(args.budget)} 限制" if args.all else f"最多 {usd(most)}"
    log(f"计划：{n} 个博主，每个{pages}{extra}；{cost}")
    return most


def main(argv: Optional[List[str]] = None) -> int:
    use_utf8()
    args = parse_args(argv)
    key = load_key()
    ok = Okdata(key, budget=args.budget)
    most = plan(args, ok.prices())
    over = most > args.budget
    if over:
        log(f"最多要 {usd(most)}，超过了 --budget {usd(args.budget)}：调大 --budget 或减少 --pages")
    if args.dry_run:
        return 3 if over else 0
    if not key:
        log(f"还没有 Key：到 {SIGN_UP} 注册，新 key 自带 $0.20 试用额度。")
        log("拿到后 export OKDATA_API_KEY=okd_...（或写进 .env），再跑同一条命令。")
        return 2
    if over:
        return 3
    jobs = ([("name", args.name)] if args.name else []) + [("link", t) for t in args.targets]
    stopped: Optional[ApiError] = None
    for i, (kind, target) in enumerate(jobs, 1):
        log(f"[{i}/{len(jobs)}] {target[:80]}")
        rows: List[Dict[str, Any]] = []
        sec_uid = ""
        try:
            sec_uid = find_account(ok, target, args.pick) if kind == "name" else account_id(ok, target)
            rows.extend(video_rows(ok, sec_uid, args))
        except ApiError as err:
            if err.code in STOP_RUN:
                stopped = err
            else:
                log(f"  跳过：{err}（扣费：{'是' if err.charged else '未知' if err.charged is None else '否'}）")
        if rows:
            files = save(rows, Path(args.out) / sec_uid, args.xlsx, args.json)
            log(f"  {rows[0]['author_name']}：{len(rows)} 条作品，存到 {', '.join(files)}")
        if stopped:
            break
    if stopped:
        log(f"停下了：{stopped}；已经拿到的已存好")
    balance = f"，余额 {usd(ok.balance)}" if ok.balance is not None else ""
    log(f"调用 {ok.calls} 次，共扣费 {usd(ok.spent)}{balance}。")
    return 1 if stopped and stopped.code != "budget_reached" else 0


if __name__ == "__main__":
    sys.exit(main())
