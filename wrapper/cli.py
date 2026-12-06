from __future__ import annotations

import argparse
import asyncio
import sys
from pathlib import Path

from . import client as core
from .aio import AsyncMailDropWeb
from .exceptions import MailDropWebError


def interval_arg(value: str) -> float:
    try:
        sec = float(value)
    except ValueError:
        raise argparse.ArgumentTypeError(f"数値で指定してください: {value}") from None
    if not core.MIN_POLL_INTERVAL <= sec <= core.MAX_POLL_INTERVAL:
        raise argparse.ArgumentTypeError(
            f"{core.MIN_POLL_INTERVAL:g}〜{core.MAX_POLL_INTERVAL:g} 秒の範囲で指定してください")
    return sec


async def pick_domain(md: AsyncMailDropWeb, choice: str | None) -> str | None:
    domains = await md.suffixes()
    if choice is None and sys.stdin.isatty():
        for i, d in enumerate(domains, 1):
            print(f"{i}) {d}", file=sys.stderr)
        choice = input("ドメイン [1]: ").strip() or None
    if choice is None:
        return None
    if choice.isdigit() and 1 <= int(choice) <= len(domains):
        return domains[int(choice) - 1]
    return choice


async def make_address(md: AsyncMailDropWeb, args) -> str:
    domain = await pick_domain(md, args.domain)
    return await md.new_address(args.prefix, domain)


def show(msg) -> None:
    print(f"\n{msg.address}  {msg.date}")
    print(f"From: {msg.sender}")
    print(f"Subject: {msg.subject}")
    if msg.otp:
        print(f"Code: {msg.otp}")
    print(msg.text[:500])


async def cmd_domains(md, args):
    for i, d in enumerate(await md.suffixes(), 1):
        print(f"{i}\t{d}")


async def cmd_new(md, args):
    print(await make_address(md, args))


async def cmd_inbox(md, args):
    for m in await md.messages(args.address, limit=args.limit):
        code = f"  [{m.otp}]" if m.otp else ""
        print(f"{m.id}\t{m.date}\t{m.sender}\t{m.subject}{code}")


async def cmd_read(md, args):
    msg = await md.get_message(args.id, args.address)
    if args.html:
        print(msg.html or "")
        return
    print(f"From: {msg.sender}\nSubject: {msg.subject}\nDate: {msg.date}")
    if msg.otp:
        print(f"Code: {msg.otp}")
    for a in msg.attachments:
        print(f"File: {a.index} {a.filename} {a.size or ''}")
    print(f"\n{msg.text}")


async def cmd_save(md, args):
    msg = await md.get_message(args.id, args.address)
    indexes = [args.index] if args.index is not None else range(len(msg.attachments))
    for i in indexes:
        print(await md.download_attachment(msg, i, Path(args.out)))


async def cmd_watch(md, args):
    addresses = args.address or [await make_address(md, args)]
    for a in addresses:
        print(f"監視中: {a}", file=sys.stderr)

    async def follow(addr):
        async for msg in md.watch(addr, interval=args.interval):
            show(msg)

    await asyncio.wait_for(asyncio.gather(*map(follow, addresses)), args.timeout or None)


async def cmd_otp(md, args):
    addr = args.address
    if addr is None:
        addr = await make_address(md, args)
        print(f"待機中: {addr}", file=sys.stderr)
    print(await md.wait_for_otp(addr, timeout=args.timeout or None, interval=args.interval))


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="maildrop", description="maildrop.cx の使い捨てメールをコマンドラインから使う")
    p.add_argument("--base-url", default=core.DEFAULT_BASE_URL, help=argparse.SUPPRESS)
    sub = p.add_subparsers(dest="command", required=True)

    def command(name, func, help):
        sp = sub.add_parser(name, help=help)
        sp.set_defaults(func=func)
        return sp

    def new_opts(sp):
        sp.add_argument("-p", "--prefix", help="アドレスの @ より前（省略するとランダム）")
        sp.add_argument("-d", "--domain", help="ドメイン名か domains の番号（省略すると一覧から選ぶ）")

    def wait_opts(sp, timeout):
        sp.add_argument("-i", "--interval", type=interval_arg, default=10, metavar="秒",
                        help="確認間隔（5〜30、既定 10）")
        sp.add_argument("-t", "--timeout", type=float, default=timeout, metavar="秒",
                        help="待つ秒数（0 で無制限）")

    command("domains", cmd_domains, "選べるドメインを表示する")

    sp = command("new", cmd_new, "新しいアドレスを決める")
    new_opts(sp)

    sp = command("inbox", cmd_inbox, "受信箱を表示する")
    sp.add_argument("address")
    sp.add_argument("-n", "--limit", type=int, default=20)

    sp = command("read", cmd_read, "メールを読む")
    sp.add_argument("address")
    sp.add_argument("id")
    sp.add_argument("--html", action="store_true", help="本文を HTML のまま出す")

    sp = command("save", cmd_save, "添付ファイルを保存する")
    sp.add_argument("address")
    sp.add_argument("id")
    sp.add_argument("-i", "--index", type=int, help="添付の番号（省略すると全部）")
    sp.add_argument("-o", "--out", default=".", help="保存先ディレクトリ")

    sp = command("watch", cmd_watch, "新着メールを待ち続ける")
    sp.add_argument("address", nargs="*", help="省略すると新しく作る。複数指定できる")
    new_opts(sp)
    wait_opts(sp, 0)

    sp = command("otp", cmd_otp, "認証コードが届くまで待って表示する")
    sp.add_argument("address", nargs="?", help="省略すると新しく作る")
    new_opts(sp)
    wait_opts(sp, 180)

    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    md = AsyncMailDropWeb(base_url=args.base_url)
    try:
        asyncio.run(args.func(md, args))
    except KeyboardInterrupt:
        return 130
    except (MailDropWebError, TimeoutError, asyncio.TimeoutError, IndexError, ValueError) as e:
        print(f"エラー: {e or '時間切れです'}", file=sys.stderr)
        return 1
    return 0
