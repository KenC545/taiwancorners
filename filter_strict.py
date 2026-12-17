import json
import os
import shutil

STRICT_WEBCAM_KEYWORDS = [
    "即時影像", "即時路況", "實況影像", "實況轉播", "即時風景", "即時景觀",
    "即時畫面", "即時觀測", "即時航班", "塔台", "監視器", "攝影機",
    "景觀鏡頭", "即時鏡頭", "鏡頭", "車流", "人流", "國家風景區",
    "觀光署", "國海院", "goocean", "live cam", "live camera", "webcam",
    "動物園", "氣象站", "氣象觀測"
]

BLOCK_KEYWORDS = [
    "eng sub", "subbed", "drama", "dynasty", "movie", "episode", "ep.",
    "電視劇", "連續劇", "古裝", "戲劇", "電影", "全集", "影視", "馬拉松",
    "中文字幕", "英文字幕", "央視", "配音", "動漫", "卡通", "綜藝",
    "新聞台", "新聞直播", "24小時新聞", "政論", "財經", "股市", "運彩",
    "誦經", "念佛", "法會", "音樂", "電台", "歌唱", "實況主", "遊戲"
]


def check_item(item: dict):
    title = item.get("name", "")
    channel = item.get("channel_title", "")
    combined = f"{title} {channel}".lower()

    for kw in BLOCK_KEYWORDS:
        if kw in combined:
            return False, f"封鎖詞({kw})"

    if "cctv" in combined and not any(k in title for k in ("即時影像", "即時路況", "路況")):
        return False, "疑似央視頻道(cctv)"

    if not any(kw in combined for kw in STRICT_WEBCAM_KEYWORDS):
        return False, "缺少明確即時影像特徵"

    return True, ""


def main():
    if not os.path.exists("channels.json"):
        raise SystemExit("找不到 channels.json")

    shutil.copyfile("channels.json", "channels_before_strict.json")
    with open("channels.json", "r", encoding="utf-8") as f:
        channels = json.load(f)

    kept = []
    removed = []

    for item in channels:
        ok, reason = check_item(item)
        if ok:
            kept.append(item)
        else:
            removed.append((item.get("name", ""), reason))

    for i, item in enumerate(kept, 1):
        item["id"] = f"cam_{i:03d}"

    with open("channels.json", "w", encoding="utf-8") as f:
        json.dump(kept, f, ensure_ascii=False, indent=2)

    valid_cameras = [
        c for c in kept
        if c.get("lat") is not None and c.get("lng") is not None and c.get("is_live", True)
    ]
    with open("cameras.json", "w", encoding="utf-8") as f:
        json.dump(valid_cameras, f, ensure_ascii=False, indent=2)

    print(f"=== 本次踢除 {len(removed)} 筆非即時影像 ===")
    for name, reason in removed:
        print(f"[踢除] {name[:45]} -> {reason}")

    print(f"\n=== 保留並顯示於地圖的 {len(valid_cameras)} 筆清單 ===")
    for c in valid_cameras:
        print(f"{c['id']} | {c['city']:<3} | {c['name'][:50]}")

    print(f"\n完成！cameras.json 已更新為 {len(valid_cameras)} 筆（原始檔已備份至 channels_before_strict.json）。")


if __name__ == "__main__":
    main()
