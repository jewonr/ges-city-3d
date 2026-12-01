"""
OpenStreetMap에서 지정한 지점 주변의 건물·도로·녹지를 받아
Three.js 페이지가 읽을 수 있는 data.js 파일로 바꿔 주는 스크립트.

사용법 (터미널에서 이 폴더로 이동한 뒤):
    python3 make_data.py                      # 기본값: GES영재교육센터 반경 300m
    python3 make_data.py 37.5759 126.9768 300 # 다른 장소 (위도 경도 반경m)

지도 데이터 © OpenStreetMap contributors (ODbL)
"""
import json
import math
import sys
import subprocess
import time

# ---------------------------------------------------------------
# 1. 설정
# ---------------------------------------------------------------
LAT = 37.4954          # 중심 위도  (서울 서초구 서초중앙로24길 27)
LON = 127.0164         # 중심 경도
RADIUS = 300           # 반경 (미터)
CENTER_NAME = "GES영재교육센터"
OUT_FILE = "data.js"

if len(sys.argv) >= 4:
    LAT, LON, RADIUS = float(sys.argv[1]), float(sys.argv[2]), float(sys.argv[3])

SERVERS = [
    "https://overpass-api.de/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",
    "https://overpass.private.coffee/api/interpreter",
]

# ---------------------------------------------------------------
# 2. OpenStreetMap(Overpass API)에서 데이터 받기
# ---------------------------------------------------------------
def fetch_osm():
    r1 = RADIUS + 40   # 건물: 경계 근처까지 넉넉히
    r2 = RADIUS + 60   # 도로·녹지
    p = f"{LAT},{LON}"
    query = f"""[out:json][timeout:90];
(
 way["building"](around:{r1},{p});
 relation["building"](around:{r1},{p});
 way["highway"](around:{r2},{p});
 way["leisure"~"park|playground|pitch|garden"](around:{r2},{p});
 way["landuse"~"grass|forest|recreation_ground|village_green"](around:{r2},{p});
 way["natural"~"wood|scrub|water"](around:{r2},{p});
 way["railway"](around:{r2},{p});
);
out geom;"""
    # 맥에 기본으로 들어 있는 curl로 요청한다 (파이썬 인증서 설정 문제를 피하기 위해)
    for attempt in range(3):
        for url in SERVERS:
            r = subprocess.run(
                ["curl", "-s", "-m", "120", "-A", "osm-3d-classroom-demo",
                 "--data-urlencode", "data=" + query, url],
                capture_output=True, text=True)
            text = r.stdout
            if r.returncode == 0 and text.lstrip().startswith("{"):
                print("받은 곳:", url)
                return json.loads(text)
            print("서버가 바쁘거나 실패:", url)
        time.sleep(5 * (attempt + 1))
    sys.exit("데이터를 받지 못했어요. 잠시 후 다시 실행해 주세요.")


# ---------------------------------------------------------------
# 3. 위도·경도 → 중심 기준 미터 좌표 (x=동쪽, y=북쪽)
# ---------------------------------------------------------------
M_PER_DEG_LAT = 110574
M_PER_DEG_LON = 111320 * math.cos(math.radians(LAT))

def to_xy(lat, lon):
    return (round((lon - LON) * M_PER_DEG_LON, 1), round((lat - LAT) * M_PER_DEG_LAT, 1))

def ring_of(geometry):
    pts = [to_xy(g["lat"], g["lon"]) for g in geometry]
    if len(pts) > 1 and pts[0] == pts[-1]:
        pts.pop()          # 닫힌 고리의 마지막 중복 점 제거
    return pts

def centroid(pts):
    return (sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts))

def point_in(pt, poly):
    x, y = pt
    inside = False
    for i in range(len(poly)):
        x1, y1 = poly[i]
        x2, y2 = poly[i - 1]
        if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1:
            inside = not inside
    return inside

def join_rings(ways):
    """멀티폴리곤 관계의 조각난 선들을 이어서 닫힌 고리로 만든다."""
    segs = [list(w) for w in ways if len(w) > 1]
    rings = []
    while segs:
        cur = segs.pop(0)
        changed = True
        while cur[0] != cur[-1] and changed:
            changed = False
            for i, s in enumerate(segs):
                if s[0] == cur[-1]:
                    cur += s[1:]
                elif s[-1] == cur[-1]:
                    cur += s[::-1][1:]
                else:
                    continue
                segs.pop(i)
                changed = True
                break
        rings.append(cur)
    return rings


