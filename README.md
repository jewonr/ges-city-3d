# GES영재교육센터 주변 3D

서울 서초구 서초중앙로24길 27 반경 300m를 OpenStreetMap 데이터와 three.js로 만든 3D 지도.

**바로 열기:** https://jewonr.github.io/ges-city-3d/

## 기능

- 건물 외곽선을 높이만큼 밀어 올린(Extrude) 3D 건물, 도로·녹지 바닥 지도
- 드래그 회전 · 확대, 센터로 이동 · 위에서 보기 · 자동 회전
- 시간 슬라이더로 해 위치와 그림자 방향 바꾸기
- 건물에 마우스를 올리면 이름 · 종류 · 높이 표시
- 높이 정보가 없어 추정한 건물을 흐리게 표시

## 파일

| 파일 | 내용 |
| --- | --- |
| `index.html` | 3D 화면 (three.js) |
| `data.js` | 변환된 지도 데이터 (`make_data.py`가 자동 생성) |
| `make_data.py` | OpenStreetMap에서 데이터를 받아 `data.js`로 변환 |

다른 장소로 만들기: `python3 make_data.py 위도 경도 반경m`

건물 높이는 OSM의 높이 → 층수 × 3.3m → 건물 종류별 추정값 순서로 정합니다.

지도 데이터 © OpenStreetMap contributors (ODbL)
