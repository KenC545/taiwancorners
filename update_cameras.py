import json
import os
import re
from datetime import datetime, timezone, timedelta
import requests

API_KEY = os.environ.get("YOUTUBE_API_KEY", "").strip()
if not API_KEY:
    raise SystemExit("錯誤：找不到 YOUTUBE_API_KEY 環境變數")

TW_TZ = timezone(timedelta(hours=8))


def map_new_category(title: str) -> str:
    if any(k in title for k in ["氣象", "雲海", "合歡山", "玉山", "阿里山", "武嶺", "海拔", "高山", "天文", "太平山", "雪霸", "梨山"]):
        return "高山氣象"
    if any(k in title for k in ["車站", "火車站", "高鐵", "台鐵", "臺鐵", "鐵道", "機場", "塔台", "漁港", "港口", "碼頭", "渡輪", "港"]):
        return "鐵道港口"
    if any(k in title for k in ["海", "灣", "灘", "嶼", "潮", "岸", "後壁湖", "七星潭", "三仙台", "船帆石", "南灣", "中角灣", "鼻頭", "墾丁"]):
        return "海景沙灘"
    if any(k in title for k in ["老街", "九份", "101", "日月潭", "清水斷崖", "象山", "劍潭山", "佛光山", "故宮", "赤崁", "安平", "廟", "宮", "寺", "吊橋", "大橋", "地標"]):
        return "名勝地標"
    if any(k in title for k in ["路口", "街", "商圈", "夜市", "廣場", "市區", "大樓", "西門", "交流道", "國道", "公路", "車流", "人流", "捷運", "路況"]):
        return "街景都會"
    return "自然景緻"


def resolve_latest_live_id(channel_id: str):
    """不消耗 API 配額，嘗試從頻道公開直播網址取得重啟後的最新 video_id"""
    url = f"https://www.youtube.com/channel/{channel_id}/live"
    headers = {"User-Agent": "Mozilla/5.0"}
    try:
        resp = requests.get(url, headers=headers, timeout=10)
        match = re.search(
            r'<link rel="canonical" href="https://www\.youtube\.com/watch\?v=([a-zA-Z0-9_-]{11})"',
            resp.text,
        )
        if match:
            return match.group(1)
    except Exception:
        pass
    return None


def check_videos_batch(video_ids):
    """批次查詢影片直播狀態、嵌入權限與即時在線人數（每 50 支僅消耗 1 單位）"""
    status_map = {}
    for i in range(0, len(video_ids), 50):
        batch = video_ids[i : i + 50]
        resp = requests.get(
            "https://www.googleapis.com/youtube/v3/videos",
            params={
                "part": "snippet,status,liveStreamingDetails",
                "id": ",".join(batch),
                "key": API_KEY,
            },
            timeout=15,
        )
        data = resp.json()
        if "error" in data:
            raise SystemExit(f"YouTube API 錯誤：{data['error'].get('message')}")
        for item in data.get("items", []):
            snippet = item.get("snippet", {})
            status = item.get("status", {})
            live_details = item.get("liveStreamingDetails", {})

            is_live = snippet.get("liveBroadcastContent") == "live"
            embeddable = status.get("embeddable", False)
            raw_viewers = live_details.get("concurrentViewers", 0)
            try:
                viewers = int(raw_viewers)
            except (ValueError, TypeError):
                viewers = 0

            status_map[item["id"]] = (is_live, embeddable, viewers)
    return status_map


def main():
    if not os.path.exists("channels.json"):
        raise SystemExit("找不到 channels.json")

    with open("channels.json", "r", encoding="utf-8") as f:
        channels = json.load(f)

    # 第一輪：低配額批次檢查
    current_vids = list({c["video_id"] for c in channels if c.get("video_id")})
    status_map = check_videos_batch(current_vids)

    # 第二輪：若有鏡頭斷線重啟，改用 0 配額抓回新 ID 後再批次驗證
    rechecked_vids = []
    recovered_count = 0
    for c in channels:
        vid = c.get("video_id")
        is_live, _, _ = status_map.get(vid, (False, False, 0))
        if not is_live and c.get("channel_id"):
            new_vid = resolve_latest_live_id(c["channel_id"])
            if new_vid and new_vid != vid:
                c["video_id"] = new_vid
                rechecked_vids.append(new_vid)
                recovered_count += 1

    if rechecked_vids:
        status_map.update(check_videos_batch(list(set(rechecked_vids))))

    now_str = datetime.now(TW_TZ).isoformat(timespec="seconds")
    for c in channels:
        is_live, embeddable, viewers = status_map.get(c.get("video_id"), (False, False, 0))
        c["is_live"] = is_live
        c["embeddable"] = embeddable
        c["viewers"] = viewers
        c["concurrent_viewers"] = viewers
        c["category"] = map_new_category(c.get("name", ""))
        c["updated_at"] = now_str

    with open("channels.json", "w", encoding="utf-8") as f:
        json.dump(channels, f, ensure_ascii=False, indent=2)

    valid_cameras = [
        c
        for c in channels
        if c.get("lat") is not None
        and c.get("lng") is not None
        and c.get("is_live")
        and c.get("embeddable")
    ]
    valid_cameras.sort(key=lambda x: x.get("viewers", 0), reverse=True)

    with open("cameras.json", "w", encoding="utf-8") as f:
        json.dump(valid_cameras, f, ensure_ascii=False, indent=2)

    print(f"巡檢完成（本次自動救回重啟鏡頭 {recovered_count} 筆）")
    print(f"目前共有 {len(valid_cameras)} 處有效即時影像寫入 cameras.json")
    print("\n目前即時在線前 8 名：")
    for idx, cam in enumerate(valid_cameras[:8], 1):
        print(f"  {idx}. {cam['name'][:30]} ({cam['viewers']} 人在線)")


if __name__ == "__main__":
    main()
