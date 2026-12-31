#!/usr/bin/env python3
"""Gerador Dashboard Lançamento Gratuito v3 — SC
   leads = Action FB Pixel Custom (Offsite Conversion) + Action Omni Purchase
   Multi-lançamento com botões (label, termo_busca)
"""

import pandas as pd, json, re, hashlib, requests
from datetime import date, datetime
try:
    from zoneinfo import ZoneInfo          # Python 3.9+
    _TZ_MADRID = ZoneInfo("Europe/Madrid")
except Exception:
    _TZ_MADRID = None

def hoje_madrid():
    """Data de 'hoje' no fuso de Madrid (público Espanha) — alinha com o carimbo dos leads.
       O GitHub Actions roda em UTC; sem isso, perto da meia-noite o 'hoje' cairia no dia errado."""
    if _TZ_MADRID is not None:
        return datetime.now(_TZ_MADRID).date()
    return date.today()
from pathlib import Path

# ══════════════════════════════════════════════════════
# CONFIG
# ══════════════════════════════════════════════════════

SHEET_ID         = "1UZ9qa1KkHuXdYp6ogGhYYGut0yvHWSEi_KPInRHsKno"
TEMPLATE_FILE    = "dashboard_lancamento_gratuito.html"
OUTPUT_FILE      = "index.html"

NOME_CLIENTE     = "Escuela eINES"
LOGO_LETRA       = "EI"
COR_ACENTO       = "#B8860B"

# Lista de lançamentos. Cada item pode ser:
#   "TERMO"             → botão e busca idênticos
#   ("LABEL","TERMO")   → botão mostra LABEL, busca "contém TERMO" no nome da campanha
# Primeiro item = selecionado por padrão ao abrir o dashboard.
LANCAMENTO_CODS  = [
    ("GR15",      "GR15",      True),        # só aparece quando a planilha tiver gasto de campanha GR15 (ver LCT_AUTO)
    ("PERPETUO-GR", "PERPETUO-GR", False),   # 3º campo True = EM CURSO (marcação). Perpétuo saiu de "em curso" em 26/12/2026
    ("GR14",      "GR14",      False),
    ("DISTRIBUIÇÃO", "ENGAJAMENTO", False),   # campanhas de envolvimento (Perfil / Interações): página própria
    # Ocultos por ora — descomente para trazer de volta o botão do lançamento:
    # ("VSL",       "VSL"),
    # ("HUB4C",     "HUB_4C"),
    # ("GR13",      "GR13"),
    # ("GR12",      "GR12"),
    # ("GR11",      "GR11"),
    # ("GR10",      "GR10"),
    # ("GR7",       "GR7"),
    # ("PLF ABR26", "PLF_ABR26"),
    # ("METEÓRICO", "METEORICO"),
    # ("LM",        "[LM]"),
]
USAR_PESQUISA    = True            # False = oculta aba Pesquisa
USAR_VENDAS      = False           # False = oculta aba Vendas
USAR_AC          = True            # True = ativa aba ActiveCampaign (CRM) + cruzamento UTM
USAR_CRIPUB      = True              # aba "Criativos & Públicos" (soma por nome entre campanhas, estilo Sérgio)
LCT_DISTRIB      = ["DISTRIBUIÇÃO"]   # lançamentos de distribuição/envolvimento: só a página "Distribuição"
LCT_AUTO         = ["GR15"]           # botão oculto até existir gasto do lançamento no meta-ads
LCT_META_ONLY    = ["PERPETUO-GR", "GR15"]   # lançamentos sem Pesquisa/LPs/aba CRM (layout enxuto)
LCT_INICIO       = {"GR15": "2026-12-26"}   # abertura da captação: registros e respostas de antes são teste e ficam fora
LCT_LP           = {"GR15": {"P1": "A", "P2": "B", "P3": "C"}}   # comparativo de LPs: campo PÁGINA do nome da campanha → landing page
_TX_GR14         = 7.38                  # taxa de conversão final do GR14 (leads do CRM / page views)
# Meta da taxa de conversão por lançamento: amarelo a partir da taxa do lançamento anterior, verde 3 pontos acima
LCT_TXCONV       = {"GR15": [round(_TX_GR14+3,2), _TX_GR14], "GR14": [round(_TX_GR14+3,2), _TX_GR14]}
LCT_COMPARA      = [["GR14", "GR15"]]   # [[anterior, atual]] → página Comparar lançamentos
# Pesquisa atual × pesquisa do lançamento anterior (mesmo formato do Lancemos). As faixas mudaram de um formulário
# para o outro, então cada grupo soma só faixas que fecham exatamente nos dois. Resposta fora da lista = "Otros".
_PZ_I, _PZ_35, _PZ_45, _PZ_55, _PZ_15, _PZ_30, _PZ_100 = "Interiorismo / diseño de interiores", "Entre 35 y 44", "Entre 45 y 54", "55 o más", "Más de 15", "Hasta 30.000 €/año", "Entre 50.000 y 100.000 €/año"
PESQ_COMPARA     = {"GR15": {"ant": "GR14", "q": {
    "¿A qué te dedicas?": {"cats": [_PZ_I, "Arquitectura", "Estudiante (aún no trabajo)"],
        "mp": {_PZ_I+", con estudio propio": _PZ_I, _PZ_I+", por cuenta ajena": _PZ_I}},
    "¿Qué edad tienes?": {"cats": ["Menos de 25", "Entre 25 y 34", _PZ_35, _PZ_45, _PZ_55],
        "mp": {"Entre 35 y 39": _PZ_35, "Entre 40 y 44": _PZ_35, "Entre 45 y 49": _PZ_45, "Entre 50 y 54": _PZ_45, "Más de 55": _PZ_55}},
    "Años de experiencia en el sector": {"cats": ["Aún no ejerzo", "Menos de 1", "Entre 1 y 5", "Entre 6 y 15", _PZ_15],
        "mp": {"Entre 6 y 10": "Entre 6 y 15", "Entre 11 y 15": "Entre 6 y 15", "Entre 16 y 20": _PZ_15, "Más de 20": _PZ_15}},
    "¿Cuánto facturas al año?": {"cats": ["Todavía no facturo", _PZ_30, "Entre 30.000 y 50.000 €/año", _PZ_100, "Entre 100.000 y 250.000 €/año", "Más de 250.000 €/año"],
        "mp": {"Menos de 10.000 €/año": _PZ_30, "Entre 10.000 y 30.000 €/año": _PZ_30, "Menos de 15.000 €/año": _PZ_30, "Entre 15.000 y 30.000 €/año": _PZ_30,
               "Entre 50.000 y 75.000 €/año": _PZ_100, "Entre 75.000 y 100.000 €/año": _PZ_100}},
}}}
LCT_VERBA        = {"GR15": 12000}       # verba total do lançamento → barra na página Meta Ads (cliente pode subir para 15000)
# Leads do CRM no lugar dos leads do Meta: {label: aba}. A aba tem 1 linha por lead
# (Fecha, utm_campaign, utm_term = público, utm_content = anúncio). Os leads do Meta desses
# lançamentos são ZERADOS e substituídos pela contagem do CRM casada por dia+campanha+conjunto+anúncio.
LEADS_CRM_ABA    = {"PERPETUO-GR": "Leads Evergreen GR", "GR15": "Registros GR15"}
# Qualidade do lead (pesquisa do Orlando): {label: gid}. VERDE = bom | ÁMBAR = médio | ROJO = ruim.
# Pontos (0 a 6) calculados na planilha dele: fatura 10 mil+ (2), experiência (6-10 anos 1, 11+ 2),
# interiorismo (1), 45 anos ou mais (1). 4+ = VERDE, 2-3 = ÁMBAR, 0-1 = ROJO. Registros de teste são descartados.
LCT_QUALI        = {"GR15": "1475928220"}   # aba "Pontuacao GR15 Pesquisa"
LCT_PESQ         = {"GR15": "555507484"}    # aba "Pesquisa GR15" (respostas completas)
# gid da aba: lida por export CSV (o gviz apaga células quando a coluna mistura número e texto, ex.: telefone com "+")
LEADS_CRM_GID    = {"PERPETUO-GR": "410615329", "GR15": "1087647233"}
# Taxa de resposta do telefone: coluna "Teléfono" preenchida = respondeu. Conta desde sempre e respeita o
# filtro de data (o campo entrou em 02/12/2026; antes disso todos aparecem sem telefone).
MOSTRAR_TUDO     = False             # botão "Tudo" (soma lançamentos) oculto
LPV_LANCAMENTO   = None          # Lançamento com comparativo de LPs; None = desativa aba

# ══ MOEDA ══════════════════════════════════════════════
# Escolha a moeda do cliente:
#   "BRL"  → R$ (Real Brasileiro)
#   "USD"  → $ (Dólar Americano)
#   "EUR"  → € (Euro)
MOEDA            = "EUR"

# Metas do funil — define cores (verde/amarelo/vermelho)
# ── Foco em VENDAS (VSL): CPV = custo por venda ──
CPV_BOM          = 80.0   # Custo por Venda ≤ este → verde | até CPV_MEDIO → amarelo | acima → vermelho
CPV_MEDIO        = 150.0
CPL_BOM          = 18.56   # (mantido p/ retrocompat, não usado no foco vendas)
CPL_MEDIO        = 21.84
CTR_BOM          = 1.1    # CTR ≥ 1.2% → verde | 0.8-1.2% → amarelo | abaixo → vermelho
CTR_MEDIO        = 0.7
CR_BOM           = 67.0   # Connect Rate ≥ 40% → verde | 25-40% → amarelo | abaixo → vermelho
CR_MEDIO         = 60.0
TX_CONV_BOM      = 25.0   # (retrocompat)
TX_CONV_MEDIO    = 18.0
# Funil VSL:
CHECKOUT_BOM     = 8.0    # Taxa de Checkout (checkout/LPView) ≥ → verde
CHECKOUT_MEDIO   = 4.0
TXLP_BOM         = 3.0    # Taxa de Conversão LP (compra/LPView) ≥ → verde
TXLP_MEDIO       = 1.5
CPM_BOM          = 20.0    
CPM_MEDIO        = 23.0

# ══════════════════════════════════════════════════════
# Mapeamento de moeda → símbolo e label
MOEDA_MAP = {
    "BRL": {"simbolo": "R$", "label": "Real (R$)"},
    "USD": {"simbolo": "$",  "label": "Dólar ($)"},
    "EUR": {"simbolo": "€",  "label": "Euro (€)"},
}
_moeda_cfg = MOEDA_MAP.get(MOEDA, MOEDA_MAP["BRL"])
MOEDA_SIMBOLO = _moeda_cfg["simbolo"]
MOEDA_LABEL   = _moeda_cfg["label"]

# Normaliza LANCAMENTO_CODS → _LCT_PAIRS (label, termo) e LANCAMENTO_CODS → só labels
def _norm(item):
    # aceita (label, termo), (label, termo, em_curso) ou string simples
    if isinstance(item,(tuple,list)):
        lb = str(item[0]).strip()
        tr = str(item[1]).strip() if len(item)>=2 else lb
        em_curso = bool(item[2]) if len(item)>=3 else False
        return (lb, tr, em_curso)
    s=str(item).strip()
    return (s, s, False)
