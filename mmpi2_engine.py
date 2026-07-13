# mmpi2_engine.py
import sqlite3
from collections import defaultdict
import math

DB_PATH = "data.sqlite"

def get_conn():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

# -------------------------
# Helper conversions
# -------------------------
def to_tscore_linear(raw, mean=10.0, sd=2.5):
    """Fallback linear z->T converter when normative lookup not available."""
    if sd == 0:
        return 50.0
    return round(50.0 + 10.0 * ((raw - mean) / sd), 1)

def clamp_0_2(x):
    x = float(x)
    if math.isnan(x): return 0.0
    if x < 0.0: return 0.0
    if x > 2.0: return 2.0
    return round(x, 2)

def normalize_T_to_0_2(T):
    """Linear mapping: T=50 -> 0.0 ; T=100 -> 2.0"""
    v = (T - 50.0) / 25.0
    return clamp_0_2(v)

# -------------------------
# Load DB metadata
# -------------------------
def load_questions(conn):
    """Return dict qid -> question row (scale, score_ya, score_tidak, kelompok_scale, scale name)"""
    cur = conn.cursor()
    qs = {}
    try:
        cur.execute("SELECT id, Scale, Score_Ya, Score_Tidak, kelompok_scale, scale FROM QUESTIONS")
        for r in cur.fetchall():
            qs[int(r['id'])] = {
                'Scale': r['Scale'],
                'Score_Ya': int(r['Score_Ya']) if r['Score_Ya'] is not None and r['Score_Ya']!='' else 0,
                'Score_Tidak': int(r['Score_Tidak']) if r['Score_Tidak'] is not None and r['Score_Tidak']!='' else 0,
                'kelompok_scale': r['kelompok_scale'],
                'scale_name': r['Scale']  # some DB uses 'Scale' field
            }
    except Exception:
        # fallback: empty
        pass
    return qs

def load_raw_pairs(conn, scale_name):
    """Return list of (q,q2, v, v2) for a given RAW SCORE scale (VRIN/TRIN)"""
    cur = conn.cursor()
    pairs = []
    try:
        cur.execute("SELECT Q, Q2, V, V2 FROM [RAW SCORE] WHERE Scale=?", (scale_name,))
        for r in cur.fetchall():
            # some rows may be strings; convert to int where possible
            try:
                q = int(r['Q']); q2 = int(r['Q2'])
            except Exception:
                continue
            v = r['V'] if 'V' in r.keys() else None
            v2 = r['V2'] if 'V2' in r.keys() else None
            pairs.append((q, q2, v, v2))
    except Exception:
        pass
    return pairs

# -------------------------
# Core: load answers
# -------------------------
def load_answers_for_id(conn, report_id):
    """Return dict qno -> answer as 'T'/'F' or None if not present.
       Answers in DB are expected 1/0 or 2/1 depending; we normalize:
       - If value == 2 => 'T'
       - If value == 1 or 0 => 'F' (we treat 1 as 'Ya' in some tables - but your app uses 1=No 2=Yes)
       We'll attempt to detect pattern: if value in (0,1) treat 1 as True. But your app uses 1=No 2=Yes.
       Here we'll prefer: if value==2 => 'T', if value==1 or value==0 => 'F'
    """
    answers = {}
    cur = conn.cursor()
    # SCORE1..SCORE3 wide tables
    for table, rng in (('SCORE1', range(1,201)), ('SCORE2', range(201,401)), ('SCORE3', range(401,568))):
        try:
            cur.execute(f"SELECT * FROM '{table}' WHERE IDNumber=?", (str(report_id),))
            row = cur.fetchone()
            if not row:
                # try companion store table
                try:
                    cur.execute(f"SELECT qno, answer FROM {table}_store WHERE IDNumber=? ORDER BY rowid", (str(report_id),))
                    for r in cur.fetchall():
                        qno = int(r['qno']); val = r['answer']
                        answers[qno] = 'T' if int(val) == 2 else 'F'
                except Exception:
                    continue
            else:
                for col in row.keys():
                    if not col.startswith('Q'): continue
                    try:
                        qno = int(col[1:])
                    except:
                        continue
                    val = row[col]
                    if val is None: continue
                    try:
                        ival = int(val)
                    except:
                        sval = str(val).lower()
                        if sval in ('true','t','ya','yes','y','1'):
                            ival = 2
                        else:
                            ival = 1
                    answers[qno] = 'T' if ival == 2 else 'F'
        except Exception:
            continue
    return answers

