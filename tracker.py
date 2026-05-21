from fastapi import FastAPI, Request
from fastapi.responses import RedirectResponse, HTMLResponse, JSONResponse
import httpx
import os
from datetime import datetime, timezone

app = FastAPI()

# 目标页面
DESTINATION_URL = "https://alignmenttech.ai/ai-visibility-check"

# Google Apps Script Webhook URL（部署后填入）
APPS_SCRIPT_URL = os.getenv("APPS_SCRIPT_URL", "")

# Lark Bot Webhook URL
LARK_WEBHOOK_URL = os.getenv("LARK_WEBHOOK_URL", "")

# 支持的来源渠道
VALID_SOURCES = ["reddit", "shopify_community", "email", "direct", "unknown"]


@app.get("/")
async def root():
    return {"status": "✅ Tracker is running", "destination": DESTINATION_URL}


@app.get("/track")
async def track_click(source: str = "unknown", request: Request = None):
    """
    接收点击，记录来源，跳转到目标页。
    使用方式: https://your-app.railway.app/track?source=reddit
    """
    source = source.lower().strip()
    if source not in VALID_SOURCES:
        source = "unknown"

    timestamp = datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S")
    ip = request.client.host if request else "unknown"
    user_agent = request.headers.get("user-agent", "unknown") if request else "unknown"

    if APPS_SCRIPT_URL:
        try:
            async with httpx.AsyncClient() as client:
                await client.post(
                    APPS_SCRIPT_URL,
                    json={
                        "source": source,
                        "timestamp": timestamp,
                        "ip": ip,
                        "user_agent": user_agent,
                    },
                    timeout=5.0,
                )
        except Exception as e:
            print(f"[WARNING] Failed to log click: {e}")

    print(f"[CLICK] {timestamp} | source={source} | ip={ip}")

    # 跳转到目标页
    return RedirectResponse(url=DESTINATION_URL, status_code=302)