_LCT_TRIOS   = [_norm(c) for c in LANCAMENTO_CODS if c and (c[0] if isinstance(c,(tuple,list)) else c)]
_LCT_TRIOS   = [(lb,tr,ec) for lb,tr,ec in _LCT_TRIOS if lb and tr]
_LCT_PAIRS   = [(lb,tr) for lb,tr,_ in _LCT_TRIOS]
LANCAMENTO_CODS = [lb for lb,_,_ in _LCT_TRIOS]
LANCAMENTO_EM_CURSO = [lb for lb,_,ec in _LCT_TRIOS if ec]   # labels marcados "em curso"
_LCT_TERMO_POR_LABEL = {lb:tr for lb,tr,_ in _LCT_TRIOS}

def matched_codes(campaign_name):
    """Retorna labels cujo termo aparece no nome da campanha."""
    if not _LCT_PAIRS: return []
    name = str(campaign_name).lower()
    return [lb for lb,tr in _LCT_PAIRS if tr.lower() in name]

def filter_groups():
    return list(LANCAMENTO_CODS) + ["all"]

# ══════════════════════════════════════════════════════
def sheet_url(t): return f"https://docs.google.com/spreadsheets/d/{SHEET_ID}/gviz/tq?tqx=out:csv&sheet={t}"
URL_META = sheet_url("meta-ads")
URL_AC   = sheet_url("active-campaign")
URL_PES  = sheet_url("Pesquisa")
URL_GA   = sheet_url("breakdown-gender-age")
URL_PT   = sheet_url("breakdown-platform")
ABA_VENDAS = "Vendas VSL"          # aba da planilha com as vendas
MOSTRAR_VENDAS = False       # True para exibir a página/menu "Vendas" quando as vendas começarem
DATA_MINIMA = "01/01/2024"   # ignora linhas ANTES desta data. Recuado p/ incluir lançamentos antigos (GR7 jun/24, GR10 mai/25, GR11 jul/25);
                             # como o dashboard usa datas dd/mm, a partir de 22/09/2026 os dias de 2025
                             # colidiriam com os de 2026 e inflariam os filtros (mesmo bug já visto na Rafa).
URL_VENDAS = sheet_url(ABA_VENDAS)

def to_num(s):
    if pd.api.types.is_numeric_dtype(s): return s.fillna(0)
    clean = s.astype(str).str.strip().str.replace("R$","",regex=False).str.replace("$","",regex=False).str.replace("€","",regex=False).str.strip()
    if clean.str.contains(r"\d,\d", regex=True).any():
        clean = clean.str.replace(".","",regex=False).str.replace(",",".",regex=False)
    return pd.to_numeric(clean, errors="coerce").fillna(0)

def safe(v):
    if v is None or (isinstance(v,float) and pd.isna(v)): return None
    return round(float(v),2) if float(v)!=0 else None

import re, pathlib
from urllib.parse import urlparse as _urlparse
_THUMBS_USADAS=set(); _THUMB_DIRS=set()
def _thumb_key(url):
    """Nome estável da miniatura: host + caminho do arquivo, sem a query assinada da Meta
    (ela muda todo dia e, com hash da URL inteira, a pasta imgs/ crescia sem parar)."""
    try:
        p=_urlparse(url)
        if re.search(r"\.(jpe?g|png|webp|gif)$", p.path, re.I): return p.netloc+p.path
    except Exception: pass
    return url
def _limpar_thumbs():
    """Apaga miniaturas (<hash16>.jpg/png) que nenhum anúncio usa mais."""
    if not _THUMBS_USADAS: return
    n=0
    for dd in _THUMB_DIRS:
        for f in pathlib.Path(dd).glob("*"):
            if f.is_file() and re.fullmatch(r"[0-9a-f]{16}\.(jpg|png)", f.name) and f.name not in _THUMBS_USADAS:
                f.unlink(); n+=1
    print(f"  imgs/: {len(_THUMBS_USADAS)} em uso | {n} antigas apagadas")

def download_thumb(url, d):
    if not url or str(url)=="nan": return ""
    try:
        ext=".png" if ".png" in url.lower() else ".jpg"
        fname = hashlib.md5(_thumb_key(url).encode()).hexdigest()[:16] + ext
        _THUMBS_USADAS.add(fname); _THUMB_DIRS.add(str(d))
        fp=d/fname
        if not fp.exists():
            r=requests.get(url,timeout=10,headers={"User-Agent":"Mozilla/5.0"})
            if r.status_code==200: fp.write_bytes(r.content)
            else: return ""
        return "imgs/"+fname
    except: return ""

# ══ META ADS ══════════════════════════════════════════
def load_meta():
    print("  Lendo meta-ads...")
    df=pd.read_csv(URL_META)
    df=df.rename(columns={
        "Date":"date","Campaign Name":"campaign","Adset Name":"adset",
        "Ad Name":"ad","Thumbnail URL":"thumb","Status":"status",
        "Spend (Cost, Amount Spent)":"spend",
        "Impressions":"impressions",
        "Action Link Clicks":"link_clicks",
        "Action Landing Page View":"page_view",
        "Action Leads":"leads_native",
        "Action Omni Initiated Checkout":"checkout",
        "Action Omni Purchase":"purchases",
        "Action Value Omni Purchase":"purchase_value",
        "Action Post Engagement":"post_eng","Action Post Shares":"shares","Action Post Comments":"comments",
        "Action Post Save (Onsite Conversion)":"saves","Video Thruplay Watched Actions":"thruplay",
        "Video 25 Percent Watched Actions":"v25","Video 50 Percent Watched Actions":"v50",
        "Video 75 Percent Watched Actions":"v75","Video 100 Percent Watched Actions":"v100",
        "Instagram Profile Visits":"ig_visits"
    })
    for c in DIST_COLS:
        if c not in df.columns: df[c]=0
        df[c]=to_num(df[c])
    df["date"]=pd.to_datetime(df["date"],errors="coerce")
    df=df.dropna(subset=["date"])
    if DATA_MINIMA:
        _lim=pd.to_datetime(DATA_MINIMA,dayfirst=True)
        _antes=int((df["date"]<_lim).sum())
        if _antes:
            df=df[df["date"]>=_lim]
            print(f"     ⚠ {_antes} linha(s) antes de {DATA_MINIMA} ignorada(s)")
    for c in ["spend","impressions","link_clicks","page_view","leads_native","checkout","purchases","purchase_value"]:
        if c not in df.columns: df[c]=0
        df[c]=to_num(df[c])
    # leads = Action FB Pixel Custom + Action Omni Purchase (purchase configurado como lead tbm)
    # leads = soma de todas as métricas de lead/conversão (cada lançamento usa uma diferente)
    df["leads"] = df["leads_native"]   # Orlando/eINES: só Action Leads tem dados
    if "status" in df.columns:
        df["status"]=df["status"].astype(str).str.strip().str.upper()
    df["lct_codes"]=df["campaign"].apply(matched_codes)
    df=df.dropna(subset=["date"])
    print(f"     {len(df)} linhas | {df['date'].min().date()} → {df['date'].max().date()}")
    return df

def calc_kpis(p):
    sp=float(p["spend"].sum()); imp=float(p["impressions"].sum())
    lc=float(p["link_clicks"].sum()); pv=float(p["page_view"].sum())
    ld=float(p["leads"].sum())
    ck=float(p["checkout"].sum()) if "checkout" in p.columns else 0.0
    pu=float(p["purchases"].sum()) if "purchases" in p.columns else 0.0
    pval=float(p["purchase_value"].sum()) if "purchase_value" in p.columns else 0.0
    return {
        "spend":round(sp,2),"impressions":int(imp),"link_clicks":int(lc),
        "page_view":int(pv),"leads":int(ld),
        "checkout":int(ck),"purchases":int(pu),"purchase_value":round(pval,2),
        "ctr":   round(lc/imp*100,2) if imp>0 else None,
        "connect_rate":round(pv/lc*100,2) if lc>0 else None,
        "tx_conv":round(ld/pv*100,2) if pv>0 else None,
        "cpl":   round(sp/ld,2) if ld>0 else None,
        "cpm":   round(sp/imp*1000,2) if imp>0 else None,
        "tx_checkout":round(ck/pv*100,2) if pv>0 else None,
        "tx_conv_lp": round(pu/pv*100,2) if pv>0 else None,
        "cpv":       round(sp/pu,2) if pu>0 else None
    }

def _temp_publico(nome):
    """Classifica a temperatura do público pela nomenclatura do cliente eINES.
       Quente = -TT- / 2FASE / 3FASE / 🟡 / 🔴
       Frio   = -TF- / 1FASE / 🔵
       IMPORTANTE: os marcadores TT/TF são casados como segmento delimitado (-TT-/-TF-),
       nunca como substring solta — senão o prefixo 'FTF-' das campanhas GR14 casaria
       com 'TF' e classificaria tudo como frio.
       Retorna 'quente', 'frio' ou None (indefinido)."""
    n = str(nome).upper()
    if ("-HOT-" in n) or ("-TT-" in n) or ("🟡" in n) or ("🔴" in n) or ("2FASE" in n) or ("3FASE" in n):
        return "quente"
    if ("-COLD-" in n) or ("-TF-" in n) or ("🔵" in n) or ("1FASE" in n):
        return "frio"
    return None

def calc_temp(p):
    """Calcula métricas por temperatura de público (frio = 1FASE/🔵, quente = 2/3FASE/🟡🔴)."""
    def t_kpi(sub):
        sp = float(sub["spend"].sum()); ld = float(sub["leads"].sum())
        return {"spend": round(sp,2), "leads": int(ld), "cpl": round(sp/ld,2) if ld>0 else None}
    temps = p["campaign"].apply(_temp_publico)
    q = p[temps == "quente"]
    f = p[temps == "frio"]
    return {"quente": t_kpi(q), "frio": t_kpi(f)}

def meta_kpis(df):
    result = {}
    for g in filter_groups():
        sub = df[df["lct_codes"].apply(lambda c: g in c)] if g!="all" else df
        kpis = calc_kpis(sub)
        kpis["temp"] = calc_temp(sub)
        result[g] = kpis
    return result

def build_daily(p):
    agg=p.groupby("date").agg(
        spend=("spend","sum"),impressions=("impressions","sum"),
        link_clicks=("link_clicks","sum"),page_view=("page_view","sum"),
        leads=("leads","sum"),checkout=("checkout","sum"),
        purchases=("purchases","sum"),purchase_value=("purchase_value","sum")
    ).reset_index().sort_values("date")
    out={k:[] for k in ["days","spend","impressions","link_clicks","page_view","leads",
        "checkout","purchases","purchase_value","ctr","connect_rate","tx_conv","cpl","cpm",
        "tx_checkout","tx_conv_lp","cpv","receita"]}
    for _,r in agg.iterrows():
        sp=float(r["spend"]); imp=float(r["impressions"]); lc=float(r["link_clicks"])
        pv=float(r["page_view"]); ld=float(r["leads"])
        ck=float(r["checkout"]); pu=float(r["purchases"]); pval=float(r["purchase_value"])
        out["days"].append(r["date"].strftime("%d/%m/%y"))
        out["spend"].append(round(sp,2)); out["impressions"].append(int(imp))
        out["link_clicks"].append(int(lc)); out["page_view"].append(int(pv))
        out["leads"].append(int(ld)); out["checkout"].append(int(ck))
        out["purchases"].append(int(pu)); out["purchase_value"].append(round(pval,2))
        out["ctr"].append(round(lc/imp*100,2) if imp>0 else None)
        out["connect_rate"].append(round(pv/lc*100,2) if lc>0 else None)
        out["tx_conv"].append(round(ld/pv*100,2) if pv>0 else None)
        out["cpl"].append(round(sp/ld,2) if ld>0 else None)
        out["cpm"].append(round(sp/imp*1000,2) if imp>0 else None)
        # ── Funil VSL ──
        out["tx_checkout"].append(round(ck/pv*100,2) if pv>0 else None)  # checkout / LPView
        out["tx_conv_lp"].append(round(pu/pv*100,2) if pv>0 else None)   # compra / LPView
        out["cpv"].append(round(sp/pu,2) if pu>0 else None)              # custo por venda
        out["receita"].append(round(pval,2))
    return out

