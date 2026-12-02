#!/usr/bin/env python3
"""把硕软系列组合技能的成功响应渲染成本地 HTML 报告（仅用 Python 标准库）。

用法：python3 render_report.py <响应 JSON 文件> [输出目录]
输出：在输出目录（默认当前目录）生成 <报告名称>报告_<企业名>_<时间>.html，并打印文件绝对路径。

本文件是各组合 Skill 包 scripts/render_report.py 的唯一来源（包内为指向本文件的链接，打包时复制为实体文件）。
"""
import html
import json
import os
import re
import sys
from datetime import datetime

STATUS_CLASS = {"发现风险": "bad", "未发现记录": "ok", "暂未获取": "muted", "已获取": "info"}
# 其余状态（有历史记录、均已结案、已终止注销、仅作为原告/申请人等）均为非当前记录，用中性色显示
NEUTRAL_STATUS = {"有历史记录", "均已结案", "已终止注销", "仅作为原告/申请人", "仅作为原告/申请人等"}
LEVEL_CLASS = {"高": "bad", "极高": "bad", "中": "warn", "低": "ok", "未发现风险": "ok"}
HEALTHY_STATUS = {"存续", "在业", "开业", "正常", "在营", "登记"}
RISKY_STATUS = {"注销", "吊销", "清算", "停业"}
NUMERALS = "一二三四五六七八九十"


def status_class(s):
    return "ok" if s in HEALTHY_STATUS else "bad" if s in RISKY_STATUS else "muted"


def as_list(v):
    if isinstance(v, list):
        return v
    return [v] if v not in (None, "") else []


def esc(value):
    return html.escape(str(value if value is not None else ""), quote=True)


def title_of(report_name):
    """报告标题：名称本身以「报告」结尾时不再重复追加"""
    return report_name if report_name.endswith("报告") else report_name + "报告"


def subject_name(data):
    query = data.get("query") or {}
    return data.get("company_name") or query.get("company_name") or query.get("credit_code") or "企业"


def chip_class(status):
    if status in NEUTRAL_STATUS:
        return "muted"
    return STATUS_CLASS.get(status, "warn")


def value_html(value):
    text = str(value if value is not None else "")
    if text.startswith(("http://", "https://")):
        return f'<a href="{esc(text)}" target="_blank" rel="noopener">打开链接</a>'
    return esc(text)


def kv_table(items):
    rows = "".join(
        f'<tr><th>{esc(i.get("label"))}</th><td>{value_html(i.get("value"))}</td></tr>' for i in items
    )
    return f'<table class="kv">{rows}</table>'


def cell_html(cell):
    text = str(cell if cell is not None else "")
    # 日期、状态、金额等短内容不换行，长文本正常折行
    cls = ' class="nw"' if 0 < len(text) <= 12 else ""
    return f"<td{cls}>{esc(text) or '—'}</td>"


def grid_table(columns, rows):
    head = "".join(f"<th>{esc(c)}</th>" for c in columns)
    body = "".join(
        "<tr>" + "".join(cell_html(cell) for cell in (row if isinstance(row, (list, tuple)) else [row])) + "</tr>"
        for row in rows
    )
    return f'<div class="scroll"><table class="grid"><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>'


def numbered(i, title):
    return f"{NUMERALS[i] if i < len(NUMERALS) else i + 1}、{title}"


def group_order(checks):
    """按模块（check.group）分组，保持首次出现的顺序；无模块时返回空列表"""
    groups = []
    for i, c in enumerate(checks):
        g = c.get("group")
        if not g:
            return []
        if not groups or groups[-1][0] != g:
            groups.append((g, []))
        groups[-1][1].append((i, c))
    return groups


