#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
build.py — 把 content/*.yml 渲染成 docs/index.html（中文）和 docs/en/index.html（英文）

用法：
    python build.py            # 渲染到 docs/
    python build.py --check    # 只校验 YAML，不渲染

规则：
- 同一套 YAML 渲染两种语言；英文页优先读 `字段_en`，没有就回落到中文字段。
- profile.yml 里 english_page: false 可关闭英文页；analytics: "" 可关闭访问统计。

依赖：PyYAML、Jinja2（conda base 已自带）
"""
import re
import sys
import shutil
import datetime
from pathlib import Path

import yaml
from jinja2 import Environment, FileSystemLoader, select_autoescape
from markupsafe import Markup, escape

ROOT = Path(__file__).resolve().parent
CONTENT = ROOT / "content"
TEMPLATES = ROOT / "templates"
ASSETS = ROOT / "assets"
DOCS = ROOT / "docs"

# 需要读取的内容文件 → 模板变量名
CONTENT_FILES = {
    "profile": "profile.yml",
    "education": "education.yml",
    "publications": "publications.yml",
    "projects": "projects.yml",
    "talks": "talks.yml",
    "skills": "skills.yml",
}

# 项目类型的显示顺序（标签文字见下面 UI）
PROJECT_ORDER = ["research", "service", "teaching", "survey", "other"]

# ---------------------------------------------------------------------
# 界面文字（板块标题、导航、页脚等）。内容本身在 content/*.yml，这里只是"壳"。
# ---------------------------------------------------------------------
UI = {
    "zh": {
        "html_lang": "zh-CN",
        "out_dir": "",              # docs/
        "base": "",                 # 资源相对路径前缀
        "switch_label": "English",
        "switch_href": "en/",
        "nav": {"about": "简介", "education": "教育", "publications": "论文",
                "talks": "会议", "projects": "项目", "skills": "能力", "cv": "CV"},
        "sections": {               # 主标题 / 副标题
            "about": ("简介", "About"),
            "education": ("教育经历", "Education"),
            "publications": ("论文", "Publications"),
            "talks": ("学术会议", "Talks"),
            "projects": ("项目与学术服务", "Projects & Service"),
            "skills": ("专业能力", "Skills"),
        },
        "interests": "研究兴趣",
        "pub_note": "加粗为本人。",
        "published": "已发表",
        "working": "工作论文",
        "in_progress": "在研",
        "default_status": "工作论文",
        "abstract": "摘要",
        "training": "学术培训",
        "photo_alt": "{name}的照片",
        "updated": "最后更新",
        "source": "源码",
        "visits": "访问量",
        "visitors": "访客",
        "project_types": {"research": "科研项目", "service": "学术服务", "teaching": "教学助教",
                          "survey": "调查实践", "other": "其他"},
        "formats": {},              # 中文原样显示
        "present": "至今",
    },
    "en": {
        "html_lang": "en",
        "out_dir": "en",            # docs/en/
        "base": "../",
        "switch_label": "中文",
        "switch_href": "../",
        "nav": {"about": "About", "education": "Education", "publications": "Publications",
                "talks": "Talks", "projects": "Projects", "skills": "Skills", "cv": "CV"},
        "sections": {
            "about": ("About", "简介"),
            "education": ("Education", "教育经历"),
            "publications": ("Publications", "论文"),
            "talks": ("Talks", "学术会议"),
            "projects": ("Projects & Service", "项目与学术服务"),
            "skills": ("Skills", "专业能力"),
        },
        "interests": "Research Interests",
        "pub_note": "Bold indicates the author.",
        "published": "Published",
        "working": "Working Papers",
        "in_progress": "In Progress",
        "default_status": "Working paper",
        "abstract": "Abstract",
        "training": "Training",
        "photo_alt": "Photo of {name}",
        "updated": "Last updated",
        "source": "Source",
        "visits": "Visits",
        "visitors": "Visitors",
        "project_types": {"research": "Research Projects", "service": "Academic Service",
                          "teaching": "Teaching Assistant", "survey": "Fieldwork & Surveys",
                          "other": "Other"},
        "formats": {"口头汇报": "Oral presentation", "海报展示": "Poster", "获奖论文": "Award-winning paper",
                    "参会": "Attendee", "评论人": "Discussant", "主持": "Chair"},
        "present": "present",
    },
}


def beijing_today() -> str:
    tz = datetime.timezone(datetime.timedelta(hours=8))
    return datetime.datetime.now(tz).strftime("%Y-%m-%d")


def load_yaml(path: Path):
    """读取 YAML；出错时打印文件名 + 行号后退出。"""
    try:
        with open(path, encoding="utf-8") as f:
            return yaml.safe_load(f)
    except yaml.YAMLError as e:
        mark = getattr(e, "problem_mark", None)
        where = f"第 {mark.line + 1} 行，第 {mark.column + 1} 列" if mark else "位置未知"
        sys.exit(f"[YAML 错误] {path.relative_to(ROOT)} {where}\n{e}\n"
                 f"提示：值里含英文冒号/井号时请用双引号包起来；缩进用两个空格。")


def bold_self(text) -> Markup:
    """把 **xxx** 转成 <strong>xxx</strong>，其余内容做 HTML 转义。"""
    if not text:
        return Markup("")
    parts = re.split(r"\*\*(.+?)\*\*", str(text))
    out = []
    for i, part in enumerate(parts):
        out.append(f"<strong>{escape(part)}</strong>" if i % 2 else str(escape(part)))
    return Markup("".join(out))


def nonempty(value) -> bool:
    """列表/字符串是否非空（用于模板隐藏空板块）。"""
    if value is None:
        return False
    if isinstance(value, str):
        return bool(value.strip())
    return len(value) > 0


def make_translator(lang: str):
    """返回 t(obj, key)：英文页优先取 key_en，缺失时回落到 key；并处理"至今"/会议形式的自动翻译。"""
    ui = UI[lang]

    def t(obj, key, default=""):
        if not obj:
            return default
        if lang != "zh":
            v = obj.get(f"{key}_{lang}")
            if nonempty(v):
                return v
        v = obj.get(key)
        if v is None or (isinstance(v, str) and not v.strip()):
            return default
        if lang != "zh" and isinstance(v, str):
            if key == "period":
                v = v.replace("至今", ui["present"])
            elif key == "format":
                v = ui["formats"].get(v, v)
        return v
    return t


def group_projects(items, ui):
    """按 type 分组，保持 PROJECT_ORDER 顺序；未知 type 归入"其他"。"""
    groups = []
    for key in PROJECT_ORDER:
        rows = [p for p in (items or [])
                if (p.get("type") or "other") == key
                or (key == "other" and (p.get("type") or "other") not in PROJECT_ORDER)]
        if rows:
            groups.append({"key": key, "label": ui["project_types"][key], "items": rows})
    return groups


def render_one(env, data, lang: str, build_date: str) -> Path:
    ui = UI[lang]
    t = make_translator(lang)
    profile = dict(data["profile"] or {})
    pubs = data["publications"] or {}

    # ---- 姓名 / 身份：主语言在前，另一语言做副标题 ----
    if lang == "zh":
        name_main, name_sub = profile.get("name_zh", ""), profile.get("name_en", "")
        role_main = f'{profile.get("title_zh", "")} · {profile.get("affiliation_zh", "")}'
        role_sub = f'{profile.get("title_en", "")}, {profile.get("affiliation_en", "")}'
        interests = profile.get("interests") or []
        page_title = f'{profile.get("name_zh", "")} {profile.get("name_en", "")} · {profile.get("affiliation_zh", "")}'
        description = (f'{profile.get("name_zh", "")}（{profile.get("name_en", "")}），'
                       f'{profile.get("affiliation_zh", "")}{profile.get("title_zh", "")}。'
                       f'研究兴趣：{"、".join(interests)}。')
    else:
        name_main, name_sub = profile.get("name_en", ""), profile.get("name_zh", "")
        role_main = f'{profile.get("title_en", "")}, {profile.get("affiliation_en", "")}'
        role_sub = f'{profile.get("title_zh", "")} · {profile.get("affiliation_zh", "")}'
        interests = profile.get("interests_en") or profile.get("interests") or []
        page_title = f'{profile.get("name_en", "")} · {profile.get("affiliation_en", "")}'
        description = (f'{profile.get("name_en", "")}, {profile.get("title_en", "")}, '
                       f'{profile.get("affiliation_en", "")}. Research interests: {", ".join(interests)}.')

    bio = t(profile, "bio_zh") if lang == "zh" else (profile.get("bio_en") or profile.get("bio_zh") or "")
    site_url = (profile.get("site_url") or "").rstrip("/")

    ctx = {
        "lang": lang,
        "ui": ui,
        "t": t,
        "base": ui["base"],
        "p": profile,
        "name_main": name_main,
        "name_sub": name_sub,
        "role_main": role_main,
        "role_sub": role_sub,
        "bio": bio,
        "interests": interests,
        "page_title": page_title,
        "description": description,
        "site_url": site_url,
        "education": data["education"] or [],
        "published": pubs.get("published") or [],
        "working": pubs.get("working") or [],
        "in_progress": pubs.get("in_progress") or [],
        "talks": data["talks"] or [],
        "project_groups": group_projects(data["projects"], ui),
        "skill_groups": (data["skills"] or {}).get("groups") or [],
        "training": (data["skills"] or {}).get("training") or [],
        "analytics": (profile.get("analytics") or "").strip().lower(),
        "build_date": build_date,
        "year": build_date[:4],
    }

    html = env.get_template("index.html.j2").render(**ctx)
    out_dir = DOCS / ui["out_dir"] if ui["out_dir"] else DOCS
    out_dir.mkdir(parents=True, exist_ok=True)
    out = out_dir / "index.html"
    out.write_text(html, encoding="utf-8", newline="\n")
    return out


def build(check_only: bool = False) -> None:
    data = {k: load_yaml(CONTENT / v) for k, v in CONTENT_FILES.items()}
    if check_only:
        print("YAML 全部通过校验。")
        return

    profile = data["profile"] or {}
    # 照片：文件存在用真图，否则用占位 SVG
    photo = profile.get("photo") or ""
    if not photo or not (ROOT / photo).exists():
        profile["photo"] = "assets/img/photo-placeholder.svg"
        profile["photo_is_placeholder"] = True
    # 链接：去掉空值；CV 文件不存在则不显示
    links = profile.get("links") or {}
    profile["links"] = {k: v for k, v in links.items() if nonempty(v)}
    cv = profile["links"].get("cv")
    if cv and not (ROOT / cv).exists():
        print(f"[提示] CV 文件不存在：{cv}，导航中的 CV 链接暂不显示。")
        profile["links"].pop("cv")
    data["profile"] = profile

    env = Environment(
        loader=FileSystemLoader(str(TEMPLATES)),
        autoescape=select_autoescape(["html", "j2"]),
        trim_blocks=True,
        lstrip_blocks=True,
    )
    env.filters["bold"] = bold_self
    env.tests["nonempty"] = nonempty

    build_date = beijing_today()
    langs = ["zh"] + (["en"] if profile.get("english_page", True) else [])
    outputs = [render_one(env, data, lang, build_date) for lang in langs]

    DOCS.mkdir(exist_ok=True)
    (DOCS / ".nojekyll").write_text("", encoding="utf-8")
    if not profile.get("english_page", True) and (DOCS / "en").exists():
        shutil.rmtree(DOCS / "en")

    # 复制静态资源（排除 private 目录）
    shutil.copytree(
        ASSETS, DOCS / "assets", dirs_exist_ok=True,
        ignore=shutil.ignore_patterns("private", "*.psd", "Thumbs.db"),
    )

    for out in outputs:
        print(f"已生成 {out.relative_to(ROOT).as_posix()}（{out.stat().st_size / 1024:.1f} KB）")
    print(f"构建日期 {build_date}。本地预览：python -m http.server -d docs 8000  →  http://localhost:8000")


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    build(check_only="--check" in sys.argv)