@app.get("/dashboard", response_class=HTMLResponse)
async def dashboard(request: Request):
    """
    可视化 Dashboard：时间序列折线图（1周/1月/3月）+ 战略概览 + 操作视图

    Apps Script 预期返回格式：
    {
      "total": 42,
      "today_total": 9,
      "yesterday_total": 6,
      "data": [{"source": "email", "count": 5}, ...],
      "today_data": [{"source": "email", "count": 3}, ...],
      "recent_clicks": [
        {"source": "email", "timestamp": "2026-05-18 14:02:00"}, ...
      ],
      "timeseries": [
        {"date": "2026-04-20", "total": 3, "email": 2, "reddit": 1, "shopify_community": 0},
        {"date": "2026-04-21", "total": 5, "email": 3, "reddit": 2, "shopify_community": 0},
        ...
      ]
    }
    """
    import json as json_module

    stats = []
    total = 0
    today_total = 0
    yesterday_total = None
    recent_clicks = []
    today_data = []
    timeseries = []
    error_msg = ""

    if APPS_SCRIPT_URL:
        try:
            async with httpx.AsyncClient() as client:
                resp = await client.get(APPS_SCRIPT_URL, timeout=10.0, follow_redirects=True)
                json_data = resp.json()
                stats = json_data.get("data", [])
                total = json_data.get("total", 0)
                today_total = json_data.get("today_total", total)
                yesterday_total = json_data.get("yesterday_total", None)
                recent_clicks = json_data.get("recent_clicks", [])
                today_data = json_data.get("today_data", stats)
                timeseries = json_data.get("timeseries", [])
        except Exception as e:
            error_msg = f"数据加载失败：{str(e)}"
    else:
        error_msg = "未配置 APPS_SCRIPT_URL 环境变量"

    SOURCE_LABELS = {"email": "客户邮件", "reddit": "Reddit", "shopify_community": "Shopify Community", "direct": "直接分享", "unknown": "未知"}
    COLORS = ["#4285F4", "#34A853", "#FBBC05", "#EA4335", "#9E9E9E"]
    color_map = {s["source"]: COLORS[i % len(COLORS)] for i, s in enumerate(stats)}

    # ── 趋势标签 ──────────────────────────────────────────────
    trend_html = ""
    if yesterday_total is not None and yesterday_total > 0:
        delta = today_total - yesterday_total
        pct = round(abs(delta) / yesterday_total * 100)
        if delta > 0:
            trend_html = f'<span style="color:#34A853;font-size:14px;margin-left:12px">▲ +{delta} 比昨天 (+{pct}%)</span>'
        elif delta < 0:
            trend_html = f'<span style="color:#EA4335;font-size:14px;margin-left:12px">▼ {delta} 比昨天 (-{pct}%)</span>'
        else:
            trend_html = '<span style="color:#9E9E9E;font-size:14px;margin-left:12px">— 与昨天持平</span>'
    elif yesterday_total == 0 and today_total > 0:
        trend_html = '<span style="color:#34A853;font-size:14px;margin-left:12px">▲ 昨日无点击，今日有新访客</span>'

    # ── 今日洞察 ──────────────────────────────────────────────
    top_source = max(today_data, key=lambda x: x["count"]) if today_data else None
    insight_html = ""
    if top_source and today_total > 0:
        top_pct = round(top_source["count"] / today_total * 100)
        top_label = SOURCE_LABELS.get(top_source["source"], top_source["source"])
        action = "建议 yiqing/yawen 今日继续跟进该渠道的潜在客户。" if top_pct > 50 else "各渠道表现相对均衡，可继续多渠道并行。"
        insight_html = f'''
        <div style="background:#f0f7ff;border-left:4px solid #4285F4;border-radius:0 8px 8px 0;padding:14px 18px;margin-bottom:24px">
            <div style="font-size:12px;color:#4285F4;font-weight:600;text-transform:uppercase;letter-spacing:0.05em">今日洞察</div>
            <div style="margin-top:6px;font-size:14px;color:#333">
                <strong>{top_label}</strong> 是今日最高效渠道，占 <strong>{top_pct}%</strong> 的点击。{action}
            </div>
        </div>'''

    # ── 今日渠道进度条 ────────────────────────────────────────
    channel_bars = ""
    for i, s in enumerate(today_data if today_data else stats):
        pct = round(s["count"] / today_total * 100, 1) if today_total > 0 else 0
        color = color_map.get(s["source"], COLORS[i % len(COLORS)])
        label = SOURCE_LABELS.get(s["source"], s["source"])
        channel_bars += f'''
        <div style="margin-bottom:16px">
            <div style="display:flex;justify-content:space-between;margin-bottom:6px">
                <span style="font-size:14px;font-weight:500">{label}</span>
                <span style="font-size:14px;color:#666">{s["count"]} 次 &nbsp;<strong style="color:{color}">{pct}%</strong></span>
            </div>
            <div style="background:#f0f0f0;border-radius:4px;height:8px">
                <div style="background:{color};width:{pct}%;height:8px;border-radius:4px;transition:width 0.6s ease"></div>
            </div>
        </div>'''

    # ── 最近点击记录 ──────────────────────────────────────────
    if recent_clicks:
        rows = ""
        for click in recent_clicks[:10]:
            src = click.get("source", "unknown")
            ts = click.get("timestamp", "")
            color = color_map.get(src, "#9E9E9E")
            label = SOURCE_LABELS.get(src, src)
            rows += f'''<tr>
                <td style="padding:10px 12px">
                    <span style="display:inline-block;padding:2px 10px;border-radius:20px;background:{color};color:white;font-size:12px;font-weight:600">{label}</span>
                </td>
                <td style="padding:10px 12px;font-size:13px;color:#666">{ts}</td>
            </tr>'''
        recent_html = f'''
        <div style="background:white;border-radius:12px;padding:28px 32px;box-shadow:0 1px 4px rgba(0,0,0,0.08);margin-bottom:24px">
            <h2 style="font-size:16px;font-weight:600;margin-bottom:4px;color:#444">最近点击记录</h2>
            <p style="font-size:13px;color:#999;margin-bottom:20px">yiqing / yawen — 对照你的发件/发帖时间，找出哪次outreach有效</p>
            <table style="width:100%;border-collapse:collapse">
                <thead><tr>
                    <th style="text-align:left;font-size:12px;color:#999;text-transform:uppercase;letter-spacing:0.05em;padding:8px 12px;border-bottom:2px solid #f0f0f0">渠道</th>
                    <th style="text-align:left;font-size:12px;color:#999;text-transform:uppercase;letter-spacing:0.05em;padding:8px 12px;border-bottom:2px solid #f0f0f0">点击时间 (UTC)</th>
                </tr></thead>
                <tbody>{rows}</tbody>
            </table>
        </div>'''
    else:
        recent_html = '''
        <div style="background:white;border-radius:12px;padding:28px 32px;box-shadow:0 1px 4px rgba(0,0,0,0.08);margin-bottom:24px">
            <h2 style="font-size:16px;font-weight:600;margin-bottom:4px;color:#444">最近点击记录</h2>
            <p style="font-size:13px;color:#999;margin-bottom:16px">yiqing / yawen — 对照你的发件/发帖时间，找出哪次outreach有效</p>
            <p style="color:#bbb;font-size:14px">暂无记录（需 Apps Script 返回 recent_clicks 字段）</p>
        </div>'''

    # ── 时间序列数据序列化给前端 JS ───────────────────────────
    # 把每条 timeseries 记录里已知的各渠道颜色也传过去
    channel_color_js = json_module.dumps({
        src: color_map.get(src, COLORS[i % len(COLORS)])
        for i, src in enumerate(["email", "reddit", "shopify_community", "direct"])
    })
    timeseries_json = json_module.dumps(timeseries)
    has_timeseries = "true" if timeseries else "false"

    today_str = datetime.now(timezone.utc).strftime("%Y-%m-%d")

    html = f"""<!DOCTYPE html>
<html lang="zh">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>AI Visibility Check · Dashboard</title>
    <script src="https://cdnjs.cloudflare.com/ajax/libs/Chart.js/4.4.1/chart.umd.min.js"></script>
    <style>
        * {{ box-sizing: border-box; margin: 0; padding: 0; }}
        body {{ font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif; background: #f5f7fa; color: #333; }}
        .header {{ background: #1a1a2e; color: white; padding: 20px 40px; display:flex; align-items:center; justify-content:space-between; }}
        .header-left h1 {{ font-size: 20px; font-weight: 600; }}
        .header-left p {{ font-size: 12px; color: #aaa; margin-top: 3px; }}
        .container {{ max-width: 960px; margin: 32px auto; padding: 0 24px; }}
        .section-label {{ font-size: 11px; font-weight: 700; text-transform: uppercase; letter-spacing: 0.1em; color: #aaa; margin-bottom: 12px; }}
        .card {{ background: white; border-radius: 12px; padding: 28px 32px; box-shadow: 0 1px 4px rgba(0,0,0,0.08); margin-bottom: 24px; }}
        .card-header {{ display:flex; align-items:center; justify-content:space-between; margin-bottom: 24px; }}
        .card-header h2 {{ font-size: 16px; font-weight: 600; color: #444; }}
        .metric-row {{ display: flex; gap: 16px; margin-bottom: 24px; }}
        .metric-box {{ background: white; border-radius: 12px; padding: 22px 24px; box-shadow: 0 1px 4px rgba(0,0,0,0.08); flex: 1; }}
        .metric-value {{ font-size: 42px; font-weight: 700; color: #1a1a2e; line-height: 1; }}
        .metric-label {{ font-size: 13px; color: #999; margin-top: 6px; }}
        .filter-group {{ display: flex; gap: 6px; }}
        .filter-btn {{
            padding: 5px 14px; border-radius: 20px; border: 1.5px solid #e0e0e0;
            background: white; color: #666; font-size: 13px; cursor: pointer; font-weight: 500;
            transition: all 0.15s;
        }}
        .filter-btn:hover {{ border-color: #4285F4; color: #4285F4; }}
        .filter-btn.active {{ background: #4285F4; color: white; border-color: #4285F4; }}
        .refresh-btn {{ padding: 8px 18px; background: #4285F4; color: white; border: none; border-radius: 8px; cursor: pointer; font-size: 13px; }}
        .refresh-btn:hover {{ background: #3367d6; }}
        .error {{ background: #fff3f3; border: 1px solid #ffcdd2; border-radius: 8px; padding: 16px; color: #c62828; margin-bottom: 24px; }}
        .divider {{ border: none; border-top: 2px dashed #e8e8e8; margin: 32px 0 24px; }}
        .no-data {{ color: #bbb; font-size: 14px; padding: 40px 0; text-align: center; }}
    </style>
</head>
<body>
    <div class="header">
        <div class="header-left">
            <h1>AI Visibility Check · 点击追踪</h1>
            <p>alignmenttech.ai/ai-visibility-check</p>
        </div>
        <button class="refresh-btn" onclick="location.reload()">刷新 &nbsp;{today_str}</button>
    </div>

    <div class="container">
        {"<div class='error'>⚠️ " + error_msg + "</div>" if error_msg else ""}

        <!-- ① 战略概览 -->
        <div class="section-label">战略概览 · Leo</div>

        <div class="metric-row">
            <div class="metric-box">
                <div class="metric-value" style="color:#4285F4">{today_total}</div>
                <div class="metric-label">今日点击 {trend_html}</div>
            </div>
            <div class="metric-box">
                <div class="metric-value">{total}</div>
                <div class="metric-label">累计总点击</div>
            </div>
            <div class="metric-box">
                <div class="metric-value">{len([s for s in (today_data or stats) if s["count"] > 0])}</div>
                <div class="metric-label">活跃渠道数</div>
            </div>
        </div>

        {insight_html}

        <!-- ② 时间序列折线图 -->
        <div class="card">
            <div class="card-header">
                <h2>点击趋势</h2>
                <div class="filter-group">
                    <button class="filter-btn active" onclick="setFilter(7, this)">1 周</button>
                    <button class="filter-btn" onclick="setFilter(30, this)">1 月</button>
                    <button class="filter-btn" onclick="setFilter(90, this)">3 月</button>
                </div>
            </div>
            <canvas id="trendChart" height="100"></canvas>
            <div id="noTrendData" class="no-data" style="display:none">
                暂无时间序列数据（需 Apps Script 返回 timeseries 字段）
            </div>
        </div>

        <!-- ③ 今日渠道分布 -->
        <div class="card">
            <div class="card-header"><h2>今日渠道分布</h2></div>
            {channel_bars if channel_bars else '<p class="no-data">暂无数据</p>'}
        </div>

        <hr class="divider">

        <!-- ④ 操作视图：给 yiqing / yawen -->
        <div class="section-label">操作视图 · yiqing / yawen</div>
        {recent_html}
    </div>

    <script>
    const ALL_DATA   = {timeseries_json};
    const HAS_DATA   = {has_timeseries};
    const CHAN_COLORS = {channel_color_js};
    const CHAN_LABELS = {{
        email: "客户邮件", reddit: "Reddit",
        shopify_community: "Shopify Community", direct: "直接分享"
    }};

    let chart = null;

    function buildDatasets(slice) {{
        // 总量线（主线，深色）
        const totalDS = {{
            label: "总点击",
            data: slice.map(d => d.total || 0),
            borderColor: "#1a1a2e",
            backgroundColor: "rgba(26,26,46,0.06)",
            borderWidth: 2.5,
            pointRadius: slice.length <= 14 ? 4 : 2,
            pointHoverRadius: 6,
            fill: true,
            tension: 0.35,
        }};

        // 各渠道细分线（细，半透明）
        const sources = ["email", "reddit", "shopify_community", "direct"];
        const channelDS = sources
            .filter(src => slice.some(d => d[src] > 0))
            .map(src => ({{
                label: CHAN_LABELS[src] || src,
                data: slice.map(d => d[src] || 0),
                borderColor: CHAN_COLORS[src] || "#999",
                backgroundColor: "transparent",
                borderWidth: 1.5,
                borderDash: [4, 3],
                pointRadius: 0,
                pointHoverRadius: 4,
                fill: false,
                tension: 0.35,
            }}));

        return [totalDS, ...channelDS];
    }}

    function setFilter(days, btn) {{
        document.querySelectorAll('.filter-btn').forEach(b => b.classList.remove('active'));
        btn.classList.add('active');

        if (!HAS_DATA || ALL_DATA.length === 0) {{
            document.getElementById('trendChart').style.display = 'none';
            document.getElementById('noTrendData').style.display = 'block';
            return;
        }}

        const slice = ALL_DATA.slice(-days);
        const labels = slice.map(d => d.date);
        const datasets = buildDatasets(slice);

        if (chart) {{
            chart.data.labels   = labels;
            chart.data.datasets = datasets;
            chart.update();
        }} else {{
            const ctx = document.getElementById('trendChart').getContext('2d');
            chart = new Chart(ctx, {{
                type: 'line',
                data: {{ labels, datasets }},
                options: {{
                    responsive: true,
                    interaction: {{ mode: 'index', intersect: false }},
                    plugins: {{
                        legend: {{
                            position: 'bottom',
                            labels: {{ boxWidth: 12, padding: 16, font: {{ size: 12 }} }}
                        }},
                        tooltip: {{
                            callbacks: {{
                                label: ctx => ` ${{ctx.dataset.label}}: ${{ctx.parsed.y}} 次`
                            }}
                        }}
                    }},
                    scales: {{
                        x: {{
                            grid: {{ display: false }},
                            ticks: {{ font: {{ size: 11 }}, maxRotation: 0 }}
                        }},
                        y: {{
                            beginAtZero: true,
                            ticks: {{ stepSize: 1, font: {{ size: 11 }} }},
                            grid: {{ color: '#f0f0f0' }}
                        }}
                    }}
                }}
            }});
        }}
    }}

    // 默认加载 1 周视图
    setFilter(7, document.querySelector('.filter-btn.active'));
    </script>
</body>
</html>"""
    return HTMLResponse(content=html)


