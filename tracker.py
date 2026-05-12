from fastapi import FastAPI, Request
from fastapi.responses import RedirectResponse, HTMLResponse
import httpx
import os
from datetime import datetime

app = FastAPI()

# 目标页面
DESTINATION_URL = "https://alignmenttech.ai/ai-visibility-check"

# Google Apps Script Webhook URL（部署后填入）
APPS_SCRIPT_URL = os.getenv("APPS_SCRIPT_URL", "")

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
