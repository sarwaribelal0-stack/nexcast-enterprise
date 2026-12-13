import os
import subprocess
import requests
import imageio_ffmpeg

def convert_to_vertical_9_16(input_path: str) -> str:
    ext = os.path.splitext(input_path)[1].lower()
    if ext not in [".mp4", ".mov", ".avi", ".mkv"]:
        return input_path
    output_path = input_path.replace(ext, f"_vertical_9x16{ext}")
    ffmpeg_exe = imageio_ffmpeg.get_ffmpeg_exe()
    cmd = [
        ffmpeg_exe, "-y", "-i", input_path,
        "-vf", "crop=ih*9/16:ih,scale=1080:1920",
        "-c:v", "libx264", "-preset", "fast", "-crf", "23",
        "-c:a", "aac", "-b:a", "128k", output_path
    ]
    try:
        subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return output_path if os.path.exists(output_path) else input_path
    except Exception:
        return input_path

def dispatch_to_telegram(bot_token: str, chat_id: str, file_path: str, caption: str) -> str:
    ext = os.path.splitext(file_path)[1].lower()
    method = "sendVideo" if ext in [".mp4", ".mov", ".avi"] else "sendPhoto"
    file_key = "video" if method == "sendVideo" else "photo"
    api_base = "https://" + "api.telegram.org" + "/bot"
    url = f"{api_base}{bot_token.strip()}/{method}"
    with open(file_path, "rb") as media_file:
        res = requests.post(
            url,
            data={"chat_id": chat_id.strip(), "caption": caption},
            files={file_key: media_file},
            timeout=60
        ).json()
    if res.get("ok"):
        return f"LIVE PUBLISHED -> {chat_id.strip()} (Post ID: {res['result']['message_id']})"
    return f"Telegram Error: {res.get('description')}"

def dispatch_to_youtube(access_token: str, file_path: str, title: str, description: str) -> str:
    upload_url = "https://" + "googleapis.com" + "/upload/youtube/v3/videos?uploadType=multipart&part=snippet,status"
    metadata = {
        "snippet": {"title": title[:95], "description": description, "categoryId": "22"},
        "status": {"privacyStatus": "public"}
    }
    headers = {"Authorization": f"Bearer {access_token.strip()}"}
    with open(file_path, "rb") as video_file:
        files = {
            "data": ("metadata.json", str(metadata).replace("'", '"'), "application/json; charset=UTF-8"),
            "media": ("video.mp4", video_file, "video/mp4")
        }
        res = requests.post(upload_url, headers=headers, files=files, timeout=120)
    if res.status_code in [200, 201]:
        vid_id = res.json().get("id", "LIVE")
        return f"YOUTUBE LIVE -> Video ID: {vid_id}"
    return f"YouTube API Error ({res.status_code}): {res.text[:120]}"

def dispatch_to_webhook(webhook_url: str, file_path: str, caption: str) -> str:
    try:
        res = requests.post(webhook_url.strip(), json={"caption": caption, "file": os.path.basename(file_path)}, timeout=20)
        return f"WEBHOOK SENT ({res.status_code})"
    except Exception as e:
        return f"Webhook Error: {str(e)}"
