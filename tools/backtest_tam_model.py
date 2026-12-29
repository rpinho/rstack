import json, math, os
from collections import defaultdict

# All 42 real Dec 2026 original posts from @rpinho_sci (scraped live Dec 27, 2026)
# Fields: (date, dow, sid, category, title, views, likes, replies, reposts, bookmarks, model_x_score)
POSTS = [
    ("2026-12-23", "Wed", "2135778397485719711", "Benchmarks-Universal", "COITAL-BENCH (29 AI models bedroom biomechanics)", 1200000, 8809, 491, 1069, 6942, 94.0),
    ("2026-12-07", "Mon", "2130013638169682378", "Space-Discovery",      "Gaia DR4 uncataloged 5-star system (429 ly)",      236000, 1822,  60,  236,  518, 62.0),
    ("2026-12-16", "Wed", "2133198187334623675", "Science-Audit",        "31,545 clinical trials (~1 in 5 impossible math)", 182600, 3931, 121,  922,  688, 66.0),
    ("2026-12-09", "Wed", "2130747149994373476", "Space-Discovery",      "NASA Roman Day-1 S3 archive (128 new worlds)",      81200, 1124,  30,  159,  265, 68.0),
    ("2026-12-20", "Sun", "2134676238086091181", "Science-Audit",        "Encouraging update from 7 labs audited",            38000,  341,  20,   32,   31, 58.0),
    ("2026-12-10", "Thu", "2131140443379499186", "Space-Discovery",      "18 hidden multi-star systems (6-to-8 star)",        36900,  504,  18,   63,   89, 58.0),
    ("2026-12-16", "Wed", "2133350479992090917", "Science-Audit",        "6,098 Excel files across 994 Nature papers",        27100,  132,   7,   23,   24, 62.0),
    ("2026-12-14", "Mon", "2132461768555307043", "Space-Discovery",      "NASA TESS DDT telescope approval",                  16100,  775,  23,   26,   31, 64.0),
    ("2026-12-15", "Tue", "2132927624850645313", "Space-Discovery",      "5,277 Red Supergiants Great Dimmings",              15900,  291,   9,   21,   35, 56.0),
    ("2026-12-16", "Wed", "2133375902952083825", "Science-Audit",        "16,000 clinical trials & Nature (<3% floor)",       12000,  109,  16,   17,   23, 56.0),
    ("2026-12-26", "Sat", "2136910396200223198", "Sports-GOAT",          "NFL QB GOAT-BENCH (Mahomes 68/68 vs Brady)",        10800,    5,   2,    3,    6, 72.0),
    ("2026-12-19", "Sat", "2134367948936474981", "Science-Audit",        "Nature Medicine 400-cite food allergy audit",       10800,  159,  10,   25,   21, 56.0),
    ("2026-12-21", "Mon", "2134981264838885473", "Science-Audit",        "Nature Metabolism lab response update",             10400,   90,   2,    6,    3, 52.0),
    ("2026-12-10", "Thu", "2131033859324354938", "Space-Discovery",      "NASA SPHEREx audit of 7 Dyson spheres",              8999,  116,   6,    8,   24, 62.0),
    ("2026-12-20", "Sun", "2134756065363591363", "AI-Science-Audit",     "Claude Conjecture 297 horseshoe crab",               8876,   79,   6,   13,   43, 58.0),
    ("2026-12-15", "Tue", "2132964832991478226", "Earth-History",        "NOAA seabed sonar two unidentified shipwrecks",      8630,  184,   7,    9,   44, 58.0),
    ("2026-12-20", "Sun", "2134626995002647032", "Science-Audit",        "Nature Metabolism 470-cite COVID-diabetes",          8439,  115,   8,   36,   21, 60.0),
    ("2026-12-23", "Wed", "2135730314718707717", "Benchmarks-Universal", "Pillow-Flip C++ neck-strain solver",                 6636,   81,   2,   17,   55, 74.0),
    ("2026-12-17", "Thu", "2133570063747658144", "Science-Audit",        "Cancer & Alzheimer's trials internal contradictions",5411,   90,   2,   18,   13, 58.0),
    ("2026-12-14", "Mon", "2132471631054340364", "Space-Discovery",      "Gaia DR4 224 three-body cycler orbits",              5038,   66,   2,   16,   15, 52.0),
    ("2026-12-25", "Fri", "2136494516542607666", "Sports-GOAT",          "Soccer GOAT-BENCH (Messi 15/20 blind)",              4419,   77,   4,   15,   60, 62.0),
    ("2026-12-21", "Mon", "2135107446397944180", "Science-Audit",        "GLP-1 Ozempic vs Mounjaro 274K FDA reports",         4324,   10,   3,    1,    8, 68.0),
    ("2026-12-12", "Sat", "2131724110401032605", "Space-Discovery",      "Gaia DR4 84 Skydex BH claims audit",                 3947,   66,   3,   10,   11, 48.0),
    ("2026-12-15", "Tue", "2132881699063370149", "Space-Discovery",      "Two stars stretched by dormant neutron stars",       3937,  139,   2,    9,   11, 52.0),
    ("2026-12-17", "Thu", "2133699567543558615", "Science-Audit",        "54% eLife/PLOS spreadsheet mismatch",                3058,   37,   1,   10,   12, 54.0),
    ("2026-12-14", "Mon", "2132644325448171531", "Space-Discovery",      "Multi-modal SETI 1M spectra zero aliens",            3029,   81,  10,    8,    3, 62.0),
    ("2026-12-19", "Sat", "2134368497731825897", "Science-Audit",        "Swapped mouse/human RNA-seq deposit",                2916,   37,   2,    3,    4, 50.0),
    ("2026-12-16", "Wed", "2133247874377101613", "Science-Audit",        "4,348-cite Nature paper Nitrogen plotted twice",     2757,   40,   3,   10,    8, 54.0),
    ("2026-12-21", "Mon", "2135042793428934833", "AI-Science-Audit",     "50 Claude Conjectures raw sequencing audit",         2647,    9,   5,    3,    4, 56.0),
    ("2026-12-17", "Thu", "2133616029251092688", "Science-Audit",        "Big Pharma vs Universities ClinicalTrials mismatch", 1791,   25,   4,    7,    6, 56.0),
    ("2026-12-24", "Thu", "2136087247023677717", "Holiday-Fun",          "Is Santa real? 57 security cam forensics",           1688,    7,   4,    1,    0, 58.0),
    ("2026-12-25", "Fri", "2136620744490578404", "Sports-GOAT",          "4-Sport GOAT-BENCH (40 legends)",                    1656,    1,   2,    1,    4, 60.0),
    ("2026-12-22", "Tue", "2135417632790614187", "AI-Science-Audit",     "Claude Conjectures kill-switch cost ($6.5K)",        1581,   13,   3,    1,    4, 50.0),
    ("2026-12-21", "Mon", "2135171229220839880", "AI-Science-Audit",     "100 Claude Conjectures real biology or trivia",      1426,    7,   3,    0,    1, 56.0),
    ("2026-12-24", "Thu", "2136271846840340506", "Holiday-Fun",          "NORAD Santa Tracker 77,000 mph physics",             1258,    3,   3,    1,    0, 54.0),
    ("2026-12-14", "Mon", "2132517269045461081", "Space-Discovery",      "Asteroid 4.4x brighter over 2 days",                 1162,   27,   4,    2,    4, 48.0),
    ("2026-12-15", "Tue", "2132825167982194950", "Formal-Lean",          "AutoPrize Linux Kernel 1,468 Lean 4 proofs",         1141,   20,   2,    2,    1, 40.0),
    ("2026-12-18", "Fri", "2133903564397326554", "Science-Audit",        "1 in 23 cell-culture Mycoplasma contamination",      1115,   16,   3,    1,    1, 46.0),
    ("2026-12-22", "Tue", "2135524859136426089", "Formal-Lean",          "Anthropic 20M-line Lean 4 crypto audit",             1106,    5,   1,    0,    1, 46.0),
    ("2026-12-25", "Fri", "2136451392701169736", "Holiday-Fun",          "Living room Tapo Santa security cam clip",           1011,    9,   2,    1,    1, 52.0),
    ("2026-12-17", "Thu", "2133707206403227938", "Science-Audit",        "Ghost trials 27,961 Phase 2 & 3 trials",              812,   11,   2,    1,    3, 48.0),
    ("2026-12-26", "Sat", "2136847814449664241", "Benchmarks-AI",        "Model Olympics (21 AIs in simulated body)",           663,    7,   3,    1,    0, 68.0),
]

