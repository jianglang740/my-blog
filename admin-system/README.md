# 博客后台 MVP

这是一个**独立于 Hugo 站点**的最小后台，放在仓库根目录的 `admin-system/`，不会影响现有 Pages 构建。

它解决三件事：

1. 用一个管理员账号登录，浏览、编辑 `content/` 下的 Markdown；
2. 新建普通长文或研究笔记，上传图片；
3. 点“发布”后提交并推送到 GitHub，触发现有 GitHub Actions 重新构建站点。

访问统计和数据看板也放在同一套 Docker Compose 里：Umami 负责 PV/UV/来源/事件，Metabase 负责 SQL 报表和漏斗。后台首页只是这些服务的入口。

> 这是 MVP，不是生产级 CMS。它没有所见即所得编辑器、多人协作、CSRF 防护和细粒度权限；适合单管理员、低频发布。正式使用前请至少按本文“安全”一节处理。

## 架构

```text
admin.example.com   → Caddy → admin-app:8000   （Basic Auth + Markdown 编辑 + git push）
stats.example.com   → Caddy → Umami:3000       （访问统计）
bi.example.com      → Caddy → Metabase:3000    （SQL 看板）
                       └── PostgreSQL          （Umami + Metabase 各一个库）
```

内容仍然是 Git 里的 Markdown，后台不保存数据库副本。发布流程：

```text
后台保存 → git add content/ → git commit → git push → GitHub Actions → Pages / 服务器
```

## 目录

```text
admin-system/
├── docker-compose.yml
├── Caddyfile
├── .env.example
├── postgres/init.sql
└── admin-app/
    ├── Dockerfile
    ├── requirements.txt
    ├── main.py
    └── git-askpass.sh
```

## 快速开始

### 1. 准备

服务器需要：

- Docker + Docker Compose
- 三个子域名解析到服务器 IP：`admin`、`stats`、`bi`
- 服务器安全组放行 80/443（不要放行 8000/3000/5432）
- 服务器上 clone 一份博客仓库，例如 `/srv/my-blog`

```bash
cd /srv/my-blog/admin-system
cp .env.example .env
```

编辑 `.env`，至少改：

- `ADMIN_DOMAIN` / `STATS_DOMAIN` / `BI_DOMAIN`
- `ADMIN_PASSWORD`
- `POSTGRES_PASSWORD`
- `UMAMI_APP_SECRET`
- `GITHUB_TOKEN`（fine-grained PAT，只给当前仓库 `Contents: Read/Write`）
- `REPO_PATH=/srv/my-blog`
- `SITE_URL` / `STATS_URL` / `BI_URL`

### 2. 启动

```bash
docker compose up -d --build
docker compose ps
```

Caddy 会自动申请 HTTPS 证书。第一次启动后：

- 打开 `https://stats.example.com`，Umami 默认账号是 `admin` / `umami`，**登录后立刻改密码**。
- 在 Umami 里添加网站，拿到 `data-website-id`，再把统计脚本加到博客的 `<head>`。
- 打开 `https://bi.example.com`，按 Metabase 向导创建管理员账号，并连接到同一个 PostgreSQL 的 `umami` 库。
- 打开 `https://admin.example.com`，浏览器会弹出 Basic Auth，输入 `.env` 里的 `ADMIN_USER` / `ADMIN_PASSWORD`。

### 3. 在博客里加统计脚本

在 Hugo 的 head partial 里加入（地址和 ID 换成你自己的）：

```html
<script defer src="https://stats.example.com/script.js"
        data-website-id="你的-website-id"></script>
```

如果暂时不想改主题，也可以先只部署后台，统计脚本以后再加。

## 本地预览（不需要云服务器）

### 只看文章最终效果

在博客仓库根目录：

```bash
hugo server -D
```

打开 `http://localhost:1313/`。这是 Hugo 自己的预览，shortcode、公式、图片、relref 都会按真实站点渲染。

### 用后台编辑器预览

先启动 Docker Desktop，然后在 `admin-system/`：

```bash
cp .env.example .env
# 至少改 ADMIN_PASSWORD；REPO_PATH 保持 .. 即可
docker compose -f docker-compose.yml -f docker-compose.local.yml up admin
```