def subset_for_group(df, g):
    return df if g=="all" else df[df["lct_codes"].apply(lambda c: g in c)]

def meta_daily(df):
    return {g: build_daily(subset_for_group(df, g)) for g in filter_groups()}

def meta_daily_camps(df):
    result={}
    for g in filter_groups():
        subset=subset_for_group(df,g)
        result[g]={camp: build_daily(subset[subset["campaign"]==camp]) for camp in subset["campaign"].unique()}
    return result

def meta_raw(df):
    rows=[]
    agg=df.groupby(["date","campaign","adset"]).agg(
        spend=("spend","sum"),leads=("leads","sum"),
        impressions=("impressions","sum"),link_clicks=("link_clicks","sum"),
        page_view=("page_view","sum")
    ).reset_index()
    codes_map=df.groupby(["date","campaign","adset"])["lct_codes"].first()
    for _,r in agg.iterrows():
        key=(r["date"],r["campaign"],r["adset"])
        codes=codes_map.get(key,[])
        rows.append({
            "d":r["date"].strftime("%d/%m/%y"),"c":str(r["campaign"]),"a":str(r["adset"]),
            "codes":codes,"sp":round(float(r["spend"]),2),
            "ld":int(r["leads"]),"imp":int(r["impressions"]),
            "lc":int(r["link_clicks"]),"pv":int(r["page_view"])
        })
    return rows

DIST_COLS=["post_eng","shares","comments","saves","thruplay","v25","v50","v75","v100","ig_visits"]

def build_distrib(df, img_dir):
    """Base diária por anúncio das campanhas de distribuição/envolvimento.
      combos: [camp, adset, ad, thumb, status]
      rows:   [day_idx, combo_idx, spend, imp, link_clicks, post_eng, ig_visits, thruplay, v25, v50, v75, v100, saves, shares, comments]"""
    if not LCT_DISTRIB: return None
    d=df[df["lct_codes"].apply(lambda c: any(x in c for x in LCT_DISTRIB))].copy()
    if d.empty: return None
    _, _, ad_status = build_status_maps(d)
    thumb_url={}
    if "thumb" in d.columns:
        for _,r in d[d["thumb"].notna()&(d["thumb"].astype(str)!="nan")].iterrows():
            k=(str(r["campaign"]),str(r["adset"]),str(r["ad"]))
            if k not in thumb_url: thumb_url[k]=str(r["thumb"])
    num=["spend","impressions","link_clicks","post_eng","ig_visits","thruplay","v25","v50","v75","v100","saves","shares","comments"]
    agg=d.groupby(["date","campaign","adset","ad"])[num].sum().reset_index().sort_values("date")
    combos=[]; cidx={}; days=[]; didx={}; rows=[]
    for _,r in agg.iterrows():
        k=(str(r["campaign"]),str(r["adset"]),str(r["ad"]))
        if all(float(r[c])==0 for c in num): continue
        if k not in cidx:
            cidx[k]=len(combos)
            combos.append([k[0],k[1],k[2],download_thumb(thumb_url.get(k,""),img_dir),ad_status.get(k,"")])
        ds=r["date"].strftime("%d/%m/%y")
        if ds not in didx: didx[ds]=len(days); days.append(ds)
        rows.append([didx[ds],cidx[k],round(float(r["spend"]),2)]+[int(r[c]) for c in num[1:]])
    return {"days":days,"combos":combos,"rows":rows}

def build_cripub(df, img_dir):
    """Base diária no nível anúncio, codificada em dicionários p/ ficar compacta.
    O front agrega por nome do criativo / nome do conjunto respeitando
    lançamento, período e datas.
      combos: [camp_idx, adset_idx, ad_idx, thumb, status]
      rows:   [day_idx, combo_idx, spend, imp, link_clicks, page_view, leads]"""
    camps=sorted(df["campaign"].astype(str).unique().tolist())
    adsets=sorted(df["adset"].astype(str).unique().tolist())
    ads=sorted(df["ad"].astype(str).unique().tolist())
    ci={n:i for i,n in enumerate(camps)}; ai={n:i for i,n in enumerate(adsets)}; di={n:i for i,n in enumerate(ads)}
    camp_status, adset_status, ad_status = build_status_maps(df)
    thumb_url={}
    if "thumb" in df.columns:
        for _,r in df[df["thumb"].notna()&(df["thumb"].astype(str)!="nan")].iterrows():
            k=(str(r["campaign"]),str(r["adset"]),str(r["ad"]))
            if k not in thumb_url: thumb_url[k]=str(r["thumb"])
    agg=df.groupby(["date","campaign","adset","ad"]).agg(
        spend=("spend","sum"),impressions=("impressions","sum"),link_clicks=("link_clicks","sum"),
        page_view=("page_view","sum"),leads=("leads","sum")).reset_index()
    combos=[]; combo_idx={}; days=[]; day_idx={}; rows=[]
    for _,r in agg.sort_values("date").iterrows():
        k=(str(r["campaign"]),str(r["adset"]),str(r["ad"]))
        if k not in combo_idx:
            combo_idx[k]=len(combos)
            combos.append([ci[k[0]],ai[k[1]],di[k[2]],
                           download_thumb(thumb_url.get(k,""),img_dir),ad_status.get(k,"")])
        d=r["date"].strftime("%d/%m/%y")
        if d not in day_idx: day_idx[d]=len(days); days.append(d)
        sp=round(float(r["spend"]),2); imp=int(r["impressions"]); lc=int(r["link_clicks"])
        pv=int(r["page_view"]); ld=int(r["leads"])
        if sp==0 and imp==0 and ld==0: continue
        rows.append([day_idx[d],combo_idx[k],sp,imp,lc,pv,ld])
    return {"camps":camps,"camp_codes":[matched_codes(c) for c in camps],
            "adsets":adsets,"ads":ads,"days":days,"combos":combos,"rows":rows}

# ══ STATUS (bolinha verde/cinza) ══════════════════════
_STATUS_PRIORITY=["ACTIVE","WITH_ISSUES","PAUSED","ADSET_PAUSED","CAMPAIGN_PAUSED","ARCHIVED"]

def _pick_status(group):
    """Status atual: linha de data mais recente. Em empate, preferir ACTIVE; senão usar prioridade."""
    if "status" not in group.columns or group.empty: return ""
    g=group.dropna(subset=["date"])
    if g.empty: return ""
    max_date=g["date"].max()
    latest=g[g["date"]==max_date]
    statuses=set(latest["status"].astype(str).str.upper())
    for s in _STATUS_PRIORITY:
        if s in statuses: return s
    return str(latest["status"].iloc[0])

def build_status_maps(df):
    """Retorna 3 dicts: camp_status, adset_status, ad_status."""
    camp_status={}; adset_status={}; ad_status={}
    if "status" not in df.columns: return camp_status, adset_status, ad_status
    for camp,g in df.groupby("campaign"):
        camp_status[str(camp)]=_pick_status(g)
        for adset,g2 in g.groupby("adset"):
            adset_status[(str(camp),str(adset))]=_pick_status(g2)
            for ad,g3 in g2.groupby("ad"):
                ad_status[(str(camp),str(adset),str(ad))]=_pick_status(g3)
    return camp_status, adset_status, ad_status

def meta_tables_period(df, p, img_dir, camp_status=None, adset_status=None, ad_status=None):
    camp_status=camp_status or {}; adset_status=adset_status or {}; ad_status=ad_status or {}
    def ag(sub,cols): return sub.groupby(cols).agg(spend=("spend","sum"),impressions=("impressions","sum"),link_clicks=("link_clicks","sum"),page_view=("page_view","sum"),leads=("leads","sum"),checkout=("checkout","sum"),purchases=("purchases","sum"),purchase_value=("purchase_value","sum")).reset_index()

    def calc_row(r):
        sp=round(float(r["spend"]),2); imp=int(r["impressions"]); lc=int(r["link_clicks"])
        pv=int(r["page_view"]); ld=int(r["leads"])
        ck=int(r["checkout"]) if "checkout" in r else 0
        pu=int(r["purchases"]) if "purchases" in r else 0
        pval=round(float(r["purchase_value"]),2) if "purchase_value" in r else 0.0
        return {"spend":sp,"imp":imp,"lc":lc,"pv":pv,"ld":ld,
            "checkout":ck,"purchases":pu,"receita":pval,
            "ctr":round(lc/imp*100,2) if imp>0 else None,
            "cr":round(pv/lc*100,2) if lc>0 else None,
            "tx_cv":round(ld/pv*100,2) if pv>0 else None,
            "tx_checkout":round(ck/pv*100,2) if pv>0 else None,
            "tx_conv_lp":round(pu/pv*100,2) if pv>0 else None,
            "cpl":round(sp/ld,2) if (ld>0 and sp>0) else None,
            "cpv":round(sp/pu,2) if pu>0 else None,
            "roas":round(pval/sp,2) if sp>0 else None,
            "cpm":round(sp/imp*1000,2) if imp>0 else None}

    camps_agg=ag(p,"campaign")
    camps=[{"n":str(r["campaign"]),"status":camp_status.get(str(r["campaign"]),""),**calc_row(r)} for _,r in camps_agg.sort_values(["purchases","leads"],ascending=False).iterrows()]

    adsets_agg=ag(p,["campaign","adset"])
    adsets=[{"n":str(r["adset"]),"camp":str(r["campaign"]),
             "status":adset_status.get((str(r["campaign"]),str(r["adset"])),""),
             **calc_row(r)} for _,r in adsets_agg.sort_values(["purchases","leads"],ascending=False).iterrows()]

    df_full_thumb=df[df["thumb"].notna()&(df["thumb"].astype(str)!="nan")] if "thumb" in df.columns else pd.DataFrame()
    thumb_map={}
    for _,r in df_full_thumb.iterrows():
        k=(str(r["ad"]),str(r["adset"]),str(r["campaign"]))
        if k not in thumb_map: thumb_map[k]=download_thumb(str(r["thumb"]),img_dir)

    ads_agg=p.groupby(["ad","adset","campaign"]).agg(spend=("spend","sum"),impressions=("impressions","sum"),link_clicks=("link_clicks","sum"),page_view=("page_view","sum"),leads=("leads","sum"),checkout=("checkout","sum"),purchases=("purchases","sum"),purchase_value=("purchase_value","sum")).reset_index().sort_values(["purchases","leads"],ascending=False)
    ads=[]
    for _,r in ads_agg.iterrows():
        sp=round(float(r["spend"]),2); imp=int(r["impressions"]); lc=int(r["link_clicks"])
        pv=int(r["page_view"]); ld=int(r["leads"])
        ck=int(r["checkout"]); pu=int(r["purchases"]); pval=round(float(r["purchase_value"]),2)
        k=(str(r["ad"]),str(r["adset"]),str(r["campaign"]))
        ads.append({"n":str(r["ad"]),"adset":str(r["adset"]),"camp":str(r["campaign"]),
            "status":ad_status.get((str(r["campaign"]),str(r["adset"]),str(r["ad"])),""),
            "thumb":thumb_map.get(k,""),"spend":sp,"imp":imp,"lc":lc,"pv":pv,"ld":ld,
            "checkout":ck,"purchases":pu,"receita":pval,
            "ctr":round(lc/imp*100,2) if imp>0 else None,
            "cr":round(pv/lc*100,2) if lc>0 else None,
            "tx_checkout":round(ck/pv*100,2) if pv>0 else None,
            "tx_conv_lp":round(pu/pv*100,2) if pv>0 else None,
            "cpv":round(sp/pu,2) if pu>0 else None,
            "roas":round(pval/sp,2) if sp>0 else None,
            "cpl":round(sp/ld,2) if (ld>0 and sp>0) else None})
    return {"camps":camps,"adsets":adsets,"ads":ads}