@app.get("/send-daily-report")
async def send_daily_report():
    """
    拉取 Google Sheets 数据，发送每日报告到 Lark。
    由 Railway Cron 每天自动调用，也可手动访问触发。
    """
    if not APPS_SCRIPT_URL:
        return JSONResponse({"error": "未配置 APPS_SCRIPT_URL"}, status_code=500)
    if not LARK_WEBHOOK_URL:
        return JSONResponse({"error": "未配置 LARK_WEBHOOK_URL"}, status_code=500)

    # 从 Apps Script 获取统计数据
    async with httpx.AsyncClient() as client:
        resp = await client.get(APPS_SCRIPT_URL, timeout=10.0, follow_redirects=True)
        json_data = resp.json()

    stats = json_data.get("data", [])
    total = json_data.get("total", 0)
    today_total = json_data.get("today_total", total)
    yesterday_total = json_data.get("yesterday_total", None)
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")

    source_labels = {"email": "客户邮件", "reddit": "Reddit", "shopify_community": "Shopify Community", "direct": "直接分享", "unknown": "未知"}

    # 趋势对比
    trend_line = ""
    if yesterday_total is not None:
        delta = today_total - yesterday_total
        if delta > 0:
            trend_line = f"\n**趋势：** ▲ 比昨天多 {delta} 次点击 (+{round(delta/yesterday_total*100) if yesterday_total > 0 else 100}%)"
        elif delta < 0:
            trend_line = f"\n**趋势：** ▼ 比昨天少 {abs(delta)} 次点击"
        else:
            trend_line = f"\n**趋势：** — 与昨天持平"

    # 渠道明细
    channel_lines = ""
    top_source = None
    for s in stats:
        if s["count"] > 0:
            pct = round(s["count"] / today_total * 100, 1) if today_total > 0 else 0
            label = source_labels.get(s["source"], s["source"])
            channel_lines += f"\n• {label}：{s['count']} 次（{pct}%）"
            if top_source is None or s["count"] > top_source["count"]:
                top_source = s

    if not channel_lines:
        channel_lines = "\n暂无点击数据"

    # 给销售的行动建议
    action_line = ""
    if top_source and today_total > 0:
        top_label = source_labels.get(top_source["source"], top_source["source"])
        top_pct = round(top_source["count"] / today_total * 100)
        if top_pct > 50:
            action_line = f"\n\n**建议 yiqing / yawen：** 今日 **{top_label}** 效果最佳（占{top_pct}%），优先跟进这批潜在客户。"
        else:
            action_line = f"\n\n**建议 yiqing / yawen：** 今日各渠道均有效果，继续多渠道并行策略。"

    # Lark 消息卡片
    message = {
        "msg_type": "interactive",
        "card": {
            "header": {
                "title": {
                    "tag": "plain_text",
                    "content": f"📊 AI Visibility Check 每日点击报告 · {today}"
                },
                "template": "blue"
            },
            "elements": [
                {
                    "tag": "div",
                    "text": {
                        "tag": "lark_md",
                        "content": f"**今日点击：{today_total} 次**（累计 {total} 次）{trend_line}\n\n**各渠道明细：**{channel_lines}{action_line}"
                    }
                },
                {
                    "tag": "hr"
                },
                {
                    "tag": "div",
                    "text": {
                        "tag": "lark_md",
                        "content": f"[查看完整 Dashboard（含时间线）](https://web-production-0b1ed.up.railway.app/dashboard)"
                    }
                }
            ]
        }
    }

    async with httpx.AsyncClient() as client:
        lark_resp = await client.post(LARK_WEBHOOK_URL, json=message, timeout=10.0)

    print(f"[LARK] Daily report sent | total={total} | status={lark_resp.status_code}")
    return JSONResponse({"status": "sent", "total": total, "channels": stats})


