import asyncio

from maildrop_cx_easy_wrapper import AsyncMailDropWeb


async def main():
    md = AsyncMailDropWeb()
    domains = await md.suffixes()
    print(domains)
    print(await md.new_address(suffix=domains[0]))
    msg = await md.wait_for_message(timeout=180, interval=10)
    print(msg.subject, msg.sender, msg.otp)


asyncio.run(main())
