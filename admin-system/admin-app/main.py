"""博客内容后台 MVP。

只做三件事：
1. 浏览 / 编辑 content/ 下的 Markdown；
2. 新建普通长文或研究笔记；
3. 把改动提交并推送到 GitHub，触发 Pages / CI 重新构建。

它不负责渲染网站、不保存数据库，也不替代 Hugo。所有内容仍然是 Git 里的 Markdown。
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import html
import json
import os
import re
import secrets
import subprocess
import time
from datetime import date
from pathlib import Path
from typing import Any

import frontmatter
import yaml
from fastapi import Depends, FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse

APP_DIR = Path(__file__).resolve().parent
REPO_DIR = Path(os.getenv("REPO_DIR", "/repo")).resolve()
CONTENT_DIR = Path(os.getenv("CONTENT_DIR", str(REPO_DIR / "content"))).resolve()

ADMIN_USER = os.getenv("ADMIN_USER", "admin")
ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD", "")
SESSION_SECRET = os.getenv("SESSION_SECRET") or ADMIN_PASSWORD
COOKIE_SECURE = os.getenv("COOKIE_SECURE", "false").lower() == "true"
GIT_BRANCH = os.getenv("GIT_BRANCH", "main")
GITHUB_TOKEN = os.getenv("GITHUB_TOKEN", "")
SITE_URL = os.getenv("SITE_URL", "/")
STATS_URL = os.getenv("STATS_URL", "#")
BI_URL = os.getenv("BI_URL", "#")
GIT_NAME = os.getenv("GIT_NAME", "Blog Admin")
GIT_EMAIL = os.getenv("GIT_EMAIL", "admin@example.com")

if not ADMIN_PASSWORD:
    raise RuntimeError("ADMIN_PASSWORD is required")

app = FastAPI(title="Blog Admin")

KNOWN_FIELDS = ("title", "date", "lastmod", "group", "status", "summary", "tags", "draft")


def make_session(user: str, days: int = 7) -> str:
    expires = int(time.time()) + days * 86400
    payload = f"{user}:{expires}"
    raw = base64.urlsafe_b64encode(payload.encode()).decode()
    sig = hmac.new(SESSION_SECRET.encode(), raw.encode(), hashlib.sha256).hexdigest()
    return f"{raw}.{sig}"


def read_session(request: Request) -> str | None:
    token = request.cookies.get("admin_session", "")
    if "." not in token:
        return None
    raw, sig = token.rsplit(".", 1)
    expected = hmac.new(SESSION_SECRET.encode(), raw.encode(), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(sig, expected):
        return None
    try:
        user, expires = base64.urlsafe_b64decode(raw.encode()).decode().split(":", 1)
    except Exception:
        return None
    if int(expires) < int(time.time()) or user != ADMIN_USER:
        return None
    return user


def current_user(request: Request) -> str:
    user = read_session(request)
    if not user:
        raise HTTPException(status_code=303, headers={"Location": "/login"})
    return user


def esc(value: Any) -> str:
    return html.escape("" if value is None else str(value))


def layout(title: str, body: str, msg: str = "") -> HTMLResponse:
    notice = f'<div class="notice">{esc(msg)}</div>' if msg else ""
    doc = f"""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(title)} · 博客后台</title>
