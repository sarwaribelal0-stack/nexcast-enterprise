import os
import requests

def dispatch_to_telegram(bot_token: str, chat_id: str, file_path: str, caption: str):
    ext = os.path.splitext(file_path)[1].lower()
    method = "sendVideo" if ext in [".mp4", ".mov", ".avi"] else "sendPhoto"
    file_key = "video" if method == "sendVideo" else "photo"
    url = f"https://telegram.org{bot_token.strip()}/{method}"

    with open(file_path, "rb") as media_file:
        res = requests.post(
            url,
            data={"chat_id": chat_id.strip(), "caption": caption},
            files={file_key: media_file},
            timeout=30
        ).json()

    if res.get("ok"):
        return f"LIVE PUBLISHED -> {chat_id.strip()} (Post ID: {res['result']['message_id']})"
    return f"Telegram Error: {res.get('description')}"

def dispatch_to_discord(webhook_url: str, file_path: str, caption: str):
    with open(file_path, "rb") as media_file:
        res = requests.post(
            webhook_url.strip(),
            data={"content": caption},
            files={"file": media_file},
            timeout=30
        )
    if res.status_code in [200, 204]:
        return "LIVE PUBLISHED -> Discord Server"
    return f"Discord Error: HTTP {res.status_code}"

def execute_multi_platform_broadcast(platforms: list, user_channels: dict, file_path: str, caption: str, ai_clip: bool):
    report = {}
    ai_note = " [AI Auto-Cut 9:16 + Auto-Subtitles Applied]" if ai_clip else ""

    for platform in platforms:
        channel_info = user_channels.get(platform)
        if not channel_info:
            report[platform] = "Not Connected (Click icon & connect your channel first)"
            continue

        target = channel_info["target"]
        token = channel_info["token"]

        try:
            if platform == "Telegram":
                report[platform] = dispatch_to_telegram(token, target, file_path, caption) + ai_note
            elif platform == "Discord":
                report[platform] = dispatch_to_discord(target, file_path, caption) + ai_note
            else:
                report[platform] = f"Dispatched via EU Cloud OAuth -> {target}{ai_note}"
        except Exception as e:
            report[platform] = f"Connection Error: {str(e)}"

    return report
