"""
BaZi (八字 / Four Pillars) engine.

Uses the 寿星天文历 (sxtwl) library, which computes solar terms (节气) with
high astronomical accuracy, to derive the four pillars. True solar time is
applied first (see solar.py) so the day/hour pillars reflect the apparent
solar time at the birth location.

Pillars:
  - Year pillar  : changes at 立春 (Start of Spring)
  - Month pillar : changes at each of the 12 "节" solar terms
  - Day pillar   : continuous 60-day cycle, changes at 子时 (23:00)
  - Hour pillar  : derived from the day stem and the 时辰 (2-hour period)
"""
from __future__ import annotations

from datetime import datetime

import sxtwl

from .solar import to_true_solar_time

# ---------------------------------------------------------------------------
# Tables
# ---------------------------------------------------------------------------
STEMS = ["甲", "乙", "丙", "丁", "戊", "己", "庚", "辛", "壬", "癸"]
BRANCHES = ["子", "丑", "寅", "卯", "辰", "巳", "午", "未", "申", "酉", "戌", "亥"]

STEM_ELEMENT = [0, 0, 1, 1, 2, 2, 3, 3, 4, 4]  # 木火土金水
BRANCH_ELEMENT = [4, 2, 0, 0, 2, 1, 1, 2, 3, 3, 2, 4]  # 子水丑土寅木卯木辰土巳火午火未土申金酉金戌土亥水
ELEMENT_NAMES = ["木", "火", "土", "金", "水"]
ELEMENT_COLORS = ["#2e7d32", "#c62828", "#8d6e63", "#b8860b", "#1565c0"]
ELEMENT_EN = {"木": "Wood", "火": "Fire", "土": "Earth", "金": "Metal", "水": "Water"}

TEN_GOD_EN = {
    "比肩": "Companion", "劫财": "Rob Wealth",
    "食神": "Eating God", "伤官": "Hurting Officer",
    "偏财": "Indirect Wealth", "正财": "Direct Wealth",
    "七杀": "Seven Killings", "正官": "Direct Officer",
    "偏印": "Indirect Seal", "正印": "Direct Seal",
    "日主": "Day Master",
}

# yang = even index
def is_yang_stem(tg: int) -> bool:
    return tg % 2 == 0

def is_yang_branch(dz: int) -> bool:
    return dz % 2 == 0

SHICHEN = ["子", "丑", "寅", "卯", "辰", "巳", "午", "未", "申", "酉", "戌", "亥"]
SHICHEN_RANGE = [
    "23:00–01:00", "01:00–03:00", "03:00–05:00", "05:00–07:00",
    "07:00–09:00", "09:00–11:00", "11:00–13:00", "13:00–15:00",
    "15:00–17:00", "17:00–19:00", "19:00–21:00", "21:00–23:00",
]

NAYIN = [
    "海中金", "海中金", "炉中火", "炉中火", "大林木", "大林木",
    "路旁土", "路旁土", "剑锋金", "剑锋金", "山头火", "山头火",
    "涧下水", "涧下水", "城头土", "城头土", "白蜡金", "白蜡金",
    "杨柳木", "杨柳木", "泉中水", "泉中水", "屋上土", "屋上土",
    "霹雳火", "霹雳火", "松柏木", "松柏木", "长流水", "长流水",
    "沙中金", "沙中金", "山下火", "山下火", "平地木", "平地木",
    "壁上土", "壁上土", "金箔金", "金箔金", "覆灯火", "覆灯火",
    "天河水", "天河水", "大驿土", "大驿土", "钗钏金", "钗钏金",
    "桑柘木", "桑柘木", "大溪水", "大溪水", "沙中土", "沙中土",
    "天上火", "天上火", "石榴木", "石榴木", "大海水", "大海水",
]