def meta_tables(df, img_dir):
    hoje=pd.Timestamp(hoje_madrid())
    camp_status, adset_status, ad_status = build_status_maps(df)
    result={}
    for g in filter_groups():
        subset=subset_for_group(df,g)
        result[g]={}
        for pname,n in [("1",1),("7",7),("14",14),("30",30),("all",0)]:
            p=subset[subset["date"]>=hoje-pd.Timedelta(days=n-1)] if n>0 else subset
            result[g][pname]=meta_tables_period(df,p,img_dir,camp_status,adset_status,ad_status)
            print(f"     [{g}][{pname}]: {len(result[g][pname]['camps'])} camps | {len(result[g][pname]['ads'])} ads")
    return result

def meta_breakdowns(df):
    print("  Lendo breakdowns...")
    hoje_bd=pd.Timestamp(hoje_madrid())
    AGE_ORDER=["18-24","25-34","35-44","45-54","55-64","65+"]
    def seg(agg,dim):
        agg=agg[agg["spend"]>0].copy()
        agg["cpl"]=(agg["spend"]/agg["leads"]).where(agg["leads"]>0).round(2)
        return [{"n":str(r[dim]),"spend":round(float(r["spend"]),2),"ld":int(r["leads"]),"cpl":safe(r["cpl"])} for _,r in agg.iterrows()]
    try:
        df_ga=pd.read_csv(URL_GA)
        df_ga["date"]=pd.to_datetime(df_ga["Date"],errors="coerce")
        df_ga["spend"]=to_num(df_ga["Spend (Cost, Amount Spent)"])
        # soma todas as métricas de lead disponíveis no breakdown
        leads_ga = pd.Series([0.0]*len(df_ga))
        for _lc in ["Action FB Pixel Custom (Offsite Conversion)","Action Leads","Action Omni Purchase"]:
            if _lc in df_ga.columns: leads_ga = leads_ga + to_num(df_ga[_lc])
        df_ga["leads"] = leads_ga
        df_ga["age"]=df_ga["Age (Breakdown)"].astype(str)
        df_ga["gender"]=df_ga["Gender (Breakdown)"].astype(str)
        if "Campaign Name" in df_ga.columns:
            df_ga["lct_codes"]=df_ga["Campaign Name"].apply(matched_codes)
        else:
            df_ga["lct_codes"]=[[] for _ in range(len(df_ga))]
        df_ga=df_ga.dropna(subset=["date"])
    except Exception as e: print(f"  Aviso GA: {e}"); df_ga=pd.DataFrame()
    try:
        df_pt=pd.read_csv(URL_PT)
        df_pt["date"]=pd.to_datetime(df_pt["Date"],errors="coerce")
        df_pt["spend"]=to_num(df_pt["Spend (Cost, Amount Spent)"])
        leads_pt = pd.Series([0.0]*len(df_pt))
        for _lc in ["Action FB Pixel Custom (Offsite Conversion)","Action Leads","Action Omni Purchase"]:
            if _lc in df_pt.columns: leads_pt = leads_pt + to_num(df_pt[_lc])
        df_pt["leads"] = leads_pt
        df_pt["platform"]=df_pt["Platform Position (Breakdown)"].astype(str)
        if "Campaign Name" in df_pt.columns:
            df_pt["lct_codes"]=df_pt["Campaign Name"].apply(matched_codes)
        else:
            df_pt["lct_codes"]=[[] for _ in range(len(df_pt))]
        df_pt=df_pt.dropna(subset=["date"])
    except Exception as e: print(f"  Aviso PT: {e}"); df_pt=pd.DataFrame()

    result={}
    for pname,n in [("1",1),("7",7),("14",14),("30",30),("all",0)]:
        start=hoje_bd-pd.Timedelta(days=n-1) if n>0 else None
        for g in filter_groups():
            if len(df_ga)>0:
                pga=df_ga if g=="all" else df_ga[df_ga["lct_codes"].apply(lambda c: g in c)]
                pga=pga[(pga["date"]>=start)&(pga["date"]<=hoje_bd)] if n>0 else pga
            else: pga=df_ga
            if len(df_pt)>0:
                ppt=df_pt if g=="all" else df_pt[df_pt["lct_codes"].apply(lambda c: g in c)]
                ppt=ppt[(ppt["date"]>=start)&(ppt["date"]<=hoje_bd)] if n>0 else ppt
            else: ppt=df_pt
            age_d=[]; gen_d=[]; plat_d=[]
            if len(pga)>0:
                ag_age=pga[pga["age"].isin(AGE_ORDER)].groupby("age").agg(spend=("spend","sum"),leads=("leads","sum")).reset_index()
                ag_age["_o"]=ag_age["age"].apply(lambda x:AGE_ORDER.index(x) if x in AGE_ORDER else 99)
                age_d=seg(ag_age.sort_values("_o"),"age")
                ag_gen=pga[pga["gender"].isin(["female","male"])].groupby("gender").agg(spend=("spend","sum"),leads=("leads","sum")).reset_index().sort_values("leads",ascending=False)
                gen_d=seg(ag_gen,"gender")
            if len(ppt)>0:
                ag_pt=ppt.groupby("platform").agg(spend=("spend","sum"),leads=("leads","sum")).reset_index().sort_values("leads",ascending=False).head(8)
                plat_d=seg(ag_pt,"platform")
            if g not in result: result[g]={}
            result[g][pname]={"age":age_d,"gender":gen_d,"platform":plat_d}

    raw_ga=[]
    if len(df_ga)>0:
        for _,r in df_ga.iterrows():
            if pd.isna(r['date']): continue
            raw_ga.append({'d':r['date'].strftime('%d/%m/%y'),'age':str(r['age']),'gen':str(r['gender']),'sp':round(float(r['spend']),2),'ld':int(r['leads']),'codes':r['lct_codes'],'camp':str(r['Campaign Name']) if 'Campaign Name' in r.index else ''})
    raw_pt=[]
    if len(df_pt)>0:
        for _,r in df_pt.iterrows():
            if pd.isna(r['date']): continue
            raw_pt.append({'d':r['date'].strftime('%d/%m/%y'),'plat':str(r['platform']),'sp':round(float(r['spend']),2),'ld':int(r['leads']),'codes':r['lct_codes'],'camp':str(r['Campaign Name']) if 'Campaign Name' in r.index else ''})
    result['_raw_ga']=raw_ga; result['_raw_pt']=raw_pt
    return result

# ══ PESQUISA ══════════════════════════════════════════
def load_pesquisa():
    print("  Lendo pesquisa..."); return pd.read_csv(sheet_url("Pesquisa"))

def pesquisa_process(df, total_leads):
    UTM_COLS=["utm_source","utm_medium","utm_campaign","utm_content"]
    SKIP_COLS=set(UTM_COLS+["utm_term","Carimbo de data/hora","Timestamp","Email","email",
                             "Dirección de correo electrónico","Correo electrónico","Correo",
                             "Qual seu e-mail de cadastro no evento?",
                             "Qual seu primeiro nome?","Qual seu whatsapp?",
                             "Nome","nome","ID","id","Unnamed: 0"])
    # Palavras que indicam campo de identificação livre (não é pergunta de múltipla escolha)
    _ID_HINTS=("nome","name","email","e-mail","mail","correo","whats","telefone","phone",
               "celular","cpf","data","hora","carimbo","timestamp","marca temporal",
               "marca de tiempo","fecha","sello","utm_",
               "exprésate","expresate","política de privacidad","politica de privacidad",
               "columna","unnamed")
    def _is_pergunta(c):
        if c in SKIP_COLS or c.lower().startswith("unnamed"): return False
        if not str(c).strip(): return False
        cl=str(c).lower()
        if any(h in cl for h in _ID_HINTS): return False
        if not pd.api.types.is_string_dtype(df[c]): return False
        serie=df[c].dropna()
        n=len(serie)
        if n==0: return False
        nun=serie.nunique()
        if nun>50: return False
        # descarta perguntas "abertas": quando a maioria das respostas é única
        # (nome, e-mail, etc. que escaparam das dicas acima). Limiar: >60% únicas
        # e com pelo menos 8 respostas para evitar falso-positivo em amostras pequenas.
        # descarta perguntas abertas só quando há amostra suficiente p/ confiar no sinal
        if n>=10 and (nun/n)>0.7: return False
        return True
    PERGUNTAS=[c for c in df.columns if _is_pergunta(c)]
    def _clean_q(s): return " ".join(str(s).split())  # remove \n e espaços duplos
    graficos=[]  # reconstruído após filtrar rows vazias
    EMPTY_TOKEN="(vazio)"
    # Normaliza UTMs: valor real (str) ou EMPTY_TOKEN quando ausente/vazio.
    # Assim TODAS as respostas entram nos filtros e "tudo marcado" = 100% dos dados.
    def _utm_val(r, col):
        if col not in df.columns: return EMPTY_TOKEN
        v = r.get(col)
        if pd.isna(v): return EMPTY_TOKEN
        s = str(v).strip()
        return s if s and s.lower()!="nan" else EMPTY_TOKEN
    rows=[]
    for _,r in df.iterrows():
        row={}
        _tem_resposta=False
        for p in PERGUNTAS:
            val=str(r[p]) if p in df.columns and pd.notna(r.get(p)) else None
            row[p]=val
            if val and val.strip(): _tem_resposta=True
        for col in UTM_COLS: row[col]=_utm_val(r, col)
        # descarta linhas totalmente vazias (planilha às vezes traz milhares de linhas em branco)
        if _tem_resposta: rows.append(row)
    # gráficos a partir das rows válidas (não do df cru com linhas vazias)
    from collections import Counter as _Counter
    for p in PERGUNTAS:
        _c=_Counter(row[p] for row in rows if row.get(p) and str(row[p]).strip())
        _tot=sum(_c.values())
        if _tot==0: continue
        graficos.append({"pergunta":p,"opcoes":[{"label":str(k),"qtd":int(v),"pct":round(v/_tot*100,1)} for k,v in _c.most_common()]})
    # Filtros a partir dos valores efetivamente presentes nas rows (inclui EMPTY_TOKEN);
    # ordena com valores reais primeiro e "(vazio)" por último.
    filtros={}
    for col in UTM_COLS:
        vals=sorted(set(row[col] for row in rows if row.get(col) and row[col]!=EMPTY_TOKEN))
        if any(row.get(col)==EMPTY_TOKEN for row in rows): vals=vals+[EMPTY_TOKEN]
        if vals: filtros[col]=vals
    # Série de respostas por dia (para o gráfico no topo, adaptável ao período)
    resp_por_dia=[]
    _date_col=None
    for c in df.columns:
        cl=str(c).lower()
        if any(h in cl for h in ("carimbo","timestamp","marca temporal","marca de tiempo","data/hora","fecha","sello de tiempo")):
            _date_col=c; break
    if _date_col is not None:
        _dt=pd.to_datetime(df[_date_col], errors="coerce", dayfirst=True)
        _por_dia=_dt.dropna().dt.strftime("%d/%m/%y").value_counts()
        def _dk(s):
            p=s.split("/"); dd=int(p[0]); mm=int(p[1]); yy=int(p[2]) if len(p)>2 else 0
            return yy*10000+mm*100+dd
        for d in sorted(_por_dia.index, key=_dk):
            resp_por_dia.append({"d":d,"n":int(_por_dia[d])})
        # rows recebem a data para permitir filtro por período no front
        _dt_fmt=_dt.dt.strftime("%d/%m/%y")
        for i,(_,r) in enumerate(df.iterrows()):
            if i<len(rows):
                v=_dt_fmt.iloc[i] if i<len(_dt_fmt) else None
                rows[i]["_d"]=v if pd.notna(v) else None
    return {"total":len(rows),"total_leads":int(total_leads),"graficos":graficos,
            "filtros":filtros,"rows":rows,"perguntas":PERGUNTAS,"resp_por_dia":resp_por_dia}