def render(body):
    data = body.get("data") or {}
    report_name = data.get("report_name") or "企业核验"
    name = subject_name(data)
    found = data.get("result") == "已查到"
    level = data.get("risk_level", "")
    status = data.get("status", "")
    checks = as_list(data.get("checks"))
    flags = as_list(data.get("risk_flags"))
    refund = body.get("refund") or {}

    badges = []
    if found:
        # 只含信息类核查项的报告（情报、资质查询等）不评风险等级
        if level:
            badges.append(f'<span class="badge {LEVEL_CLASS.get(level, "muted")}">风险等级：{esc(level)}</span>')
        if status:
            badges.append(f'<span class="badge {status_class(status)}">{esc(status)}</span>')
    else:
        badges.append('<span class="badge muted">未查到该企业</span>')

    parts = []
    if refund.get("message"):
        parts.append(f'<div class="card note">{esc(refund.get("message"))}</div>')
    if found:
        if flags:
            items = "".join(f"<li>{esc(f)}</li>" for f in flags)
            parts.append(f'<div class="card risk"><h2>风险提示</h2><ul>{items}</ul></div>')
        elif level == "未发现风险":
            parts.append('<div class="card safe">各核查项均未发现当前风险记录</div>')

        def has_detail(c):
            return bool(c.get("rows") or c.get("items") or c.get("tables"))

        def overview_row(i, c):
            title, chip = esc(c.get("title")), f'<span class="chip {chip_class(c.get("status"))}">{esc(c.get("status"))}</span>'
            if has_detail(c):
                return (f'<tr><th><a href="#check-{i}">{title}</a></th>'
                        f'<td><a class="row-link" href="#check-{i}">{chip} <span class="sub">{esc(c.get("summary"))}</span>'
                        f' <span class="go">查看 ›</span></a></td></tr>')
            return f'<tr><th>{title}</th><td>{chip} <span class="sub">{esc(c.get("summary"))}</span></td></tr>'

        groups = group_order(checks)
        if groups:
            overview = "".join(
                f'<tr class="grp"><td colspan="2">{esc(numbered(n, g))}</td></tr>'
                + "".join(overview_row(i, c) for i, c in items)
                for n, (g, items) in enumerate(groups)
            )
        else:
            overview = "".join(overview_row(i, c) for i, c in enumerate(checks))
        parts.append(f'<div class="card" id="overview"><h2>核查概览</h2><table class="kv">{overview}</table></div>')

        subject = data.get("subject") or {}
        if subject.get("items"):
            parts.append(f'<div class="card"><h2>{esc(subject.get("title") or "主体信息")}</h2>{kv_table(subject["items"])}</div>')

        def detail_card(i, c):
            inner = []
            if c.get("items"):
                inner.append(kv_table(c["items"]))
            if c.get("rows"):
                inner.append(grid_table(c.get("columns") or [], c["rows"]))
            for t in c.get("tables") or []:
                inner.append(f'<h3>{esc(t.get("title"))} <span class="sub">{esc(t.get("summary"))}</span></h3>'
                             f'{grid_table(t.get("columns") or [], t.get("rows") or [])}')
            return (
                f'<div class="card" id="check-{i}"><a class="back" href="#overview">↑ 回到概览</a><h2>{esc(c.get("title"))}'
                f' <span class="chip {chip_class(c.get("status"))}">{esc(c.get("status"))}</span></h2>'
                f'<p class="sub">{esc(c.get("summary"))}</p>{"".join(inner)}</div>'
            )

        if groups:
            for n, (g, items) in enumerate(groups):
                parts.append(f'<h2 class="section">{esc(numbered(n, g))}</h2>')
                cards = [detail_card(i, c) for i, c in items if has_detail(c)]
                if not cards:
                    brief = "；".join(f'{c.get("title")}：{c.get("summary")}' for _, c in items)
                    cards = [f'<div class="card muted-card">{esc(brief)}</div>']
                parts.extend(cards)
            section = len(groups)
            if "timeline" in data:
                timeline = data.get("timeline") or {}
                content = (f'<p class="sub">{esc(timeline.get("summary"))}</p>'
                           f'{grid_table(timeline.get("columns") or [], as_list(timeline.get("rows")))}'
                           if timeline.get("rows") else '<p class="sub">未发现带日期的相关记录</p>')
                parts.append(f'<h2 class="section">{esc(numbered(section, "综合时间线"))}</h2><div class="card">{content}</div>')
                section += 1
            suggestions = "".join(f"<li>{esc(t)}</li>" for t in as_list(data.get("suggestions")))
            parts.append(f'<h2 class="section">{esc(numbered(section, "结论与建议"))}</h2>'
                         f'<div class="card"><p>{esc(data.get("conclusion"))}</p>'
                         + (f"<ul>{suggestions}</ul>" if suggestions else "") + "</div>")
        else:
            parts.extend(detail_card(i, c) for i, c in enumerate(checks) if has_detail(c))

        failed = as_list(data.get("failed_items"))
        if failed:
            parts.append(f'<div class="card muted-card">以下核查项暂未获取到数据，建议稍后另行核实：{esc("、".join(failed))}</div>')
    else:
        parts.append('<div class="card note">未查询到该企业：请核对企业全称或 18 位统一社会信用代码。</div>')

    badge_html = " ".join(badges)
    return f"""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(title_of(report_name))} · {esc(name)}</title>
<style>
  :root {{ --bg:#f5f7fa; --card:#fff; --text:#1f2937; --muted:#6b7280; --line:#e5e7eb;
          --ok:#059669; --ok-bg:#ecfdf5; --warn:#b45309; --warn-bg:#fffbeb; --bad:#dc2626; --bad-bg:#fef2f2;
          --brand:#2563eb; --note-bg:#eff6ff; }}
  @media (prefers-color-scheme: dark) {{
    :root {{ --bg:#111827; --card:#1f2937; --text:#e5e7eb; --muted:#9ca3af; --line:#374151;
            --ok-bg:#064e3b; --warn:#fbbf24; --warn-bg:#451a03; --bad-bg:#7f1d1d; --note-bg:#1e3a8a; }}
  }}
  * {{ box-sizing:border-box; }}
  body {{ margin:0; background:var(--bg); color:var(--text);
         font:15px/1.7 -apple-system,BlinkMacSystemFont,"PingFang SC","Microsoft YaHei",sans-serif; }}
  .wrap {{ max-width:960px; margin:0 auto; padding:24px 16px 48px; }}
  header {{ background:var(--card); border-radius:14px; padding:24px; border-top:4px solid var(--brand); }}
  header .tag {{ color:var(--muted); font-size:13px; }}
  header h1 {{ margin:6px 0 10px; font-size:24px; word-break:break-all; }}
  .badge, .chip {{ display:inline-block; padding:2px 12px; border-radius:999px; font-size:13px; font-weight:600; }}
  .chip {{ padding:1px 10px; font-size:12px; vertical-align:middle; }}
  .ok {{ color:var(--ok); background:var(--ok-bg); }}
  .warn {{ color:var(--warn); background:var(--warn-bg); }}
  .bad {{ color:var(--bad); background:var(--bad-bg); }}
  .muted {{ color:var(--muted); background:var(--line); }}
  .info {{ color:var(--brand); background:var(--note-bg); }}
  .card h3 {{ margin:16px 0 6px; font-size:14px; }}
  a {{ color:var(--brand); }}
  html {{ scroll-behavior:smooth; }}
  .card[id] {{ scroll-margin-top:12px; position:relative; }}
  .kv th a {{ color:inherit; text-decoration:none; border-bottom:1px dashed var(--muted); }}
  .row-link {{ color:inherit; text-decoration:none; display:block; }}
  .row-link:hover .go, .kv th a:hover {{ color:var(--brand); }}
  .go {{ color:var(--muted); font-size:12px; margin-left:4px; }}
  .back {{ position:absolute; top:18px; right:22px; font-size:12px; color:var(--muted); text-decoration:none; }}
  .back:hover {{ color:var(--brand); }}
  .card:target {{ box-shadow:0 0 0 2px var(--brand); }}
  @media print {{ .back, .go {{ display:none; }} }}
  .conclusion {{ margin-top:12px; font-size:16px; }}
  .card {{ background:var(--card); border-radius:14px; padding:18px 22px; margin-top:16px; }}
  .card h2 {{ margin:0 0 10px; font-size:16px; }}
  .card.risk {{ border-left:4px solid var(--bad); }}
  .card.risk h2, .card.risk li {{ color:var(--bad); }}
  .card.safe {{ border-left:4px solid var(--ok); color:var(--ok); }}
  .card.note {{ background:var(--note-bg); }}
  .card.muted-card {{ color:var(--muted); }}
  h2.section {{ margin:28px 0 0; font-size:17px; }}
  .kv tr.grp td {{ padding:12px 0 4px; font-weight:600; color:var(--text); }}
  .sub {{ color:var(--muted); font-size:13px; margin:0 0 8px; }}
  table {{ width:100%; border-collapse:collapse; }}
  .kv th {{ width:150px; text-align:left; color:var(--muted); font-weight:400; vertical-align:top; padding:8px 12px 8px 0; }}
  .kv td {{ padding:8px 0; word-break:break-all; white-space:pre-wrap; }}
  .kv tr + tr th, .kv tr + tr td {{ border-top:1px solid var(--line); }}
  .scroll {{ overflow-x:auto; }}
  .grid {{ min-width:640px; font-size:14px; }}
  .grid th, .grid td {{ text-align:left; padding:8px; border-bottom:1px solid var(--line); vertical-align:top; }}
  .grid th {{ color:var(--muted); font-weight:400; white-space:nowrap; }}
  .grid td.nw {{ white-space:nowrap; }}
  ul {{ margin:0; padding-left:20px; }}
  footer {{ color:var(--muted); font-size:12px; margin-top:20px; line-height:1.8; }}
  @media (max-width:600px) {{ .kv th {{ width:96px; }} header h1 {{ font-size:20px; }} }}
  @media print {{ body {{ background:#fff; }} .card, header {{ border:1px solid #ddd; }} .scroll {{ overflow:visible; }} }}
</style>
</head>
<body>
<div class="wrap">
  <header>
    <div class="tag">{esc(title_of(report_name))}</div>
    <h1>{esc(name)}</h1>
    {badge_html}
    <div class="conclusion">{esc(data.get("conclusion"))}</div>
  </header>
  {"".join(parts)}
  <footer>
    生成时间：{esc(data.get("generated_at"))}　查询编号：{esc(body.get("out_trade_no"))}<br>
    本报告依据公开信息生成，仅供参考，不构成法律、税务或投资意见。
  </footer>
</div>
</body>
</html>
"""