# Ten Gods (十神) relative to the Day Master
TEN_GODS = {
    "same_same": "比肩", "same_diff": "劫财",
    "gen_same": "食神", "gen_diff": "伤官",
    "ctrl_same": "偏财", "ctrl_diff": "正财",
    "ctrlme_same": "七杀", "ctrlme_diff": "正官",
    "genme_same": "偏印", "genme_diff": "正印",
}

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def sexagenary_index(tg: int, dz: int) -> int:
    """0..59 index in the 60 甲子 cycle."""
    for k in range(6):
        n = tg + 10 * k
        if n % 12 == dz:
            return n
    return 0


def ten_god(day_tg: int, other_tg: int) -> str:
    """Ten God of `other_tg` relative to the Day Master `day_tg`.

    Generate cycle (A generates B if B=(A+1)%5): 木→火→土→金→水
    Control  cycle (A controls B if B=(A+2)%5): 木→土→水→火→金

    Relative to the Day Master (dm):
      印   other generates dm   -> other_el == (dm_el+4)%5
      官   other controls  dm   -> other_el == (dm_el+3)%5
      财   dm   controls  other -> other_el == (dm_el+2)%5
      食伤 dm   generates other -> other_el == (dm_el+1)%5
      比劫 same element
    """
    dm_el = STEM_ELEMENT[day_tg]
    ot_el = STEM_ELEMENT[other_tg]
    same_pol = (day_tg % 2) == (other_tg % 2)
    key = None
    if ot_el == dm_el:
        key = "same_same" if same_pol else "same_diff"
    elif ot_el == (dm_el + 4) % 5:  # other generates day master -> 印
        key = "genme_same" if same_pol else "genme_diff"
    elif ot_el == (dm_el + 3) % 5:  # other controls day master -> 官
        key = "ctrlme_same" if same_pol else "ctrlme_diff"
    elif ot_el == (dm_el + 2) % 5:  # day master controls other -> 财
        key = "ctrl_same" if same_pol else "ctrl_diff"
    else:  # (dm_el+1)%5: day master generates other -> 食伤
        key = "gen_same" if same_pol else "gen_diff"
    return TEN_GODS[key]