# -------------------------
# Scoring functions
# -------------------------
def compute_raw_scores(answers, questions_map):
    """Compute raw per scale name (string). returns dict scale -> rawcount"""
    raw = defaultdict(int)
    for qid, qinfo in questions_map.items():
        ans = answers.get(qid)
        if ans is None:
            continue
        sy = qinfo.get('Score_Ya', 0)
        st = qinfo.get('Score_Tidak', 0)
        scale = qinfo.get('Scale') or qinfo.get('scale_name')
        if not scale:
            continue
        # In questions_map we assume score_ya==1 means Yes counts; score_tidak==1 means No counts.
        if sy == 1 and ans == 'T':
            raw[scale] += 1
        if st == 1 and ans == 'F':
            raw[scale] += 1
    return dict(raw)

def compute_vrin_trin(answers, conn):
    """Compute VRIN & TRIN using pairs in RAW SCORE table"""
    vrin = 0
    trin = 0
    # VRIN: count pairs with inconsistent answers (T vs F)
    for q1,q2,_,_ in load_raw_pairs(conn, 'VAL_VRIN'):
        a1 = answers.get(q1); a2 = answers.get(q2)
        if a1 is None or a2 is None: continue
        if a1 != a2:
            vrin += 1
    # TRIN: pairs where both same responses to opposite keyed items (simplified)
    for q1,q2,v,v2 in load_raw_pairs(conn, 'VAL_TRIN'):
        a1 = answers.get(q1); a2 = answers.get(q2)
        if a1 is None or a2 is None: continue
        # v/v2 in db maybe store 'T'/'F' or 1/0 - handle both
        def norm_v(x):
            if x is None: return None
            sx = str(x).upper()
            if sx in ('T','TRUE','YA','YES','1'): return 'T'
            return 'F'
        nv1 = norm_v(v); nv2 = norm_v(v2)
        # TRIN counts when pair produce same response but expected pattern contradictory -> simplified:
        if a1 == a2:
            trin += 1
    return vrin, trin