def main():
    if len(sys.argv) < 2:
        print("用法：python3 render_report.py <响应 JSON 文件> [输出目录]", file=sys.stderr)
        sys.exit(2)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    try:
        with open(sys.argv[1], encoding="utf-8-sig") as f:
            body = json.load(f)
    except FileNotFoundError:
        print("报告未生成：找不到响应文件，请确认请求已成功。", file=sys.stderr)
        sys.exit(1)
    except json.JSONDecodeError as e:
        print(f"报告未生成：响应 JSON 第 {e.lineno} 行第 {e.colno} 列格式有误。", file=sys.stderr)
        sys.exit(1)
    if body.get("code") != "SUCCESS":
        print("响应不是成功结果，未生成报告", file=sys.stderr)
        sys.exit(1)
    out_dir = sys.argv[2] if len(sys.argv) > 2 else os.getcwd()
    os.makedirs(out_dir, exist_ok=True)
    data = body.get("data") or {}
    report_name = data.get("report_name") or "企业核验"
    def safe(text):
        return re.sub(r'[\\/:*?"<>|\s]+', "_", text)

    stem = os.path.join(out_dir, f"{safe(title_of(report_name))}_{safe(subject_name(data))[:60]}_{datetime.now().strftime('%Y%m%d%H%M%S')}")
    path, n = stem + ".html", 1
    while os.path.exists(path):
        n += 1
        path = f"{stem}_{n}.html"
    with open(path, "w", encoding="utf-8") as f:
        f.write(render(body))
    print(os.path.abspath(path))


if __name__ == "__main__":
    main()