def rank(arr):
    s = sorted((v, i) for i, v in enumerate(arr))
    r = [0.0]*len(arr)
    i = 0
    while i < len(s):
        j = i
        while j + 1 < len(s) and s[j+1][0] == s[i][0]:
            j += 1
        avg = (i + j) / 2.0 + 1.0
        for k in range(i, j + 1):
            r[s[k][1]] = avg
        i = j + 1
    return r

def pearson(x, y):
    mx, my = sum(x)/len(x), sum(y)/len(y)
    num = sum((a-mx)*(b-my) for a,b in zip(x,y))
    den = math.sqrt(sum((a-mx)**2 for a in x) * sum((b-my)**2 for b in y))
    return num / den if den else 0.0

def spearman(x, y):
    return pearson(rank(x), rank(y))

scores = [p[10] for p in POSTS]
log_views = [math.log10(max(1, p[5])) for p in POSTS]
log_likes = [math.log10(max(1, p[6])) for p in POSTS]
log_bms   = [math.log10(max(1, p[9])) for p in POSTS]

print(f"N = {len(POSTS)} Dec 2026 original posts on @rpinho_sci")
print(f"Spearman(X_Score, Views)     = {spearman(scores, [p[5] for p in POSTS]):+.3f} | Pearson(X_Score, log10 Views) = {pearson(scores, log_views):+.3f}")
print(f"Spearman(X_Score, Likes)     = {spearman(scores, [p[6] for p in POSTS]):+.3f} | Pearson(X_Score, log10 Likes) = {pearson(scores, log_likes):+.3f}")
print(f"Spearman(X_Score, Bookmarks) = {spearman(scores, [p[9] for p in POSTS]):+.3f} | Pearson(X_Score, log10 BMs)   = {pearson(scores, log_bms):+.3f}")

