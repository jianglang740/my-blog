# Sveltia CMS 内容后台

这是用开源 [Sveltia CMS](https://github.com/sveltia/sveltia-cms) 替换自研编辑器的第一版配置。它直接编辑仓库里的 Markdown，通过 GitHub OAuth 登录，发布时由 CMS 调用 GitHub API 提交，仍然走现有 GitHub Actions 构建。

## 目录

```text
cms/admin/
├── index.html     # Sveltia CMS 入口
└── config.yml     # GitHub backend、collections、字段
```

## 部署位置

Sveltia CMS 是纯静态页面，有两种放法：

1. **放在博客站点的 `/admin/`**：把 `cms/admin/` 复制到 `static/admin/`，构建后访问 `https://你的域名/admin/`。
2. **独立子域名**：用 Caddy/Nginx 把 `admin.example.com` 指向这个目录。

推荐第 1 种：和博客同源，配置最少，也不需要额外反向代理。

## GitHub OAuth

Sveltia CMS 的 GitHub backend 需要一个 OAuth 代理。可以用官方的 `sveltia-cms-auth` 部署到 Cloudflare Workers（免费额度足够）：

1. 在 GitHub → Settings → Developer settings → OAuth Apps 新建应用：
   - Homepage URL：`https://你的域名`
   - Authorization callback URL：`https://你的-auth-worker.workers.dev/callback`
2. 部署 `sveltia-cms-auth`，配置环境变量：
   - `GITHUB_CLIENT_ID`
   - `GITHUB_CLIENT_SECRET`
   - `ALLOWED_DOMAINS`：你的博客域名
3. 修改 `config.yml`：

```yaml
backend:
  name: github
  repo: jianglang740/my-blog
  branch: main
  base_url: https://你的-auth-worker.workers.dev
  auth_endpoint: auth
```

4. 打开 `/admin/`，用 GitHub 登录并授权。

OAuth App 只申请 `repo` 权限；CMS 只能操作这个仓库，不需要在服务器上保存密码或 token。

## Collections

当前配置了两个 collection：

- **技术长文**：`content/post`，支持嵌套目录，字段为 title/date/lastmod/categories/tags/weight/body。
- **研究笔记**：`content/factor`，字段为 title/date/lastmod/group/status/summary/tags/draft/math/body。

没有配置的 front matter 字段，Sveltia 在保存时可能会丢弃；迁移旧文章前先在测试分支上改一篇，确认字段没有丢。后续再补 `cta`、`projects`、`books`。

## 图片与 Page Bundle

当前 `media_folder` 是 `static/uploads`，适合普通文章的外链图片，但**不符合博客“图片跟 page bundle 放一起”的约定**。

如果 CMS 要直接编辑 page bundle（`index.md` + 同目录图片），需要改成按 collection/entry 配置媒体目录，并用 `path` 模板让新条目生成 `{{slug}}/index.md`。这部分要在测试文章上验证后再切换，避免图片被写到错误目录。

## 与现有自研后台的关系

`admin-system/admin-app` 仍然保留，作为本地预览和过渡方案；Sveltia 跑通后可以只保留 CMS + Umami + Metabase，自研编辑器下线。

## 已知限制

- Sveltia 是较新的项目，Hugo shortcode、`relref` 和复杂 front matter 的编辑体验需要在真实文章上验证。
- CMS 的 Markdown 预览不等同于 Hugo 构建结果；最终效果仍用 `hugo server` 检查。
- 媒体目录和 page bundle 需要单独配置，当前版本先按 `static/uploads` 处理。
- 没有在本地做端到端 OAuth 测试；需要部署后用一个测试分支验证首次登录、保存和发布。
