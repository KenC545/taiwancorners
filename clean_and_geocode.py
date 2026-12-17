import json
import os
import re
import shutil
import time
import requests

CITIES = [
    "台北市", "臺北市", "新北市", "基隆市", "桃園市", "新竹市", "新竹縣",
    "苗栗縣", "台中市", "臺中市", "彰化縣", "南投縣", "雲林縣", "嘉義市",
    "嘉義縣", "台南市", "臺南市", "高雄市", "屏東縣", "宜蘭縣", "花蓮縣",
    "台東縣", "臺東縣", "澎湖縣", "金門縣", "連江縣"
]

CITY_SHORT_MAP = {
    "台北": "臺北市", "臺北": "臺北市",
    "新北": "新北市", "基隆": "基隆市",
    "桃園": "桃園市", "新竹": "新竹市",
    "苗栗": "苗栗縣", "台中": "臺中市", "臺中": "臺中市",
    "彰化": "彰化縣", "南投": "南投縣",
    "雲林": "雲林縣", "嘉義": "嘉義縣",
    "台南": "臺南市", "臺南": "臺南市",
    "高雄": "高雄市", "屏東": "屏東縣",
    "宜蘭": "宜蘭縣", "花蓮": "花蓮縣",
    "台東": "臺東縣", "臺東": "臺東縣",
    "澎湖": "澎湖縣", "金門": "金門縣",
    "馬祖": "連江縣", "連江": "連江縣"
}

FOREIGN_KEYWORDS = [
    "waikiki", "hawaii", "tokyo", "shibuya", "shinjuku", "hokkaido", "osaka",
    "kyoto", "okinawa", "fukuoka", "nagoya", "yokohama", "sapporo", "narita",
    "haneda", "japan", "korea", "seoul", "busan", "thailand", "bangkok",
    "vietnam", "singapore", "malaysia", "hong kong", "macau", "beijing",
    "shanghai", "shenzhen", "california", "new york", "florida", "alaska",
    "london", "paris", "europe", "australia", "sydney", "nasa", "iss live",
    "miami", "las vegas", "amsterdam", "venice", "rome", "switzerland",
    "日本", "東京", "大阪", "京都", "北海道", "沖繩", "澀谷", "新宿",
    "新千歲", "千歲空港", "富士山", "韓國", "首爾", "釜山", "夏威夷",
    "威基基", "美國", "紐約", "洛杉磯", "英國", "倫敦", "法國", "巴黎",
    "泰國", "曼谷", "新加坡", "香港", "澳門", "深圳", "上海", "北京",
    "廣州", "重慶", "成都", "新疆", "西藏", "中國大陸"
]

SPAM_KEYWORDS = [
    "兒歌", "卡通", "動畫", "鯊魚寶寶", "baby shark", "pinkfong", "碰碰狐",
    "音樂電台", "輕音樂", "背景音樂", "純音樂", "lofi", "lo-fi", "助眠",
    "催眠", "白噪音", "念佛", "唸佛", "佛經", "誦經", "法會", "講經",
    "新聞台", "新聞直播", "政論", "財經", "台股", "美股", "期貨", "加密貨幣",
    "比特幣", "運彩", "彩券", "樂透", "塔羅", "占卜", "算命", "實況主",
    "vtuber", "asmr", "直播帶貨", "拍賣", "綜藝", "連續劇", "有聲書",
    "說書", "電競", "relaxing music", "study with me", "sleep music",
    "24/7 radio", "music live", "jazz", "piano"
]

TAIWAN_EN_HINTS = [
    "taiwan", "taipei", "taichung", "tainan", "kaohsiung", "hualien",
    "taitung", "kenting", "alishan", "taoyuan", "keelung", "hsinchu",
    "nantou", "chiayi", "pingtung", "yilan", "penghu", "kinmen", "matsu",
    "sun moon lake", "taroko", "jiufen", "tamsui", "yangmingshan", "gocean"
]