print("\n=== BY CATEGORY (Median Views & Median Likes) ===")
by_cat = defaultdict(list)
for p in POSTS:
    by_cat[p[3]].append(p)
for cat, rows in sorted(by_cat.items(), key=lambda kv: -sorted(x[5] for x in kv[1])[len(kv[1])//2]):
    vs = sorted(x[5] for x in rows)
    ls = sorted(x[6] for x in rows)
    bms = sorted(x[9] for x in rows)
    print(f"  {cat:22s} n={len(rows):2d} | med_views={vs[len(vs)//2]:7,d} | max_views={vs[-1]:9,d} | med_likes={ls[len(ls)//2]:4d} | med_bm={bms[len(bms)//2]:4d}")

print("\n=== BY DAY OF WEEK (Median Views) ===")
by_dow = defaultdict(list)
for p in POSTS:
    by_dow[p[1]].append(p)
for dow in ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]:
    rows = by_dow[dow]
    vs = sorted(x[5] for x in rows)
    ls = sorted(x[6] for x in rows)
    print(f"  {dow}: n={len(rows):2d} | med_views={vs[len(vs)//2]:7,d} | med_likes={ls[len(ls)//2]:4d} | max={vs[-1]:9,d}")

# Biggest model misses (predicted high vs bombed, or predicted mid vs exploded)
print("\n=== BIGGEST OVERPERFORMERS (Beat Model) ===")
for p in sorted(POSTS, key=lambda x: math.log10(x[5]) - x[10]/20.0, reverse=True)[:5]:
    print(f"  {p[0]} ({p[1]}) score={p[10]:.0f} -> {p[5]:9,d} views, {p[6]:4d} likes | {p[4]}")

print("\n=== BIGGEST UNDERPERFORMERS (Missed Model) ===")
for p in sorted(POSTS, key=lambda x: math.log10(x[5]) - x[10]/20.0)[:6]:
    print(f"  {p[0]} ({p[1]}) score={p[10]:.0f} -> {p[5]:9,d} views, {p[6]:4d} likes | {p[4]}")