# ══ INJEÇÃO ════════════════════════════════════════════

# ══════════════════════════════════════════════════════
# VENDAS
# ══════════════════════════════════════════════════════
def load_vendas():
    print("  Lendo Vendas...")
    df = pd.read_csv(URL_VENDAS)
    df = df.rename(columns={
        "Precio Total (Euros)": "valor", "Precio Total": "valor", "Valor": "valor",
        "Data": "data", "Fecha": "data",
        "Campanha": "campanha", "Campaña": "campanha",
        "Conjunto": "conjunto", "Criativo": "criativo",
        "Pagamento": "pagamento", "Pago": "pagamento",
        "País": "pais", "Pais": "pais", "Email": "email",
    })
    df["valor"] = to_num(df["valor"]) if "valor" in df.columns else 0
    df["data"]  = pd.to_datetime(df.get("data"), errors="coerce", dayfirst=True)
    for c in ["campanha", "conjunto", "criativo", "pagamento", "pais", "email"]:
        if c not in df.columns: df[c] = None
    # descarta linhas totalmente vazias (planilha traz milhares de linhas em branco)
    df = df[(df["valor"] > 0) | df["email"].notna()]
    print(f"     {len(df)} vendas")
    return df


def build_vendas_data(df_v, df_meta):
    """Cruza vendas com investimento. Receita TOTAL entra no ROAS do lançamento
    (a UTM do CRM não sobrescreve: comprador antigo carrega UTM de lançamento
    anterior ou vazia, mas a venda é deste lançamento)."""
    import re as _re
    from collections import defaultdict

    df_v = df_v.copy()
    for c in ["campanha", "conjunto", "criativo", "pagamento", "pais"]:
        df_v[c] = df_v[c].fillna("").astype(str).str.strip()

    # ── Investimento do lançamento, por nível ──
    _lct_f = LANCAMENTO_CODS[0] if LANCAMENTO_CODS else None
    m = df_meta[df_meta["lct_codes"].apply(lambda c: _lct_f in c)] if _lct_f else df_meta
    inv_total = float(m["spend"].sum())
    inv_camp  = m.groupby("campaign")["spend"].sum().to_dict()
    inv_conj  = m.groupby("adset")["spend"].sum().to_dict()
    inv_criat = m.groupby("ad")["spend"].sum().to_dict()
    inv_lpv   = defaultdict(float)
    for _, r in m.iterrows():
        mm = _re.search(r"LPV(\d+)", str(r.get("campaign", "")))
        if mm: inv_lpv["LPV" + mm.group(1)] += float(r.get("spend", 0) or 0)

    def r2(v): return round(float(v), 2)
    def roas(rec, inv): return r2(rec / inv) if inv and inv > 0 else None

    # ── Totais ──
    receita = float(df_v["valor"].sum())
    n_vendas = int(len(df_v))
    _termo_f = _LCT_TERMO_POR_LABEL.get(_lct_f, _lct_f) if _lct_f else None
    atrib   = df_v[df_v["campanha"].str.contains(_termo_f, na=False, case=False)] if _termo_f else df_v
    outras  = df_v.drop(atrib.index)

    totals = {
        "receita": r2(receita), "vendas": n_vendas,
        "ticket": r2(receita / n_vendas) if n_vendas else None,
        "invest": r2(inv_total), "roas": roas(receita, inv_total),
        "cac": r2(inv_total / n_vendas) if n_vendas else None,
        "receita_atrib": r2(atrib["valor"].sum()), "vendas_atrib": int(len(atrib)),
        "receita_outras": r2(outras["valor"].sum()), "vendas_outras": int(len(outras)),
        "roas_atrib": roas(float(atrib["valor"].sum()), inv_total),
    }

    # ── Série diária ──
    dias = sorted(df_v["data"].dropna().dt.strftime("%d/%m/%y").unique(),
                  key=lambda s: tuple(int(x) for x in reversed(s.split("/"))))
    g = df_v.dropna(subset=["data"]).groupby(df_v["data"].dt.strftime("%d/%m/%y"))
    daily = {"days": dias,
             "receita": [r2(g.get_group(d)["valor"].sum()) if d in g.groups else 0 for d in dias],
             "vendas":  [int(len(g.get_group(d))) if d in g.groups else 0 for d in dias]}
    # investimento por dia (do meta) — para ROAS diário quando houver sobreposição
    mg = m.groupby(m["date"].dt.strftime("%d/%m/%y"))["spend"].sum().to_dict()
    daily["invest"] = [r2(mg.get(d, 0)) for d in dias]

    # ── Quebras (só vendas com UTM deste lançamento cruzam com investimento) ──
    def quebra(col, inv_map, inv_ref=None):
        out = []
        sub = atrib[atrib[col] != ""]
        for nome, grp in sub.groupby(col):
            rec = float(grp["valor"].sum()); inv = float(inv_map.get(nome, 0))
            out.append({"n": nome, "vendas": int(len(grp)), "receita": r2(rec),
                        "invest": r2(inv), "roas": roas(rec, inv),
                        "ticket": r2(rec / len(grp)) if len(grp) else None})
        out = sorted(out, key=lambda x: -x["receita"])
        # investimento que não gerou venda neste nível → linha agregada,
        # para o TOTAL da tabela bater com o investimento real do lançamento
        base = inv_ref if inv_ref is not None else sum(inv_map.values())
        resto = base - sum(x["invest"] for x in out)
        if resto > 0.01:
            out.append({"n": "__SEM_VENDA__", "vendas": 0, "receita": 0.0,
                        "invest": r2(resto), "roas": 0.0, "ticket": None})
        return out

    camps     = quebra("campanha", inv_camp, inv_total)
    publicos  = quebra("conjunto", inv_conj, inv_total)
    criativos = quebra("criativo", inv_criat, inv_total)

    # LPs: agrega por LPVxx
    lp_rec = defaultdict(float); lp_n = defaultdict(int)
    for _, r in atrib.iterrows():
        mm = _re.search(r"LPV(\d+)", r["campanha"])
        if not mm: continue
        k = "LPV" + mm.group(1)
        lp_rec[k] += float(r["valor"] or 0); lp_n[k] += 1
    lps = []
    for k in sorted(set(list(lp_rec.keys()) + list(inv_lpv.keys())),
                    key=lambda x: int(x.replace("LPV", ""))):
        rec = lp_rec.get(k, 0.0); inv = inv_lpv.get(k, 0.0)
        lps.append({"n": k, "vendas": lp_n.get(k, 0), "receita": r2(rec),
                    "invest": r2(inv), "roas": roas(rec, inv),
                    "ticket": r2(rec / lp_n[k]) if lp_n.get(k) else None})
    _resto_lp = inv_total - sum(x["invest"] for x in lps)
    if _resto_lp > 0.01:
        lps.append({"n": "__SEM_VENDA__", "vendas": 0, "receita": 0.0,
                    "invest": r2(_resto_lp), "roas": 0.0, "ticket": None})

    # ── Simples (sem investimento) ──
    def simples(col, src):
        out = []
        s = src.copy()
        s[col] = s[col].replace("", "__SEM_REG__")
        for nome, grp in s.groupby(col):
            out.append({"n": nome, "vendas": int(len(grp)), "receita": r2(grp["valor"].sum())})
        return sorted(out, key=lambda x: -x["receita"])

    pagamentos = simples("pagamento", df_v)
    paises     = simples("pais", df_v)

    # Outras origens: agrupa por campanha (vazio → "Sem campanha")
    o = outras.copy()
    o["origem"] = o["campanha"].replace("", "__SEM__")
    outras_lst = []
    for nome, grp in o.groupby("origem"):
        outras_lst.append({"n": "(sem campanha)" if nome == "__SEM__" else nome,
                           "vendas": int(len(grp)), "receita": r2(grp["valor"].sum())})
    outras_lst = sorted(outras_lst, key=lambda x: -x["receita"])

    return {"totals": totals, "daily": daily, "camps": camps, "publicos": publicos,
            "criativos": criativos, "lps": lps, "pagamentos": pagamentos,
            "paises": paises, "outras": outras_lst}



# ══ ACTIVE CAMPAIGN (CRM — leads reais por UTM) ══════════
def load_active_campaign():
    """Lê a aba 'active-campaign' (export do CRM): 1 linha = 1 lead real, com utm_* já em colunas."""
    print("  Lendo active-campaign...")
    try:
        df = pd.read_csv(URL_AC)
    except Exception as e:
        print(f"     ⚠ active-campaign indisponível: {e}")
        return None
    # normaliza nomes de coluna
    ren = {}
    for c in df.columns:
        cl = str(c).strip().lower()
        if cl == "data de entrada": ren[c] = "data_entrada"   # coluna N carimbada pelo Apps Script
        elif cl == "data": ren[c] = "data"                     # coluna A (data que vem do AC)
        elif cl in ("data e hora","data_hora","datahora"): ren[c] = "data_hora"
        elif cl == "email": ren[c] = "email"
        elif cl.startswith("utm_source"):   ren[c] = "utm_source"
        elif cl.startswith("utm_medium"):   ren[c] = "utm_medium"
        elif cl.startswith("utm_campaign"): ren[c] = "utm_campaign"
        elif cl.startswith("utm_term"):     ren[c] = "utm_term"
        elif cl.startswith("utm_content"):  ren[c] = "utm_content"
    df = df.rename(columns=ren)
    # DATA usada no dashboard = "Data de Entrada" (coluna N, carimbada pelo script na entrada real
    # no lançamento). Cai para a coluna "Data" (A) quando a de entrada estiver vazia — cobre as linhas
    # antigas já corrigidas manualmente. NUNCA usar "Data e hora" (cdate = criação do contato, traz
    # datas antigas de quem já era contato). Formato BR dd/mm/aaaa → dayfirst=True.
    if "data_entrada" not in df.columns and "data" not in df.columns:
        print("     ⚠ aba sem coluna de data"); return None
    _de = pd.to_datetime(df["data_entrada"], errors="coerce", dayfirst=True) if "data_entrada" in df.columns else pd.Series(pd.NaT, index=df.index)
    _da = pd.to_datetime(df["data"],         errors="coerce", dayfirst=True) if "data" in df.columns else pd.Series(pd.NaT, index=df.index)
    df["data"] = _de.fillna(_da)   # prioriza Data de Entrada; usa Data como reserva
    df = df.dropna(subset=["data"])
    for u in ["utm_source","utm_medium","utm_campaign","utm_term","utm_content"]:
        if u not in df.columns: df[u] = ""
        df[u] = df[u].fillna("").astype(str).str.strip()
    # corta pelo mesmo DATA_MINIMA do meta (coerência de janela)
    if DATA_MINIMA:
        _lim = pd.to_datetime(DATA_MINIMA, dayfirst=True)
        df = df[df["data"] >= _lim]
    print(f"     {len(df)} leads reais | {df['data'].min().date() if len(df) else '—'} → {df['data'].max().date() if len(df) else '—'}")
    return df