WEBCAM_HINTS = [
    "即時影像", "即時路況", "實況轉播", "實況影像", "監視器", "攝影機",
    "景觀鏡頭", "鏡頭", "車流", "人流", "風景", "海岸", "沙灘", "漁港",
    "碼頭", "車站", "機場", "塔台", "動物園", "水庫", "步道", "觀景",
    "國家公園", "國家風景區", "live cam", "live camera", "webcam", "cctv",
    "goocean", "國海院", "觀光", "路口", "氣象", "雲海", "大橋", "老街",
    "園區", "公園", "山", "灣", "湖", "溪", "島", "嶼", "岬", "港"
]

NOISE_WORDS = [
    "即時影像", "即時路況", "實況轉播", "實況影像", "重要路口", "監視器",
    "攝影機", "景觀鏡頭", "鏡頭", "直播中", "直播", "觀光即時影像",
    "國家風景區管理處", "國家風景區", "觀光署", "觀光局", "管理處",
    "國海院", "車流人流狀況", "即時航班動態", "塔台通訊", "天氣", "地震",
    "車流", "人流", "改為", "雙向行車動線", "地下化", "以及", "全天候",
    "高畫質", "超清晰", "現場", "線上看"
]

HEADERS = {"User-Agent": "TaiwanLiveCamMapCleaner/2.0"}


def has_japanese_or_korean(text: str) -> bool:
    return bool(re.search(r"[\u3040-\u309F\u30A0-\u30FF\uAC00-\uD7AF]", text))


def has_chinese(text: str) -> bool:
    return bool(re.search(r"[\u4e00-\u9fff]", text))


def is_valid_taiwan_webcam(item: dict):
    title = item.get("name", "")
    channel = item.get("channel_title", "")
    combined_lower = f"{title} {channel}".lower()

    if has_japanese_or_korean(title):
        return False, "含日文或韓文"

    for kw in FOREIGN_KEYWORDS:
        if kw in combined_lower:
            return False, f"國外關鍵字({kw})"

    for kw in SPAM_KEYWORDS:
        if kw in combined_lower:
            return False, f"非景觀直播({kw})"

    if not any(h in combined_lower for h in WEBCAM_HINTS):
        return False, "缺少即時影像或景點特徵"

    if not has_chinese(title):
        if not any(en in combined_lower for en in TAIWAN_EN_HINTS):
            return False, "純外文且未標註台灣"

    return True, ""


def infer_city_from_text(text: str) -> str:
    for city in CITIES:
        if city in text:
            return city.replace("台", "臺")
    for short, full in CITY_SHORT_MAP.items():
        if short in text:
            return full
    return "臺灣"


def infer_category(title: str) -> str:
    if any(k in title for k in ["車站", "火車站", "高鐵", "台鐵", "臺鐵", "國道", "公路", "交流道", "路口", "車流", "大橋", "機場", "塔台", "捷運", "路況"]):
        return "交通"
    if any(k in title for k in ["海", "港", "灣", "灘", "嶼", "潮", "岸", "渡輪", "碼頭", "後壁湖", "七星潭", "三仙台", "船帆石", "南灣"]):
        return "海景"
    if any(k in title for k in ["動物", "鳥", "熊貓", "水豚", "企鵝", "魚", "鷹", "生態", "猴", "黑熊"]):
        return "動物"
    if any(k in title for k in ["氣象", "雲海", "天文", "觀測", "雷達", "雨量"]):
        return "氣象"
    if any(k in title for k in ["街", "商圈", "夜市", "廣場", "市區", "大樓", "101", "西門", "廟口", "老街"]):
        return "街景"
    return "風景"


