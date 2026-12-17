import json
import os
import re
import time
from datetime import datetime, timezone, timedelta
import requests

API_KEY = os.environ.get("YOUTUBE_API_KEY", "").strip()
if not API_KEY:
    raise SystemExit("錯誤：找不到 YOUTUBE_API_KEY 環境變數，請先執行 export YOUTUBE_API_KEY='你的金鑰'")

TW_TZ = timezone(timedelta(hours=8))

SEARCH_QUERIES = [
    "台灣 即時影像",
    "國家風景區 即時影像",
    "觀光即時影像 台灣",
    "Live Cam 台灣",
    "車站 即時影像",
    "海岸 沙灘 即時影像",
    "動物園 直播 台灣",
    "高速公路 即時路況 直播",
]

CITIES = [
    "台北市", "臺北市", "新北市", "基隆市", "桃園市", "新竹市", "新竹縣",
    "苗栗縣", "台中市", "臺中市", "彰化縣", "南投縣", "雲林縣", "嘉義市",
    "嘉義縣", "台南市", "臺南市", "高雄市", "屏東縣", "宜蘭縣", "花蓮縣",
    "台東縣", "臺東縣", "澎湖縣", "金門縣", "連江縣"
]

def infer_category(title: str) -> str:
    if any(k in title for k in ["海", "港", "灣", "灘", "嶼", "潮", "岸", "渡輪", "碼頭"]):
        return "海景"
    if any(k in title for k in ["車站", "高鐵", "台鐵", "臺鐵", "國道", "公路", "交流道", "大橋", "機場", "捷運", "路況"]):
        return "交通"
    if any(k in title for k in ["動物", "鳥", "熊貓", "水豚", "企鵝", "魚", "鷹", "生態"]):
        return "動物"
    if any(k in title for k in ["氣象", "雲海", "天文", "觀測", "雷達", "雨量"]):
        return "氣象"
    if any(k in title for k in ["街", "商圈", "夜市", "廣場", "市區", "大樓", "101", "西門", "車站前"]):
        return "街景"
    return "風景"

def infer_city(text: str) -> str:
    for city in CITIES:
        if city in text:
            return city.replace("台", "臺")
    return "臺灣"

def clean_place_name(title: str) -> str:
    cleaned = re.sub(r"【.*?】|\[.*?\]|\(.*?\)|（.*?）", " ", title)
    cleaned = re.sub(r"(4K|HD|1080p|LIVE|Live|live|即時影像|實況轉播|監視器|攝影機|鏡頭|直播中|直播)", " ", cleaned)
    cleaned = re.sub(r"[｜|/／\-－_]+", " ", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned[:24] if cleaned else title[:24]

def geocode_taiwan(place_query: str):
    url = "https://nominatim.openstreetmap.org/search"
    params = {
        "q": f"{place_query} 台灣",
        "format": "json",
        "limit": 1,
        "accept-language": "zh-TW"
    }
    headers = {"User-Agent": "TaiwanLiveCamMapBuilder/1.0"}
    try:
        resp = requests.get(url, params=params, headers=headers, timeout=10)
        data = resp.json()
        if data:
            lat = float(data[0]["lat"])
            lng = float(data[0]["lon"])
            if 21.8 <= lat <= 25.5 and 119.2 <= lng <= 122.2:
                return round(lat, 5), round(lng, 5)
    except Exception:
        pass
    return None, None

def search_live_videos():
    video_ids = set()
    for q in SEARCH_QUERIES:
        print(f"正在搜尋關鍵字：{q}")
        resp = requests.get(
            "https://www.googleapis.com/youtube/v3/search",
            params={
                "part": "snippet",
                "q": q,
                "type": "video",
                "eventType": "live",
                "regionCode": "TW",
                "relevanceLanguage": "zh-Hant",
                "maxResults": 50,
                "key": API_KEY,
            },
            timeout=15,
        )
        data = resp.json()
        if "error" in data:
            print("API 回傳錯誤：", data["error"]["message"])
            break
        for item in data.get("items", []):
            vid = item.get("id", {}).get("videoId")
            if vid:
                video_ids.add(vid)
        time.sleep(0.3)
    return list(video_ids)

def fetch_video_details(video_ids):
    results = []
    for i in range(0, len(video_ids), 50):
        batch = video_ids[i:i + 50]
        resp = requests.get(
            "https://www.googleapis.com/youtube/v3/videos",
            params={
                "part": "snippet,status,recordingDetails,liveStreamingDetails",
                "id": ",".join(batch),
                "key": API_KEY,
            },
            timeout=15,
        )
        data = resp.json()
        results.extend(data.get("items", []))
    return results

def main():
    existing = {}
    if os.path.exists("channels.json"):
        with open("channels.json", "r", encoding="utf-8") as f:
            for item in json.load(f):
                existing[item["video_id"]] = item

    video_ids = search_live_videos()
    print(f"共找到 {len(video_ids)} 個候選直播影片，開始批次驗證嵌入權限與座標...")
    items = fetch_video_details(video_ids)

    now_str = datetime.now(TW_TZ).isoformat(timespec="seconds")
    channels = list(existing.values())
    known_vids = set(existing.keys())
    added = 0

    for item in items:
        vid = item["id"]
        if vid in known_vids:
            continue

        snippet = item.get("snippet", {})
        status = item.get("status", {})
        if snippet.get("liveBroadcastContent") != "live":
            continue
        if not status.get("embeddable", False):
            continue

        title = snippet.get("title", "").strip()
        desc = snippet.get("description", "")
        channel_id = snippet.get("channelId", "")
        channel_title = snippet.get("channelTitle", "")

        rec_loc = item.get("recordingDetails", {}).get("location", {})
        lat = rec_loc.get("latitude")
        lng = rec_loc.get("longitude")

        if lat is None or lng is None:
            place_name = clean_place_name(title)
            lat, lng = geocode_taiwan(place_name)
            time.sleep(1.1)

        city = infer_city(f"{title} {desc[:120]} {channel_title}")
        category = infer_category(title)

        entry = {
            "id": f"cam_{len(channels) + 1:03d}",
            "name": title,
            "category": category,
            "city": city,
            "lat": lat,
            "lng": lng,
            "channel_id": channel_id,
            "channel_title": channel_title,
            "video_id": vid,
            "is_live": True,
            "embeddable": True,
            "updated_at": now_str,
        }
        channels.append(entry)
        known_vids.add(vid)
        added += 1
        coord_text = f"{lat}, {lng}" if lat and lng else "待補座標"
        print(f"[新增] {title} ({city} / {category} / {coord_text})")

    with open("channels.json", "w", encoding="utf-8") as f:
        json.dump(channels, f, ensure_ascii=False, indent=2)

    valid_cameras = [c for c in channels if c.get("lat") is not None and c.get("lng") is not None and c.get("is_live")]
    with open("cameras.json", "w", encoding="utf-8") as f:
        json.dump(valid_cameras, f, ensure_ascii=False, indent=2)

    print(f"\n完成！本次新增 {added} 筆，channels.json 共 {len(channels)} 筆，具備座標可顯示於地圖的 cameras.json 共 {len(valid_cameras)} 筆。")

if __name__ == "__main__":
    main()