# ---------------------------------------------------------------
# 4. 건물 높이 정하기
#    ① height 태그 → ② building:levels(층수) × 3.3m → ③ 종류별 추정값
# ---------------------------------------------------------------
GUESS = {
    "apartments": 45, "residential": 12, "house": 8, "detached": 8,
    "commercial": 20, "office": 30, "retail": 10, "hotel": 30,
    "school": 15, "university": 18, "public": 15, "government": 20,
    "church": 15, "hospital": 25, "garage": 4, "roof": 4, "shed": 3,
    "construction": 8, "kiosk": 3,
}

def parse_num(v):
    try:
        return float(str(v).replace("m", "").replace(",", ".").strip().split(";")[0])
    except ValueError:
        return None

def height_of(tags):
    h = parse_num(tags.get("height", ""))
    if h:
        return h, "height"
    lv = parse_num(tags.get("building:levels", ""))
    if lv:
        return lv * 3.3 + 1, "levels"
    return GUESS.get(tags.get("building"), 10), "guess"


# ---------------------------------------------------------------
# 5. 변환
# ---------------------------------------------------------------
def main():
    raw = fetch_osm()
    center_xy = (0.0, 0.0)
    buildings, roads, greens, rails = [], [], [], []

    for e in raw["elements"]:
        t = e.get("tags", {})

        if "building" in t:
            if e["type"] == "way" and "geometry" in e:
                outer, holes = ring_of(e["geometry"]), []
            elif e["type"] == "relation":
                outs = [ring_of(m["geometry"]) for m in e.get("members", []) if m.get("role") == "outer" and "geometry" in m]
                ins = [ring_of(m["geometry"]) for m in e.get("members", []) if m.get("role") == "inner" and "geometry" in m]
                outs, ins = join_rings(outs), join_rings(ins)
                if not outs:
                    continue
                outer, holes = max(outs, key=len), ins
            else:
                continue
            if len(outer) < 3:
                continue
            cx, cy = centroid(outer)
            if math.hypot(cx, cy) > RADIUS:      # 중심점이 원 밖이면 제외
                continue
            h, src = height_of(t)
            buildings.append({
                "id": e["id"],
                "name": t.get("name", ""),
                "type": t.get("building", "yes"),
                "h": round(h, 1),
                "src": src,
                "levels": t.get("building:levels", ""),
                "outer": outer,
                "holes": [r for r in holes if len(r) >= 3],
                "center": point_in(center_xy, outer),
            })

        elif "highway" in t and "geometry" in e:
            if t.get("tunnel") in ("yes", "building_passage") or t.get("layer", "0").startswith("-"):
                continue
            roads.append({"kind": t["highway"], "name": t.get("name", ""), "pts": [to_xy(g["lat"], g["lon"]) for g in e["geometry"]]})

        elif "railway" in t and "geometry" in e:
            if t.get("tunnel") == "yes" or t.get("layer", "0").startswith("-") or t.get("railway") == "subway":
                continue                          # 지하철(지하 구간)은 그리지 않음
            rails.append([to_xy(g["lat"], g["lon"]) for g in e["geometry"]])

        elif "geometry" in e and any(k in t for k in ("leisure", "landuse", "natural")):
            kind = t.get("natural") == "water" and "water" or "green"
            greens.append({"kind": kind, "pts": ring_of(e["geometry"])})

    data = {
        "meta": {
            "centerName": CENTER_NAME, "lat": LAT, "lon": LON, "radius": RADIUS,
            "source": "© OpenStreetMap contributors (ODbL)",
            "fetched": time.strftime("%Y-%m-%d"),
        },
        "buildings": buildings, "roads": roads, "greens": greens, "rails": rails,
    }
    with open(OUT_FILE, "w", encoding="utf-8") as f:
        f.write("// make_data.py가 자동으로 만든 파일입니다. 직접 고치지 마세요.\n")
        f.write("window.CITY_DATA = ")
        json.dump(data, f, ensure_ascii=False, separators=(",", ":"))
        f.write(";\n")

    n = len(buildings)
    srcs = {s: sum(b["src"] == s for b in buildings) for s in ("height", "levels", "guess")}
    print(f"건물 {n}개 (실제 높이 {srcs['height']}, 층수 기반 {srcs['levels']}, 추정 {srcs['guess']})")
    print(f"도로 {len(roads)}개, 녹지·물 {len(greens)}개, 지상 철도 {len(rails)}개")
    print("센터 건물:", [b["name"] or b["id"] for b in buildings if b["center"]])
    print("저장:", OUT_FILE)


if __name__ == "__main__":
    main()