def extract_place_candidates(title: str) -> list:
    # 清除括號標籤、Emoji、特殊圓圈符號、英數字編號
    s = re.sub(r"[\U00010000-\U0010FFFF\u24B6-\u24FF\u2600-\u27BF]", " ", title)
    s = re.sub(r"【[^】]*】|\[[^\]]*\]|\([^)]*\)|（[^）]*）", " ", s)
    s = re.sub(r"[A-Za-z0-9_.\-/|｜:：,，、!！?？《》「」『』~～]+", " ", s)

    for w in NOISE_WORDS:
        s = s.replace(w, " ")

    chunks = [c.strip() for c in re.findall(r"[\u4e00-\u9fff]{2,}", s)]
    chunks = [c for c in chunks if c not in ("台灣", "臺灣", "中華民國")]

    candidates = []
    seen = set()

    def add_cand(val: str):
        val = val.strip()
        if len(val) >= 2 and val not in seen:
            seen.add(val)
            candidates.append(val)

    # 1. 前兩個詞組合併（常為「縣市 + 景點」）
    if len(chunks) >= 2 and len(chunks[0]) + len(chunks[1]) <= 12:
        add_cand(chunks[0] + chunks[1])
        add_cand(f"{chunks[0]} {chunks[1]}")

    # 2. 各別中文詞組
    for c in chunks[:5]:
        add_cand(c)
        # 若開頭含縣市簡稱，拆出純地標名與空白分隔版
        for short in CITY_SHORT_MAP:
            if c.startswith(short) and len(c) > len(short) + 1:
                rest = c[len(short):].lstrip("市縣")
                if len(rest) >= 2:
                    add_cand(f"{short} {rest}")
                    add_cand(rest)
                break

    # 3. 特殊情況：若標題有「台灣桃園國際機場」等被括號或長字卡住，直接從原標題掃描地標詞
    for m in re.findall(r"[\u4e00-\u9fff]{2,10}(?:國際機場|機場|火車站|車站|國家公園|水庫|漁港|碼頭|沙灘|步道|觀景台|公園|老街|吊橋|大橋|動物園)", title):
        add_cand(m)

    return candidates[:8]


def extract_city_from_address(address: dict) -> str:
    for key in ("city", "county", "state", "region"):
        val = address.get(key, "")
        if val:
            city = infer_city_from_text(val)
            if city != "臺灣":
                return city
    return "臺灣"


def geocode_taiwan_strict(candidates: list, hinted_city: str):
    url = "https://nominatim.openstreetmap.org/search"
    for cand in candidates:
        params = {
            "q": cand,
            "countrycodes": "tw",
            "format": "json",
            "addressdetails": 1,
            "limit": 3,
            "accept-language": "zh-TW",
        }
        try:
            resp = requests.get(url, params=params, headers=HEADERS, timeout=10)
            data = resp.json()
            time.sleep(1.05)
        except Exception:
            time.sleep(1.05)
            continue

        valid_hits = []
        for row in data:
            if row.get("addresstype") == "country" or row.get("type") == "country":
                continue
            lat = float(row["lat"])
            lng = float(row["lon"])
            if not (21.7 <= lat <= 26.4 and 118.0 <= lng <= 122.2):
                continue
            addr_city = extract_city_from_address(row.get("address", {}))
            valid_hits.append((round(lat, 5), round(lng, 5), addr_city))

        if not valid_hits:
            continue

        # 若標題有明確縣市，優先選擇符合該縣市的結果
        if hinted_city != "臺灣":
            for lat, lng, addr_city in valid_hits:
                if addr_city == hinted_city:
                    return lat, lng, addr_city

        return valid_hits[0]

    return None, None, hinted_city


def reverse_geocode_city(lat: float, lng: float) -> str:
    url = "https://nominatim.openstreetmap.org/reverse"
    params = {
        "lat": lat,
        "lon": lng,
        "format": "json",
        "addressdetails": 1,
        "accept-language": "zh-TW",
    }
    try:
        resp = requests.get(url, params=params, headers=HEADERS, timeout=10)
        data = resp.json()
        time.sleep(1.05)
        return extract_city_from_address(data.get("address", {}))
    except Exception:
        time.sleep(1.05)
        return "臺灣"


def is_taiwan_center_bug(lat, lng) -> bool:
    if lat is None or lng is None:
        return False
    return abs(lat - 23.973875) < 0.02 and abs(lng - 120.982024) < 0.02


