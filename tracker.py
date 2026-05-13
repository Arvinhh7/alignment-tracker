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
    # 清理来源参数
    source = source.lower().strip()
    if source not in VALID_SOURCES:
        source = "unknown"

    # 获取访客信息
    timestamp = datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S")
    ip = request.client.host if request else "unknown"
    user_agent = request.headers.get("user-agent", "unknown") if request else "unknown"

    # 发送数据到 Google Sheets（通过 Apps Script）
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
            # 即使记录失败，也继续跳转，不影响用户体验
            print(f"[WARNING] Failed to log click: {e}")

    print(f"[CLICK] {timestamp} | source={source} | ip={ip}")

    # 跳转到目标页
    return RedirectResponse(url=DESTINATION_URL, status_code=302)


@app.get("/dashboard", response_class=HTMLResponse)
async def dashboard(request: Request):
    """
    可视化 Dashboard：显示各渠道点击数柱状图
    """
    stats = []
    total = 0
    error_msg = ""

    if APPS_SCRIPT_URL:
        try:
            async with httpx.AsyncClient() as client:
                resp = await client.get(APPS_SCRIPT_URL, timeout=10.0, follow_redirects=True)
                json_data = resp.json()
                stats = json_data.get("data", [])
                total = json_data.get("total", 0)
        except Exception as e:
            error_msg = f"数据加载失败：{str(e)}"
    else:
        error_msg = "未配置 APPS_SCRIPT_URL 环境变量"

    labels = [s["source"] for s in stats]
    counts = [s["count"] for s in stats]
    colors = ["#4285F4", "#34A853", "#FBBC05", "#EA4335", "#9E9E9E"]

    html = f"""<!DOCTYPE html>
<html lang="zh">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Alignment Tech - 点击追踪 Dashboard</title>
    <script src="https://cdnjs.cloudflare.com/ajax/libs/Chart.js/4.4.1/chart.umd.min.js"></script>
    <style>
        * {{ box-sizing: border-box; margin: 0; padding: 0; }}
        body {{ font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif; background: #f5f7fa; color: #333; }}
        .header {{ background: #1a1a2e; color: white; padding: 24px 40px; }}
        .header h1 {{ font-size: 22px; font-weight: 600; }}
        .header p {{ font-size: 13px; color: #aaa; margin-top: 4px; }}
        .container {{ max-width: 900px; margin: 32px auto; padding: 0 24px; }}
        .total-card {{ background: white; border-radius: 12px; padding: 28px 32px; margin-bottom: 24px;
                       box-shadow: 0 1px 4px rgba(0,0,0,0.08); display: flex; align-items: center; gap: 20px; }}
        .total-number {{ font-size: 52px; font-weight: 700; color: #4285F4; line-height: 1; }}
        .total-label {{ font-size: 15px; color: #666; margin-top: 6px; }}
        .chart-card {{ background: white; border-radius: 12px; padding: 28px 32px;
                       box-shadow: 0 1px 4px rgba(0,0,0,0.08); margin-bottom: 24px; }}
        .chart-card h2 {{ font-size: 16px; font-weight: 600; margin-bottom: 24px; color: #444; }}
        .table-card {{ background: white; border-radius: 12px; padding: 28px 32px;
                       box-shadow: 0 1px 4px rgba(0,0,0,0.08); }}
        .table-card h2 {{ font-size: 16px; font-weight: 600; margin-bottom: 20px; color: #444; }}
        table {{ width: 100%; border-collapse: collapse; }}
        th {{ text-align: left; font-size: 12px; color: #999; text-transform: uppercase;
              letter-spacing: 0.05em; padding: 8px 12px; border-bottom: 2px solid #f0f0f0; }}
        td {{ padding: 14px 12px; border-bottom: 1px solid #f5f5f5; font-size: 14px; }}
        tr:last-child td {{ border-bottom: none; }}
        .badge {{ display: inline-block; padding: 3px 10px; border-radius: 20px;
                  font-size: 12px; font-weight: 600; color: white; }}
        .refresh-btn {{ display: inline-block; margin-top: 8px; padding: 8px 18px; background: #4285F4;
                        color: white; border: none; border-radius: 8px; cursor: pointer; font-size: 13px; }}
        .refresh-btn:hover {{ background: #3367d6; }}
        .error {{ background: #fff3f3; border: 1px solid #ffcdd2; border-radius: 8px;
                  padding: 16px; color: #c62828; margin-bottom: 24px; }}
        .updated {{ font-size: 12px; color: #aaa; margin-top: 8px; }}
    </style>
</head>
<body>
    <div class="header">
        <h1>📊 点击追踪 Dashboard</h1>
        <p>alignmenttech.ai/ai-visibility-check</p>
    </div>
    <div class="container">
        {"<div class='error'>⚠️ " + error_msg + "</div>" if error_msg else ""}

        <div class="total-card">
            <div>
                <div class="total-number">{total}</div>
                <div class="total-label">总点击次数</div>
            </div>
            <div style="margin-left:auto;text-align:right">
                <button class="refresh-btn" onclick="location.reload()">🔄 刷新数据</button>
                <div class="updated">数据来自 Google Sheets</div>
            </div>
        </div>

        {"" if not stats else f'''
        <div class="chart-card">
            <h2>各渠道点击数</h2>
            <canvas id="barChart" height="120"></canvas>
        </div>

        <div class="table-card">
            <h2>渠道明细</h2>
            <table>
                <thead>
                    <tr>
                        <th>渠道</th>
                        <th>点击数</th>
                        <th>占比</th>
                    </tr>
                </thead>
                <tbody>
                    {"".join([
                        f"<tr><td><span class='badge' style='background:{colors[i % len(colors)]}'>{s['source']}</span></td>"
                        f"<td><strong>{s['count']}</strong></td>"
                        f"<td>{round(s['count'] / total * 100, 1) if total > 0 else 0}%</td></tr>"
                        for i, s in enumerate(stats)
                    ])}
                </tbody>
            </table>
        </div>
        '''}
    </div>

    {"" if not stats else f"""
    <script>
        const ctx = document.getElementById('barChart').getContext('2d');
        new Chart(ctx, {{
            type: 'bar',
            data: {{
                labels: {labels},
                datasets: [{{
                    label: '点击数',
                    data: {counts},
                    backgroundColor: {colors[:len(stats)]},
                    borderRadius: 8,
                    borderSkipped: false,
                }}]
            }},
            options: {{
                responsive: true,
                plugins: {{
                    legend: {{ display: false }},
                    tooltip: {{
                        callbacks: {{
                            label: function(context) {{
                                return ' ' + context.parsed.y + ' 次点击';
                            }}
                        }}
                    }}
                }},
                scales: {{
                    y: {{
                        beginAtZero: true,
                        ticks: {{ stepSize: 1 }},
                        grid: {{ color: '#f0f0f0' }}
                    }},
                    x: {{ grid: {{ display: false }} }}
                }}
            }}
        }});
    </script>
    """}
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
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")

    # 构建渠道明细文本
    channel_lines = ""
    for s in stats:
        if s["count"] > 0:
            pct = round(s["count"] / total * 100, 1) if total > 0 else 0
            channel_lines += f"\n▸ {s['source']}：{s['count']} 次（{pct}%）"

    if not channel_lines:
        channel_lines = "\n暂无点击数据"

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
                        "content": f"**总点击次数：{total} 次**\n\n**各渠道明细：**{channel_lines}"
                    }
                },
                {
                    "tag": "hr"
                },
                {
                    "tag": "div",
                    "text": {
                        "tag": "lark_md",
                        "content": f"[查看完整 Dashboard](https://web-production-0b1ed.up.railway.app/dashboard)"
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