SEM_ATRIB = "Sem atribuição (UTM não preenchida)"
AC_DATA_LCT = {}   # {label: {"raw":[...]}} → aba ActiveCampaign por lançamento (todos os leads, pago + orgânico)

LEADS_META = {}    # {label: [[dia, campanha, conjunto, anúncio, leads]]} → leads que o gerenciador marca (visão Gerenciador)

QUALI_REG = {}     # {label: [{d, pg, p}]} → registros por página de captura (A/B)

def _eh_teste(fonte, form):
    """Registros de teste: utm_source começando com 'test' ou formulário marcado PRUEBA."""
    return fonte.str.strip().str.lower().str.startswith("test") | form.str.upper().str.contains("PRUEBA", regex=False)

def _origem(fonte, conteudo, no_anuncio):
    """'' = lead dos anúncios do lançamento; senão 'fonte|conteúdo' (e-mail, bio do Instagram…)."""
    if no_anuncio: return ""
    limpa = lambda s: "" if "{{" in str(s) or "no encontrado" in str(s).lower() else str(s).strip()
    f = limpa(fonte).lower()
    return f"{f}|" + ("" if f == "meta-ads" else limpa(conteudo))

def _pagina(form):
    m = re.search(r"talleres-([a-z])\b", str(form).lower())
    return m.group(1).upper() if m else ""

PESQUISA_LCT = {}  # {label: pesquisa_process(...)} → página Pesquisa própria do lançamento

def _ler_gid(gid):
    return pd.read_csv(f"https://docs.google.com/spreadsheets/d/{SHEET_ID}/export?format=csv&gid={gid}", dtype=str).fillna("")

def _col(df, ini):
    return next((c for c in df.columns if str(c).strip().lower().startswith(ini)), None)

def load_quali():
    """Cor de cada lead que respondeu a pesquisa + perguntas da pesquisa por lançamento.
       O e-mail serve só para cruzar as duas abas aqui; nunca vai para a página."""
    out = {}
    for lb, gid in LCT_QUALI.items():
        if lb not in LANCAMENTO_CODS: continue
        termo = _LCT_TERMO_POR_LABEL.get(lb, lb).lower()
        res = {"rows": [], "regs": QUALI_REG.get(lb, []), "ok_reg": lb in QUALI_REG, "ok_cor": False}
        out[lb] = res
        try:
            q = _ler_gid(gid)
        except Exception as e:
            print(f"     ⚠ pontuação [{lb}]: {e}"); continue
        C = {k: _col(q, v) for k, v in {"d":"fecha","em":"email","c":"color","ad":"anuncio","st":"conjunto","cp":"campaña","us":"fuente","pg":"página"}.items()}
        if any(v is None for v in C.values()):
            print(f"     ⚠ pontuação [{lb}] indisponível (colunas não encontradas)"); continue
        res["ok_cor"] = True
        q = q.rename(columns={v: k for k, v in C.items()})[list(C)].apply(lambda s: s.str.strip())
        q["teste"] = _eh_teste(q["us"], q["pg"])
        q["dia"] = pd.to_datetime(q["d"].str[:10], errors="coerce", dayfirst=True)
        if lb in LCT_INICIO: q["teste"] = q["teste"] | (q["dia"] < pd.Timestamp(LCT_INICIO[lb]))
        q["cor"] = q["c"].str.upper().str[:1].map({"V":"V","Á":"A","A":"A","R":"R"})
        q["pago"] = (q["us"].str.lower()=="meta-ads") & q["cp"].str.lower().str.contains(termo, regex=False)
        v = q[~q["teste"] & q["cor"].notna() & q["dia"].notna()]
        for _, r in v.iterrows():
            res["rows"].append({"d": r["dia"].strftime("%d/%m/%y"), "c": r["cor"], "p": int(r["pago"]), "pg": _pagina(r["pg"]), "o": _origem(r["us"], r["ad"], r["pago"]),
                                "ad": r["ad"] if r["pago"] else "", "st": r["st"] if r["pago"] else ""})
        print(f"  ✓ Qualidade [{lb}]: {len(v)} respostas | {int(q['teste'].sum())} teste(s) fora | {int((~q['teste']).sum())-len(v)} sem cor/data")
        if lb in LCT_PESQ:
            try: _pesquisa_lct(lb, q)
            except Exception as e: print(f"     ⚠ pesquisa [{lb}]: {e}")
    return out

def _pesquisa_lct(lb, q):
    p = _ler_gid(LCT_PESQ[lb])
    cd, ce = _col(p, "marca temporal"), _col(p, "dirección de correo")
    if cd is None or ce is None: print(f"     ⚠ pesquisa [{lb}]: colunas não encontradas"); return
    # cruza por e-mail + minuto da resposta; se não achar, só pelo e-mail
    ch = lambda e, d: (e.strip().lower(), pd.to_datetime(d, errors="coerce", dayfirst=True))
    exato, por_email = {}, {}
    for _, r in q.iterrows():
        e, d = ch(r["em"], r["d"]); por_email[e] = r
        if pd.notna(d): exato[(e, d.floor("min"))] = r
    info = []
    for e, d in zip(p[ce], p[cd]):
        e, d = ch(e, d); info.append(exato.get((e, d.floor("min")) if pd.notna(d) else None, por_email.get(e)))
    manter = [i for i, r in enumerate(info) if not (r is not None and r["teste"]) and p[cd].iloc[i].strip()]
    if lb in LCT_INICIO:
        _dp = pd.to_datetime(p[cd].str[:10], errors="coerce", dayfirst=True)
        manter = [i for i in manter if not (_dp.iloc[i] < pd.Timestamp(LCT_INICIO[lb]))]
    info = [info[i] for i in manter]; p = p.iloc[manter].reset_index(drop=True)
    # fora: e-mail, telefone, respostas abertas e consentimento
    fora = [c for c in p.columns if c==ce or str(c).lower().startswith(("exprésate","protección de datos")) or "whatsapp" in str(c).lower()]
    p = p.drop(columns=fora).replace("", None)
    val = lambda r, k: (r[k] if r is not None and "no encontrado" not in r[k].lower() else None) or None
    for col, k in (("utm_source","us"),("utm_campaign","cp"),("utm_content","ad")): p[col] = [val(r, k) for r in info]
    pes = pesquisa_process(p, len(QUALI_REG.get(lb, [])))
    pes["filtros"].pop("utm_medium", None)
    if len(pes["rows"]) == len(p):
        nomes = {"V":"VERDE","A":"ÁMBAR","R":"ROJO"}
        for row, r in zip(pes["rows"], info): row["color"] = nomes.get(r["cor"], "(vazio)") if r is not None else "(vazio)"
        tem = {row["color"] for row in pes["rows"]}
        pes["filtros"] = {"color": [c for c in ("VERDE","ÁMBAR","ROJO","(vazio)") if c in tem], **pes["filtros"]}
    PESQUISA_LCT[lb] = pes
    print(f"  ✓ Pesquisa [{lb}]: {pes['total']} respostas | {len(pes['perguntas'])} perguntas")

def apply_crm_leads(df):
    """Troca os leads do Meta pelos leads do CRM nos lançamentos de LEADS_CRM_ABA.
       Só entram nas campanhas os leads com utm_source=meta-ads e utm_medium=paid, cada um
       casado com a sua campanha/conjunto/anúncio. Todos os leads (inclusive orgânicos) vão
       para AC_DATA_LCT[label] → aba ActiveCampaign."""
    import urllib.parse
    for lb, aba in (globals().get("LEADS_CRM_ABA") or {}).items():
        termo = _LCT_TERMO_POR_LABEL.get(lb, lb).lower()
        print(f"  Lendo leads CRM [{lb}] da aba '{aba}'...")
        _gid = (globals().get("LEADS_CRM_GID") or {}).get(lb)
        _url = f"https://docs.google.com/spreadsheets/d/{SHEET_ID}/export?format=csv&gid={_gid}" if _gid else sheet_url(urllib.parse.quote(aba))
        crm = pd.read_csv(_url, dtype=str).fillna("")
        crm.columns = [str(c).strip().lower() for c in crm.columns]
        if lb in LCT_QUALI:
            # aba ainda não criada/autorizada (o gviz devolve outra aba ou erro) → mantém os leads do Meta
            if not {"fecha","utm_source","utm_content","registro form"} <= set(crm.columns):
                print(f"     ⚠ aba '{aba}' indisponível: {lb} segue com os leads do Meta"); continue
            crm = crm[~_eh_teste(crm["utm_source"], crm["registro form"])]
            if "email" in crm.columns:   # e-mails internos de teste (ex.: orlando.cotado+algo@...)
                crm = crm[~crm["email"].str.strip().str.lower().str.startswith("orlando.cotado+")]
        crm["date"] = pd.to_datetime(crm["fecha"].str.strip(), errors="coerce", dayfirst=True)
        sem_data = int(crm["date"].isna().sum())
        crm = crm.dropna(subset=["date"])
        if lb in LCT_INICIO: crm = crm[crm["date"] >= pd.Timestamp(LCT_INICIO[lb])]
        for c in ["utm_source","utm_medium","utm_campaign","utm_term","utm_content"]:
            if c not in crm.columns: crm[c] = ""
            crm[c] = crm[c].str.strip()
        _ctel = next((c for c in crm.columns if c in ("teléfono","telefono","telefone")), None)
        _tel = crm[_ctel].str.strip().str.contains(r"\d", regex=True) if _ctel else pd.Series(False, index=crm.index)   # só sim/não; o número nunca vai p/ a página
        _pago = (crm["utm_source"].str.lower()=="meta-ads") & (crm["utm_medium"].str.lower()=="paid")
        AC_DATA_LCT[lb] = {"raw": [{"d": r["date"].strftime("%d/%m/%y"), "us": r["utm_source"], "um": r["utm_medium"],
                                    "uc": r["utm_campaign"], "uco": r["utm_content"], "ut": r["utm_term"], "p": int(pg), "t": int(tl)}
                                   for (_, r), pg, tl in zip(crm.iterrows(), _pago, _tel)],
                           "tel": bool(_ctel)}
        if _ctel: print(f"     telefone preenchido: {int(_tel.sum())} leads")
        if lb in LCT_QUALI:
            QUALI_REG[lb] = [{"d": r["date"].strftime("%d/%m/%y"), "pg": _pagina(r["registro form"]), "p": int(pg),
                              "o": _origem(r["utm_source"], r["utm_content"], pg and termo in r["utm_campaign"].lower())}
                             for (_, r), pg in zip(crm.iterrows(), _pago)]
        n_org = int((~_pago).sum())
        crm = crm[_pago]
        # leads pagos sem o termo do lançamento na utm_campaign (ex.: bug do Meta que manda
        # "{{campaign.name}}" sem preencher) → só na aba ActiveCampaign
        _tem = crm["utm_campaign"].str.lower().str.contains(termo, regex=False)
        fora = crm[~_tem]
        crm = crm[_tem]   # sem campanha reconhecível → fica só na aba ActiveCampaign (não entra no Meta Ads)
        cnt = crm.groupby(["date","utm_campaign","utm_term","utm_content"]).size().rename("crm").reset_index()
        cnt.columns = ["date","campaign","adset","ad","crm"]
        m = df["campaign"].astype(str).str.lower().str.contains(termo, regex=False)
        LEADS_META[lb] = [[r["date"].strftime("%d/%m/%y"), str(r["campaign"]), str(r["adset"]), str(r["ad"]), int(r["leads_native"])]
                          for _, r in df[m & (df["leads_native"] > 0)].iterrows()]
        df.loc[m, "leads"] = 0
        sub = df[m][["date","campaign","adset","ad"]].reset_index()
        j = sub.merge(cnt, on=["date","campaign","adset","ad"], how="inner")
        j = j.drop_duplicates(subset=["date","campaign","adset","ad"])   # 1 linha Meta por combinação
        df.loc[j["index"], "leads"] = j["crm"].values
        # leads do CRM sem linha correspondente no Meta (dia sem entrega etc.) → linha só com o lead
        k = cnt.merge(j[["date","campaign","adset","ad"]], how="left", indicator=True)
        k = k[k["_merge"]=="left_only"]
        if len(k) and m.any():
            extra = []
            for _, r in k.iterrows():
                base = df[m & (df["campaign"]==r["campaign"]) & (df["adset"]==r["adset"]) & (df["ad"]==r["ad"])]
                row = (base.iloc[0].copy() if len(base) else df[m].iloc[0].copy())
                for c in ["spend","impressions","link_clicks","page_view","leads_native","checkout","purchases","purchase_value"]:
                    if c in row.index: row[c] = 0
                row["date"], row["campaign"], row["adset"], row["ad"], row["leads"] = r["date"], r["campaign"], r["adset"], r["ad"], r["crm"]
                row["lct_codes"] = [lb]   # pertence ao lançamento mesmo sem campanha reconhecida
                if r["campaign"] == SEM_ATRIB:
                    for c in ["thumb","status","Image URL"]:
                        if c in row.index: row[c] = ""
                row["sem_atrib"] = (r["campaign"] == SEM_ATRIB)
                extra.append(row)
            df = pd.concat([df, pd.DataFrame(extra)], ignore_index=True)
        print(f"     CRM [{lb}]: {len(AC_DATA_LCT[lb]['raw'])} leads no total | {n_org} não meta-ads/paid (só na aba ActiveCampaign)")
        print(f"     {len(crm)} leads meta-ads/paid [{lb}] | casados c/ Meta: {int(j['crm'].sum())} | sem linha Meta (adicionados): {int(k['crm'].sum()) if len(k) else 0}"
              + (f" | sem campanha (só na aba ActiveCampaign): {len(fora)}" if len(fora) else "") + (f", {sem_data} sem data" if sem_data else ""))
    return df