def main():
    if not os.path.exists("channels.json"):
        raise SystemExit("找不到 channels.json")

    shutil.copyfile("channels.json", "channels_backup.json")
    with open("channels.json", "r", encoding="utf-8") as f:
        raw_channels = json.load(f)

    cleaned = []
    removed_count = 0
    rescued_count = 0

    print(f"開始清洗 {len(raw_channels)} 筆資料（已備份至 channels_backup.json）...\n")

    for idx, item in enumerate(raw_channels, 1):
        ok, reason = is_valid_taiwan_webcam(item)
        if not ok:
            removed_count += 1
            print(f"[剔除] {item.get('name', '')[:40]} -> {reason}")
            continue

        title = item.get("name", "")
        channel_title = item.get("channel_title", "")

        # 修正分類與標題縣市
        item["category"] = infer_category(title)
        hinted_city = infer_city_from_text(title)
        if hinted_city == "臺灣":
            hinted_city = infer_city_from_text(channel_title)

        lat = item.get("lat")
        lng = item.get("lng")

        # 檢查座標是否缺失，或掉在台灣中心點誤判位置
        need_geocode = (lat is None or lng is None or is_taiwan_center_bug(lat, lng))

        if need_geocode:
            candidates = extract_place_candidates(title)
            if not candidates and hinted_city != "臺灣":
                candidates = [hinted_city]

            new_lat, new_lng, addr_city = geocode_taiwan_strict(candidates, hinted_city)
            if new_lat is not None and new_lng is not None:
                item["lat"] = new_lat
                item["lng"] = new_lng
                item["city"] = addr_city if addr_city != "臺灣" else hinted_city
                rescued_count += 1
                print(f"[補回座標] {title[:36]} -> {item['city']} ({new_lat}, {new_lng})")
            else:
                item["lat"] = None
                item["lng"] = None
                item["city"] = hinted_city
                print(f"[仍待補座標] {title[:36]} (嘗試詞: {candidates[:3]})")
        else:
            # 已有座標但縣市不明或原被誤判，透過標題或反查修正縣市
            if hinted_city != "臺灣":
                item["city"] = hinted_city
            elif item.get("city", "臺灣") == "臺灣":
                resolved = reverse_geocode_city(lat, lng)
                if resolved != "臺灣":
                    item["city"] = resolved
                    print(f"[補齊縣市] {title[:36]} -> {resolved}")

        cleaned.append(item)

    # 重新編號並存檔
    for i, c in enumerate(cleaned, 1):
        c["id"] = f"cam_{i:03d}"

    with open("channels.json", "w", encoding="utf-8") as f:
        json.dump(cleaned, f, ensure_ascii=False, indent=2)

    valid_cameras = [
        c for c in cleaned
        if c.get("lat") is not None and c.get("lng") is not None and c.get("is_live", True)
    ]
    with open("cameras.json", "w", encoding="utf-8") as f:
        json.dump(valid_cameras, f, ensure_ascii=False, indent=2)

    still_missing = [
        {"id": c["id"], "name": c["name"], "city": c["city"], "video_id": c["video_id"]}
        for c in cleaned if c.get("lat") is None or c.get("lng") is None
    ]
    with open("missing_coords.json", "w", encoding="utf-8") as f:
        json.dump(still_missing, f, ensure_ascii=False, indent=2)

    print("\n================ 清洗完成 ================")
    print(f"原始總數：{len(raw_channels)} 筆")
    print(f"剔除國外與雜訊：{removed_count} 筆")
    print(f"保留台灣鏡頭：{len(cleaned)} 筆")
    print(f"本次新補回座標：{rescued_count} 筆")
    print(f"目前可顯示於地圖的 cameras.json：{len(valid_cameras)} 筆")
    print(f"仍待補座標：{len(still_missing)} 筆（清單已存於 missing_coords.json）")


if __name__ == "__main__":
    main()
