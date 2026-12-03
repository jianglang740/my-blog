"""博客内容后台 MVP。

只做三件事：
1. 浏览 / 编辑 content/ 下的 Markdown；
2. 新建普通长文或研究笔记；
3. 把改动提交并推送到 GitHub，触发 Pages / CI 重新构建。

它不负责渲染网站、不保存数据库，也不替代 Hugo。所有内容仍然是 Git 里的 Markdown。
"""

from __future__ import annotations

import html
import json
import os
import re
import secrets
import subprocess
from datetime import date
from pathlib import Path
from typing import Any

import frontmatter
import yaml
from fastapi import Depends, FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from fastapi.security import HTTPBasic, HTTPBasicCredentials

APP_DIR = Path(__file__).resolve().parent
REPO_DIR = Path(os.getenv("REPO_DIR", "/repo")).resolve()
CONTENT_DIR = Path(os.getenv("CONTENT_DIR", str(REPO_DIR / "content"))).resolve()

ADMIN_USER = os.getenv("ADMIN_USER", "admin")
ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD", "")
GIT_BRANCH = os.getenv("GIT_BRANCH", "main")
GITHUB_TOKEN = os.getenv("GITHUB_TOKEN", "")
SITE_URL = os.getenv("SITE_URL", "/")
STATS_URL = os.getenv("STATS_URL", "#")
BI_URL = os.getenv("BI_URL", "#")
GIT_NAME = os.getenv("GIT_NAME", "Blog Admin")
GIT_EMAIL = os.getenv("GIT_EMAIL", "admin@example.com")

if not ADMIN_PASSWORD:
    raise RuntimeError("ADMIN_PASSWORD is required")

security = HTTPBasic()
app = FastAPI(title="Blog Admin")

KNOWN_FIELDS = ("title", "date", "lastmod", "group", "status", "summary", "tags", "draft")


def auth(credentials: HTTPBasicCredentials = Depends(security)) -> str:
    ok_user = secrets.compare_digest(credentials.username, ADMIN_USER)
    ok_pass = secrets.compare_digest(credentials.password, ADMIN_PASSWORD)
    if not (ok_user and ok_pass):
        raise HTTPException(
            status_code=401,
            detail="Invalid credentials",
            headers={"WWW-Authenticate": "Basic"},
        )
    return credentials.username


def esc(value: Any) -> str:
    return html.escape("" if value is None else str(value))


def layout(title: str, body: str, msg: str = "") -> HTMLResponse:
    nav = f"""
    <header>
      <strong>博客后台</strong>
      <nav>
        <a href="/">内容</a>
        <a href="/new">新建</a>
        <a href="/status">Git 状态</a>
        <a href="{esc(SITE_URL)}">站点</a>
        <a href="{esc(STATS_URL)}">访问统计</a>
        <a href="{esc(BI_URL)}">数据看板</a>
      </nav>
    </header>
    """
    notice = f'<div class="notice">{esc(msg)}</div>' if msg else ""
    doc = f"""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(title)} · 博客后台</title>
<link rel="stylesheet" href="https://cdnjs.cloudflare.com/ajax/libs/KaTeX/0.16.9/katex.min.css">
<style>
  :root {{ color-scheme: light dark; }}
  body {{ font: 15px/1.6 -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
         max-width: 1100px; margin: 0 auto; padding: 24px; }}
  header {{ display: flex; flex-wrap: wrap; gap: 16px; align-items: center;
            justify-content: space-between; border-bottom: 1px solid #8884;
            padding-bottom: 12px; margin-bottom: 20px; }}
  nav a {{ margin-right: 12px; }}
  a {{ color: #2563eb; text-decoration: none; }}
  table {{ width: 100%; border-collapse: collapse; }}
  th, td {{ text-align: left; padding: 8px 6px; border-bottom: 1px solid #8883;
            vertical-align: top; }}
  input, textarea, select {{ width: 100%; box-sizing: border-box; padding: 8px;
            border: 1px solid #8886; border-radius: 6px; background: transparent; }}
  textarea {{ min-height: 420px; font-family: ui-monospace, SFMono-Regular, Menlo, monospace; }}
  .grid {{ display: grid; grid-template-columns: 1fr 1fr; gap: 12px; }}
  .row {{ margin-bottom: 12px; }}
  .actions {{ display: flex; gap: 8px; flex-wrap: wrap; margin: 16px 0; }}
  button {{ padding: 8px 14px; border-radius: 6px; border: 1px solid #8886; cursor: pointer; }}
  .primary {{ background: #2563eb; color: white; border-color: #2563eb; }}
  .notice {{ padding: 10px 12px; background: #16a34a22; border: 1px solid #16a34a66;
             border-radius: 6px; margin-bottom: 16px; white-space: pre-wrap; }}
  .muted {{ color: #777; }}
  .editor-grid {{ display: grid; grid-template-columns: 1fr 1fr; gap: 16px; align-items: start; }}
  .toolbar {{ display: flex; flex-wrap: wrap; gap: 4px; padding: 8px; border: 1px solid #8886;
              border-radius: 8px 8px 0 0; background: #8881; }}
  .toolbar button {{ padding: 5px 8px; font-size: 13px; line-height: 1; }}
  .editor-pane textarea {{ border-radius: 0 0 8px 8px; min-height: 560px; }}
  .preview-pane {{ border: 1px solid #8886; border-radius: 8px; padding: 16px;
                   min-height: 560px; max-height: 80vh; overflow: auto; }}
  .preview-pane h1, .preview-pane h2, .preview-pane h3 {{ margin-top: 1em; }}
  .preview-pane img {{ max-width: 100%; }}
  .preview-pane pre {{ overflow: auto; padding: 12px; background: #8881; border-radius: 6px; }}
  .preview-pane code {{ font-family: ui-monospace, SFMono-Regular, Menlo, monospace; }}
  .preview-pane table {{ border-collapse: collapse; }}
  .preview-pane th, .preview-pane td {{ border: 1px solid #8886; padding: 6px 8px; }}
  .preview-hint {{ color: #777; font-size: 12px; margin: 4px 0 8px; }}
  @media (max-width: 900px) {{ .editor-grid {{ grid-template-columns: 1fr; }} }}
</style>
</head>
<body>
{nav}
{notice}
{body}
</body>
</html>"""
    return HTMLResponse(doc)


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
            "title": meta.get("title", p.stem),
            "date": str(meta.get("date", "")),
            "group": meta.get("group", ""),
            "status": meta.get("status", ""),
            "draft": meta.get("draft", False),
        }