def build_ac_data(df_ac):
    """Estrutura de leads reais para o dashboard:
       - raw: [{d, us, um, uc, uco, ut}] (1 por lead) → JS filtra por período
       - daily: leads reais por dia
       - por_utm: contagem por cada dimensão de UTM
       - cross: índice campanha→conjunto→criativo com contagem (para o cruzamento no Meta)"""
    if df_ac is None or not len(df_ac):
        return None
    # raw
    raw = []
    for _, r in df_ac.iterrows():
        raw.append({
            "d":   r["data"].strftime("%d/%m/%y"),
            "us":  r["utm_source"], "um": r["utm_medium"], "uc": r["utm_campaign"],
            "uco": r["utm_content"], "ut": r["utm_term"],
        })
    # daily
    agg = df_ac.groupby(df_ac["data"].dt.date).size().reset_index(name="q").sort_values("data")
    daily = {"days":[pd.Timestamp(d).strftime("%d/%m/%y") for d in agg["data"]],
             "leads":[int(q) for q in agg["q"]]}
    # por_utm — contagem por dimensão (só valores não-vazios)
    def cont(col):
        s = df_ac[df_ac[col]!=""][col].value_counts()
        return [{"v":str(k),"q":int(v)} for k,v in s.items()]
    por_utm = {
        "source":   cont("utm_source"),
        "medium":   cont("utm_medium"),
        "campaign": cont("utm_campaign"),
        "content":  cont("utm_content"),
        "term":     cont("utm_term"),
    }
    # cross — campanha → conjunto → criativo (contagem de leads reais)
    cross = {}
    for _, r in df_ac.iterrows():
        c  = r["utm_campaign"] or "—"
        cj = r["utm_medium"]   or "—"
        cr = r["utm_content"]  or "—"
        cross.setdefault(c, {"_q":0, "sets":{}})
        cross[c]["_q"] += 1
        cross[c]["sets"].setdefault(cj, {"_q":0, "ads":{}})
        cross[c]["sets"][cj]["_q"] += 1
        cross[c]["sets"][cj]["ads"][cr] = cross[c]["sets"][cj]["ads"].get(cr,0)+1
    total = int(len(df_ac))
    return {"raw":raw, "daily":daily, "por_utm":por_utm, "cross":cross, "total":total}

def replace_js_const(html, name, value):
    pattern=rf"const {name}\s*=\s*(?:null|true|false|-?\d[\d\.]*|'[^']*'|\"[^\"]*\"|\{{[\s\S]*?\}}|\[[\s\S]*?\])\s*;"
    replacement=f"const {name} = {json.dumps(value,ensure_ascii=False)};"
    found=[0]
    def do_replace(m): found[0]+=1; return replacement
    new_html=re.sub(pattern,do_replace,html,count=1)
    if not found[0]: print(f"  AVISO: não encontrou const {name}")
    return new_html


# ══ COMPARAÇÃO LP (LPV01 vs LPV02) ════════════════════════
def build_lpv_data(df):
    import re as _re
    from collections import defaultdict
    # Usa LPV_LANCAMENTO se definido, senão primeiro da lista
    _lct_filter = globals().get("LPV_LANCAMENTO") or (LANCAMENTO_CODS[0] if LANCAMENTO_CODS else None)
    sub = df[df["lct_codes"].apply(lambda c: _lct_filter in c)] if _lct_filter else df

    lpv_daily = defaultdict(lambda: defaultdict(lambda: defaultdict(float)))
    lpv_camps = defaultdict(lambda: defaultdict(float))
    camp_lpv  = {}
    all_days_set = set()
    lpv_seen  = set()

    def detect_lpv(camp):
        m = _re.search(r"LPV(\d+)", camp)
        return ("LPV" + m.group(1)) if m else None

    for _, row in sub.iterrows():
        camp = str(row.get("campaign", ""))
        lv   = detect_lpv(camp)
        if lv is None: continue
        d    = row["date"].strftime("%d/%m/%y")
        sp   = float(row.get("spend",       0) or 0)
        imp  = float(row.get("impressions", 0) or 0)
        lc   = float(row.get("link_clicks", 0) or 0)
        pv   = float(row.get("page_view",   0) or 0)
        ld   = float(row.get("leads",       0) or 0)
        ck   = float(row.get("checkout",    0) or 0)
        pu   = float(row.get("purchases",   0) or 0)
        pval = float(row.get("purchase_value",0) or 0)
        all_days_set.add(d); camp_lpv[camp] = lv; lpv_seen.add(lv)
        for k,v in [("sp",sp),("imp",imp),("lc",lc),("pv",pv),("ld",ld),("ck",ck),("pu",pu),("pval",pval)]:
            lpv_daily[lv][d][k] += v
            lpv_camps[camp][k]  += v

    def day_key(s):
        parts=s.split("/"); dd=parts[0]; mm=parts[1]; yy=int(parts[2]) if len(parts)>2 else 0
        return yy*10000+int(mm)*100+int(dd)
    days = sorted(all_days_set, key=day_key)
    # ordena LPV01, LPV02, LPV03... numericamente
    lpv_list = sorted(lpv_seen, key=lambda x: int(x.replace("LPV","")))

    def metrics(agg):
        sp=round(float(agg.get("sp",0)),2); imp=int(agg.get("imp",0))
        lc=int(agg.get("lc",0)); pv=int(agg.get("pv",0)); ld=int(agg.get("ld",0))
        ck=int(agg.get("ck",0)); pu=int(agg.get("pu",0)); pval=round(float(agg.get("pval",0)),2)
        return {"spend":sp,"imp":imp,"lc":lc,"pv":pv,"leads":ld,
                "checkout":ck,"purchases":pu,"receita":pval,
                "cpm":  round(sp/imp*1000,2) if imp>0 else None,
                "ctr":  round(lc/imp*100,2)  if imp>0 else None,
                "cr":   round(pv/lc*100,2)   if lc>0  else None,
                "cpl":  round(sp/ld,2)        if ld>0  else None,
                "cpv":  round(sp/pu,2)        if pu>0  else None,
                "tx_checkout":round(ck/pv*100,2) if pv>0 else None,
                "tx_conv_lp": round(pu/pv*100,2)  if pv>0 else None,
                "roas": round(pval/sp,2)      if sp>0  else None,
                "tx_conv":round(ld/pv*100,2)  if pv>0  else None}

    def build_daily(lv):
        out={"days":days,"spend":[],"imp":[],"lc":[],"pv":[],"leads":[],"checkout":[],"purchases":[],"receita":[],
             "cpl":[],"cpv":[],"cr":[],"tx_checkout":[],"tx_conv_lp":[],"tx_conv":[]}
        for d in days:
            v=lpv_daily[lv][d]
            sp=round(float(v.get("sp",0)),2); imp=int(v.get("imp",0))
            lc=int(v.get("lc",0)); pv=int(v.get("pv",0)); ld=int(v.get("ld",0))
            ck=int(v.get("ck",0)); pu=int(v.get("pu",0)); pval=round(float(v.get("pval",0)),2)
            out["spend"].append(sp); out["imp"].append(imp); out["lc"].append(lc)
            out["pv"].append(pv);   out["leads"].append(ld)
            out["checkout"].append(ck); out["purchases"].append(pu)
            out["receita"].append(pval)
            out["cpl"].append(round(sp/ld,2) if ld>0 else None)
            out["cpv"].append(round(sp/pu,2) if pu>0 else None)
            out["tx_checkout"].append(round(ck/pv*100,2) if pv>0 else None)
            out["tx_conv_lp"].append(round(pu/pv*100,2) if pv>0 else None)
            out["cr"].append(round(pv/lc*100,2) if lc>0 else None)
            out["tx_conv"].append(round(ld/pv*100,2) if pv>0 else None)
        return out

    def totals(lv):
        t=defaultdict(float)
        for d in days:
            for k,v in lpv_daily[lv][d].items(): t[k]+=v
        return t

    result = {"days": days, "order": lpv_list}
    for lv in lpv_list:
        result[lv] = {
            "totals": metrics(totals(lv)),
            "daily":  build_daily(lv),
            "camps":  [{"n":c, **metrics(v)} for c,v in sorted(lpv_camps.items(), key=lambda x:-x[1].get("ld",0)) if camp_lpv.get(c)==lv],
        }
    return result