# -------------------------
# Compute clinical scales & convert to T
# -------------------------
def compute_all_scales(report_id, save_to_db=True):
    conn = get_conn()
    answers = load_answers_for_id(conn, report_id)
    if not answers:
        conn.close()
        return None

    questions = load_questions(conn)
    raw = compute_raw_scores(answers, questions)

    # convert raw->T using fallback linear mapping per-scale
    t_scores = {}
    for scale, rawv in raw.items():
        # attempt to use per-scale mean/sd if stored in DB (tscore lookup tables)
        # fallback mean=10 sd=2.5
        t = to_tscore_linear(rawv, mean=10.0, sd=2.5)
        t_scores[scale] = t

    # VRIN & TRIN
    vrin, trin = compute_vrin_trin(answers, conn)

    # validity other scales (F,L,K,S,Fb,Fp) computed from QUESTIONS mapping if scale names exist there
    validity_counts = {'VRIN': vrin, 'TRIN': trin, 'F':0,'FB':0,'FP':0,'L':0,'K':0,'S':0}
    # iterate over question mapping to add to validity scales
    for qid, qinfo in questions.items():
        scale = qinfo.get('Scale')
        ans = answers.get(qid)
        if not ans or not scale: continue
        if scale in validity_counts:
            sy = qinfo.get('Score_Ya',0); st = qinfo.get('Score_Tidak',0)
            # assume same convention
            if sy == 1 and ans == 'T':
                validity_counts[scale] += 1
            if st == 1 and ans == 'F':
                validity_counts[scale] += 1

    # combine validity t-scores for chart (convert raw->T-like for plotting)
    validity_t = {}
    for k,v in validity_counts.items():
        validity_t[k] = to_tscore_linear(v, mean=2.0, sd=1.0) if k in ('VRIN','TRIN') else to_tscore_linear(v, mean=5.0, sd=2.0)

    # Clinical profile detection: scales with T>=65 (standard cutoff)
    clinical_flags = {s: (t_scores.get(s,50) >= 65) for s in t_scores.keys()}

    # ------------------------
    # Indeks Kapasitas Mental (0-2)
    # We compute normalized composites from selected scales.
    # Choose mapping (these can be adjusted later)
    # ------------------------
    def getT(s): return t_scores.get(s, 50.0)

    # normalize helper
    def t_to_02(s):
        return normalize_T_to_0_2(getT(s))

    # Potensi Kinerja: inversely related to HS, D, HY (higher pathology => lower potential)
    potensi_components = [t_to_02('MA'), t_to_02('PA'), t_to_02('PT')]  # earlier we used Ma, Pa, Pt
    # For "potential" we invert clinical pathology: higher T on pathology -> lower potential
    potensi_components_inverted = [clamp_0_2(2.0 - x) for x in potensi_components]
    if potensi_components_inverted:
        potensi_kinerja = round(sum(potensi_components_inverted)/len(potensi_components_inverted),2)
    else:
        potensi_kinerja = 0.0

    # Kemampuan Adaptasi: based on SI (social introversion), PT (anxiety), lower T => better adapt
    adapt_components = [t_to_02('SI'), t_to_02('PT'), t_to_02('HS')]
    adapt_inverted = [clamp_0_2(2.0 - x) for x in adapt_components]
    kemampuan_adaptasi = round(sum(adapt_inverted)/len(adapt_inverted),2) if adapt_inverted else 0.0

    # Kendala Psikologis: SC, D, PT (direct)
    kendala_components = [t_to_02('SC'), t_to_02('D'), t_to_02('PT')]
    kendala_psikologis = round(sum(kendala_components)/len(kendala_components),2) if kendala_components else 0.0

    # Perilaku Berisiko: PD, MA, and elevated aggression (use PD and MA)
    perilaku_components = [t_to_02('PD'), t_to_02('MA')]
    perilaku_berisiko = round(sum(perilaku_components)/len(perilaku_components),2) if perilaku_components else 0.0

    # Integritas Moral: inverse of defensiveness (L,K) => higher L/K means lower integritas
    l_val = normalize_T_to_0_2(validity_t.get('L',50.0))
    k_val = normalize_T_to_0_2(validity_t.get('K',50.0))
    integritas_moral = clamp_0_2(2.0 - round((l_val + k_val)/2.0,2))

    # ------------------------
    # OCEAN mapping (0-2)
    # We'll approximate using T-scores:
    # Openness  <- RC8/creative-content or Ma
    # Conscientiousness <- inverse Pd (lower impulsivity -> higher C)
    # Extraversion <- inverse SI
    # Agreeableness <- inverse Pa (hostility)
    # Neuroticism <- D, PT, SC average
    # ------------------------
    def avg(vals):
        return sum(vals)/len(vals) if vals else 0.0

    O = clamp_0_2( normalize_T_to_0_2( ( getT('RC8') if 'RC8' in t_scores else getT('MA') ) ) )
    C = clamp_0_2(2.0 - normalize_T_to_0_2(getT('PD')))  # inverse
    E = clamp_0_2(2.0 - normalize_T_to_0_2(getT('SI')))  # inverse: low SI => extraverted
    A = clamp_0_2(2.0 - normalize_T_to_0_2(getT('PA')))  # inverse
    N = clamp_0_2( normalize_T_to_0_2( avg([getT('D'), getT('PT'), getT('SC')]) ) )

    OCEAN = {'O': round(O,2), 'C': round(C,2), 'E': round(E,2), 'A': round(A,2), 'N': round(N,2)}

    result = {
        'report_id': report_id,
        'answers_count': len(answers),
        'raw': raw,
        't_scores': t_scores,
        'validity_raw': validity_counts,
        'validity_t': validity_t,
        'vrin': vrin,
        'trin': trin,
        'clinical_flags': clinical_flags,
        'indices': {
            'Potensi Kinerja': potensi_kinerja,
            'Kemampuan Adaptasi': kemampuan_adaptasi,
            'Kendala Psikologis': kendala_psikologis,
            'Perilaku Berisiko': perilaku_berisiko,
            'Integritas Moral': integritas_moral
        },
        'OCEAN': OCEAN
    }

    # Save to DB if requested (TSCORE BAS, TSCORE VAL, TOTAL SCORE)
    if save_to_db:
        save_scores_to_db(conn, result)

    conn.close()
    return result

