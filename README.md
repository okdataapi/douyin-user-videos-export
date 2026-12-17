# 抖音博主作品怎么导出？贴主页链接或账号名，作品列表存成 Excel / CSV

抖音博主作品导出工具：把博主主页链接、App 里复制的主页分享文字、sec_uid，或者只是账号名，交给 `douyin_user_videos.py`，
这个号发的视频和图文从新到旧导出成 Excel 能直接打开的 CSV（也能另存 `.xlsx` 和 JSON Lines）：文案、话题、点赞、评论、转发、收藏、发布时间和作品链接。
**不用登录抖音，不用 Cookie，不开浏览器，也不用自己写爬虫**：一个 Python 文件，只用标准库，Python 3.9 以上就能跑。

适合：盯竞品和同行抖音号最近发了什么、哪条数据最好；批量导出多个博主的作品做达人筛选；把作品文案喂给 AI 拆选题。

[网页版：查抖音账号数据](https://okdata.online/zh/tools/douyin-account/?src=gh-douyin-user-videos-export) ·
[注册拿 Key](https://okdata.online/zh/signup/?src=gh-douyin-user-videos-export)（新 key 自带 $0.20 试用额度） ·
[作品列表接口文档](https://okdata.online/zh/apis/douyin/users/videos/list/?src=gh-douyin-user-videos-export) ·
[English](#english)

## 安装

```bash
npx skills add okdataapi/douyin-user-videos-export     # 装成 AI 助手的 Skill（Claude Code、Codex、Cursor 等）
# 或者直接用脚本：
git clone https://github.com/okdataapi/douyin-user-videos-export && cd douyin-user-videos-export
```

## 用法

```bash
export OKDATA_API_KEY=okd_...      # 或者 cp .env.example .env 再填进去；不要写进代码或提交到仓库

python3 douyin_user_videos.py https://www.douyin.com/user/MS4wLjABAAAA...                  # 主页链接，默认最多 5 页
python3 douyin_user_videos.py "长按复制此条消息，打开抖音搜索，查看TA的更多作品。 https://v.douyin.com/xxxx/"   # 主页分享文字原样粘贴
python3 douyin_user_videos.py --name 瑞幸咖啡 --xlsx                                      # 只知道名字：先搜一次账号
python3 douyin_user_videos.py --file creators.txt --since 2026-12-01                       # 一行一个博主，只要 12 月以后发的
python3 douyin_user_videos.py --name 瑞幸咖啡 --dry-run                                   # 只看计划和最多花多少，不调用
```

还没有 Key 也可以先跑：脚本只打印这次要读几页、最多花多少和去哪注册，不调用收费接口。

`douyin.com/user/` 后面 `MS4wLjABAAAA` 开头的那一串就是 sec_uid，链接里有它就不用多花一次调用；`v.douyin.com` 短链和分享文字要先解析一次。
用 `--name` 时脚本先搜一次账号，名字完全一样的优先，否则选粉丝最多的，并把前 5 个候选打印出来，选错了用 `--pick 序号` 换。
要导出作品下面的评论，把这里导出的链接交给姊妹仓库 [douyin-comments-export](https://github.com/okdataapi/douyin-comments-export)。

## 真实运行

2026 年 12 月 18 日，只给账号名，导出瑞幸咖啡官方号最近的作品：

```text
$ python3 douyin_user_videos.py --name 瑞幸咖啡 --pages 2 --json --budget 0.05
计划：1 个博主，每个最多 2 页（约 40 条作品） + 1 次找账号；最多 $0.0075
[1/1] 瑞幸咖啡
  1. 瑞幸咖啡官方旗舰店  粉丝 901346  作品 334  MS4wLjABAAAAtI0BhriyYFCrLtBZ9G3zwUsXD5O_6tOcI-s1gfphuGM
  2. 瑞幸咖啡  粉丝 8487866  作品 2085  MS4wLjABAAAAqToDPmMuXPVGt7jNJTgewNGXmImMr0EgMwiN0VygLOQ
  3. 瑞幸即享官方旗舰店  粉丝 2717732  作品 1175  MS4wLjABAAAAAQEpWm8alILmD7kjtdpAuQbr6X89wOpGFkX6R139X4-mf3acct_UqGHYlpgca2t0
  4. 瑞幸即享冻干咖啡直播间  粉丝 882559  作品 337  MS4wLjABAAAAz79rXwB2Te7-Boynp7WbLVkUME10LqOhuK-R-H2OOdE
  5. 瑞幸咖啡团购  粉丝 2118251  作品 867  MS4wLjABAAAAHL8c-t7bC32NuG9WYATIi-JMDSxqTIye3lHhNE7nyTVond2yYcRPiAJQ_jhRK-TD
  选了：瑞幸咖啡（换一个用 --pick 序号）
  第 1 页：20 条，扣费 $0.0025
  瑞幸咖啡：20 条作品，存到 out/MS4wLjABAAAAqToDPmMuXPVGt7jNJTgewNGXmImMr0EgMwiN0VygLOQ.csv, out/MS4wLjABAAAAqToDPmMuXPVGt7jNJTgewNGXmImMr0EgMwiN0VygLOQ.jsonl
调用 2 次，共扣费 $0.005，余额 $…。
```

这一次接口给了最新的一页（20 条）、没有给下一页，脚本就停了，第 2 页没有调用，也没有扣费。导出的前 8 行在
[examples/luckin-coffee.csv](examples/luckin-coffee.csv)（正文里 @ 到的账号名换成了 @某用户）。其中几行：

| published_at_beijing | type | text | likes | comments | shares | favorites |
|---|---|---|---:|---:|---:|---:|
| 2026-12-11 12:46:21 | image | 应沈阳瑞幸用户的建议，我们终于……拍了一组大片 #那痕么 | 581417 | 47857 | 486742 | 15806 |
| 2026-12-10 11:47:29 | image | 🎁 瑞幸咖啡×原神 周边攻略来咯！…… | 25205 | 2673 | 26038 | 6185 |
| 2026-12-09 14:00:00 | video | 这根香蕉，有点人脉 #瑞幸咖啡 #巴拿拿拿铁 #瑞幸联名海绵宝宝 | 1277 | 68 | 162 | 159 |
| 2026-12-08 11:00:00 | video | 香蕉可可酸奶上市！…… | 411 | 53 | 86 | 39 |

最前面几条可能是置顶作品，发布时间会比后面的早（比如这次第 1、2 行是 12 月 7 日和 6 月 8 日发的）。

## 导出哪些列

每个博主一个 `out/<sec_uid>.csv`（带 BOM，Excel 打开中文不乱码）；加 `--xlsx` 另存 `.xlsx`，加 `--json` 另存 `.jsonl`。

| 列 | 意思 |
|---|---|
| `author_name` / `author_id` | 博主昵称和 sec_uid |
| `video_id` / `url` | 作品 ID 和链接 |
| `published_at_beijing` / `published_at_utc` | 发布时间，北京时间和 UTC 各一列 |
| `type` | `video` 视频，`image` 图文 |
| `text` / `hashtags` | 文案和话题（话题用空格隔开） |
| `likes` / `comments` / `shares` / `favorites` | 点赞、评论、转发、收藏数 |
| `views` | 播放量：这个接口不给，留空 |

以 `=`、`+`、`-`、`@` 开头的文字，CSV 里会在前面加一个 `'`，免得 Excel 把它当公式执行；要原样的文字用 `--xlsx` 或 `--json`。

## 花多少

| 做什么 | 接口 | 价格 |
|---|---|---|
| 作品列表，每页约 20 条 | `douyin.list.user_videos` | $0.0025 / 页 |
| 用 `--name` 搜账号 | `douyin.search.users` | $0.0025 / 次 |
| 解析短链或分享文字 | `douyin.get.user` | $0.0025 / 次 |

价格以 [接口目录](https://api.okdata.online/v1/catalog) 为准，脚本每次运行前会读一次。按次计费，没有订阅，详见 [计费说明](https://okdata.online/zh/docs/billing/?src=gh-douyin-user-videos-export)。

- 开跑前先打印最多花多少；超过 `--budget`（默认 $0.5）就不跑；`--all` 读到 `--budget` 就停，已经拿到的照样存下。
- 没有下一页、或者一整页都和前面重复时就不再往下翻。
- 每次调用带一个新的 `Idempotency-Key`；网络断了重试同一页时沿用同一个，服务端直接返回第一次的结果。

## 参数

| 参数 | 默认 | 说明 |
|---|---|---|
| 博主 | | 主页链接、分享文字或 sec_uid，可以给多个 |
| `--name` | | 只知道账号名时用，先搜一次账号 |
| `--pick N` | | 和 `--name` 一起用：选搜索结果里的第 N 个 |
| `--file` | | 一行一个博主的文本文件（`#` 开头的行跳过） |
| `--pages N` | 5 | 每个博主最多读几页 |
| `--all` | 关 | 读到没有下一页（受 `--budget` 限制） |
| `--since` | | 只要这天及以后发的（如 `2026-12-01`，按 UTC 日期），读到更早的就停 |
| `--sort` | `latest` | `latest` 从新到旧，`most_liked` 点赞最多在前 |
| `--xlsx` | 关 | 另存 Excel（需要 `pip install openpyxl`） |
| `--json` | 关 | 另存 JSON Lines |
| `--out` | `out` | 输出目录 |
| `--budget` | 0.5 | 这次最多花多少美元 |
| `--dry-run` | 关 | 只看计划和最多花多少 |

## 在 AI 助手里用

装成 Skill（`npx skills add okdataapi/douyin-user-videos-export`）后直接说：“把这三个抖音号最近发的作品导出成 Excel，按点赞排，
告诉我哪条数据最好，先说最多花多少。”写法见 [SKILL.md](SKILL.md)。

也可以把 okdata 的远程 MCP（`https://api.okdata.online/mcp`）接进 Claude Code、Cursor 等，让 AI 直接调同样的接口。
Claude Code 在项目里放一个 `.mcp.json`，Key 从环境变量 `OKDATA_API_KEY` 读，不写进文件：

```json
{
  "mcpServers": {
    "okdata": {
      "type": "http",
      "url": "https://api.okdata.online/mcp",
      "headers": { "Authorization": "Bearer ${OKDATA_API_KEY}" }
    }
  }
}
```

其他客户端看 [MCP 接入说明](https://okdata.online/zh/mcp/?src=gh-douyin-user-videos-export)。多个平台一起盯竞品，用
[okdataapi/skills](https://github.com/okdataapi/skills) 里的 `okdata-competitors`。

## 常见问题

**导出抖音博主的作品要登录吗？** 不用。脚本用你的 okdata Key 调接口，不需要抖音账号、Cookie 或浏览器。

**sec_uid 在哪？** 电脑上打开博主主页，地址栏 `douyin.com/user/` 后面 `MS4wLjABAAAA` 开头的那一串；手里只有 App 分享文字就整段粘贴，或者直接用 `--name`。

**能批量导出多个博主吗？** 能。命令后面给多个主页链接，或者用 `--file` 给一个列表，每个博主各存一个文件。

**能导出全部作品吗？** 加 `--all`，脚本会一页页往下读，直到没有下一页或到了 `--budget`。不过 2026-12-18 实测两个账号，都只拿到最新的一页（约 20 条），接口没有给下一页。

**有播放量吗？** 这个接口不给播放量。单条视频的播放量见 [抖音视频播放量查询](https://okdata.online/zh/tools/douyin-play-count/?src=gh-douyin-user-videos-export)。

---

## English

**Export a Douyin account's videos to Excel or CSV, no login.** Give `douyin_user_videos.py` a Douyin (the Chinese TikTok) profile link,
the share text copied from the app, a sec_uid, or just the account name with `--name`. It saves the account's videos and image posts,
newest first, to a CSV that opens in Excel (`--xlsx` for an .xlsx file, `--json` for JSON Lines): caption, hashtags, likes, comments,
shares, saves, time posted and link. No Douyin account, no cookies, no browser, no scraper to maintain: one Python 3.9+ file, standard library only.

```bash
git clone https://github.com/okdataapi/douyin-user-videos-export && cd douyin-user-videos-export
export OKDATA_API_KEY=okd_...
python3 douyin_user_videos.py --name 瑞幸咖啡 --since 2026-12-01 --xlsx
```

A page of about 20 videos is $0.0025 and a name search $0.0025, pay per call with no subscription; the script prints the most a run can
cost before it starts and stops at `--budget`. Without a key it prints the plan and where to sign up, and calls nothing.
[Get a key](https://okdata.online/signup/?src=gh-douyin-user-videos-export): a new key comes with $0.20 of trial credit.
[Endpoint docs](https://okdata.online/apis/douyin/users/videos/list/?src=gh-douyin-user-videos-export) ·
[MCP server](https://okdata.online/mcp/?src=gh-douyin-user-videos-export)

## 说明

- 这是 [okdata](https://okdata.online/zh/?src=gh-douyin-user-videos-export) 的示例工具，和抖音没有关系；脚本只调用 okdata 的接口，本身没有爬虫。
- 只导出公开发布的作品。
- 测试：`python3 -m unittest discover -s tests`（本地模拟服务器，不联网、不花钱）。
- 问题和建议请提 issue。MIT 许可证。