def inject_all(tpl, meta_k, meta_d, meta_dc, meta_raw_c, meta_t, meta_bd, pes, lpv_data=None, vendas_data=None, ac_data=None, cripub=None, distrib=None, quali=None):
    html=Path(tpl).read_text(encoding="utf-8")
    html=replace_js_const(html,"META_KPIS",       meta_k)
    html=replace_js_const(html,"META_DAILY",       meta_d)
    html=replace_js_const(html,"META_DAILY_CAMPS", meta_dc)
    html=replace_js_const(html,"META_RAW_CAMP",    meta_raw_c)
    html=replace_js_const(html,"META_TABLES",      meta_t)
    html=replace_js_const(html,"META_BD",          meta_bd)
    html=replace_js_const(html,"PESQUISA",         pes if USAR_PESQUISA else False)
    if lpv_data is not None:
        html=replace_js_const(html,"LPV_DATA", lpv_data)
        # LPV_MODO: 'leads' para lançamentos de captação, 'vendas' para VSL/venda direta
        _lpv_modo = "leads"  # IP03 é captação
        html=re.sub(r"const LPV_MODO\s*=\s*[^;]+;", f"const LPV_MODO='{_lpv_modo}';", html, count=1)
    html=replace_js_const(html,"VENDAS_DATA", vendas_data if (USAR_VENDAS and vendas_data) else False)
    html=replace_js_const(html,"AC_DATA", ac_data if (USAR_AC and ac_data) else False)
    html=replace_js_const(html,"LCT_TERMOS", _LCT_TERMO_POR_LABEL)
    html=replace_js_const(html,"LANCAMENTO_CODS",  LANCAMENTO_CODS)
    html=replace_js_const(html,"LANCAMENTO_EM_CURSO", LANCAMENTO_EM_CURSO)
    html=replace_js_const(html,"MOSTRAR_VENDAS",  MOSTRAR_VENDAS)
    html=replace_js_const(html,"LCT_META_ONLY",   LCT_META_ONLY)
    html=replace_js_const(html,"LCT_LP",          LCT_LP)
    html=replace_js_const(html,"LCT_VERBA",       LCT_VERBA)
    html=replace_js_const(html,"LCT_COMPARA",     LCT_COMPARA)
    html=replace_js_const(html,"PESQ_COMPARA",    PESQ_COMPARA)
    html=replace_js_const(html,"LCT_TXCONV",      LCT_TXCONV)
    html=replace_js_const(html,"LCT_DISTRIB",     LCT_DISTRIB)
    html=replace_js_const(html,"DISTRIB",         distrib if distrib else False)
    html=replace_js_const(html,"AC_DATA_LCT",     AC_DATA_LCT)
    html=replace_js_const(html,"LEADS_META",      LEADS_META)
    html=replace_js_const(html,"QUALI",           quali or False)
    html=replace_js_const(html,"PESQUISA_LCT",    PESQUISA_LCT)
    html=replace_js_const(html,"CRIPUB",          cripub if (USAR_CRIPUB and cripub) else False)
    html=replace_js_const(html,"MOSTRAR_TUDO",    MOSTRAR_TUDO)
    html=replace_js_const(html,"HORA_GERACAO",     (datetime.now(_TZ_MADRID) if _TZ_MADRID is not None else datetime.now()).strftime("%d/%m %H:%M"))
    html=replace_js_const(html,"DATA_GERACAO",     hoje_madrid().strftime("%Y-%m-%d"))

    _cpl_bom   = globals().get("CPL_BOM",   globals().get("CPA_BOM",   5.0))
    _cpl_medio = globals().get("CPL_MEDIO", globals().get("CPA_MEDIO", 10.0))

    for k,v in [
        ("NOME_CLIENTE",   f"'{NOME_CLIENTE}'"),
        ("LOGO_LETRA",     f"'{LOGO_LETRA}'"),
        ("COR_ACENTO",     f"'{COR_ACENTO}'"),
        # Moeda
        ("MOEDA_SIMBOLO",  f"'{MOEDA_SIMBOLO}'"),
        ("MOEDA_COD",      f"'{MOEDA}'"),
        # Thresholds
        ("CPL_BOM",        str(_cpl_bom)),
        ("CPL_MEDIO",      str(_cpl_medio)),
        ("CTR_BOM",        str(CTR_BOM)),
        ("CTR_MEDIO",      str(CTR_MEDIO)),
        ("CR_BOM",         str(CR_BOM)),
        ("CR_MEDIO",       str(CR_MEDIO)),
        ("TX_CONV_BOM",    str(TX_CONV_BOM)),
        ("TX_CONV_MEDIO",  str(TX_CONV_MEDIO)),
        ("CPM_BOM",        str(CPM_BOM)),
        ("CPM_MEDIO",      str(CPM_MEDIO)),
        # Funil VSL (vendas)
        ("CPV_BOM",        str(CPV_BOM)),
        ("CPV_MEDIO",      str(CPV_MEDIO)),
        ("CHECKOUT_BOM",   str(CHECKOUT_BOM)),
        ("CHECKOUT_MEDIO", str(CHECKOUT_MEDIO)),
        ("TXLP_BOM",       str(TXLP_BOM)),
        ("TXLP_MEDIO",     str(TXLP_MEDIO)),
    ]:
        html=re.sub(rf"const {k}\s*=\s*[^;]+;", f"const {k}={v};", html, count=1)

    html=re.sub(r"\d{2}/\d{2}/\d{4} · via planilha", hoje_madrid().strftime("%d/%m/%Y")+" · via planilha", html)
    return html

# ══ MAIN ═══════════════════════════════════════════════
def main():
    print("="*60)
    print(f"Dashboard — {NOME_CLIENTE} / {chr(44).join(LANCAMENTO_CODS) or 'Todos'}")
    print(f"Moeda: {MOEDA} ({MOEDA_SIMBOLO})")
    print("="*60)
    img_dir=Path("imgs"); img_dir.mkdir(exist_ok=True)

    print("\n[META ADS]")
    df_meta=load_meta()
    for lb in LCT_AUTO:
        if not (df_meta["lct_codes"].apply(lambda c: lb in c) & (df_meta["spend"]>0)).any():
            print(f"  · {lb}: sem gasto ainda, botão oculto")
            for lst in (LANCAMENTO_CODS, LANCAMENTO_EM_CURSO):
                if lb in lst: lst.remove(lb)
            LEADS_CRM_ABA.pop(lb, None)
    df_meta=apply_crm_leads(df_meta)
    m_k=meta_kpis(df_meta)
    m_d=meta_daily(df_meta)
    m_dc=meta_daily_camps(df_meta)
    m_raw=meta_raw(df_meta)
    m_t=meta_tables(df_meta,img_dir)
    m_bd=meta_breakdowns(df_meta)
    _g0 = LANCAMENTO_CODS[0] if LANCAMENTO_CODS else "all"
    total_leads=m_k[_g0]["leads"]
    print(f"  ✓ {total_leads} leads Meta [{_g0}] | {MOEDA_SIMBOLO} {m_k[_g0]['spend']:,.2f} invest.")

    # ActiveCampaign (CRM) carregado ANTES da Pesquisa p/ que o "total de leads" da aba
    # Pesquisa use os leads REAIS do CRM (não os do Meta)
    ac_data=None
    if USAR_AC:
        try:
            df_ac=load_active_campaign()
            ac_data=build_ac_data(df_ac)
        except Exception as e:
            print(f"  ⚠ AC: {e}"); ac_data=None
    if ac_data and ac_data.get("total") is not None:
        total_leads = ac_data["total"]   # total real do CRM p/ a taxa de resposta da Pesquisa

    print("\n[PESQUISA]")
    if USAR_PESQUISA:
        df_pes=load_pesquisa()
        pes=pesquisa_process(df_pes, total_leads)
        print(f"  ✓ {pes['total']} respostas")
    else:
        pes=None
        print("  (desativada)")

    print("\n[COMPARAÇÃO LP]")
    _lpv_lancamento = globals().get("LPV_LANCAMENTO")
    if _lpv_lancamento:
        try:
            lpv_data = build_lpv_data(df_meta)
            lpv_list = lpv_data.get("order", [])
            for lv in lpv_list:
                t = lpv_data[lv]["totals"]
                print(f"  {lv}: {t['leads']} leads | CPL {MOEDA_SIMBOLO}{t['cpl']} | invest {MOEDA_SIMBOLO}{t['spend']:.2f}")
        except Exception as e:
            print(f"  ⚠ {e}"); lpv_data = None
    else:
        lpv_data = None
        print("  (desativada)")

    print("\n[VENDAS]")
    vendas_data = None
    if USAR_VENDAS:
        try:
            df_vendas = load_vendas()
            vendas_data = build_vendas_data(df_vendas, df_meta)
            t = vendas_data["totals"]
            print(f"  ✓ {t['vendas']} vendas | receita {MOEDA_SIMBOLO}{t['receita']:,.2f} | "
                  f"invest {MOEDA_SIMBOLO}{t['invest']:,.2f} | ROAS {t['roas']}x")
            for lp in vendas_data["lps"]:
                print(f"     {lp['n']}: {lp['vendas']} vendas | {MOEDA_SIMBOLO}{lp['receita']:,.2f} | ROAS {lp['roas']}x")
        except Exception as e:
            print(f"  ⚠ {e}"); vendas_data = None
    else:
        print("  (desativada)")

    print("\n[HTML]")
    if not Path(TEMPLATE_FILE).exists():
        print(f"  ERRO: {TEMPLATE_FILE} não encontrado"); return
    _df_cp = df_meta[~df_meta["sem_atrib"].fillna(False).astype(bool)] if "sem_atrib" in df_meta.columns else df_meta
    cripub=build_cripub(_df_cp,img_dir) if USAR_CRIPUB else None
    if cripub: print(f"  ✓ Criativos & Públicos: {len(cripub['ads'])} criativos | {len(cripub['adsets'])} públicos | {len(cripub['rows'])} linhas")
    distrib=build_distrib(df_meta,img_dir)
    if distrib: print(f"  ✓ Distribuição: {len(distrib['combos'])} veiculações | {len(distrib['rows'])} linhas")
    html=inject_all(TEMPLATE_FILE,m_k,m_d,m_dc,m_raw,m_t,m_bd,pes,lpv_data,vendas_data,ac_data,cripub,distrib,load_quali())
    Path(OUTPUT_FILE).write_text(html,encoding="utf-8")
    print(f"  ✓ {OUTPUT_FILE} ({len(html)//1024}KB)")

    data_json={
        "cliente":NOME_CLIENTE,"cor":COR_ACENTO,"letra":LOGO_LETRA,
        "lancamentos":LANCAMENTO_CODS,"moeda":MOEDA,"moeda_simbolo":MOEDA_SIMBOLO,
        "atualizado":hoje_madrid().strftime("%d/%m/%Y"),
        "kpis":{
            "spend":m_k[_g0].get("spend"),
            "leads":m_k[_g0].get("leads"),
            "cpl":m_k[_g0].get("cpl")
        }
    }
    Path("data.json").write_text(json.dumps(data_json,ensure_ascii=False,indent=2),encoding="utf-8")
    print(f"  ✓ data.json\n{'='*60}")

if __name__=="__main__":
    main()
    _limpar_thumbs()