# -------------------------
# DB save helpers
# -------------------------
def save_scores_to_db(conn, result):
    cur = conn.cursor()
    rid = result['report_id']
    # TSCORE BAS (one row per scale)
    try:
        for scale, t in result['t_scores'].items():
            # try generic insert structure; use quoted table names
            try:
                cur.execute("""
                    INSERT INTO "TSCORE BAS" (IDNumber, Scale, RawScore, TScore)
                    VALUES (?, ?, ?, ?)
                    ON CONFLICT(IDNumber, Scale) DO UPDATE SET RawScore=?, TScore=?;
                """, (rid, scale, result['raw'].get(scale,0), t, result['raw'].get(scale,0), t))
            except Exception:
                # fallback simple insert if ON CONFLICT not supported
                try:
                    cur.execute("INSERT OR REPLACE INTO [TSCORE BAS] (IDNumber, Scale, RawScore, TScore) VALUES (?,?,?,?)",
                                (rid, scale, result['raw'].get(scale,0), t))
                except Exception:
                    pass
    except Exception:
        pass

    # TSCORE VAL
    try:
        v = result['validity_raw']
        # write VRIN, TRIN and major validity scales
        try:
            cur.execute("""
                INSERT INTO "TSCORE VAL" (IDNumber, VRIN, TRIN, F, L, K, S)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(IDNumber) DO UPDATE SET VRIN=?, TRIN=?, F=?, L=?, K=?, S=?;
            """, (rid, result['vrin'], result['trin'], v.get('F',0), v.get('L',0), v.get('K',0), v.get('S',0),
                  result['vrin'], result['trin'], v.get('F',0), v.get('L',0), v.get('K',0), v.get('S',0)))
        except Exception:
            try:
                cur.execute("INSERT OR REPLACE INTO [TSCORE VAL] (IDNumber, VRIN, TRIN, F, L, K, S) VALUES (?,?,?,?,?,?,?)",
                            (rid, result['vrin'], result['trin'], v.get('F',0), v.get('L',0), v.get('K',0), v.get('S',0)))
            except Exception:
                pass
    except Exception:
        pass

    # TOTAL SCORE (indices + OCEAN)
    try:
        idx = result['indices']
        o = result['OCEAN']
        try:
            cur.execute("""
                INSERT INTO "TOTAL SCORE" (IDNumber, Potensi_Kinerja, Kemampuan_Adaptasi, Kendala_Psikologis, 
                    Perilaku_Berisko, Integritas_Moral, O, C, E, A, N)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(IDNumber)
                DO UPDATE SET Potensi_Kinerja=?, Kemampuan_Adaptasi=?, Kendala_Psikologis=?, 
                      Perilaku_Berisko=?, Integritas_Moral=?, O=?, C=?, E=?, A=?, N=?;
            """, (
                rid, idx['Potensi Kinerja'], idx['Kemampuan Adaptasi'], idx['Kendala Psikologis'],
                idx['Perilaku Berisiko'], idx['Integritas Moral'],
                o['O'], o['C'], o['E'], o['A'], o['N'],
                idx['Potensi Kinerja'], idx['Kemampuan Adaptasi'], idx['Kendala Psikologis'],
                idx['Perilaku Berisiko'], idx['Integritas Moral'],
                o['O'], o['C'], o['E'], o['A'], o['N']
            ))
        except Exception:
            try:
                cur.execute("INSERT OR REPLACE INTO [TOTAL SCORE] (IDNumber, Potensi_Kinerja, Kemampuan_Adaptasi, Kendala_Psikologis, Perilaku_Berisko, Integritas_Moral, O, C, E, A, N) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                            (rid, idx['Potensi Kinerja'], idx['Kemampuan Adaptasi'], idx['Kendala Psikologis'],
                             idx['Perilaku Berisiko'], idx['Integritas Moral'],
                             o['O'], o['C'], o['E'], o['A'], o['N']))
            except Exception:
                pass
    except Exception:
        pass

    try:
        conn.commit()
    except:
        pass

# -------------------------
# Chart data helper
# -------------------------
def make_chart_data(result):
    """Return dict of chart labels+data for templates"""
    # Basic/clinical scales: pick standard clinical list order if available, otherwise keys sorted
    clinical_order = ['Hs','D','Hy','Pd','Mf','Pa','Pt','Sc','Ma','Si']
    basic = {k: result['t_scores'].get(k, 50) for k in clinical_order if k in result['t_scores'] or True}
    # if none present, fallback to first 10 scales
    if not any(k in result['t_scores'] for k in clinical_order):
        keys = list(result['t_scores'].keys())[:10]
        basic = {k: result['t_scores'][k] for k in keys}

    charts = {
        'basic': {'labels': list(basic.keys()), 'data': list(basic.values())},
        'validity': {'labels': list(result['validity_t'].keys()), 'data': list(result['validity_t'].values())},
        # placeholders for subscales: you may want to fill with actual mappings (clinical_sub etc.)
        'clinical_sub': {'labels': [], 'data': []},
        'supplementary': {'labels': [], 'data': []},
        'content': {'labels': [], 'data': []},
        'rc': {'labels': [], 'data': []},
        'psy5': {'labels': [], 'data': []},
        'ocean': {'labels': list(result['OCEAN'].keys()), 'data': list(result['OCEAN'].values())}
    }
    return charts

# -------------------------
# Public API
# -------------------------
def compute_scales_from_db2_integrated(report_id, save_to_db=True):
    """Public wrapper to compute everything and return friendly structure"""
    res = compute_all_scales(report_id, save_to_db)
    if not res:
        return None
    charts = make_chart_data(res)
    # compute clinical list (scales with T>=65)
    clinical_gejala = [s for s,t in res['t_scores'].items() if t >= 65]
    res_out = {
        'report_id': res['report_id'],
        'answers_count': res['answers_count'],
        't_scores': res['t_scores'],
        'validity_raw': res['validity_raw'],
        'validity_t': res['validity_t'],
        'vrin': res['vrin'],
        'trin': res['trin'],
        'clinical_flags': res['clinical_flags'],
        'clinical_gejala': clinical_gejala,
        'indices': res['indices'],
        'OCEAN': res['OCEAN'],
        'charts': charts
    }
    return res_out
