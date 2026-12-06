# maildrop_cx_easy_wrapper

[maildrop.cx](https://maildrop.cx/app) の非公式クライアントです。Web 画面が使っている API を直接呼ぶので、ブラウザもログインも API キーも要りません。標準ライブラリだけで動きます（Python 3.9 以上）。maildrop.cx とは無関係の非公式ツールです。

## CLI

```bash
python -m maildrop_cx_easy_wrapper domains
python -m maildrop_cx_easy_wrapper new -p mybox -d 2
python -m maildrop_cx_easy_wrapper watch
python -m maildrop_cx_easy_wrapper otp -t 120
python -m maildrop_cx_easy_wrapper inbox mybox@206969.xyz
python -m maildrop_cx_easy_wrapper read mybox@206969.xyz 123
python -m maildrop_cx_easy_wrapper save mybox@206969.xyz 123 -o downloads
```

`pip install .` すると `maildrop` コマンドでも呼べます。

ドメインは起動のたびにサーバーから取得します。`-d` には名前か `domains` の番号を渡せます。省略して端末から実行すると一覧が出るので、番号で選べます。

`watch` と `otp` の更新間隔は `-i` で 5〜30 秒（既定 10 秒）。`watch` はアドレスを複数並べると同時に監視します。

## ライブラリ

```python
import asyncio
from maildrop_cx_easy_wrapper import AsyncMailDropWeb

async def main():
    md = AsyncMailDropWeb()
    domains = await md.suffixes()
    addr = await md.new_address(suffix=domains[0])
    code = await md.wait_for_otp(addr, timeout=180, interval=10)

asyncio.run(main())
```

同期版は `MailDropWeb`、メソッドは同じ名前です。`watch()` は新着を古い順に返す非同期ジェネレーターです。

## 仕組み

| エンドポイント | 応答 |
|---|---|
| `GET /api/suffixes.php` | `["206969.xyz", ...]` |
| `GET /api/generate_prefix.php` | `{"prefix": "..."}` |
| `GET /api/emails.php?addr=&page=&limit=` | `{"emails": [...], "total": n}` または `{"reload": true}` |
| `GET /api/email_content.php?id=&addr=` | `{id, subject, from_addr, date, content, attachment}` |
| `GET /api/download.php?id=&addr=&i=` | 添付ファイル本体 |

`{"reload": true}` のアドレスは使えず、`AddressUnavailableError` になります。

## テスト

```bash
python -m unittest discover -s tests
```

## 注意

- 非公開 API なので予告なく変わることがあります。
- リクエストは 1 秒以上、確認は 5 秒以上空けます。非同期版も 1 本ずつ順番に送ります。
- `BlockedError` は Bot 対策などで JSON が返らなかったときです。回避せず、公式の API キー方式を検討してください。
- 利用規約を守り、学習目的で使ってください。

## ライセンス

MIT License © adhad。改変・再配布は自由です。