@app.get("/links", response_class=HTMLResponse)
async def show_links(request: Request):
    """
    显示所有可用追踪链接（方便复制）
    """
    base_url = str(request.base_url).rstrip("/")
    sources = {
        "Reddit": "reddit",
        "Shopify Community": "shopify_community",
        "客户邮件": "email",
        "直接分享": "direct",
    }

    rows = ""
    for label, source in sources.items():
        link = f"{base_url}/track?source={source}"
        rows += f"""
        <tr>
            <td style="padding:10px;font-weight:bold">{label}</td>
            <td style="padding:10px;font-family:monospace;font-size:13px">
                <a href="{link}" target="_blank">{link}</a>
            </td>
        </tr>
        """

    html = f"""
    <!DOCTYPE html>
    <html>
    <head>
        <title>Alignment Tech - 追踪链接</title>
        <style>
            body {{ font-family: sans-serif; padding: 40px; max-width: 800px; margin: auto; }}
            table {{ border-collapse: collapse; width: 100%; }}
            tr {{ border-bottom: 1px solid #eee; }}
            h1 {{ color: #333; }}
            p {{ color: #666; }}
        </style>
    </head>
    <body>
        <h1>🔗 Alignment Tech 点击追踪链接</h1>
        <p>目标页面: <a href="{DESTINATION_URL}">{DESTINATION_URL}</a></p>
        <table>{rows}</table>
    </body>
    </html>
    """
    return HTMLResponse(content=html)