def render_page_list(msg: str = "") -> HTMLResponse:
    rows = []
    for item in iter_pages():
        flags = []
        if item["draft"]:
            flags.append("草稿")
        if item["group"]:
            flags.append(str(item["group"]))
        if item["status"]:
            flags.append(str(item["status"]))
        rows.append(
            f"<tr><td><a href=\"/edit?path={esc(item['rel'])}\">{esc(item['title'])}</a>"
            f"<div class='muted'>{esc(item['rel'])}</div></td>"
            f"<td>{esc(item['date'])}</td><td>{esc(' / '.join(flags))}</td></tr>"
        )
    body = f"""
    <h2>内容（{len(rows)} 篇）</h2>
    <p class="muted">编辑后先保存，再点「发布」提交并推送到 GitHub。推送会触发站点重新构建。</p>
    <table><thead><tr><th>标题 / 路径</th><th>日期</th><th>标记</th></tr></thead>
    <tbody>{''.join(rows) or '<tr><td colspan="3">还没有内容</td></tr>'}</tbody></table>
    """
    return layout("内容", body, msg)


@app.get("/", response_class=HTMLResponse)
def index(_: str = Depends(auth), msg: str = ""):
    return render_page_list(msg)


@app.get("/edit", response_class=HTMLResponse)
def edit(path: str, _: str = Depends(auth), msg: str = ""):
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
    <h2>{esc(meta.get('title', p.name))}</h2>
    <p class="muted">{esc(path)}</p>
    <form method="post" action="/save">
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
      <div class="actions">
        <button class="primary" type="submit">保存</button>
        <a href="/">返回列表</a>
      </div>
    </form>
    <input type="file" id="image-input" accept=".png,.jpg,.jpeg,.webp,.gif" hidden>
    <hr>
    <form method="post" action="/publish">
      <button class="primary" type="submit">发布：提交并推送</button>
    </form>
    <script src="https://cdnjs.cloudflare.com/ajax/libs/marked/12.0.2/marked.min.js"></script>
    <script src="https://cdnjs.cloudflare.com/ajax/libs/KaTeX/0.16.9/katex.min.js"></script>
    <script src="https://cdnjs.cloudflare.com/ajax/libs/KaTeX/0.16.9/contrib/auto-render.min.js"></script>
    <script>
    (() => {{
      const ta = document.getElementById('body');
      const preview = document.getElementById('preview');
      const contentPath = {json.dumps(path, ensure_ascii=False)};
      if (!ta || !preview) return;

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
    _: str = Depends(auth),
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
def new_form(_: str = Depends(auth), msg: str = ""):
    body = """
    <h2>新建内容</h2>
    <form method="post" action="/new">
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
      <div class="actions"><button class="primary" type="submit">创建</button></div>
    </form>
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
    _: str = Depends(auth),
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
    _: str = Depends(auth),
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
def status(_: str = Depends(auth)):
    def run(args):
        try:
            r = subprocess.run(args, cwd=REPO_DIR, capture_output=True, text=True, timeout=20)
            return (r.stdout + r.stderr).strip()
        except Exception as e:
            return f"{type(e).__name__}: {e}"

    body = f"""
    <h2>Git 状态</h2>
    <h3>最近提交</h3><pre>{esc(run(['git', 'log', '-1', '--oneline']))}</pre>
    <h3>未提交改动</h3><pre>{esc(run(['git', 'status', '--short']) or '（干净）')}</pre>
    <p class="muted">发布按钮只会提交 content/ 下的改动，然后推送到 origin/{esc(GIT_BRANCH)}。</p>
    """
    return layout("Git 状态", body)


@app.post("/publish")
def publish(_: str = Depends(auth)):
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


@app.get("/healthz")
def healthz():
    return {"ok": True}