打开 `http://localhost:8000`，输入 `.env` 里的管理员账号即可使用编辑器、工具栏和右侧预览。这个模式只启动 admin，不启动 Caddy/Umami/Metabase，也不需要域名和云服务器。

### 本地预览访问统计和数据看板

```bash
docker compose -f docker-compose.yml -f docker-compose.local.yml up -d db umami metabase
```

- Umami：`http://localhost:3000`，首次登录 `admin` / `umami`，登录后先改密码。
- Metabase：`http://localhost:3001`，按向导创建管理员账号并连接 `umami` 数据库。
- 后台左侧的“访问统计”“数据看板”会指向这两个本地地址。

首次启动需要拉取 Umami/Metabase 镜像，Metabase 镜像比较大；如果 Docker 拉取超时，先按 Docker Desktop 的代理设置处理网络。

注意：后台的右侧预览是浏览器端 marked + KaTeX，依赖 cdnjs；如果 CDN 访问不了，预览会退化为提示文字，但保存和发布不影响。需要看最终效果时，仍以 `hugo server` 为准。

## 后台怎么用

- 首页列出 `content/` 下所有 Markdown（不含 `_index`）。
- 点标题进入编辑页，可改标题、日期、group、status、summary、tags 和正文。
- 正文上方有 Markdown 工具栏：加粗、斜体、标题、引用、列表、代码、链接、表格、公式和图片。
- 右侧是实时预览，使用浏览器端 marked + KaTeX 渲染；Hugo shortcode / relref 不会展开，最终效果以构建后的页面为准。
- “保存”只写文件，不提交；可以连续改。
- “发布”会执行 `git add content/`、`git commit`、`git push origin main`。
- 推送成功后，GitHub Actions 按现有流程构建并发布 Pages。
- 图片通过工具栏的“图片”按钮上传，保存到当前 Markdown 同目录，并自动在光标处插入 `![文件名](文件名)`；page bundle 请编辑 `index.md`。
- 未识别的 front matter 字段会以 JSON 隐藏字段保留，不会被这次编辑丢掉。

## 安全

这是 MVP，默认只做了 HTTP Basic Auth。上线前至少做：

1. 只通过 HTTPS 访问；不要把 `admin` 的 8000 端口直接暴露。
2. 使用长随机密码；不要用 `admin/admin`。
3. GitHub Token 只给当前仓库的 Contents 读写权限，不要用全权限 token。
4. 建议在 Caddy 前面再套一层 **Cloudflare Access** 或 Tailscale，只允许自己的邮箱/设备访问 `admin` 子域名。
5. 数据库只在内网；定期备份 `db_data`。
6. 当前没有 CSRF token、登录限流和审计日志，不要把它当成多人后台。

## 已知限制

- 预览是浏览器端的近似渲染，Hugo shortcode、relref、页面资源解析不会展开；最终以构建结果为准。
- 预览依赖浏览器访问 cdnjs 的 marked / KaTeX；如果服务器或网络访问不了 CDN，预览会退化为提示文字，但编辑和发布不受影响。
- 工具栏是 Markdown 语法快捷插入，不是 Word 式富文本；预览和正文始终是 Markdown。
- 图片只支持 png/jpg/webp/gif，且只能上传到当前 Markdown 同目录。
- 不支持自动 `git pull`；如果远程有新提交，先在服务器仓库手动 `git pull --rebase`，否则发布可能被拒绝。
- 只提交 `content/`，不会提交 `static/`、模板或配置。
- Metabase 目前用同一个数据库用户；生产环境建议建只读用户。
- 没有登录页面，使用浏览器 Basic Auth 弹窗；后续可换成 Authentik/Cloudflare Access。

## 下一步

- 统计：先看 Umami 的 PV/UV/来源，再给关键按钮加 `data-umami-event`，例如 `github_click`、`subscribe_click`。
- 转化：在 Metabase 里做“访问 → 项目页 → GitHub 点击”的漏斗。
- 内容：已新增 [Sveltia CMS 配置](cms/README.md)，优先用它替换自研编辑器；跑通 OAuth 和一篇测试文章后再下线 `admin-app`。
- 部署：如果云服务器也要托管博客，建议 GitHub Actions 构建后 `rsync public/` 到服务器，而不是在服务器上 `git pull + hugo`。