def shichen_index(hour: int) -> int:
    return ((hour + 1) // 2) % 12


# ---------------------------------------------------------------------------
# Compatibility (romantic pairing)
# ---------------------------------------------------------------------------
# Branch index -> branch name (0..11)
_B = ["子", "丑", "寅", "卯", "辰", "巳", "午", "未", "申", "酉", "戌", "亥"]
_B_EN = ["Rat", "Ox", "Tiger", "Rabbit", "Dragon", "Snake",
         "Horse", "Goat", "Monkey", "Rooster", "Dog", "Pig"]

# 六合 (Six Harmonies) — harmonious pairs
SIX_HARMONY = {(0, 1), (2, 11), (3, 10), (4, 9), (5, 8), (6, 7)}
# 三合 (Three Harmonies) — each triple is mutually harmonious
THREE_HARMONY = [(8, 0, 4), (11, 3, 7), (2, 6, 10), (5, 9, 1)]  # 申子辰 亥卯未 寅午戌 巳酉丑
# 相冲 (Clashes) — conflicting pairs
CLASHES = {(0, 6), (1, 7), (2, 8), (3, 9), (4, 10), (5, 11)}


def _branch_pairs(ordered: tuple) -> list:
    """All unordered pairs within a tuple."""
    return [(ordered[i], ordered[j]) for i in range(len(ordered)) for j in range(i + 1, len(ordered))]


def day_master_relation(el_a: int, el_b: int) -> tuple:
    """Relation of chart B's element to chart A's element.
    Returns (relation_code, description).
    el: 0木 1火 2土 3金 4水. Generates: A->B if B=(A+1)%5; Controls: B=(A+2)%5.
    """
    if el_a == el_b:
        return "same", "Same element — compatible, easy rapport, but can be passive."
    if el_b == (el_a + 1) % 5:      # A generates B
        return "a_generates_b", f"{ELEMENT_NAMES[el_a]} generates {ELEMENT_NAMES[el_b]} — nurturing, supportive pairing."
    if el_a == (el_b + 1) % 5:      # B generates A
        return "b_generates_a", f"{ELEMENT_NAMES[el_b]} generates {ELEMENT_NAMES[el_a]} — nurturing, supportive pairing."
    if el_b == (el_a + 2) % 5:      # A controls B
        return "a_controls_b", f"{ELEMENT_NAMES[el_a]} controls {ELEMENT_NAMES[el_b]} — dynamic but can create tension."
    return "b_controls_a", f"{ELEMENT_NAMES[el_b]} controls {ELEMENT_NAMES[el_a]} — dynamic but can create tension."


def branch_compatibility(chart_a: dict, chart_b: dict) -> dict:
    """Rule-based romantic compatibility between two charts."""
    # Collect branch indices from the charts (only known pillars)
    branches_a = []
    branches_b = []
    for p in chart_a["pillars"]:
        if p["known"] and p["branch"] in _B:
            branches_a.append(_B.index(p["branch"]))
    for p in chart_b["pillars"]:
        if p["known"] and p["branch"] in _B:
            branches_b.append(_B.index(p["branch"]))

    harmonies = []
    clashes = []
    three_h = []

    for ba in branches_a:
        for bb in branches_b:
            pair = tuple(sorted((ba, bb)))
            if pair in SIX_HARMONY:
                harmonies.append({"a": _B[ba], "b": _B[bb],
                                  "a_en": _B_EN[ba], "b_en": _B_EN[bb], "type": "六合", "type_en": "Six Harmony"})
            if pair in CLASHES:
                clashes.append({"a": _B[ba], "b": _B[bb],
                                "a_en": _B_EN[ba], "b_en": _B_EN[bb], "type": "相冲", "type_en": "Clash"})

    # Three harmony: check if two *different* branches from the two charts
    # belong to the same harmony triple
    for triple in THREE_HARMONY:
        in_a = [b for b in branches_a if b in triple]
        in_b = [b for b in branches_b if b in triple]
        if not in_a or not in_b:
            continue
        for ba in in_a:
            for bb in in_b:
                if ba == bb:
                    continue
                three_h.append({"a": _B[ba], "b": _B[bb],
                                "a_en": _B_EN[ba], "b_en": _B_EN[bb], "type": "三合", "type_en": "Three Harmony"})

    # Day master relationship
    el_a = STEM_ELEMENT[_stem_idx(chart_a["day_master"]["stem"])]
    el_b = STEM_ELEMENT[_stem_idx(chart_b["day_master"]["stem"])]
    rel_code, rel_desc = day_master_relation(el_a, el_b)

    # Scoring heuristic
    score = 50
    score += min(30, 10 * len(harmonies))
    score += min(16, 8 * len(three_h))
    score -= 12 * len(clashes)
    if rel_code == "a_generates_b" or rel_code == "b_generates_a":
        score += 10
    elif rel_code == "a_controls_b" or rel_code == "b_controls_a":
        score -= 6
    score = max(10, min(95, score))

    if score >= 75:
        verdict = "Highly compatible"
    elif score >= 60:
        verdict = "Compatible"
    elif score >= 45:
        verdict = "Mixed — requires effort"
    elif score >= 30:
        verdict = "Challenging"
    else:
        verdict = "Difficult pairing"

    # Deduplicate harmonies/clashes
    seen = set()
    unique_harmonies = []
    for h in harmonies:
        key = (h["a"], h["b"], h["type"])
        if key not in seen:
            seen.add(key)
            unique_harmonies.append(h)
    seen = set()
    unique_clashes = []
    for c in clashes:
        key = (c["a"], c["b"], c["type"])
        if key not in seen:
            seen.add(key)
            unique_clashes.append(c)
    seen = set()
    unique_three = []
    for t in three_h:
        key = (t["a"], t["b"], t["type"])
        if key not in seen:
            seen.add(key)
            unique_three.append(t)

    return {
        "score": score,
        "verdict": verdict,
        "day_master": {
            "a": chart_a["day_master"]["stem"],
            "b": chart_b["day_master"]["stem"],
            "relation": rel_desc,
            "code": rel_code,
        },
        "harmonies": unique_harmonies,
        "three_harmonies": unique_three,
        "clashes": unique_clashes,
    }


def _stem_idx(stem: str) -> int:
    return STEMS.index(stem) if stem in STEMS else 0


# ---------------------------------------------------------------------------
# Main computation
# ---------------------------------------------------------------------------
def compute_bazi(
    local_dt: datetime,
    longitude: float,
    utc_offset_hours: float,
    hour_known: bool = True,
) -> dict:
    """Compute the full BaZi chart from a civil local datetime + location.

    If `hour_known` is False the hour pillar is marked unknown and excluded
    from the element tally (the caller should pass a nominal noon time so the
    day pillar is still resolved correctly).
    """
    tst = to_true_solar_time(local_dt, longitude, utc_offset_hours)

    day = sxtwl.fromSolar(tst.year, tst.month, tst.day)

    ygz = day.getYearGZ()
    mgz = day.getMonthGZ()
    dgz = day.getDayGZ()
    hgz = day.getHourGZ(tst.hour) if hour_known else None

    day_tg = dgz.tg

    pillars = []
    pillar_specs = (("年", "Year", ygz, True), ("月", "Month", mgz, True),
                    ("日", "Day", dgz, True), ("时", "Hour", hgz, hour_known))
    for name, name_en, gz, known in pillar_specs:
        if not known or gz is None:
            pillars.append({
                "name": name,
                "name_en": name_en,
                "stem": "",
                "branch": "",
                "known": False,
                "stem_element": "",
                "branch_element": "",
                "stem_element_en": "",
                "branch_element_en": "",
                "stem_color": "#999",
                "branch_color": "#999",
                "nayin": "Unknown",
                "ten_god": "Unknown",
                "ten_god_en": "Unknown",
            })
            continue
        tg, dz = gz.tg, gz.dz
        idx = sexagenary_index(tg, dz)
        ten = ten_god(day_tg, tg) if name != "日" else "日主"
        pillars.append({
            "name": name,
            "name_en": name_en,
            "known": True,
            "stem": STEMS[tg],
            "branch": BRANCHES[dz],
            "stem_element": ELEMENT_NAMES[STEM_ELEMENT[tg]],
            "branch_element": ELEMENT_NAMES[BRANCH_ELEMENT[dz]],
            "stem_element_en": ELEMENT_EN[ELEMENT_NAMES[STEM_ELEMENT[tg]]],
            "branch_element_en": ELEMENT_EN[ELEMENT_NAMES[BRANCH_ELEMENT[dz]]],
            "stem_color": ELEMENT_COLORS[STEM_ELEMENT[tg]],
            "branch_color": ELEMENT_COLORS[BRANCH_ELEMENT[dz]],
            "nayin": NAYIN[idx],
            "ten_god": ten,
            "ten_god_en": TEN_GOD_EN.get(ten, ten),
        })

    # Day master info
    dm_el = ELEMENT_NAMES[STEM_ELEMENT[day_tg]]
    day_master = {
        "stem": STEMS[day_tg],
        "element": dm_el,
        "element_en": ELEMENT_EN[dm_el],
        "color": ELEMENT_COLORS[STEM_ELEMENT[day_tg]],
        "yin_yang": "阳" if is_yang_stem(day_tg) else "阴",
        "yin_yang_en": "Yang" if is_yang_stem(day_tg) else "Yin",
    }

    # 时辰
    sc_idx = shichen_index(tst.hour)
    shichen = {
        "name": SHICHEN[sc_idx],
        "range": SHICHEN_RANGE[sc_idx],
        "hour": tst.hour,
        "minute": tst.minute,
    }

    # Element strength tally (count of each element across known characters)
    tally = {"木": 0, "火": 0, "土": 0, "金": 0, "水": 0}
    for p in pillars:
        if not p["known"]:
            continue
        tally[p["stem_element"]] += 1
        tally[p["branch_element"]] += 1

    # 时辰
    if hour_known:
        sc_idx = shichen_index(tst.hour)
        shichen = {
            "known": True,
            "name": SHICHEN[sc_idx],
            "range": SHICHEN_RANGE[sc_idx],
            "hour": tst.hour,
            "minute": tst.minute,
        }
    else:
        shichen = {"known": False, "name": "?", "range": "Unknown", "hour": None, "minute": None}

    # 大运 (luck periods) — computed by the caller once gender is known
    luck = None

    return {
        "input": {
            "local_datetime": local_dt.isoformat(),
            "longitude": longitude,
            "utc_offset_hours": utc_offset_hours,
            "hour_known": hour_known,
        },
        "true_solar_time": tst.isoformat(),
        "day_master": day_master,
        "pillars": pillars,
        "shichen": shichen,
        "element_tally": tally,
        "luck_periods": luck,
    }


def compute_luck_periods_full(
    day, tst: datetime, day_tg: int, mgz, gender: str
) -> list:
    """Full 大运 computation. gender: 'male' or 'female'."""
    year_yang = is_yang_stem(day.getYearGZ().tg)
    forward = (year_yang and gender == "male") or (not year_yang and gender == "female")

    # Find the relevant 节 (month-starting solar term) and its JD.
    # 节 indices: 立春3 惊蛰5 清明7 立夏9 芒种11 小暑13 立秋15 白露17 寒露19 立冬21 大雪23 小寒1
    jie_indices = {3, 5, 7, 9, 11, 13, 15, 17, 19, 21, 23, 1}

    t = sxtwl.Time()
    t.Y, t.M, t.D = tst.year, tst.month, tst.day
    t.h, t.m, t.s = tst.hour, tst.minute, tst.second
    birth_jd = sxtwl.toJD(t)

    # Gather jieqi for surrounding years
    candidates = []
    for y in (tst.year - 1, tst.year, tst.year + 1):
        for jq in sxtwl.getJieQiByYear(y):
            if jq.jqIndex in jie_indices:
                candidates.append((jq.jd, jq.jqIndex))

    candidates.sort()
    if forward:
        target = next((jd for jd, _ in candidates if jd > birth_jd), None)
    else:
        target = next((jd for jd, _ in reversed(candidates) if jd < birth_jd), None)

    if target is None:
        return []

    days = abs(target - birth_jd)
    # 3 days = 1 year, 1 day = 4 months, 1 hour = 5 days
    years_float = days / 3.0
    start_years = int(years_float)
    rem_days = (years_float - start_years) * 3.0
    start_months = int(rem_days * 4.0)
    rem_days2 = rem_days - start_months / 4.0
    start_days = int(rem_days2 * 30.0)

    # Luck pillars: step from month pillar forward/backward by 1 each 10 years
    luck = []
    tg, dz = mgz.tg, mgz.dz
    step = 1 if forward else -1
    for i in range(8):
        lt = (tg + step * i) % 10
        ld = (dz + step * i) % 12
        idx = sexagenary_index(lt, ld)
        start_age = start_years + i * 10
        ten = ten_god(day_tg, lt)
        luck.append({
            "index": i + 1,
            "stem": STEMS[lt],
            "branch": BRANCHES[ld],
            "nayin": NAYIN[idx],
            "stem_element": ELEMENT_NAMES[STEM_ELEMENT[lt]],
            "branch_element": ELEMENT_NAMES[BRANCH_ELEMENT[ld]],
            "stem_element_en": ELEMENT_EN[ELEMENT_NAMES[STEM_ELEMENT[lt]]],
            "branch_element_en": ELEMENT_EN[ELEMENT_NAMES[BRANCH_ELEMENT[ld]]],
            "stem_color": ELEMENT_COLORS[STEM_ELEMENT[lt]],
            "branch_color": ELEMENT_COLORS[BRANCH_ELEMENT[ld]],
            "ten_god": ten,
            "ten_god_en": TEN_GOD_EN.get(ten, ten),
            "start_age": start_age,
            "end_age": start_age + 9,
        })

    return {
        "direction": "顺行" if forward else "逆行",
        "direction_en": "Forward (Shun Xing)" if forward else "Backward (Ni Xing)",
        "start_age": {"years": start_years, "months": start_months, "days": start_days},
        "periods": luck,
    }