<link rel="stylesheet" href="https://cdnjs.cloudflare.com/ajax/libs/KaTeX/0.16.9/katex.min.css">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Lato:wght@300;400;700&display=swap">
<style>
  :root {{
    --bg: #f5f5fa; --panel: #ffffff; --line: #e6e8ef; --text: #1f2937;
    --muted: #6b7280; --accent: #1B365D; --accent-soft: #1B365D12;
    --green: #047857; --green-soft: #d1fae5; --amber: #b45309; --amber-soft: #fef3c7;
    --red: #b91c1c; --red-soft: #fee2e2; --radius: 16px;
  }}
  @media (prefers-color-scheme: dark) {{
    :root {{
      --bg: #101214; --panel: #1c2128; --line: #ffffff1a; --text: #e5e7eb;
      --muted: #9ca3af; --accent: #9db8d6; --accent-soft: #9db8d61f;
      --green: #6ee7b7; --green-soft: #064e3b66; --amber: #fcd34d; --amber-soft: #78350f66;
      --red: #fca5a5; --red-soft: #7f1d1d66;
    }}
  }}
  * {{ box-sizing: border-box; }}
  body {{ margin: 0; background: var(--bg); color: var(--text);
         font: 14px/1.65 Lato, -apple-system, BlinkMacSystemFont, "PingFang SC",
               "Hiragino Sans GB", "Microsoft YaHei", sans-serif; }}
  a {{ color: var(--accent); text-decoration: none; }}
  .app {{ display: grid; grid-template-columns: 230px minmax(0, 1fr); min-height: 100vh; }}
  .sidebar {{ border-right: 1px solid var(--line); background: var(--panel);
              padding: 22px 16px; display: flex; flex-direction: column; gap: 22px;
              position: sticky; top: 0; height: 100vh; }}
  .brand {{ display: flex; gap: 10px; align-items: center; padding: 0 6px; }}
  .avatar {{ width: 38px; height: 38px; border-radius: 50%; object-fit: cover;
             border: 2px solid var(--panel); box-shadow: 0 0 0 1px var(--line); }}
  .brand strong {{ display: block; font-size: 15px; letter-spacing: -.01em; }}
  .brand small {{ display: block; color: var(--muted); font-size: 11px; }}
  .side-label {{ color: var(--muted); font-size: 11px; text-transform: uppercase;
                 letter-spacing: .08em; padding: 0 8px; margin-bottom: -12px; }}
  .sidebar nav {{ display: flex; flex-direction: column; gap: 3px; }}
  .sidebar nav a {{ color: var(--text); padding: 9px 10px; border-radius: 8px; font-size: 14px; }}
  .sidebar nav a:hover {{ background: var(--accent-soft); color: var(--accent); }}
  .sidebar nav a.active {{ background: var(--accent-soft); color: var(--accent); font-weight: 600; }}
  .side-footer {{ margin-top: auto; border-top: 1px solid var(--line); padding-top: 14px;
                  display: flex; justify-content: space-between; align-items: center;
                  color: var(--muted); font-size: 12px; }}
  main {{ padding: 28px 34px 60px; max-width: 1280px; width: 100%; }}
  .topbar {{ display: flex; justify-content: space-between; align-items: center;
             gap: 16px; margin-bottom: 24px; }}
  .crumb {{ color: var(--muted); font-size: 13px; }}
  .page-head {{ display: flex; justify-content: space-between; align-items: flex-start;
                gap: 18px; margin-bottom: 22px; }}
  .page-head h1 {{ font-size: 26px; letter-spacing: -.03em; margin: 0 0 4px; }}
  .page-head p {{ margin: 0; color: var(--muted); font-size: 13px; }}
  .actions {{ display: flex; gap: 8px; flex-wrap: wrap; align-items: center; }}
  button, .button {{ padding: 9px 14px; border-radius: 9px; border: 1px solid var(--line);
            background: var(--panel); color: var(--text); font: inherit; cursor: pointer;
            display: inline-flex; align-items: center; gap: 6px; }}
  button:hover, .button:hover {{ border-color: var(--accent); color: var(--accent); }}
  .primary {{ background: var(--accent); border-color: var(--accent); color: white; }}
  .primary:hover {{ color: white; filter: brightness(1.05); }}
  .notice {{ padding: 10px 14px; background: var(--green-soft); border: 1px solid var(--green);
             color: var(--green); border-radius: 10px; margin-bottom: 18px; white-space: pre-wrap; }}
  .stats {{ display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 12px; margin-bottom: 22px; }}
  .stat {{ background: var(--panel); border: 1px solid var(--line); border-radius: var(--radius);
           padding: 16px 18px; box-shadow: 0 6px 24px #1B365D08; }}
  .stat b {{ display: block; font-size: 24px; letter-spacing: -.03em; }}
  .stat span {{ color: var(--muted); font-size: 12px; }}
  .toolbar-row {{ display: flex; gap: 10px; flex-wrap: wrap; align-items: center;
                  justify-content: space-between; margin: 18px 0 10px; }}
  .search {{ flex: 1; min-width: 220px; padding: 9px 12px; border: 1px solid var(--line);
             border-radius: 9px; background: var(--panel); color: var(--text); font: inherit; }}
  .filters {{ display: flex; gap: 6px; flex-wrap: wrap; }}
  .filter {{ padding: 6px 10px; border-radius: 999px; border: 1px solid var(--line);
             background: transparent; color: var(--muted); font-size: 12px; cursor: pointer; }}
  .filter.active {{ background: var(--accent-soft); color: var(--accent); border-color: transparent; }}
  .content-list {{ display: flex; flex-direction: column; border: 1px solid var(--line);
                   border-radius: var(--radius); overflow: hidden; background: var(--panel);
                   box-shadow: 0 6px 24px #1B365D08; }}
  .content-row {{ display: flex; justify-content: space-between; gap: 16px; padding: 13px 16px;
                  border-bottom: 1px solid var(--line); color: var(--text); }}
  .content-row:last-child {{ border-bottom: 0; }}
  .content-row:hover {{ background: var(--accent-soft); }}
  .row-title {{ font-weight: 600; margin-bottom: 2px; }}
  .row-path {{ color: var(--muted); font-size: 11px; font-family: ui-monospace, monospace; }}
  .row-meta {{ display: flex; gap: 8px; align-items: center; flex-wrap: wrap;
               justify-content: flex-end; color: var(--muted); font-size: 12px; }}
  .badge {{ display: inline-block; padding: 2px 7px; border-radius: 999px; font-size: 11px;
            background: var(--accent-soft); color: var(--accent); }}
  .badge.draft {{ background: var(--amber-soft); color: var(--amber); }}
  .badge.done {{ background: var(--green-soft); color: var(--green); }}
  .badge.partial {{ background: var(--red-soft); color: var(--red); }}
  .empty {{ display: none; padding: 28px; text-align: center; color: var(--muted); }}
  .grid {{ display: grid; grid-template-columns: 1fr 1fr; gap: 12px; }}
  .row {{ margin-bottom: 12px; }}
  label {{ display: block; font-size: 12px; color: var(--muted); font-weight: 600; }}
  input, textarea, select {{ width: 100%; box-sizing: border-box; padding: 9px 11px;
            border: 1px solid var(--line); border-radius: 9px; background: var(--panel);
            color: var(--text); font: inherit; margin-top: 5px; }}
  textarea {{ min-height: 120px; font-family: ui-monospace, SFMono-Regular, Menlo, monospace; }}
  .editor-grid {{ display: grid; grid-template-columns: 1fr 1fr; gap: 16px; align-items: start; }}
  .toolbar {{ display: flex; flex-wrap: wrap; gap: 4px; padding: 8px; border: 1px solid var(--line);
              border-radius: 10px 10px 0 0; background: var(--panel); }}
  .toolbar button {{ padding: 5px 8px; font-size: 12px; border-radius: 6px; }}
  .editor-pane textarea {{ border-radius: 0 0 10px 10px; min-height: 560px; margin: 0; }}
  .preview-pane {{ border: 1px solid var(--line); border-radius: 10px; padding: 18px;
                   min-height: 560px; max-height: 80vh; overflow: auto; background: var(--panel); }}
  .preview-pane h1, .preview-pane h2, .preview-pane h3 {{ margin-top: 1em; }}
  .preview-pane img {{ max-width: 100%; }}
  .preview-pane pre {{ overflow: auto; padding: 12px; background: var(--bg); border-radius: 6px; }}
  .preview-pane code {{ font-family: ui-monospace, SFMono-Regular, Menlo, monospace; }}
  .preview-pane table {{ border-collapse: collapse; }}
  .preview-pane th, .preview-pane td {{ border: 1px solid var(--line); padding: 6px 8px; }}
  .preview-hint {{ color: var(--muted); font-size: 12px; margin: 0 0 10px; }}
  .muted {{ color: var(--muted); }}
  .card {{ background: var(--panel); border: 1px solid var(--line); border-radius: var(--radius);
           padding: 20px; }}
  pre {{ white-space: pre-wrap; }}
  @media (max-width: 980px) {{
    .app {{ grid-template-columns: 1fr; }}
    .sidebar {{ position: static; height: auto; border-right: 0; border-bottom: 1px solid var(--line);
                flex-direction: row; flex-wrap: wrap; align-items: center; }}
    .sidebar nav {{ flex-direction: row; flex-wrap: wrap; }}
    .side-label, .side-footer {{ display: none; }}
    main {{ padding: 20px; }}
    .stats {{ grid-template-columns: 1fr 1fr; }}
    .editor-grid {{ grid-template-columns: 1fr; }}
    .page-head {{ flex-direction: column; }}
  }}
</style>
</head>
<body>
<div class="app">
  <aside class="sidebar">
    <div class="brand"><img class="avatar" src="/avatar.jpg" alt="头像"><div><strong>博客后台</strong><small>Content Studio</small></div></div>
    <div class="side-label">工作区</div>
    <nav>
      <a href="/" data-nav="content">内容</a>
      <a href="/new" data-nav="new">新建</a>
      <a href="/status" data-nav="status">Git 状态</a>
    </nav>
    <div class="side-label">站点</div>
    <nav>
      <a href="{esc(SITE_URL)}">打开站点</a>
      <a href="{esc(STATS_URL)}">访问统计</a>
      <a href="{esc(BI_URL)}">数据看板</a>
    </nav>
    <div class="side-footer"><span>管理员</span><a href="/logout">退出</a></div>
  </aside>
  <main>
    {notice}
    {body}
  </main>
</div>
<script>
(() => {{
  const p = location.pathname;
  const key = p === '/' || p === '/edit' ? 'content' : p === '/new' ? 'new' : p === '/status' ? 'status' : '';
  const el = document.querySelector(`[data-nav="${{key}}"]`);
  if (el) el.classList.add('active');
}})();
</script>
</body>
</html>"""
    return HTMLResponse(doc, headers={"Cache-Control": "no-store"})

def content_path(rel: str) -> Path:
    if not rel:
        raise HTTPException(400, "缺少路径")
    p = (CONTENT_DIR / rel).resolve()
    if p != CONTENT_DIR and CONTENT_DIR not in p.parents:
        raise HTTPException(400, "路径越界")
    if p.suffix.lower() != ".md":
        raise HTTPException(400, "只支持 Markdown 文件")
    return p


def iter_pages():
    for p in sorted(CONTENT_DIR.rglob("*.md")):
        if p.name.startswith("_index"):
            continue
        rel = p.relative_to(CONTENT_DIR).as_posix()
        try:
            post = frontmatter.load(p)
            meta = post.metadata
        except Exception:
            meta = {}
        yield {
            "rel": rel,
            "section": rel.split("/", 1)[0],
            "title": meta.get("title", p.stem),
            "date": str(meta.get("date", "")),
            "group": meta.get("group", ""),
            "status": meta.get("status", ""),
            "draft": meta.get("draft", False),
        }


def render_page_list(msg: str = "") -> HTMLResponse:
    items = list(iter_pages())
    section_labels = {"post": "文章", "factor": "研究笔记", "cta": "CTA",
                      "projects": "项目", "books": "书籍", "about": "页面",
                      "reviews": "复盘"}
    status_labels = {"done": "已完成", "in-progress": "进行中",
                     "exploring": "探索中", "paused": "暂停"}
    stats = [
        (len(items), "全部内容"),
        (sum(1 for x in items if x["draft"]), "草稿"),
        (sum(1 for x in items if x["section"] == "factor"), "研究笔记"),
        (sum(1 for x in items if x["section"] == "projects"), "项目页"),
    ]
    stats_html = "".join(f"<div class='stat'><b>{n}</b><span>{esc(label)}</span></div>"
                         for n, label in stats)

    rows = []
    for item in items:
        badges = []
        if item["draft"]:
            badges.append('<span class="badge draft">草稿</span>')
        if item["status"]:
            cls = "done" if item["status"] == "done" else (
                "partial" if item["status"] == "in-progress" else "")
            badges.append(f'<span class="badge {cls}">{esc(status_labels.get(str(item["status"]), item["status"]))}</span>')
        if item["group"]:
            badges.append(f'<span class="badge">{esc(item["group"])}</span>')
        section = section_labels.get(str(item["section"]), str(item["section"]))
        search = f"{item['title']} {item['rel']}".lower()
        rows.append(
            f'<a class="content-row" href="/edit?path={esc(item["rel"])}" '
            f'data-section="{esc(item["section"])}" data-search="{esc(search)}">'
            f'<div><div class="row-title">{esc(item["title"])}</div>'
            f'<div class="row-path">{esc(item["rel"])}</div></div>'
            f'<div class="row-meta"><span class="badge">{esc(section)}</span>'
            f'{"".join(badges)}<span>{esc(item["date"])}</span></div></a>'
        )

    filter_buttons = "".join(
        f'<button type="button" class="filter{" active" if key == "all" else ""}" '
        f'data-filter="{key}">{label}</button>'
        for key, label in [("all", "全部"), ("post", "文章"), ("factor", "研究笔记"),
                           ("projects", "项目"), ("books", "书籍"), ("cta", "CTA")]
    )
    body = f"""
    <div class="page-head">
      <div><h1>内容</h1><p>编辑 Markdown，保存后点发布，GitHub Actions 会重新构建站点。</p></div>
      <div class="actions"><a class="button primary" href="/new">＋ 新建内容</a></div>
    </div>
    <div class="stats">{stats_html}</div>
    <div class="toolbar-row">
      <input id="content-search" class="search" placeholder="搜索标题或路径…" autocomplete="off">
      <div class="filters">{filter_buttons}</div>
    </div>
    <div class="content-list" id="content-list">{''.join(rows)}</div>
    <div class="empty" id="content-empty">没有匹配的内容。</div>
    <script>
    (() => {{
      const rows = Array.from(document.querySelectorAll('.content-row'));
      const search = document.getElementById('content-search');
      const empty = document.getElementById('content-empty');
      let section = 'all';
      const apply = () => {{
        const q = (search.value || '').trim().toLowerCase();
        let visible = 0;
        rows.forEach(row => {{
          const okSection = section === 'all' || row.dataset.section === section;
          const okText = !q || (row.dataset.search || '').includes(q);
          const show = okSection && okText;
          row.style.display = show ? '' : 'none';
          if (show) visible++;
        }});
        empty.style.display = visible ? 'none' : 'block';
      }};
      search.addEventListener('input', apply);
      document.querySelectorAll('.filter').forEach(button => {{
        button.addEventListener('click', () => {{
          section = button.dataset.filter;
          document.querySelectorAll('.filter').forEach(b => b.classList.toggle('active', b === button));
          apply();
        }});
      }});
    }})();
    </script>
    """
    return layout("内容", body, msg)

def login_page(error: str = "") -> HTMLResponse:
    err = f'<div class="error">{esc(error)}</div>' if error else ""
    doc = f"""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>登录 · 博客后台</title>
<style>
  * {{ box-sizing: border-box; }}
  body {{ margin: 0; min-height: 100vh; display: grid; place-items: center;
         font: 15px/1.6 -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
         background: radial-gradient(1200px 600px at 20% 0%, #1d4ed822, transparent 60%),
                     radial-gradient(900px 500px at 100% 100%, #7c3aed22, transparent 60%),
                     #f6f7fb; color: #111827; }}
  @media (prefers-color-scheme: dark) {{
    body {{ background: radial-gradient(1200px 600px at 20% 0%, #1d4ed833, transparent 60%),
                       radial-gradient(900px 500px at 100% 100%, #7c3aed33, transparent 60%),
                       #0b1020; color: #e5e7eb; }}
    .card {{ background: #111827cc; border-color: #ffffff1a; }}
    input {{ background: #0b1020; border-color: #ffffff26; color: #e5e7eb; }}
  }}
  .card {{ width: min(380px, calc(100vw - 32px)); padding: 32px; border-radius: 20px;
           background: #ffffffcc; border: 1px solid #11182714; backdrop-filter: blur(10px);
           box-shadow: 0 24px 80px #11182714; }}
  .brand {{ font-size: 22px; font-weight: 700; letter-spacing: -.02em; }}
  .sub {{ color: #6b7280; margin: 6px 0 24px; font-size: 13px; }}
  label {{ display: block; font-size: 13px; font-weight: 600; margin: 14px 0 6px; }}
  input {{ width: 100%; padding: 11px 12px; border: 1px solid #d1d5db; border-radius: 10px;
           font: inherit; }}
  button {{ width: 100%; margin-top: 20px; padding: 12px; border: 0; border-radius: 10px;
            background: #111827; color: white; font: inherit; font-weight: 600; cursor: pointer; }}
  @media (prefers-color-scheme: dark) {{ button {{ background: #e5e7eb; color: #111827; }} }}
  .error {{ background: #ef44441a; border: 1px solid #ef444455; color: #b91c1c;
            padding: 8px 10px; border-radius: 8px; font-size: 13px; margin-bottom: 10px; }}
  .hint {{ color: #6b7280; font-size: 12px; margin-top: 16px; }}
</style>
</head>
<body>
<form class="card" method="post" action="/login">
  <div class="brand">博客后台</div>
  <div class="sub">内容编辑与发布</div>
  {err}
  <label for="username">用户名</label>
  <input id="username" name="username" autocomplete="username" autofocus>
  <label for="password">密码</label>
  <input id="password" name="password" type="password" autocomplete="current-password">
  <button type="submit">登录</button>
  <div class="hint">账号由 ADMIN_USER / ADMIN_PASSWORD 环境变量配置。</div>
</form>
</body>
</html>"""
    return HTMLResponse(doc, headers={"Cache-Control": "no-store"})


@app.get("/login", response_class=HTMLResponse)
def login_form(request: Request):
    if read_session(request):
        return RedirectResponse("/", status_code=303)
    return login_page()


@app.post("/login")
def login(request: Request, username: str = Form(""), password: str = Form("")):
    ok_user = secrets.compare_digest(username, ADMIN_USER)
    ok_pass = secrets.compare_digest(password, ADMIN_PASSWORD)
    if not (ok_user and ok_pass):
        return login_page("用户名或密码不正确")
    resp = RedirectResponse("/", status_code=303)
    resp.set_cookie(
        "admin_session", make_session(ADMIN_USER), max_age=7 * 86400,
        httponly=True, samesite="lax", secure=COOKIE_SECURE,
    )
    return resp


@app.get("/logout")
def logout():
    resp = RedirectResponse("/login", status_code=303)
    resp.delete_cookie("admin_session")
    return resp


@app.get("/", response_class=HTMLResponse)
def index(_: str = Depends(current_user), msg: str = ""):
    return render_page_list(msg)


@app.get("/edit", response_class=HTMLResponse)
def edit(path: str, _: str = Depends(current_user), msg: str = ""):
    p = content_path(path)
    if not p.exists():
        raise HTTPException(404, "文件不存在")
    post = frontmatter.load(p)
    meta = dict(post.metadata)
    extra = {k: v for k, v in meta.items() if k not in KNOWN_FIELDS}
    tags = meta.get("tags", [])
    if isinstance(tags, str):
        tags = [tags]
    body = f"""
    <div class="page-head">
      <div><h1>{esc(meta.get('title', p.name))}</h1><p>{esc(path)}</p></div>
      <div class="actions">
        <span id="dirty" class="muted">已保存</span>
        <button form="edit-form" class="primary" type="submit">保存</button>
        <form method="post" action="/publish" style="display:inline">
          <button class="primary" type="submit">发布</button>
        </form>
        <a class="button" href="/">返回</a>
      </div>
    </div>
    <form id="edit-form" method="post" action="/save">
      <input type="hidden" name="path" value="{esc(path)}">
      <input type="hidden" name="extra_json" value="{esc(json.dumps(extra, ensure_ascii=False, default=str))}">
      <div class="grid">
        <div class="row"><label>标题<input name="title" value="{esc(meta.get('title',''))}"></label></div>
        <div class="row"><label>日期<input name="date" value="{esc(meta.get('date',''))}"></label></div>
        <div class="row"><label>更新日期<input name="lastmod" value="{esc(meta.get('lastmod',''))}"></label></div>
        <div class="row"><label>方向 group<input name="group" value="{esc(meta.get('group',''))}"></label></div>
        <div class="row"><label>状态 status<input name="status" value="{esc(meta.get('status',''))}"></label></div>
        <div class="row"><label>标签（逗号分隔）<input name="tags" value="{esc(', '.join(map(str, tags)))}"></label></div>
        <div class="row"><label><input type="checkbox" name="draft" value="true" {"checked" if meta.get("draft") else ""} style="width:auto"> 草稿（勾选后不发布）</label></div>
      </div>
      <div class="row"><label>摘要 summary<textarea name="summary" style="min-height:80px">{esc(meta.get('summary',''))}</textarea></label></div>
      <div class="row">
        <div class="toolbar" id="editor-toolbar">
          <button type="button" data-action="bold">B</button>
          <button type="button" data-action="italic">I</button>
          <button type="button" data-action="h2">H2</button>
          <button type="button" data-action="h3">H3</button>
          <button type="button" data-action="quote">引用</button>
          <button type="button" data-action="ul">列表</button>
          <button type="button" data-action="ol">有序</button>
          <button type="button" data-action="code">代码</button>
          <button type="button" data-action="codeblock">代码块</button>
          <button type="button" data-action="link">链接</button>
          <button type="button" data-action="table">表格</button>
          <button type="button" data-action="math">公式</button>
          <button type="button" data-action="image">图片</button>
        </div>
        <div class="editor-grid">
          <div class="editor-pane">
            <textarea id="body" name="body">{esc(post.content)}</textarea>
          </div>
          <div class="preview-pane">
            <div class="preview-hint">预览为浏览器端近似渲染，Hugo shortcode / relref 不会展开；最终效果以构建后的站点为准。</div>
            <div id="preview"></div>
          </div>
        </div>
      </div>
    </form>
    <input type="file" id="image-input" accept=".png,.jpg,.jpeg,.webp,.gif" hidden>
    <script src="https://cdnjs.cloudflare.com/ajax/libs/marked/12.0.2/marked.min.js"></script>
    <script src="https://cdnjs.cloudflare.com/ajax/libs/KaTeX/0.16.9/katex.min.js"></script>
    <script src="https://cdnjs.cloudflare.com/ajax/libs/KaTeX/0.16.9/contrib/auto-render.min.js"></script>
    <script>
    (() => {{
      const ta = document.getElementById('body');
      const preview = document.getElementById('preview');
      const contentPath = {json.dumps(path, ensure_ascii=False)};
      const dirty = document.getElementById('dirty');
      if (!ta || !preview) return;
      ta.addEventListener('input', () => {{
        if (dirty) {{ dirty.textContent = '有未保存修改'; dirty.style.color = '#b45309'; }}
      }});
      window.addEventListener('beforeunload', (event) => {{
        if (dirty && dirty.textContent !== '已保存') {{
          event.preventDefault();
          event.returnValue = '';
        }}
      }});
      document.addEventListener('keydown', (event) => {{
        if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === 's') {{
          event.preventDefault();
          document.getElementById('edit-form').requestSubmit();
        }}
      }});

      const render = () => {{
        if (!window.marked) {{
          preview.textContent = '预览库未加载（需要访问 cdnjs），正文仍可保存。';
          return;
        }}
        preview.innerHTML = marked.parse(ta.value || '');
        if (window.renderMathInElement) {{
          renderMathInElement(preview, {{
            delimiters: [
              {{left: '$$', right: '$$', display: true}},
              {{left: '\\\\[', right: '\\\\]', display: true}},
              {{left: '\\\\(', right: '\\\\)', display: false}}
            ],
            throwOnError: false
          }});
        }}
      }};
      let timer = null;
      ta.addEventListener('input', () => {{
        clearTimeout(timer);
        timer = setTimeout(render, 120);
      }});

      const replaceSelection = (before, after = before, placeholder = '文本') => {{
        const start = ta.selectionStart, end = ta.selectionEnd;
        const selected = ta.value.slice(start, end) || placeholder;
        ta.setRangeText(before + selected + after, start, end, 'end');
        ta.focus();
        ta.dispatchEvent(new Event('input'));
      }};
      const prefixLines = (prefix) => {{
        const start = ta.selectionStart, end = ta.selectionEnd;
        const lineStart = ta.value.lastIndexOf('\\n', start - 1) + 1;
        const segment = ta.value.slice(lineStart, end);
        const text = segment.split('\\n').map(line => prefix + line).join('\\n');
        ta.setRangeText(text, lineStart, end, 'end');
        ta.focus();
        ta.dispatchEvent(new Event('input'));
      }};
      const insert = (text) => {{
        const start = ta.selectionStart;
        ta.setRangeText(text, start, ta.selectionEnd, 'end');
        ta.focus();
        ta.dispatchEvent(new Event('input'));
      }};

      document.querySelectorAll('[data-action]').forEach(button => {{
        button.addEventListener('click', () => {{
          const action = button.dataset.action;
          if (action === 'bold') replaceSelection('**');
          else if (action === 'italic') replaceSelection('*');
          else if (action === 'h2') prefixLines('## ');
          else if (action === 'h3') prefixLines('### ');
          else if (action === 'quote') prefixLines('> ');
          else if (action === 'ul') prefixLines('- ');
          else if (action === 'ol') prefixLines('1. ');
          else if (action === 'code') replaceSelection('`', '`', 'code');
          else if (action === 'codeblock') insert('\\n```\\n' + '代码\\n' + '```\\n');
          else if (action === 'link') {{
            const url = prompt('链接地址', 'https://');
            if (url) replaceSelection('[', `](${{url}})`, '链接文字');
          }} else if (action === 'table') {{
            insert('\\n| 列 1 | 列 2 |\\n| --- | --- |\\n| 内容 | 内容 |\\n');
          }} else if (action === 'math') {{
            replaceSelection('\\\\(', '\\\\)', 'x');
          }} else if (action === 'image') {{
            document.getElementById('image-input').click();
          }}
        }});
      }});

      document.getElementById('image-input').addEventListener('change', async (event) => {{
        const file = event.target.files[0];
        if (!file) return;
        const fd = new FormData();
        fd.append('path', contentPath);
        fd.append('file', file);
        const response = await fetch('/upload', {{
          method: 'POST', body: fd, headers: {{'Accept': 'application/json'}}
        }});
        const data = await response.json().catch(() => ({{}}));
        if (response.ok && data.ok) {{
          insert(`\\n![${{data.filename}}](${{data.filename}})\\n`);
        }} else {{
          alert(data.detail || '上传失败');
        }}
        event.target.value = '';
      }});

      render();
    }})();
    </script>
    """
    return layout("编辑", body, msg)


@app.post("/save")
def save(
    path: str = Form(...),
    title: str = Form(""),
    date_value: str = Form("", alias="date"),
    lastmod: str = Form(""),
    group: str = Form(""),
    status: str = Form(""),
    summary: str = Form(""),
    tags: str = Form(""),
    draft: str = Form(""),
    body: str = Form(""),
    extra_json: str = Form("{}"),
    _: str = Depends(current_user),
):
    p = content_path(path)
    post = frontmatter.load(p) if p.exists() else frontmatter.Post("")
    meta = dict(post.metadata)
    for key, value in {
        "title": title,
        "date": date_value,
        "lastmod": lastmod,
        "group": group,
        "status": status,
        "summary": summary,
    }.items():
        if value:
            meta[key] = value
        else:
            meta.pop(key, None)
    meta["tags"] = [t.strip() for t in tags.split(",") if t.strip()]
    meta["draft"] = bool(draft)
    try:
        extra = json.loads(extra_json or "{}")
        if isinstance(extra, dict):
            meta.update(extra)
    except Exception:
        pass
    post.metadata = meta
    post.content = body
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".md.tmp")
    yaml_text = yaml.safe_dump(meta, allow_unicode=True, sort_keys=False).rstrip()
    tmp.write_text(f"---\n{yaml_text}\n---\n\n{body}\n", encoding="utf-8")
    os.replace(tmp, p)
    return RedirectResponse(f"/edit?path={path}&msg=已保存", status_code=303)


@app.get("/new", response_class=HTMLResponse)
def new_form(_: str = Depends(current_user), msg: str = ""):
    body = """
    <div class="page-head"><div><h1>新建内容</h1><p>先创建草稿，编辑完成后再取消草稿并发布。</p></div></div>
    <div class="card"><form method="post" action="/new">
      <div class="row"><label>路径（相对 content/，例如 post/技术栈/新文章.md）
        <input name="path" value="post/技术栈/新文章.md"></label></div>
      <div class="row"><label>标题<input name="title" value=""></label></div>
      <div class="grid">
        <div class="row"><label>类型
          <select name="kind"><option value="post">技术长文</option><option value="factor">研究笔记</option></select>
        </label></div>
        <div class="row"><label>group<input name="group" value="construction"></label></div>
        <div class="row"><label>status<input name="status" value="exploring"></label></div>
        <div class="row"><label>标签（逗号分隔）<input name="tags" value=""></label></div>
      </div>
      <div class="actions"><button class="primary" type="submit">创建</button><a class="button" href="/">取消</a></div>
    </form></div>
    """
    return layout("新建", body, msg)


@app.post("/new")
def new_page(
    path: str = Form(...),
    title: str = Form(...),
    kind: str = Form("post"),
    group: str = Form(""),
    status: str = Form(""),
    tags: str = Form(""),
    _: str = Depends(current_user),
):
    rel = path.strip().lstrip("/")
    if not rel.endswith(".md"):
        rel += ".md"
    p = content_path(rel)
    if p.exists():
        return RedirectResponse(f"/edit?path={rel}&msg=文件已存在", status_code=303)
    p.parent.mkdir(parents=True, exist_ok=True)
    meta = {
        "title": title,
        "date": date.today().isoformat(),
        "lastmod": date.today().isoformat(),
        "draft": True,
        "tags": [t.strip() for t in tags.split(",") if t.strip()],
        "comments": False,
        "license": False,
    }
    if kind == "factor":
        meta.update({"group": group or "construction", "status": status or "exploring",
                     "math": True})
    text = "---\n" + yaml.safe_dump(meta, allow_unicode=True, sort_keys=False) + "---\n\n"
    p.write_text(text, encoding="utf-8")
    return RedirectResponse(f"/edit?path={rel}&msg=已创建草稿", status_code=303)


@app.post("/upload")
def upload(
    request: Request,
    path: str = Form(...),
    file: UploadFile = File(...),
    _: str = Depends(current_user),
):
    p = content_path(path)
    name = Path(file.filename or "").name
    name = re.sub(r"[^\w.\-]+", "-", name).strip("-") or "image"
    suffix = Path(name).suffix.lower()
    if suffix not in {".png", ".jpg", ".jpeg", ".webp", ".gif"}:
        raise HTTPException(400, "只支持 png/jpg/webp/gif")
    target = p.parent / name
    if target.exists():
        stem, suf = target.stem, target.suffix
        target = p.parent / f"{stem}-{secrets.token_hex(3)}{suf}"
    target.write_bytes(file.file.read())
    if "application/json" in request.headers.get("accept", ""):
        return JSONResponse({"ok": True, "filename": target.name,
                             "markdown": f"![{target.stem}]({target.name})"})
    return RedirectResponse(f"/edit?path={path}&msg=图片已保存为 {target.name}", status_code=303)


@app.get("/status", response_class=HTMLResponse)
def status(_: str = Depends(current_user)):
    def run(args):
        try:
            r = subprocess.run(args, cwd=REPO_DIR, capture_output=True, text=True, timeout=20)
            return (r.stdout + r.stderr).strip()
        except Exception as e:
            return f"{type(e).__name__}: {e}"

    body = f"""
    <div class="page-head"><div><h1>Git 状态</h1><p>仓库工作区与发布目标</p></div></div>
    <div class="card"><h3>最近提交</h3><pre>{esc(run(['git', 'log', '-1', '--oneline']))}</pre>
    <h3>未提交改动</h3><pre>{esc(run(['git', 'status', '--short']) or '（干净）')}</pre>
    <p class="muted">发布按钮只会提交 content/ 下的改动，然后推送到 origin/{esc(GIT_BRANCH)}。</p></div>
    """
    return layout("Git 状态", body)


@app.post("/publish")
def publish(_: str = Depends(current_user)):
    env = os.environ.copy()
    env["GIT_ASKPASS"] = str(APP_DIR / "git-askpass.sh")
    env["GIT_TERMINAL_PROMPT"] = "0"
    env["GITHUB_TOKEN"] = GITHUB_TOKEN
    try:
        add = subprocess.run(["git", "add", "--", "content"], cwd=REPO_DIR,
                             capture_output=True, text=True, timeout=30)
        if add.returncode != 0:
            raise RuntimeError(add.stderr)
        diff = subprocess.run(["git", "diff", "--cached", "--quiet"], cwd=REPO_DIR)
        if diff.returncode == 0:
            return RedirectResponse("/?msg=没有需要提交的改动", status_code=303)
        commit = subprocess.run(
            ["git", "-c", f"user.name={GIT_NAME}", "-c", f"user.email={GIT_EMAIL}",
             "commit", "-m", f"content: update via admin ({date.today().isoformat()})"],
            cwd=REPO_DIR, capture_output=True, text=True, timeout=30,
        )
        if commit.returncode != 0:
            raise RuntimeError(commit.stderr or commit.stdout)
        push = subprocess.run(["git", "push", "origin", GIT_BRANCH], cwd=REPO_DIR,
                              env=env, capture_output=True, text=True, timeout=120)
        if push.returncode != 0:
            raise RuntimeError((push.stderr or "") + (push.stdout or ""))
    except Exception as e:
        return layout("发布失败", f"<h2>发布失败</h2><pre>{esc(e)}</pre><p><a href='/status'>查看 Git 状态</a></p>")
    return RedirectResponse("/?msg=已提交并推送，等待站点重新构建", status_code=303)


@app.get("/avatar.jpg")
def avatar():
    return FileResponse(APP_DIR / "avatar.jpg")


@app.get("/healthz")
def healthz():
    return {"ok": True}
