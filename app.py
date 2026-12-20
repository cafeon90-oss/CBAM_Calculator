"""
EU CBAM (Carbon Border Adjustment Mechanism) 한국 기업 영향 계산기
=====================================================================

목적:
  EU CBAM 본격 시행 (2026.1.1) 후 한국 주요 수출기업의 부담을 시뮬레이션하고,
  탄소감축 수단(CCS, DRI-H₂, EAF, RE100 등) 적용 시 회피 가능액을 계산.

핵심 수식 (IR 2025/2620):
  CBAM cost = (SEE − Free EU benchmark × CBAM factor) × EUA × import volume
  CBAM factor = 1 − Phase-in  (2026: 97.5% → 2034: 0%)

지표 정의:
  SEE     [tCO₂/t]     Specific Embedded Emissions
  Phase-in factor       2026: 2.5% → 2034: 100% — benchmark분 무상할당 공제의 축소율
  Free benchmark         EU 무상할당 벤치마크 (sector·공정별 상이)
  EUA                    EU Emissions Allowance 가격 (€/tCO₂)

데이터 소스:
  - EU Regulation (EU) 2023/956  (CBAM 본법)
  - EU IR 2023/1773              (전이기간 시행령)
  - EU IR 2025/2621              (Annex I default values, Annex II 전력 EF)
  - 대한상의 SGI Brief 22 (2024) 철강 영향
  - KOTRA 공급망 인사이트 (CBAM)
  - POSCO Climate Risk 2025
  - InfluenceMap (2024) 한·일 철강 CBAM
  - ICAP, Sandbag, EEX, ICE EUA Futures
  - IEA, IEAGHG, NETL, World Steel Association

자매 도구: https://github.com/cafeon90-oss/CCUS_benchmark
실행:    streamlit run app.py
"""

import json
import math
import os
from datetime import datetime, date
from pathlib import Path

import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st
import base64
from html import escape as html_escape

# ───────────────────────────────────────────────────────────────────────
# 자매 도구 (CCUS Benchmark)와의 데이터 연계 — Single Source of Truth
# 자매 repo의 ccus_metrics.json fetch + helper 함수 모두 이 모듈에서 제공
# 두 도구가 같은 loader.py 사용 → 자매 도구 갱신 시 한 곳만 수정
# ───────────────────────────────────────────────────────────────────────
import see_steel as ss
from reference_values import rv, meta as rv_meta, STATUS as RV_STATUS, VALUES as RV_VALUES, status_label
import reg_alerts
from ccus_metrics_loader import (
    load_ccus_metrics as _load_ccus_metrics_raw,
    get_tech_data,
    list_techs_by_trl,
    techs_for_capacity,
)

# ======================================================================
# 페이지 설정 + 라이트 테마 CSS
# ======================================================================
st.set_page_config(
    page_title="EU CBAM 영향 계산기",
    page_icon="🌍",
    layout="wide",
    initial_sidebar_state="auto",   # 데스크톱은 펼침, 모바일은 접힘
)

st.markdown(
    """
<style>
    @import url("https://cdn.jsdelivr.net/gh/orioncactus/pretendard@v1.3.9/dist/web/variable/pretendardvariable-dynamic-subset.min.css");

    /* ─────────────────────────────────────────────────
       라이트 테마 — 보고서형 (남색 단일 강조, 흰 카드, 얇은 테두리)
       ───────────────────────────────────────────────── */
    :root {
        --bg: #F6F7F9; --surface: #FFFFFF; --border: #E2E6EC; --border-strong: #CBD2DC;
        --text: #111827; --text2: #374151; --text3: #6B7280;
        --primary: #1F3A8A; --primary-soft: #EEF2FB;
        --good: #15803D; --warn: #B45309; --bad: #B91C1C;
    }
    html, body, .stApp, p, li, label, input, textarea, button, h1, h2, h3, h4, h5, h6,
    [data-testid="stMarkdownContainer"], [data-testid="stMetricValue"], [data-testid="stMetricLabel"],
    [data-baseweb="select"] div, [data-baseweb="tab"] {
        font-family: "Pretendard Variable", Pretendard, -apple-system, BlinkMacSystemFont,
                     "Malgun Gothic", "Apple SD Gothic Neo", sans-serif !important;
    }
    /* 아이콘 글꼴은 그대로 둔다 (펼침 화살표 등) */
    [data-testid="stIconMaterial"], span[class*="material-symbols"], .material-icons {
        font-family: "Material Symbols Rounded" !important;
    }
    .stApp, [data-testid="stAppViewContainer"], [data-testid="stMain"] { background: var(--bg) !important; }
    body, .stMarkdown, .stMarkdown p, .stMarkdown li { color: var(--text2); font-weight: 500; }
    header[data-testid="stHeader"] { background: var(--bg) !important; }
    [data-testid="stDecoration"] { display: none !important; }
    .main .block-container, [data-testid="stMainBlockContainer"] { padding-top: 3.6rem !important; max-width: 1400px; }

    h1, h2, h3, h4, h5 { color: var(--text) !important; letter-spacing: -0.01em; }
    h2, h3 { font-weight: 800 !important; }
    h4, h5 { font-weight: 700 !important; }
    [data-testid="stHeadingWithActionElements"] h3 { font-size: 1.25rem !important; margin-top: 0.4rem; }
    hr { border-color: var(--border) !important; }

    /* 사이드바 */
    section[data-testid="stSidebar"] { background: var(--surface) !important; border-right: 1px solid var(--border); }
    section[data-testid="stSidebar"] [data-testid="stExpander"] { border: 1px solid var(--border) !important; background: var(--surface); }
    section[data-testid="stSidebar"] [data-testid="stExpander"] summary p { font-weight: 700 !important; color: var(--text) !important; font-size: 0.92rem; }
    .sidebar-brand { font-size: 0.78rem; color: var(--text3); letter-spacing: 0.02em; margin: 2px 0 10px; }
    .sidebar-brand b { color: var(--text); font-weight: 800; font-size: 0.95rem; letter-spacing: -0.01em; }
    @media (min-width: 768px) {
        section[data-testid="stSidebar"] { min-width: 360px !important; width: 360px !important; }
        section[data-testid="stSidebar"] > div { min-width: 360px !important; }
    }

    /* 헤더 */
    .app-header { border-bottom: 1px solid var(--border); padding-bottom: 14px; margin-bottom: 14px; }
    .app-title { font-size: 1.7rem; font-weight: 800; color: var(--text); letter-spacing: -0.02em; line-height: 1.25; }
    .app-sub { font-size: 0.86rem; color: var(--text3); margin-top: 4px; }
    .app-sub a { color: var(--primary); text-decoration: none; font-weight: 600; }
    .app-meta { display: flex; flex-wrap: wrap; gap: 6px; margin-top: 10px; }
    .app-meta span { font-size: 0.74rem; color: var(--text2); background: var(--surface);
                     border: 1px solid var(--border); border-radius: 999px; padding: 2px 10px; }
    .app-meta .reg-chip a { color: var(--text2); text-decoration: none; }
    .app-meta .reg-chip.warn { background: #FEF3E2; border-color: #F5D7A8; }
    .app-meta .reg-chip.warn a { color: var(--warn); font-weight: 700; }

    /* 규정 변경 알림 (reg_tracker) */
    .reg-box code { font-size: 0.8rem; background: #F1F3F6; padding: 1px 5px; border-radius: 4px; }
    .reg-item { display: flex; gap: 12px; align-items: flex-start; padding: 10px 0 2px; border-top: 1px solid var(--border); margin-top: 10px; }
    .reg-item a { color: var(--text); font-weight: 700; text-decoration: none; }
    .reg-item a:hover { color: var(--primary); text-decoration: underline; }
    .reg-imp { flex: none; white-space: nowrap; font-size: 0.72rem; font-weight: 800; padding: 2px 9px; margin-top: 2px;
               border-radius: 999px; background: #F1F3F6; color: var(--text3); }
    .reg-imp.bad { background: #FDECEC; color: var(--bad); }
    .reg-imp.warn { background: #FEF3E2; color: var(--warn); }
    .reg-head { font-size: 0.88rem; color: var(--text2); margin-top: 2px; }
    .reg-loc { font-size: 0.78rem; color: var(--text3); margin-top: 2px; }

    /* 탭 — 밑줄형, 남색 */
    div[data-baseweb="tab-list"] { gap: 6px !important; border-bottom: 1px solid var(--border); overflow-x: auto; flex-wrap: nowrap; }
    div[data-baseweb="tab-list"] button { flex-shrink: 0; padding: 10px 14px !important; }
    div[data-baseweb="tab-list"] button p { font-size: 0.95rem !important; font-weight: 600 !important; color: var(--text3) !important; }
    div[data-baseweb="tab-list"] button[aria-selected="true"] p { color: var(--primary) !important; font-weight: 800 !important; }
    div[data-baseweb="tab-highlight"] { background-color: var(--primary) !important; height: 3px !important; }
    /* 자료 탭 안의 작은 탭 */
    div[data-baseweb="tab-panel"] div[data-baseweb="tab-list"] button p { font-size: 0.86rem !important; }

    /* KPI 카드 */
    div[data-testid="stMetric"] { background: var(--surface); border: 1px solid var(--border); border-radius: 10px;
                                  padding: 14px 16px; box-shadow: 0 1px 2px rgba(17,24,39,0.04); }
    div[data-testid="stMetricLabel"] p { font-size: 0.8rem !important; color: var(--text3) !important; font-weight: 600 !important; }
    div[data-testid="stMetricValue"] { font-size: 1.3rem !important; font-weight: 800 !important; color: var(--text) !important;
                                       letter-spacing: -0.02em; font-variant-numeric: tabular-nums; }
    div[data-testid="stMetricValue"] div, div[data-testid="stMetricValue"] p {
        white-space: normal !important; overflow: visible !important; text-overflow: clip !important; line-height: 1.25; }
    div[data-testid="stMetricDelta"] { font-size: 0.76rem !important; }
    div[data-testid="stMetricDelta"] svg { display: none; }

    /* 요약 박스 */
    .insight-box { background: var(--surface); border: 1px solid var(--border); border-left: 4px solid var(--primary);
                   border-radius: 8px; padding: 12px 16px; margin: 6px 0 14px; color: var(--text2);
                   font-size: 0.92rem; line-height: 1.65; }
    .insight-box strong { color: var(--text); font-weight: 800; }
    .insight-box.good { border-left-color: var(--good); }
    .insight-box.warn { border-left-color: var(--warn); }
    .insight-box.bad  { border-left-color: var(--bad); }
    .insight-box .good { color: var(--good); font-weight: 700; }
    .insight-box .warn { color: var(--warn); font-weight: 700; }
    .insight-box .bad  { color: var(--bad); font-weight: 700; }

    .sister-card { background: var(--surface); border: 1px solid var(--border); border-left: 4px solid #4338CA;
                   border-radius: 8px; padding: 13px 16px; margin: 10px 0; font-size: 0.9rem; color: var(--text2); line-height: 1.6; }
    .sister-card a { color: #4338CA; text-decoration: none; font-weight: 700; }
    .sister-card h4 { color: var(--text) !important; }

    /* 표·펼침·캡션 */
    div[data-testid="stDataFrame"] { border: 1px solid var(--border); border-radius: 8px; overflow: hidden; background: var(--surface); }
    div[data-testid="stExpander"] { background: var(--surface); border: 1px solid var(--border) !important; border-radius: 8px !important; }
    div[data-testid="stExpander"] summary p { font-weight: 600; color: var(--text2); }
    [data-testid="stCaptionContainer"], .stCaption { color: var(--text3) !important; }
    div[data-testid="stPlotlyChart"] { background: var(--surface); border: 1px solid var(--border); border-radius: 10px; padding: 6px; }

    /* 그래프 정적화 — 모바일 터치 줌 차단 */
    .js-plotly-plot, .plotly, .plot-container, .main-svg,
    div[data-testid="stPlotlyChart"], div[data-testid="stPlotlyChart"] * {
        touch-action: pan-y !important; -ms-touch-action: pan-y !important;
        -webkit-user-select: none !important; user-select: none !important;
        -webkit-tap-highlight-color: transparent !important;
    }
    .js-plotly-plot .plotly svg, .js-plotly-plot .main-svg .draglayer,
    .js-plotly-plot .main-svg .nsewdrag, .js-plotly-plot .main-svg .cursor-pointer { pointer-events: none !important; }
    .js-plotly-plot .plotly .modebar, .js-plotly-plot .plotly .modebar-container,
    .js-plotly-plot .plotly .hoverlayer, .js-plotly-plot .plotly .hovertext { display: none !important; }
    .js-plotly-plot * { cursor: default !important; }
    .js-plotly-plot { -webkit-touch-callout: none !important; }

    /* 푸터 */
    .footer-card { background: var(--surface); border: 1px solid var(--border); border-radius: 10px;
                   padding: 18px 22px; margin: 28px 0 8px 0; }

    @media (max-width: 640px) {
        .app-title { font-size: 1.3rem; }
        div[data-testid="stMetricValue"] { font-size: 1.1rem !important; }
        div[data-baseweb="tab-list"] button { padding: 8px 9px !important; }
        div[data-baseweb="tab-list"] button p { font-size: 0.85rem !important; }
        .insight-box { font-size: 0.85rem; }
    }
</style>
""",
    unsafe_allow_html=True,
)

# ======================================================================
# Plotly 정적화 config (모든 차트 공통)
# ======================================================================
# ─────────────────────────────────────────────────
# 색상 팔레트 — 라이트 보고서형 (남색 단일 강조)
# ─────────────────────────────────────────────────
C_BG       = "#FFFFFF"   # 차트 배경 (흰 카드)
C_PAGE     = "#F6F7F9"   # 페이지 배경
C_CARD     = "#FFFFFF"   # 카드 배경
C_PRIMARY  = "#1F3A8A"   # 주 강조 (남색)
C_ACCENT   = "#64748B"   # 보조 (슬레이트)
C_GOOD     = "#15803D"   # 좋음
C_WARN     = "#B45309"   # 주의
C_BAD      = "#B91C1C"   # 나쁨
C_HIGH     = "#B45309"   # 강조선
C_TEXT     = "#111827"   # 본문 제목
C_TEXT2    = "#374151"   # 본문
C_TEXT3    = "#6B7280"   # 보조 글자
C_TEXT4    = "#9CA3AF"   # 흐린 글자
C_BORDER   = "#E2E6EC"   # 테두리
C_GRID     = "#EDF0F4"   # 차트 격자
C_MUTED    = C_TEXT4
PLOTLY_TEMPLATE = "plotly_white"
FONT_FAMILY = "Pretendard Variable, Pretendard, -apple-system, Malgun Gothic, sans-serif"

PLOTLY_CONFIG = {
    "displayModeBar": False,
    "scrollZoom": False,
    "doubleClick": False,
    "showTips": False,
    "displaylogo": False,
    "staticPlot": True,                  # 핵심 정적 모드
    "showAxisDragHandles": False,
    "showAxisRangeEntryBoxes": False,
    "responsive": True,
    "editable": False,
    "modeBarButtonsToRemove": [
        "zoom2d", "pan2d", "select2d", "lasso2d",
        "zoomIn2d", "zoomOut2d", "autoScale2d", "resetScale2d",
        "hoverClosestCartesian", "hoverCompareCartesian",
        "toggleSpikelines", "toImage",
    ],
}


def lock_static(fig):
    """차트 정적 잠금 + 라이트 테마 글꼴·색 통일.
    모든 fig 직전에 호출."""
    # 기본 layout 갱신 — title은 강제로 건드리지 않음
    # (title.text가 None인 fig에 title.font를 강제하면 빈 객체로 그려져 'undefined' 노출)
    fig.update_layout(
        dragmode=False,
        hovermode=False,
        clickmode="none",
        font=dict(color=C_TEXT2, family=FONT_FAMILY, size=12),
        legend=dict(font=dict(color=C_TEXT2, size=11)),
        paper_bgcolor=C_BG,
        plot_bgcolor=C_BG,
    )
    # title은 이미 텍스트가 있는 경우만 폰트 색상 적용
    existing_title = fig.layout.title
    if existing_title is not None and existing_title.text:
        fig.update_layout(title=dict(text=existing_title.text,
                                     font=dict(color=C_TEXT, size=14)))
    else:
        # 명시적으로 title 비활성화 (Plotly 일부 버전에서 빈 title이 'undefined'로 렌더되는 케이스 차단)
        fig.update_layout(title=dict(text=""))
    # 축 라벨/눈금/그리드
    axis_style = dict(
        color=C_TEXT2,
        tickfont=dict(color=C_TEXT3, size=11),
        title_font=dict(color=C_TEXT2, size=12),
        gridcolor=C_GRID,
        linecolor=C_BORDER,
        zerolinecolor=C_BORDER,
        fixedrange=True,
    )
    fig.update_xaxes(**axis_style)
    fig.update_yaxes(**axis_style)
    return fig

# 지역 색상 코딩
REGION_COLORS = {
    "US":  "🟦",
    "EU":  "🟨",
    "UK":  "🟪",
    "KR":  "🟧",
    "ANY": "⚪",
    "GLOBAL": "🌍",
}

def region_icon(key: str) -> str:
    return REGION_COLORS.get(key.upper(), "⚪")


# ======================================================================
# 자매 CCUS 도구 연계 (Phase 2 — 현재는 stub + placeholder)
# ======================================================================
CCUS_APP_URL = "https://ccusbenchmark-rcuf9appppppppykmyeca8nwgk.streamlit.app/"   # 사용자 노출용 (라이브 앱)
CCUS_REPO_URL = "https://github.com/cafeon90-oss/CCUS_benchmark"                       # GitHub repo
CCUS_JSON_URL = ("https://raw.githubusercontent.com/cafeon90-oss/CCUS_benchmark/"
                  "main/data/ccus_metrics.json")                                         # loader 내부 사용 (참조용)

# ─────────────────────────────────────────────
# CBAM-specific sector → CCUS 기술 적합도 매핑
# (자매 도구 schema 1.0의 키 기준: MEA_baseline, MHI_KS21, ...)
# 본 도구에서만 유지 (CBAM-specific 정보 — loader.py에 없음)
# ─────────────────────────────────────────────
CCUS_SECTOR_FIT = {
    # 철강 BF-BOF (CO₂ 25~30%, retrofit 어려움)
    "steel_BF_BOF":   ["MHI_KS21", "Cansolv_DC103", "Aker_S26",
                        "CaL", "MEA_baseline"],
    # 철강 EAF (CO₂ 5~10%, 저농도)
    "steel_EAF":      ["TSA_Solid", "Biphasic_DMX", "MEA_baseline"],
    # 시멘트 (calcination CO₂, CaL 자연 통합)
    "cement":         ["CaL", "Aker_S26", "MHI_KS21",
                        "MEA_baseline"],
    # 알루미늄 (anode CO₂ + 전력 grid)
    "aluminum":       ["MEA_baseline", "Cansolv_DC103", "Biphasic_DMX"],
    # 비료 NH₃ (고농도 부생 CO₂)
    "fertilizer_NH3": ["MEA_baseline", "K2CO3_KIERSOL", "Cansolv_DC103"],
    # 수소 SMR (PSA off-gas 고농도)
    "hydrogen_SMR":   ["VPSA_Syngas", "MEA_baseline", "Cansolv_DC103", "Biphasic_DMX",
                        "K2CO3_KIERSOL", "MHI_KS21"],
    # 발전 (CO₂ 12~15%, 표준)
    "power":          ["MHI_KS21", "Cansolv_DC103", "Aker_S26",
                        "CaL", "MEA_baseline"],
}

# CBAM 업종 → CCUS 벤치마크의 배출원 업종 키. CCUS JSON에 applicable_sectors가 있는 기술
# (예: VPSA_Syngas = 고압 합성가스 전용, "h2_smr")은 맞는 업종에서만 비교에 넣는다.
CBAM_TO_CCUS_SOURCE = {
    "steel_BF_BOF": "steel_bf", "steel_EAF": None, "cement": "cement",
    "aluminum": None, "fertilizer_NH3": "h2_smr", "hydrogen_SMR": "h2_smr",
    "power": "power_subc",
}


def ccus_tech_applies(tdata: dict, ccus_sector: str) -> bool:
    """CCUS 기술이 이 CBAM 업종에 적용 가능한지 (applicable_sectors가 없으면 전 업종)."""
    allowed = tdata.get("applicable_sectors")
    if not allowed:
        return True
    return CBAM_TO_CCUS_SOURCE.get(ccus_sector) in allowed


# ─────────────────────────────────────────────
# CCS 비용 — 자매 CCUS 벤치마크(evaluate_tech·calc_COCA)와 같은 계산.
# JSON의 CAPEX는 NOAK·2018년 달러·발전소·3.7 Mt/yr 기준값이라 업종·retrofit·규모·성숙도 보정을 여기서 한다.
# 계수를 바꿀 때는 CCUS_benchmark app.py의 같은 상수(SOURCE_SECTORS·PROJECT_SCENARIOS·FOAK_MULT 등)도 함께.
# ─────────────────────────────────────────────
CCS_COST = {
    "cpi_factor": 130.5 / 100.0,    # US CPI 2026 ÷ 2018 (CCUS 비용 기준 연도 기본값 2026)
    "location_factor": 1.00,        # 한국 건설비 계수 (미국 걸프 = 1.00, CCUS 가정)
    "ref_capture_t_yr": 3.7e6,      # NETL B12B 기준 규모
    "scale_exp": 0.65,              # CAPEX 규모 지수 — 계열 안에서만
    "multi_train_exp": 0.9,         # 계열 n개 총비용 = 1계열 × n^0.9
    "min_scale_t_yr": 1e4,          # 규모 보정 하한 (CCUS 입력 하한 0.01 Mt/yr)
    "srd_per_decade": 0.10,         # 규모 10배 → 재생 열 +10% (IEAGHG 2013/04)
    "we_comp_per_decade": 0.06,     # 규모 10배 → 압축 전력 −6%
    "clip": (0.85, 1.20),
    "p_final_bar": 152.0,           # 저장용 압축 최종 압력
    "p_ref_bar": 1.8,
    "boiler_eff": 0.85,             # 가스 보일러 (연료 → 증기)
    "steam_om_usd_gj": 0.5,
}
# CBAM 업종(ccus_sector) → (CAPEX 업종 계수, 재생 열 업종 계수, 프로젝트 유형 계수)
# = CCUS SOURCE_SECTORS(steel_bf·cement·h2_smr·power_subc) × PROJECT_SCENARIOS(기존 공장 retrofit: 산업 1.20, 발전 1.00).
# 전기로·알루미늄은 CCUS에 해당 업종이 없어 발전 기준 계수를 씀
CCS_SECTOR_COST = {
    "steel_BF_BOF":   (1.25, 0.90, 1.20),
    "steel_EAF":      (1.00, 1.00, 1.20),
    "cement":         (1.20, 0.95, 1.20),
    "aluminum":       (1.00, 1.00, 1.20),
    "fertilizer_NH3": (0.90, 0.80, 1.20),
    "hydrogen_SMR":   (0.90, 0.80, 1.20),
    "power":          (1.00, 1.00, 1.00),
}


def ccs_steam_price_usd_gj(gas_usd_gj: float) -> float:
    """재생 증기 단가 [USD/GJ] = 가스 단가 ÷ 보일러 효율 + O&M (CCUS default_heat_price와 같음)."""
    return gas_usd_gj / CCS_COST["boiler_eff"] + CCS_COST["steam_om_usd_gj"]


def ccs_unit_cost(tdata: dict, ccus_sector: str, plant_capture_t_yr: float,
                  foak_mult: float = 1.0, elec_usd_mwh: float = 133.0,
                  steam_usd_gj: float = 19.1, discount: float = 0.08,
                  lifetime: int = 25) -> dict:
    """CCUS JSON 기술 하나의 포집 톤당 비용 (자매 CCUS 도구와 같은 식).

    CAPEX [USD/(t/yr)] = JSON(NOAK) × CPI × 업종 × 지역 × FOAK × 프로젝트 유형
                         × (3.7 Mt ÷ 계열당 규모)^0.35 × 계열 수^(0.9−1)
    OPEX [USD/t] = 용매·기타 + 전력(We × 전기 단가) + 재생 증기(SRD × 업종·규모 보정 × 증기 단가)
    LCOC = CAPEX × CRF(discount, lifetime) + OPEX
    plant_capture_t_yr는 사업장 전체 포집량 — 규모의 경제는 설비 크기로 정해짐.
    """
    m = CCS_COST
    capex_mult, srd_mult, proj_mult = CCS_SECTOR_COST.get(ccus_sector, (1.0, 1.0, 1.20))
    eco = tdata.get("economics", {})
    perf = tdata.get("performance", {})
    en = tdata.get("energy_components_GJe_per_tCO2", {})
    ref = m["ref_capture_t_yr"]
    cap = max(plant_capture_t_yr, m["min_scale_t_yr"])

    max_train = (tdata.get("operations", {}).get("max_train_mt_yr") or ref / 1e6) * 1e6
    n_trains = 1 if cap <= max_train else int(math.ceil(cap / max_train - 1e-9))
    base = (eco.get("CAPEX_USD_per_tCO2_yr", 0.0) * m["cpi_factor"] * capex_mult
            * m["location_factor"] * foak_mult * proj_mult)
    capex = (base * (ref / (cap / n_trains)) ** (1 - m["scale_exp"])
             * n_trains ** (m["multi_train_exp"] - 1))

    lo, hi = m["clip"]
    decades = math.log10(cap / ref)
    srd = (perf.get("SRD_GJ_per_tCO2", 0.0) * srd_mult
           * min(max(1 + m["srd_per_decade"] * decades, lo), hi))
    p_regen = perf.get("p_regen_bar") or m["p_ref_bar"]
    p_factor = max(math.log(m["p_final_bar"] / p_regen)
                   / math.log(m["p_final_bar"] / m["p_ref_bar"]), 0.3)
    we_comp = (en.get("We_comp", 0.0) * p_factor
               * min(max(1 - m["we_comp_per_decade"] * decades, lo), hi))
    we_elec = en.get("We_pump", 0.0) + we_comp + en.get("We_chill", 0.0) + en.get("We_aux", 0.0)

    elec_cost = we_elec * 277.78 / 1000 * elec_usd_mwh     # GJe → MWh
    steam_cost = srd * steam_usd_gj
    opex = (eco.get("OPEX_solvent_USD_per_tCO2", 0.0) + eco.get("OPEX_other_USD_per_tCO2", 0.0)
            + elec_cost + steam_cost)
    crf = discount * (1 + discount) ** lifetime / ((1 + discount) ** lifetime - 1)
    return {
        "capex_per_tpy": capex,
        "annual_capex": capex * crf,
        "elec_cost": elec_cost,
        "steam_cost": steam_cost,
        "opex": opex,
        "lcoc": capex * crf + opex,
        "n_trains": n_trains,
    }


# ─────────────────────────────────────────────
# CCUS Metrics — 자매 도구 ccus_metrics_loader 사용 (Phase 2)
# loader는 자매 도구가 master, 본 도구도 같은 파일 mirror
# 자매 도구 갱신 시 양쪽 push 필요 (Single Source of Truth 원칙)
# ─────────────────────────────────────────────

# 본 도구의 wrapper — load_ccus_metrics는 loader가 정의 (24h 캐시 포함)
# 본 도구는 (data, mode) tuple 형식을 기대하지만, loader는 dict만 반환
# → wrapper로 mode 정보(live/fallback) 추가
def load_ccus_metrics():
    """자매 도구 loader.py의 fetch 함수 wrapper.
    loader.py가 (a) GitHub raw fetch, (b) 24h 캐시, (c) fallback 모두 처리.
    본 도구는 mode flag만 추가로 반환.

    Returns: (metrics_dict, mode_str)
    mode: 'live' (정상 fetch) / 'fallback' (네트워크 실패 시 stub)
    """
    data = _load_ccus_metrics_raw()
    is_fallback = (
        "fallback" in str(data.get("schema_version", "")).lower()
        or "_fallback_warning" in data
    )
    mode = "fallback" if is_fallback else "live"
    return data, mode


# ─────────────────────────────────────────────
# loader.py에 없는 본 도구 전용 thin wrapper
# (CAPEX·OPEX는 JSON 원값을 그대로 쓰지 말고 ccs_unit_cost로 보정해서 씀)
# ─────────────────────────────────────────────

def get_tech_capture_rate(metrics: dict, tech_key: str) -> float:
    """기본 capture_rate 반환 (default 0.90)."""
    return get_tech_data(metrics, tech_key).get(
        "performance", {}).get("capture_rate_default", 0.90)


# ======================================================================
# EUA 가격 자동 fetch (GitHub Actions로 주 1회 갱신되는 JSON 사용)
# ======================================================================
EUA_JSON_LOCAL = Path(__file__).parent / "data" / "eua_price.json"
CBAM_NEWS_LOCAL = Path(__file__).parent / "data" / "cbam_news.json"
USAGE_MD_LOCAL = Path(__file__).parent / "USAGE.md"
USAGE_SVG_LOCAL = Path(__file__).parent / "cbam_mechanism.svg"


@st.cache_data(ttl=3600)
def load_usage_md():
    """USAGE.md 파일 로드. 실패 시 fallback 안내."""
    try:
        if USAGE_MD_LOCAL.exists():
            return USAGE_MD_LOCAL.read_text(encoding="utf-8"), "auto"
    except Exception:
        pass
    return "(USAGE.md를 불러올 수 없습니다.)", "fallback"


@st.cache_data(ttl=3600)
def load_usage_svg():
    """cbam_mechanism.svg 파일 로드."""
    try:
        if USAGE_SVG_LOCAL.exists():
            return USAGE_SVG_LOCAL.read_text(encoding="utf-8"), "auto"
    except Exception:
        pass
    return None, "fallback"

@st.cache_data(ttl=86400)
def load_eua_price():
    """data/eua_price.json에서 최신 EUA 가격 로드. 실패 시 fallback."""
    try:
        if EUA_JSON_LOCAL.exists():
            data = json.loads(EUA_JSON_LOCAL.read_text(encoding="utf-8"))
            return float(data.get("price_eur_per_tco2", rv("param.eua_fallback"))), data.get("date", "n/a"), "auto"
    except Exception:
        pass
    return rv("param.eua_fallback"), "fallback", "fallback"


@st.cache_data(ttl=3600)   # 1시간 캐시 (월 1회 갱신이지만 새로고침 시 빠르게 보이게)
def load_cbam_news():
    """data/cbam_news.json에서 최신 EU CBAM 뉴스 로드. GitHub Actions 월 1회 갱신."""
    try:
        if CBAM_NEWS_LOCAL.exists():
            data = json.loads(CBAM_NEWS_LOCAL.read_text(encoding="utf-8"))
            items = sorted(
                data.get("items", []),
                key=lambda x: x.get("date", ""),
                reverse=True,
            )
            return items, data.get("last_updated", "n/a"), "auto"
    except Exception:
        pass
    return [], "fallback", "fallback"


# 카테고리별 표시 색상 + 이모지
NEWS_CATEGORY_META = {
    "milestone":   {"emoji": "🚀", "label": "이정표",  "color": "#1F3A8A"},
    "regulation":  {"emoji": "⚖️", "label": "규제",   "color": "#B45309"},
    "guidance":    {"emoji": "📘", "label": "가이드", "color": "#4338CA"},
    "notice":      {"emoji": "📢", "label": "공지",   "color": "#15803D"},
    "proposal":    {"emoji": "💡", "label": "제안",   "color": "#0E7490"},
    "negotiation": {"emoji": "🗳️", "label": "협상",   "color": "#64748B"},
    "other":       {"emoji": "📰", "label": "기타",   "color": "#6B7280"},
}

NEWS_IMPORTANCE_BADGE = {
    "high":   {"label": "⚠️ 중요",  "bg": "#FEF2F2", "fg": "#B91C1C"},
    "medium": {"label": "○ 보통",  "bg": "#E2E6EC", "fg": "#6B7280"},
    "low":    {"label": "·",       "bg": "#E2E6EC", "fg": "#6B7280"},
}


def _hex_to_rgba(hex_color: str, alpha: float) -> str:
    """#RRGGBB → rgba(r,g,b,a). Streamlit HTML sanitizer가 #RRGGBBAA 표기를
    잘못 파싱하는 문제 회피."""
    h = hex_color.lstrip("#")
    if len(h) != 6:
        return f"rgba(79,195,247,{alpha})"
    r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    return f"rgba({r},{g},{b},{alpha})"


def render_news_card(item: dict, compact: bool = False) -> str:
    """뉴스 카드 HTML 렌더링. Streamlit st.markdown 호환을 위해 단일 라인 HTML."""
    cat = item.get("category", "other")
    cat_meta = NEWS_CATEGORY_META.get(cat, NEWS_CATEGORY_META["other"])
    importance = item.get("importance", "medium")
    imp_meta = NEWS_IMPORTANCE_BADGE.get(importance, NEWS_IMPORTANCE_BADGE["medium"])
    color = cat_meta["color"]
    color_bg = _hex_to_rgba(color, 0.13)
    # 자동 수집 항목(외부 RSS)도 들어오므로 HTML에 넣기 전에 escape
    title = html_escape(item.get("title_ko") or item.get("title_en", "(제목 없음)"))
    summary = html_escape(item.get("summary_ko") or item.get("title_en", ""))
    date = html_escape(item.get("date", ""))
    url = html_escape(item.get("url", "#"))
    src = html_escape(item.get("source", ""))
    cat_label = cat_meta["label"]
    cat_emoji = cat_meta["emoji"]

    if compact:
        return (
            '<div style="border-left:2px solid ' + color + ';padding:10px 14px;'
            'margin:6px 0;background:#FFFFFF;border-radius:0 6px 6px 0;">'
            '<div style="font-size:0.72rem;color:#6B7280;margin-bottom:4px;">'
            + cat_emoji + ' ' + date + ' · ' + cat_label + '</div>'
            '<div style="font-size:0.88rem;color:#111827;font-weight:500;'
            'margin-bottom:6px;line-height:1.4;">' + title + '</div>'
            '<a href="' + url + '" target="_blank" style="color:' + color + ';'
            'text-decoration:none;font-size:0.76rem;">원문 보기 ↗</a>'
            '</div>'
        )

    return (
        '<div style="border-left:3px solid ' + color + ';padding:14px 18px;'
        'margin:10px 0;background:#FFFFFF;border:1px solid #E2E6EC;'
        'border-left-width:3px;border-radius:0 8px 8px 0;">'
        # 메타 행
        '<div style="display:flex;align-items:center;gap:10px;'
        'margin-bottom:8px;flex-wrap:wrap;">'
        '<span style="background:' + color_bg + ';color:' + color + ';'
        'font-size:0.72rem;padding:2px 8px;border-radius:4px;font-weight:500;">'
        + cat_emoji + ' ' + cat_label + '</span>'
        '<span style="color:#6B7280;font-size:0.78rem;">' + date + '</span>'
        '<span style="color:#6B7280;font-size:0.74rem;">· ' + src + '</span>'
        '<span style="margin-left:auto;background:' + imp_meta['bg'] + ';'
        'color:' + imp_meta['fg'] + ';font-size:0.7rem;padding:2px 8px;'
        'border-radius:4px;">' + imp_meta['label'] + '</span>'
        '</div>'
        # 제목
        '<div style="font-size:0.96rem;color:#111827;font-weight:500;'
        'margin-bottom:8px;line-height:1.4;">' + title + '</div>'
        # 요약
        '<div style="color:#374151;font-size:0.86rem;line-height:1.65;'
        'margin-bottom:10px;">' + summary + '</div>'
        # 원문 링크
        '<a href="' + url + '" target="_blank" style="color:' + color + ';'
        'text-decoration:none;font-size:0.82rem;font-weight:500;">'
        '원문 보기 ↗</a>'
        '</div>'
    )


# ======================================================================
# 헬퍼 함수
# ======================================================================
def fmt_krw_amt(krw: float, sign: bool = False) -> str:
    """억원/조원 자동 단위. sign=True면 부호 포함."""
    if abs(krw) >= 1e12:
        val, prec, unit = krw / 1e12, 2, "조원"
    else:
        val = krw / 1e8
        prec = 0 if abs(val) >= 100 else 1
        unit = "억원"
    s = f"{val:+,.{prec}f}" if sign else f"{val:,.{prec}f}"
    return f"{s}{unit}"


def fmt_eur(eur: float, per_t: bool = False) -> str:
    if per_t:
        return f"€{eur:,.1f}/t"
    if abs(eur) >= 1e9:
        return f"€{eur/1e9:,.2f}B"
    if abs(eur) >= 1e6:
        return f"€{eur/1e6:,.2f}M"
    return f"€{eur:,.0f}"


def tip(term: str, label: str = None) -> str:
    """약어에 hover 툴팁 적용 (HTML abbr)."""
    desc = TOOLTIPS.get(term, "")
    text = label or term
    return (f'<abbr title="{desc}" '
            f'style="text-decoration:underline dotted;cursor:help;">{text}</abbr>')


# ======================================================================
# CBAM 핵심 상수 (EU Regulation 2023/956 + IR 2025/2621)
# ======================================================================
# Phase-in factor — benchmark분 무상할당 공제가 줄어드는 비율 (= 1 − CBAM factor), 2026~2034
PHASE_IN_FACTORS = {
    2023: 0.0,    2024: 0.0,    2025: 0.0,
    2026: 0.025,  2027: 0.05,   2028: 0.10,
    2029: 0.225,  2030: 0.485,  2031: 0.61,
    2032: 0.735,  2033: 0.86,   2034: 1.00,
}

# 2026-07-17 집행위 ETS 개편안 COM(2026) 616 (제안 단계·미확정)의 CBAM factor(무상할당 공제 비율).
# 2028년부터 공제가 완만하게 줄고 2034~2037년 15%가 남았다가 2038년 0% (2027-09-30부터 적용 제안).
REFORM_CBAM_FACTORS = {
    2026: 0.975, 2027: 0.95, 2028: 0.915, 2029: 0.81, 2030: 0.59,
    2031: 0.48, 2032: 0.375, 2033: 0.27,
    2034: 0.15, 2035: 0.15, 2036: 0.15, 2037: 0.15,
}

# 규제 시나리오 — 기본은 현행법. 개편안은 확정 전이라 선택형으로만 제공
SCENARIOS = {
    "current": "현행법 (Reg. 2023/956)",
    "reform_2040": "2040 개편안 (COM(2026) 616, 제안·미확정)",
}


def phase_in(year: int, scenario: str = "current") -> float:
    """연도별 CBAM phase-in (0~1) = 1 − CBAM factor. 현행법은 2034년, 개편안은 2038년 100%."""
    if scenario == "reform_2040":
        if year >= 2038:
            return 1.0
        return round(1.0 - REFORM_CBAM_FACTORS.get(year, 1.0), 4)
    if year >= 2034:
        return 1.0
    return PHASE_IN_FACTORS.get(year, 0.0)


def cbam_factor(year: int, scenario: str = "current") -> float:
    """CBAM factor (EU ETS Directive Art.10a) — EU 생산자에게 남는 무상할당 비율 = 1 − phase-in.
    수입품은 benchmark × CBAM factor만큼 인증서를 공제받는다 (IR 2025/2620)."""
    return 1.0 - phase_in(year, scenario)


# 교차부문 보정계수 (Cross-Sectoral Correction Factor) — 무상할당 공제에 곱해진다.
# 2026~2030은 100% = 1.0으로 확정 (집행위 이행결정 (EU) 2026/1862, 2026-07-23).
CSCF = rv("param.cscf")

# 2026년분 CBAM 인증서 가격 = 분기별 EUA 경매 평균가 (집행위 발표, €/tCO₂).
# 미발표 분기는 사이드바 EUA 입력값을 쓴다. Q4는 2027-01-04 발표 예정 → 발표되면 추가.
CBAM_CERT_PRICE_2026 = {q: rv(f"param.cert_price_2026.{q}") for q in ("Q1", "Q2", "Q3")}  # 분기 발표 시 JSON에 추가


def certificate_price(year: int, eua_price_eur: float) -> float:
    """연도별 CBAM 인증서 가격 (€/tCO₂). 2026년분은 발표된 분기 평균과 미발표 분기의 EUA 입력값을
    분기 균등 가중으로 평균하고, 2027년부터는 주간 평균이라 EUA 입력값을 그대로 쓴다."""
    if year != 2026:
        return eua_price_eur
    published = list(CBAM_CERT_PRICE_2026.values())
    return (sum(published) + eua_price_eur * (4 - len(published))) / 4


# 한국 grid 배출계수 (간접 emissions 산정용, kgCO₂/kWh)
EU_GRID_FACTOR = 0.230    # 2024 EU 평균


# ======================================================================
# Sector 라이브러리 (LIT) — 6개 CBAM sector + 한국 평균 SEE
# ======================================================================
# default_SEE: 한국 기본값 (IR 2026/1740로 정정된 IR 2025/2621 기본값표, 집행위 Excel 2026-08-06).
#   철강·알루미늄·수소는 직접배출만, 시멘트·비료는 직접+간접 합계. 한국 값이 '-'면 기타국가 값.
# eu_benchmark: 집행위 CBAM benchmark Excel (2026-02) Column B — 전 공정 기준.
# default_benchmark: 기본값을 쓰면 무상할당 공제도 기본값의 생산경로 benchmark를 쓴다
#   (예: 한국 7208 기본값은 경로 (C) BF-BOF → 1.370). 없으면 eu_benchmark.
LIT = {
    # ─────────────── 철강 ───────────────
    "steel_BF_BOF": {
        "name": "철강 (BF-BOF)",
        "name_en": "Steel (Blast Furnace + Basic Oxygen Furnace)",
        "sector_key": "steel",
        "process": "BF-BOF",
        "product": "Hot-rolled coil",
        "bm_route": "C",
        "default_SEE": rv("sector.steel_BF_BOF.default_SEE"),         # 한국 7208 (HRC) 기본값, 경로 (C)
        # POSCO 2024 ESG Factbook: 직접배출(Scope 1) 69.67 Mt ÷ 조강 35.0 Mt = 1.99 (공시 원단위 2.03은 Scope 1+2).
        # Scope 1에 코크스로·자가발전이 들어 있어 CBAM 경계 기준으로는 상한값
        "kr_avg_SEE": rv("sector.steel_BF_BOF.kr_avg_SEE"),
        "eu_benchmark": rv("sector.steel_BF_BOF.eu_benchmark"),        # 7208 경로 (C) BF-BOF
        "unit": "tCO₂/t crude steel",
        "product_unit": "ton",
        "ccus_sector": "steel_BF_BOF",
        "kr_eu_export_usd_2021": rv("sector.steel_BF_BOF.kr_eu_export_usd_2021"),  # ~$4.3B
        "color": "#1F3A8A",
        "refs": ["EU_IR_2026_1740", "EC_CBAM_BENCHMARKS", "EU_IR_2025_2621", "EU_REG_2023_956", "EUROMETAL_Bench", "POSCO_Climate_2025", "WSA_2024"],
    },
    "steel_DRI_EAF": {
        "name": "철강 (DRI-EAF, 수소 환원)",
        "name_en": "Steel (Direct Reduced Iron + Electric Arc Furnace)",
        "sector_key": "steel",
        "process": "DRI-EAF",
        "product": "Steel (DRI)",
        "bm_route": "D",
        "default_SEE": rv("sector.steel_DRI_EAF.default_SEE"),          # 한국 7208 기본값은 경로 (C) 하나뿐 — 공정 무관
        "default_benchmark": rv("sector.steel_DRI_EAF.default_benchmark"),    # 기본값 경로 (C)의 benchmark
        "kr_avg_SEE": rv("sector.steel_DRI_EAF.kr_avg_SEE"),             # IEA 철강 로드맵: 천연가스 DRI-EAF 직접배출 1.0 (전력 포함 1.4). 국내 DRI 없음
        "eu_benchmark": rv("sector.steel_DRI_EAF.eu_benchmark"),         # 7208 경로 (D) DRI-EAF
        "unit": "tCO₂/t crude steel",
        "product_unit": "ton",
        "ccus_sector": "steel_BF_BOF",
        "kr_eu_export_usd_2021": rv("sector.steel_DRI_EAF.kr_eu_export_usd_2021"),
        "color": "#2563EB",
        "refs": ["EU_IR_2026_1740", "EC_CBAM_BENCHMARKS", "EUROMETAL_Bench", "EU_REG_2023_956", "IEA_Steel_Roadmap_2020", "WSA_2024"],
    },
    "steel_scrap_EAF": {
        "name": "철강 (Scrap-EAF, 전기로)",
        "name_en": "Steel (Scrap-based Electric Arc Furnace)",
        "sector_key": "steel",
        "process": "Scrap-EAF",
        "product": "Steel (EAF)",
        "bm_route": "E",
        "default_SEE": rv("sector.steel_scrap_EAF.default_SEE"),          # 한국 7208 기본값 (경로 (C))
        "default_benchmark": rv("sector.steel_scrap_EAF.default_benchmark"),    # 기본값 경로 (C)의 benchmark
        # 직접배출만: 전기로 조강 0.04~0.1 (IEA) + 열연 가열로 ~0.08. 이전 0.40은 전력 배출이 대부분
        "kr_avg_SEE": rv("sector.steel_scrap_EAF.kr_avg_SEE"),
        "eu_benchmark": rv("sector.steel_scrap_EAF.eu_benchmark"),         # 7208 경로 (E) scrap-EAF
        "unit": "tCO₂/t crude steel",
        "product_unit": "ton",
        "ccus_sector": "steel_EAF",
        "kr_eu_export_usd_2021": rv("sector.steel_scrap_EAF.kr_eu_export_usd_2021"),
        "color": "#60A5FA",
        "refs": ["EU_IR_2026_1740", "EC_CBAM_BENCHMARKS", "EUROMETAL_Bench", "EU_REG_2023_956", "IEA_Steel_Roadmap_2020", "Hyundai_Steel_2024"],
    },
    # ─────────────── 시멘트 ───────────────
    "cement_clinker": {
        "name": "시멘트 (Clinker)",
        "name_en": "Cement (Clinker)",
        "sector_key": "cement",
        "process": "Dry kiln",
        "product": "Clinker",
        "default_SEE": rv("sector.cement_clinker.default_SEE"),           # 한국 2523 10 00 90 회색 clinker, 직접 0.88 + 간접 0.03
        # 아시아시멘트 0.79·한라시멘트 0.83 (2023, Scope 1+2 / 클링커), 6개사 평균 0.821 —
        # 시멘트 분쇄 전력은 CBAM 클링커 범위 밖이라 약간 낮춤
        "kr_avg_SEE": rv("sector.cement_clinker.kr_avg_SEE"),
        "eu_benchmark": rv("sector.cement_clinker.eu_benchmark"),         # 2523 10 00 경로 (A) 회색 clinker
        "unit": "tCO₂/t clinker",
        "product_unit": "ton",
        "ccus_sector": "cement",
        "kr_eu_export_usd_2021": rv("sector.cement_clinker.kr_eu_export_usd_2021"),
        "color": "#78716C",
        "refs": ["EU_IR_2026_1740", "EC_CBAM_BENCHMARKS", "EU_IR_2025_2621", "AsiaCement_2024", "Norcem_Brevik_2024", "IEAGHG_Cement"],
    },
    # ─────────────── 알루미늄 ───────────────
    "aluminum_primary": {
        "name": "알루미늄 (Primary, Hall-Héroult)",
        "name_en": "Aluminum (Primary smelter)",
        "sector_key": "aluminum",
        "process": "Hall-Héroult",
        "product": "Primary aluminum ingot",
        "bm_route": "K",
        # CBAM은 알루미늄의 직접배출만 센다 (전력 간접배출 제외) — IAI 14.8 같은
        # 전력 포함 전 과정 값과 다르다.
        # 한국은 primary smelter가 없어 한국 7601 기본값은 경로 (L) 재생(2차) 알루미늄 값이다.
        "default_SEE": rv("sector.aluminum_primary.default_SEE"),           # 한국 7601 기본값, 경로 (L)
        "default_benchmark": rv("sector.aluminum_primary.default_benchmark"),    # 7601 경로 (L) benchmark
        "kr_avg_SEE": rv("sector.aluminum_primary.kr_avg_SEE"),             # 수입 primary ingot 대표값 = 중국 7601 기본값 (경로 (K))
        "eu_benchmark": rv("sector.aluminum_primary.eu_benchmark"),         # 7601 경로 (K) primary
        "unit": "tCO₂/t Al",
        "product_unit": "ton",
        "ccus_sector": "aluminum",
        "kr_eu_export_usd_2021": rv("sector.aluminum_primary.kr_eu_export_usd_2021"),
        "color": "#64748B",
        "refs": ["EU_IR_2026_1740", "EC_CBAM_BENCHMARKS", "EU_IR_2025_2621", "IAI_Aluminum_2024", "Novelis_Korea"],
    },
    # ─────────────── 비료 ───────────────
    "fertilizer_NH3": {
        "name": "비료 (NH₃, 암모니아)",
        "name_en": "Fertilizer (Ammonia)",
        "sector_key": "fertilizer",
        "process": "Haber-Bosch (SMR)",
        "product": "Ammonia",
        "default_SEE": rv("sector.fertilizer_NH3.default_SEE"),           # 2814 10 00 — 한국 값 없음 → 기타국가 (직접 2.97 + 간접 0.15)
        "kr_avg_SEE": rv("sector.fertilizer_NH3.kr_avg_SEE"),
        "eu_benchmark": rv("sector.fertilizer_NH3.eu_benchmark"),
        "unit": "tCO₂/t NH₃",
        "product_unit": "ton",
        "ccus_sector": "fertilizer_NH3",
        "kr_eu_export_usd_2021": rv("sector.fertilizer_NH3.kr_eu_export_usd_2021"),
        "color": "#7C3AED",
        "refs": ["EU_IR_2026_1740", "EC_CBAM_BENCHMARKS", "EU_IR_2025_2621", "IEA_Ammonia_2021", "IFA_Fertilizer"],
    },
    # ─────────────── 수소 ───────────────
    "hydrogen_gray": {
        "name": "수소 (Gray, SMR)",
        "name_en": "Hydrogen (Gray, Steam Methane Reforming)",
        "sector_key": "hydrogen",
        "process": "SMR (no CCS)",
        "product": "H₂",
        # IEA: 천연가스 SMR 전과정 10~14 kgCO₂e/kgH₂ 중 상류·중류(메탄 등) 1~5.
        # CBAM은 생산 공정 배출(공정 CO₂ + 연소)만 세므로 상류를 뺀 ~9
        "default_SEE": rv("sector.hydrogen_gray.default_SEE"),          # 한국 2804 10 00 기본값 (직접배출)
        "kr_avg_SEE": rv("sector.hydrogen_gray.kr_avg_SEE"),
        "eu_benchmark": rv("sector.hydrogen_gray.eu_benchmark"),
        "unit": "tCO₂/t H₂",
        "product_unit": "ton",
        "ccus_sector": "hydrogen_SMR",
        "kr_eu_export_usd_2021": rv("sector.hydrogen_gray.kr_eu_export_usd_2021"),
        "color": "#B45309",
        "refs": ["EU_IR_2026_1740", "EC_CBAM_BENCHMARKS", "EU_IR_2025_2621", "IEA_H2_Definitions_2023", "IEA_Hydrogen_2024", "SK_ES_H2"],
    },
    "hydrogen_blue": {
        "name": "수소 (Blue, SMR + CCS)",
        "name_en": "Hydrogen (Blue, SMR + CCS)",
        "sector_key": "hydrogen",
        "process": "SMR + CCS (90%)",
        "product": "H₂",
        "default_SEE": rv("sector.hydrogen_blue.default_SEE"),          # 기본값은 생산방식 구분 없음 — Blue도 검증값을 내야 이득
        "kr_avg_SEE": rv("sector.hydrogen_blue.kr_avg_SEE"),
        "eu_benchmark": rv("sector.hydrogen_blue.eu_benchmark"),          # Gray와 같은 benchmark
        "unit": "tCO₂/t H₂",
        "product_unit": "ton",
        "ccus_sector": "hydrogen_SMR",
        "kr_eu_export_usd_2021": rv("sector.hydrogen_blue.kr_eu_export_usd_2021"),
        "color": "#0E7490",
        "refs": ["EU_IR_2026_1740", "EC_CBAM_BENCHMARKS", "EU_IR_2025_2621", "IEA_Hydrogen_2024", "Northern_Lights_2024"],
    },
    # ─────────────── 전력 ───────────────
    "electricity": {
        "name": "전력 (Grid)",
        "name_en": "Electricity (Grid average)",
        "sector_key": "electricity",
        "process": "Mixed grid",
        "product": "Electricity",
        "default_SEE": rv("sector.electricity.default_SEE"),           # Annex III에 한국 없음 → EU 값 0.612
        "kr_avg_SEE": rv("sector.electricity.kr_avg_SEE"),            # 국가 전력 배출계수 2023 (0.4173, 2025-12 확정)
        "eu_benchmark": rv("sector.electricity.eu_benchmark"),             # 전력은 무상할당 공제 없음 (IR 2025/2620)
        "unit": "tCO₂/MWh",
        "product_unit": "MWh",
        "ccus_sector": "power",
        "kr_eu_export_usd_2021": rv("sector.electricity.kr_eu_export_usd_2021"),
        "color": "#CA8A04",
        "refs": ["EU_IR_2025_2620", "EU_IR_2025_2621", "KR_GRID_2023", "IEA_Elec_Maps_2024"],
    },
}

# 제품(CN)별 값 — 같은 업종이라도 제품마다 benchmark·한국 기본값이 다르다.
# bm: IR 2025/2620 Annex 5절 Column B (전구체 포함) 생산경로별. default_SEE: IR 2026/1740 한국 표.
# 첫 항목이 업종 대표값(LIT)과 같다. 기본값은 모두 한 생산경로(default_route) 기준.
PRODUCTS = {
    "steel": {
        "7208": {"name": "열연 (HRC, 7208)", "short": "열연",
                 "bm": {"C": rv("sector.steel_BF_BOF.eu_benchmark"), "D": rv("sector.steel_DRI_EAF.eu_benchmark"),
                        "E": rv("sector.steel_scrap_EAF.eu_benchmark")},
                 "default_SEE": rv("sector.steel_BF_BOF.default_SEE"), "default_route": "C"},
        "7209": {"name": "냉연 (7209)", "short": "냉연",
                 "bm": {"C": rv("product.steel_7209.bm_C"), "D": rv("product.steel_7209.bm_D"),
                        "E": rv("product.steel_7209.bm_E")},
                 "default_SEE": rv("product.steel_7209.default_SEE"), "default_route": "C"},
        "7210": {"name": "도금·코팅재 (7210)", "short": "도금재",
                 "bm": {"C": rv("product.steel_7210.bm_C"), "D": rv("product.steel_7210.bm_D"),
                        "E": rv("product.steel_7210.bm_E")},
                 "default_SEE": rv("product.steel_7210.default_SEE"), "default_route": "C"},
        "7213": {"name": "선재·철근·형강 (7213·7214 20·7216)", "short": "봉형강",
                 "bm": {"C": rv("product.steel_7213.bm_C"), "D": rv("product.steel_7213.bm_D"),
                        "E": rv("product.steel_7213.bm_E")},
                 "default_SEE": rv("product.steel_7213.default_SEE"), "default_route": "C"},
    },
    "aluminum": {
        "7601": {"name": "괴 (Unwrought, 7601)", "short": "괴",
                 "bm": {"K": rv("sector.aluminum_primary.eu_benchmark"), "L": rv("sector.aluminum_primary.default_benchmark")},
                 "default_SEE": rv("sector.aluminum_primary.default_SEE"), "default_route": "L"},
        "7606": {"name": "판·스트립 (7606)", "short": "판",
                 "bm": {"K": rv("product.al_7606.bm_K"), "L": rv("product.al_7606.bm_L")},
                 "default_SEE": rv("product.al_7606.default_SEE"), "default_route": "L"},
        "7607": {"name": "박 (Foil, 7607)", "short": "박",
                 "bm": {"K": rv("product.al_7607.bm_K"), "L": rv("product.al_7607.bm_L")},
                 "default_SEE": rv("product.al_7607.default_SEE"), "default_route": "L"},
    },
}


def product_sector(sector_lit, cn=None, recycled_pct=0.0):
    """업종 값에 제품(CN)별 기본값·benchmark를 덮어쓴 사본. 제품 구분이 없는 업종은 그대로.

    알루미늄은 재생(2차) 원료 비율 r만큼 실측 공제 benchmark를 섞는다:
    (1−r)·경로 (K) + r·경로 (L). IR 2025/2620 식 4 — 복합재의 공제는 전구체(괴)별 공제의 질량 가중 합.
    기본값을 쓰면 기본값 경로 (L) benchmark를 그대로 쓴다 (default_benchmark).
    """
    base = LIT[sector_lit]
    prods = PRODUCTS.get(base["sector_key"])
    if not prods:
        return base
    cn = cn if cn in prods else next(iter(prods))
    p = prods[cn]
    out = dict(base)
    out["cn"] = cn
    out["product"] = p["name"]
    out["name"] = f"{base['name']} · {p['short']}"
    out["default_SEE"] = p["default_SEE"]
    out["eu_benchmark"] = p["bm"][base["bm_route"]]
    r = min(max(float(recycled_pct or 0.0), 0.0), 100.0) / 100.0
    if base["bm_route"] == "K" and r > 0:
        out["eu_benchmark"] = (1 - r) * p["bm"]["K"] + r * p["bm"]["L"]
        out["bm_mix_note"] = (f"primary (K) {p['bm']['K']:.3f} × {1 - r:.0%} + "
                              f"재생 (L) {p['bm']['L']:.3f} × {r:.0%}")
    if p["default_route"] != base["bm_route"]:
        out["default_benchmark"] = p["bm"][p["default_route"]]
    else:
        out.pop("default_benchmark", None)
    return out


SHORT_NAMES = {
    "steel_BF_BOF":     "BF-BOF",
    "steel_DRI_EAF":    "DRI-EAF",
    "steel_scrap_EAF":  "Scrap-EAF",
    "cement_clinker":   "Clinker",
    "aluminum_primary": "Al(prim)",
    "fertilizer_NH3":   "NH₃",
    "hydrogen_gray":    "H₂(gray)",
    "hydrogen_blue":    "H₂(blue)",
    "electricity":      "Grid",
}


# ======================================================================
# 시나리오 프리셋 (한국 기업 기반)
# ======================================================================
PRESETS = {
    "kr_posco_BF": {
        "label": "🇰🇷 POSCO (BF-BOF, ~35 Mt/yr)",
        "description": ("포스코 광양·포항 BF-BOF · EU 수출 비중 5%는 가정 "
                        "(실적 발표상 수출의 10~15%가 EU, EU 물량은 미공시)"),
        "sector_lit": "steel_BF_BOF",
        "settings": {
            "annual_production_mt": rv("preset.kr_posco_BF.annual_production_mt"),     # 2024 조강 35.0 Mt (POSCO 2024 ESG Factbook, 국내 사업장)
            "eu_export_share_pct": rv("preset.kr_posco_BF.eu_export_share_pct"),
            "user_SEE": rv("preset.kr_posco_BF.user_SEE"),              # 2024 ESG Factbook 직접배출 / 조강
            "company_name": "POSCO",
        },
    },
    "kr_industry_steel": {
        "label": "🇰🇷 한국 철강업계 전체 (대EU 수출 324만t)",
        "description": ("2025 대EU 철강 수출 324만t(무역협회) · SEE 2.00 고로 기준(대한상의 SGI 보고서와 동일) "
                        "— 업계 전체 규모 비교용, 기업별 SEE 차이는 반영 안 함"),
        "sector_lit": "steel_BF_BOF",
        "settings": {
            "annual_production_mt": rv("preset.kr_industry_steel.annual_production_mt"),            # 2025 한국 조강 (세계철강협회)
            "eu_export_share_pct": rv("preset.kr_industry_steel.eu_export_share_pct"),   # → EU 수출 324만t
            "user_SEE": rv("preset.kr_industry_steel.user_SEE"),
            "company_name": "한국 철강업계 전체",
        },
    },
    "kr_hyundai_BF": {
        "label": "🇰🇷 현대제철 (고로, ~12.4 Mt/yr)",
        "description": "현대제철 당진 고로 조강 12.45Mt (2024) — 전기로는 별도 프리셋",
        "sector_lit": "steel_BF_BOF",
        "settings": {
            "annual_production_mt": rv("preset.kr_hyundai_BF.annual_production_mt"),
            "eu_export_share_pct": rv("preset.kr_hyundai_BF.eu_export_share_pct"),
            "user_SEE": rv("preset.kr_hyundai_BF.user_SEE"),
            "company_name": "현대제철 (BF)",
        },
    },
    "kr_hyundai_EAF": {
        "label": "🇰🇷 현대제철 (전기로, ~5.6 Mt/yr)",
        "description": "현대제철 EAF 라인 — 친환경 강재 EU 수출",
        "sector_lit": "steel_scrap_EAF",
        "settings": {
            "annual_production_mt": rv("preset.kr_hyundai_EAF.annual_production_mt"),
            "eu_export_share_pct": rv("preset.kr_hyundai_EAF.eu_export_share_pct"),
            "user_SEE": rv("preset.kr_hyundai_EAF.user_SEE"),              # 직접배출 기준 (전력 제외) — 공정별 공시 없음, IEA 범위
            "company_name": "현대제철 (EAF)",
        },
    },
    "kr_cement": {
        "label": "🇰🇷 한일시멘트 (~8.2 Mt/yr clinker)",
        "description": "한일시멘트(한일현대 포함) 클링커 8.16Mt (2024) — EU 수출 비중 매우 낮음",
        "sector_lit": "cement_clinker",
        "settings": {
            "annual_production_mt": rv("preset.kr_cement.annual_production_mt"),
            "eu_export_share_pct": rv("preset.kr_cement.eu_export_share_pct"),
            "user_SEE": rv("preset.kr_cement.user_SEE"),              # 업계 평균 (클링커, 직접 + 클링커 공정 전력)
            "company_name": "한일시멘트",
        },
    },
    "kr_novelis": {
        "label": "🇰🇷 노벨리스 코리아 (Al, ~1.0 Mt/yr)",
        "description": "알루미늄 압연판 7606 (영주·울산 약 100만t) · 재생 원료 60% 가정 · EU 수출",
        "sector_lit": "aluminum_primary",
        "product": "7606",   # 주력 제품 = 압연판
        "settings": {
            "annual_production_mt": rv("preset.kr_novelis.annual_production_mt"),
            "eu_export_share_pct": rv("preset.kr_novelis.eu_export_share_pct"),
            # CBAM 직접배출 기준 (전력 간접배출 제외). 재활용 60%+ 비중 →
            # primary 3.0 (중국 기본값) × 0.4 + 재생 0.36 (한국 기본값) × 0.6 ≈ 1.42
            # 추정치 — 실제 verified 값 입력 권장
            "user_SEE": rv("preset.kr_novelis.user_SEE"),
            "al_recycled_pct": rv("preset.kr_novelis.recycled_share_pct"),
            "company_name": "노벨리스 코리아",
        },
    },
    "kr_hanwha": {
        "label": "🌐 천연가스 SMR 암모니아 (참고 · 국내 생산 없음)",
        "description": "한국은 암모니아를 생산하지 않음(수입 의존) — 가스 SMR 공장 참고값 (IEA 직접 1.8 + 전력)",
        "sector_lit": "fertilizer_NH3",
        "settings": {
            "annual_production_mt": rv("preset.kr_hanwha.annual_production_mt"),
            "eu_export_share_pct": rv("preset.kr_hanwha.eu_export_share_pct"),
            "user_SEE": rv("preset.kr_hanwha.user_SEE"),
            "company_name": "가스 SMR 암모니아 (참고)",
        },
    },
    "kr_sk_h2_gray": {
        "label": "🇰🇷 SK E&S (Gray H₂, 100 kt/yr)",
        "description": "SMR 수소 — CCS 없음. 향후 EU 수출 잠재력",
        "sector_lit": "hydrogen_gray",
        "settings": {
            "annual_production_mt": rv("preset.kr_sk_h2_gray.annual_production_mt"),
            "eu_export_share_pct": rv("preset.kr_sk_h2_gray.eu_export_share_pct"),
            "user_SEE": rv("preset.kr_sk_h2_gray.user_SEE"),               # 생산 공정 배출만 (상류 메탄 제외)
            "company_name": "SK E&S (Gray)",
        },
    },
    "kr_sk_h2_blue": {
        "label": "🇰🇷 SK E&S + CCS (Blue H₂, 100 kt/yr)",
        "description": "SMR + CCS 90% — Gray H₂ 대비 CBAM 부담 대부분 회피",
        "sector_lit": "hydrogen_blue",
        "settings": {
            "annual_production_mt": rv("preset.kr_sk_h2_blue.annual_production_mt"),
            "eu_export_share_pct": rv("preset.kr_sk_h2_blue.eu_export_share_pct"),
            "user_SEE": rv("preset.kr_sk_h2_blue.user_SEE"),
            "company_name": "SK E&S + CCS (Blue)",
        },
    },
    "se_h2gs": {
        "label": "🇸🇪 Stegra (구 H2 Green Steel, DRI-H₂)",
        "description": "스웨덴 Stegra 보덴 1단계 250만t (2027년 초 가동 예정) — Green H₂ DRI-EAF · 한국 기업 비교 기준 (EU 역내 생산 = CBAM 없음)",
        "sector_lit": "steel_DRI_EAF",
        "settings": {
            "annual_production_mt": rv("preset.se_h2gs.annual_production_mt"),
            "eu_export_share_pct": rv("preset.se_h2gs.eu_export_share_pct"),    # EU 내 생산자 — CBAM 0
            "user_SEE": rv("preset.se_h2gs.user_SEE"),
            "company_name": "Stegra (SE)",
        },
    },
    "custom": {
        "label": "✏️ Custom (직접 입력)",
        "description": "모든 입력값을 사용자가 직접 조정",
        "sector_lit": "steel_BF_BOF",
        "settings": {},
    },
}


def apply_see_calc(sector_lit, see, benchmark):
    """SEE 산정 탭 결과를 사이드바에 반영 — Verified 모드 + 실측 공제 benchmark."""
    see = float(min(max(see, 0.0), 20.0))   # 반올림하지 않음 — SEE 산정 탭과 사이드바 결과가 같아야 함
    st.session_state["sector_lit"] = sector_lit
    st.session_state["see_mode_radio"] = "Verified 자체 데이터"
    st.session_state["user_SEE"] = see
    st.session_state["see_calc_applied"] = {"sector_lit": sector_lit, "see": see,
                                            "benchmark": float(benchmark)}


def clear_see_calc():
    st.session_state.pop("see_calc_applied", None)


def apply_preset():
    """프리셋 변경 시 모든 입력값 자동 세팅."""
    key = st.session_state.get("preset_select")
    if not key or key == "custom":
        return
    p = PRESETS.get(key)
    if not p:
        return
    st.session_state["sector_lit"] = p["sector_lit"]
    prods = PRODUCTS.get(LIT[p["sector_lit"]]["sector_key"])
    if prods:
        st.session_state["product_cn"] = p.get("product", next(iter(prods)))
    for k, v in p["settings"].items():
        st.session_state[k] = v


# ======================================================================
# 참고문헌 (REFS)
# ======================================================================
REFS = {
    # ────────────── EU 본법 + 시행령 (시간순) ──────────────
    "EU_REG_2023_956": {
        "cat": "regulation",
        "date": "2023-05-10 (adopted) · OJ L 130, 2023-05-16",
        "cite": "Regulation (EU) 2023/956 of the European Parliament and of the Council of "
                "10 May 2023 establishing a Carbon Border Adjustment Mechanism (CBAM). "
                "Entry into force: 17 May 2023. Transitional phase: 1 Oct 2023 – 31 Dec 2025. "
                "Definitive phase: 1 Jan 2026.",
        "url": "https://eur-lex.europa.eu/eli/reg/2023/956/oj",
        "used_for": "CBAM 본법 — sector·phase-in·인증서 의무",
    },
    "EU_IR_2023_1773": {
        "cat": "regulation",
        "date": "2023-08-17 (adopted) · OJ L 228, 2023-09-15",
        "cite": "Commission Implementing Regulation (EU) 2023/1773 of 17 August 2023 — "
                "transitional period reporting rules (quarterly CBAM reports). "
                "Applied: 1 Oct 2023 – 31 Dec 2025.",
        "url": "https://eur-lex.europa.eu/eli/reg_impl/2023/1773/oj",
        "used_for": "전이기간 (2023.10~2025.12) 분기별 보고",
    },
    "EU_IR_2025_2620": {
        "cat": "regulation",
        "date": "2025-12-16 (adopted) · applies from 2026-01-01",
        "cite": "Commission Implementing Regulation (EU) 2025/2620 of 16 December 2025 — "
                "calculation of the free allocation adjustment to the number of CBAM certificates "
                "(Art. 31 of Reg. 2023/956): CBAM benchmark × CBAM factor × cross-sectoral "
                "correction factor × quantity of goods.",
        "url": "https://eur-lex.europa.eu/eli/reg_impl/2025/2620/oj",
        "used_for": "무상할당 공제 = benchmark × CBAM factor — 핵심 계산식",
    },
    "EC_CBAM_QA": {
        "cat": "regulation",
        "date": "definitive period version (2026)",
        "cite": "European Commission, Carbon Border Adjustment Mechanism (CBAM) Questions and Answers — "
                "Q3.7 (certificates = embedded emissions − embedded free allocation − carbon price paid), "
                "Q3.8 (free allocation adjustment), Q3.10 (carbon price paid in third countries), "
                "Q4.32 (negative obligation set to zero).",
        "url": "https://taxation-customs.ec.europa.eu/document/download/013fa763-5dce-4726-a204-69fec04d5ce2_en",
        "used_for": "인증서 수 계산 순서·음수 0 처리·수출국 탄소가격 차감 원칙",
    },
    "EU_COM_2026_616": {
        "cat": "regulation",
        "date": "2026-07-17 (proposal) · procedure 2026/0212(COD)",
        "cite": "European Commission proposal COM(2026) 616 revising the EU ETS (2040 framework). "
                "Proposed Art. 10a(1a) CBAM factors: 2028 91.5%, 2029 81%, 2030 59%, 2031 48%, "
                "2032 37.5%, 2033 27%, 2034–2037 15%, 2038 0%. Not adopted — no Parliament or "
                "Council position yet.",
        "url": "https://eur-lex.europa.eu/legal-content/EN/ALL/?uri=COM:2026:616:FIN",
        "used_for": "규제 시나리오 '2040 개편안' (제안·미확정)",
    },
    "EU_COM_2026_619": {
        "cat": "regulation",
        "date": "2026-07-17 (proposal)",
        "cite": "European Commission proposal COM(2026) 619 on 2026–2030 free allocation — raises "
                "free allocation for 2026–2030 while keeping the cross-sectoral correction factor "
                "from being triggered, as committed in recent implementing regulations.",
        "url": "https://climate.ec.europa.eu/document/download/672f0f66-a1c2-41d4-a6d6-ff82fea1eb62_en",
        "used_for": "CSCF 미적용 방침 (제안 당시 설명)",
    },
    "EU_DEC_2026_1862": {
        "cat": "regulation",
        "date": "2026-07-23 (OJ 2026-07-24)",
        "cite": "Commission Implementing Decision (EU) 2026/1862 — uniform cross-sectoral correction "
                "factor of 100 % for each year 2026–2030 (Art. 1).",
        "url": "https://eur-lex.europa.eu/eli/dec_impl/2026/1862/oj/eng",
        "used_for": "CSCF 2026~2030 = 1.0 확정",
    },
    "EC_CBAM_PRICE": {
        "cat": "regulation",
        "date": "Q1 2026 published 2026-04-07 · Q2 2026-07-06 · Q3 2026-10-05",
        "cite": "European Commission, Price of CBAM certificates — 2026: quarterly volume-weighted "
                "average of EUA auction prices (Q1 €75.36, Q2 €75.28, Q3 €82.32 per tCO₂e; "
                "Q4 due 2027-01-04). From 2027: weekly average.",
        "url": "https://taxation-customs.ec.europa.eu/carbon-border-adjustment-mechanism/price-cbam-certificates_en",
        "used_for": "2026년분 인증서 가격 (분기 평균)",
    },
    "EU_OMNIBUS_2025": {
        "cat": "regulation",
        "date": "2025-09-29 (adopted) · OJ 2025-10-17 · effective 2025-10-20",
        "cite": "CBAM Omnibus Simplification Regulation (Sep 2025) — proposal: 26 Feb 2025; "
                "political agreement: 18 June 2025; final adoption: 29 Sep 2025; OJ: 17 Oct 2025; "
                "effective: 20 Oct 2025. Key changes: (1) 50-tonne de minimis threshold "
                "(excl. H₂ & electricity), (2) certificate sales postponed from 1 Jan 2026 → 1 Feb 2027, "
                "(3) annual declaration deadline 31 May → 30 Sep, (4) quarterly holdings 80% → 50%, "
                "(5) authorization grace period until 31 Mar 2026.",
        "url": "https://icapcarbonaction.com/en/news/eu-adopts-simplifications-cbam-rules-ahead-compliance-phase-starting-2026",
        "used_for": "2025년 Omnibus 단순화 — 50t threshold, 인증서 판매 일정, 연간 declaration",
    },
    "EU_PACKAGE_2025_12": {
        "cat": "regulation",
        "date": "2025-12-17 (released)",
        "cite": "European Commission CBAM Operational Package (17 Dec 2025) — 8 implementing acts "
                "+ 1 delegated act for definitive phase operation. Includes: CBAM certificate pricing "
                "(2026 quarterly avg, 2027+ weekly avg of EUA), verifier accreditation, "
                "definitive CBAM Registry rules. Plus proposal to extend scope to downstream "
                "steel/aluminium products (target: 2028).",
        "url": "https://taxation-customs.ec.europa.eu/carbon-border-adjustment-mechanism/cbam-legislation-and-guidance_en",
        "used_for": "Operational rules + downstream 확장 로드맵 (2028)",
    },
    "EU_IR_2025_2621": {
        "cat": "regulation",
        "date": "2025 · part of definitive phase package",
        "cite": "Commission Implementing Regulation (EU) 2025/2621 — country-specific default "
                "values (Annex I), electricity emission factors (Annex II: Korea 0.475) and "
                "imported-electricity defaults (Annex III: Korea not listed → EU 0.612) for CBAM definitive "
                "phase. Mark-up: 10% (2026) → 20% (2027) → 30% (2028+) for steel/cement/"
                "aluminium/hydrogen; 1% for fertilisers; none for electricity.",
        "url": "https://eur-lex.europa.eu/legal-content/EN/TXT/HTML/?uri=OJ:L_202502621",
        "used_for": "Default SEE 값 + 전력 EF (2026~ 본격 시행)",
    },
    "EU_IR_2026_1740": {
        "cat": "regulation",
        "date": "2026-07 · 집행위 Excel 2026-08-06",
        "cite": "Commission Implementing Regulation (EU) 2026/1740 correcting IR 2025/2621 — "
                "corrected country-specific default values. Commission Excel "
                "'DV correcting act_final update_06.08'.",
        "url": "https://taxation-customs.ec.europa.eu/document/download/1c05d211-80cb-4aaa-8ef0-e08005a95d7e_en?filename=DV%20correcting%20act_final%20update_06.08.xlsx",
        "used_for": "한국 기본값 (철강 7208 2.118, clinker 0.92, 알루미늄 7601 0.36, 수소 14.03) · 기타국가 NH₃ 3.13",
    },
    "EC_CBAM_BENCHMARKS": {
        "cat": "regulation",
        "date": "2026-02 (CBAM Benchmarks_20260206)",
        "cite": "European Commission — CBAM benchmarks for the free allocation adjustment "
                "(IR 2025/2620), by CN code and production route. Column B used.",
        "url": "https://taxation-customs.ec.europa.eu/document/download/9877523c-2a02-4926-a211-aefae7cf6d0d_en?filename=CBAM%20Benchmarks_20260206.xlsx",
        "used_for": "EU benchmark (HRC C 1.370·D 0.481·E 0.072, clinker 0.666, Al K 1.423·L 0.091, NH₃ 1.522, H₂ 5.089)",
    },
    "EU_CBAM_TaxCustoms": {
        "cat": "regulation",
        "date": "live (페이지 — 지속 갱신)",
        "cite": "European Commission — Taxation & Customs Union: CBAM Official Page. "
                "Compliance phase in force since 1 Jan 2026.",
        "url": "https://taxation-customs.ec.europa.eu/carbon-border-adjustment-mechanism_en",
        "used_for": "공식 sector list, 일정, FAQ",
    },
    # ────────────── 시장 데이터 / 산업 보고 ──────────────
    "EUROMETAL_Bench": {
        "cat": "report",
        "date": "2025-11 (publication)",
        "cite": "EUROMETAL (Nov 2025). EU Commission finalizes CBAM benchmarks, default values "
                "ahead of January 2026 launch — HRC: BF/BOF 1.370, DRI/EAF 0.481, scrap-EAF 0.072 tCO₂/t.",
        "url": "https://eurometal.net/eu-commission-finalizes-cbam-benchmarks-default-values-ahead-of-january-2026-launch/",
        "used_for": "철강 EU benchmark 확정값",
    },
    "ICAP_CBAM_2026": {
        "cat": "report",
        "date": "2026-01 (post-launch update)",
        "cite": "ICAP — International Carbon Action Partnership (Jan 2026). EU CBAM enters "
                "compliance phase. Phase-in factor 2.5%(2026)→100%(2034).",
        "url": "https://icapcarbonaction.com/en/news/eu-cbam-enters-compliance-phase-and-outlines-path-ahead",
        "used_for": "Phase-in schedule 검증",
    },
    "Coolset_CBAM": {
        "cat": "report",
        "date": "2026 (academy resource)",
        "cite": "Coolset (2026). CBAM timeline, deadlines and phases: What to expect in 2026. "
                "Free allowance phase-out 97.5%→0%, CBAM 2.5%→100%.",
        "url": "https://www.coolset.com/academy/cbam-timeline-deadlines-phases-what-to-expect-2026",
        "used_for": "Phase-in/out 표 정리",
    },
    "Climat_be_PhaseIn": {
        "cat": "report",
        "date": "2025-2026 (Belgium federal climate portal, live)",
        "cite": "Climat.be — Gradual CBAM phase-in (2026: 2.5%, 2027: 5%, 2028: 10%, "
                "2029: 22.5%, 2030: 48.5%, 2031: 61%, 2032: 73.5%, 2033: 86%, 2034: 100%).",
        "url": "https://climat.be/cbam-en/cbam-certificates/gradual-cbam-phase-in",
        "used_for": "연도별 phase-in factor 정확값",
    },
    "SGI_CBAM_2024": {
        "cat": "report",
        "date": "2024-08-28",
        "cite": "대한상공회의소 SGI BRIEF vol.22 「CBAM 도입이 철강산업에 미치는 영향과 시사점」 — "
                "철강 CBAM 비용 2026 851억 → 2034 5,589억원. 가정: SEE 2.00(고로, JRC 2022), "
                "수출 335만t(2023), EU-ETS 83,480원/t('24.4) 고정, benchmark 미기재(역산 약 1.74).",
        "url": "https://sgi.korcham.net/File/Sgi/2024%20%EB%8C%80%ED%95%9C%EC%83%81%EC%9D%98%20SGI%20%EB%B8%8C%EB%A6%AC%ED%94%84%20%EC%A0%9C22%ED%98%B8.pdf",
        "used_for": "업계 전체 프리셋 SEE 2.00, 언론 보도 수치 비교",
    },
    "KITA_EU_Steel_2025": {
        "cat": "market",
        "date": "2026-08 (2025년 실적)",
        "cite": "한국무역협회 통계(EBN 2026-08-24 보도) — 2025 철강 수출 2,825만t 중 EU 324만t (11.5%). "
                "2024년은 393만t, 44.8억 달러.",
        "url": "https://kr.investing.com/news/stock-market-news/article-2071734",
        "used_for": "한국 철강업계 대EU 수출 물량",
    },
    "POSCO_IR_2026Q2": {
        "cat": "report",
        "date": "2026-07-30 (2026 2분기 실적 발표)",
        "cite": "POSCO Holdings 2026 2분기 실적 발표 — POSCO 수출 중 EU 비중 약 10~15%.",
        "url": "https://finance.yahoo.com/markets/stocks/articles/posco-holdings-inc-pkx-q2-130017668.html",
        "used_for": "POSCO 프리셋 EU 수출 비중 (가정의 범위 근거)",
    },
    "WSA_2026": {
        "cat": "market",
        "date": "2026 (World Steel in Figures 2026)",
        "cite": "World Steel Association — 2025 crude steel production: South Korea 62.2 Mt "
                "(2024 63.6 Mt).",
        "url": "https://worldsteel.org/media/press-releases/2026/december-2025-crude-steel-production-2025-global-crude-steel-production/",
        "used_for": "한국 조강 생산량",
    },
    "Hyundai_DART_2024": {
        "cat": "report",
        "date": "2026-04 (DART 인용 보도)",
        "cite": "현대제철 사업보고서 인용 보도 — 2024 조강 18.09Mt (2023 18.95Mt, 2025 17.68Mt).",
        "url": "https://www.ceoscoredaily.com/page/view/2026041410404981190",
        "used_for": "현대제철 프리셋 생산량 점검",
    },
    "TTI_Korea_CBAM": {
        "cat": "report",
        "date": "2026 (Korea intelligence brief)",
        "cite": "Terawatt Times Institute (2026). Korea CBAM Intelligence — "
                "POSCO HRC 2026 €71/t → 2034 €259/t. SEE 2.127 vs benchmark 1.370.",
        "url": "https://terawatttimes.org/cbam-country-intelligence-korea-2026/",
        "used_for": "POSCO CBAM 부담 추정",
    },
    "InfluenceMap_KR_Steel": {
        "cat": "report",
        "date": "2024",
        "cite": "InfluenceMap (2024). Corporate Engagement by Japanese and Korean Steel "
                "Industry with the EU CBAM.",
        "url": "https://influencemap.org/report/Corporate-Engagement-by-Japanese-and-Korean-Steel-Industry-with-the-EU-CBAM-26493",
        "used_for": "한국 철강업체 CBAM 대응 분석",
    },
    "POSCO_Climate_2025": {
        "cat": "report",
        "date": "2025 (annual disclosure)",
        "cite": "POSCO (2025). 2024 POSCO ESG Factbook — Domestic Worksites, p.5. Scope 1 "
                "69,665,353 tCO₂e, Scope 2 1,399,825 tCO₂e, intensity (Scope 1&2) 2.03 t/t crude steel (2024).",
        "url": "https://sustainability.posco.com/assets_eng/file/2024_POSCO_ESG_Factbook_eng.pdf",
        "used_for": "POSCO 직접배출 원단위 1.99 (Scope 1 ÷ 조강)",
    },
    "KOTRA_CBAM": {
        "cat": "report",
        "date": "2024",
        "cite": "KOTRA 공급망 인사이트 (2024). CBAM 한국 수출 영향 — 철강 $43억, 알루미늄 $5억, "
                "비료 $500만, 시멘트 $100만 (2021 기준).",
        "url": "https://dream.kotra.or.kr/",
        "used_for": "한국 sector별 EU 수출액 (2021)",
    },
    "KCCI_SGI_22": {
        "cat": "report",
        "date": "2024 (대한상의 SGI brief)",
        "cite": "대한상공회의소 SGI 브리프 22호 (2024). CBAM 도입이 철강산업에 미치는 영향과 시사점.",
        "url": "https://sgi.korcham.net/File/Sgi/2024%20%EB%8C%80%ED%95%9C%EC%83%81%EC%9D%98%20SGI%20%EB%B8%8C%EB%A6%AC%ED%94%84%20%EC%A0%9C22%ED%98%B8.pdf",
        "used_for": "한국 철강 산업 CBAM 영향 분석",
    },
    "KITA_CBAM_3000": {
        "cat": "report",
        "date": "2024",
        "cite": "한국무역협회 (2024). CBAM 영향 보고서 — 약 3,000개 한국 기업·사업장 직간접 영향.",
        "url": "https://www.kita.net/",
        "used_for": "한국 영향 기업 수",
    },
    "WSA_2024": {
        "cat": "report",
        "date": "2024 (annual)",
        "cite": "World Steel Association (2024). World Steel in Figures 2024. Crude steel production "
                "+ CO₂ intensity by route.",
        "url": "https://worldsteel.org/",
        "used_for": "철강 글로벌 SEE 평균",
    },
    "Norcem_Brevik_2024": {
        "cat": "report",
        "date": "2024 (commissioning)",
        "cite": "Heidelberg Materials / Norcem Brevik CCS Project (2024). World's first cement plant "
                "CCS, 0.4 Mt/yr, ~€500M CAPEX.",
        "url": "https://www.heidelbergmaterials.com/en/sustainability/ccus",
        "used_for": "시멘트 CCS retrofit benchmark",
    },
    "NETL_Rev4a": {
        "cat": "report",
        "date": "2022 (Rev. 4a)",
        "cite": "DOE/NETL (2022). Cost and Performance Baseline for Fossil Energy Plants, Vol. 1, Rev. 4a "
                "(OSTI 1893822). Case B12A/B12B.90 (SC PC 650 MWnet, Shell Cansolv, Dec 2018$): "
                "포집 증분 TOC $1,070M ÷ 포집 4.31 Mt/yr.",
        "url": "https://www.osti.gov/biblio/1893822",
        "used_for": "CCS 기준 CAPEX(NOAK) — 자매 CCUS 도구 JSON 값의 근거",
    },
    "NETL_QGESS_FOAK": {
        "cat": "report",
        "date": "2012",
        "cite": "DOE/NETL (2012). Quality Guidelines for Energy System Studies: Technology Learning Curve "
                "(FOAK to NOAK). DOE/NETL-341/042211.",
        "url": "https://webarchive.library.unt.edu/web/20130215181625/http://www.netl.doe.gov/energy-analyses/quality_guidelines.html",
        "used_for": "기준 CAPEX = NOAK, 첫 상용 플랜트는 FOAK 배수 (배수 2.0은 자매 도구가 실측 4곳에 맞춘 값)",
    },
    "KEPCO_Industrial_2025": {
        "cat": "report",
        "date": "2026-02",
        "cite": "KEPCO 산업용 전력 판매단가 2025년 평균 181.9원/kWh (전력통계월보 인용 보도, 2026-02).",
        "url": "https://epsis.kepco.co.kr/",
        "used_for": "CCS 포집 설비 전기 단가 기본값",
    },
    "KOGAS_Industrial_Gas": {
        "cat": "report",
        "date": "2026",
        "cite": "한국가스공사 산업용 도매요금 약 19.2원/MJ + 지역 공급비용 약 2.5원/MJ (2026) ≈ 21.7원/MJ. "
                "연료비 연동으로 매달 바뀜.",
        "url": "https://www.kogas.or.kr/",
        "used_for": "CCS 재생 증기(가스 보일러) 연료 단가 기본값",
    },
    "IEAGHG_Cement": {
        "cat": "report",
        "date": "2013 (Report 2013/19)",
        "cite": "IEAGHG (2013). Deployment of CCS in the Cement Industry. Report 2013/19.",
        "url": "https://ieaghg.org/publications/technical-reports",
        "used_for": "시멘트 CCS 산업 분석",
    },
    "IAI_Aluminum_2024": {
        "cat": "report",
        "date": "2024",
        "cite": "International Aluminium Institute (2024). Greenhouse Gas Emissions — primary "
                "smelter intensity by region.",
        "url": "https://international-aluminium.org/",
        "used_for": "알루미늄 sector SEE",
    },
    "Novelis_Korea": {
        "cat": "report",
        "date": "2014 (회사 발표) · FY2026 10-K",
        "cite": "Novelis — 영주·울산 압연 능력 약 100만t (2014 보도자료). "
                "FY2026 10-K: 전사 재활용 투입 비중 61%.",
        "url": "https://investors.novelis.com/news-events/press-releases/detail/1341",
        "used_for": "노벨리스 코리아 프리셋 생산량 · 재활용 비중 가정",
    },
    "Hyundai_SR_2025": {
        "cat": "report",
        "date": "2025 (2024 실적)",
        "cite": "현대제철 2025 지속가능경영보고서 p.114 — 2024 조강: 고로 12,449천t, 전기로 5,645천t.",
        "url": "https://k-esg.org/common/fdown?pfiId=4149",
        "used_for": "현대제철 고로·전기로 프리셋 생산량",
    },
    "Hanil_SR_2025": {
        "cat": "report",
        "date": "2025 (2024 실적)",
        "cite": "한일시멘트 2025 지속가능경영보고서 p.122 — 2024 클링커 생산량 8,156천t (한일현대 포함).",
        "url": "https://www.hanilcement.com/static/download/Hanil_2025_Sustainability_Report.pdf",
        "used_for": "시멘트 프리셋 생산량",
    },
    "Stegra_2026": {
        "cat": "report",
        "date": "2026 (회사 발표·보도)",
        "cite": "Stegra(구 H2 Green Steel) — 보덴 1단계 연 250만t, 가동 2027년 초로 지연(GMK Center); "
                "강재 1t당 200kg CO₂ 미만(회사 발표); EU Innovation Fund 지원(CINEA).",
        "url": "https://stegra.com/en/news-and-stories/is-the-steel-really-green",
        "used_for": "Stegra 프리셋 생산량·SEE",
    },
    "ECB_FX_2026_10_30": {
        "cat": "market",
        "date": "2026-10-30",
        "cite": "European Central Bank euro foreign exchange reference rates — 2026-10-30: "
                "USD 1.1172, KRW 1,491.76 per EUR.",
        "url": "https://www.ecb.europa.eu/stats/policy_and_exchange_rates/euro_reference_exchange_rates/html/eurofxref-graph-usd.en.html",
        "used_for": "표시 통화 환율 기본값",
    },
    "Hyundai_Steel_2024": {
        "cat": "report",
        "date": "2024 (annual)",
        "cite": "현대제철 지속가능성보고서 (2024). EAF 라인 + 친환경 강재 EU 수출 전략.",
        "url": "https://www.hyundai-steel.com/",
        "used_for": "현대제철 공정 개요 (EAF 직접배출 원단위는 공시 없음 → IEA 범위 사용)",
    },
    "IEA_Steel_Roadmap_2020": {
        "cat": "report",
        "date": "2020-10",
        "cite": "IEA (2020). Iron and Steel Technology Roadmap, p.39·43 — direct CO₂ intensity: "
                "BF-BOF 1.2, scrap-EAF 0.04, gas DRI-EAF 1.0 t/t crude steel (direct + indirect 2.2 / 0.3 / 1.4).",
        "url": "https://iea.blob.core.windows.net/assets/eb0c8ec1-3665-4959-97d0-187ceca189a8/Iron_and_Steel_Technology_Roadmap.pdf",
        "used_for": "전기로·DRI 직접배출 원단위",
    },
    "AsiaCement_2024": {
        "cat": "report",
        "date": "2024-06",
        "cite": "아시아시멘트 (2024). 2024 지속가능경영보고서 — 클링커당 배출 집약도 0.79 tCO₂e/t (2023, "
                "Scope 1+2), 한라시멘트 0.83. 증권사 6개사 평균 0.821.",
        "url": "https://kind.krx.co.kr/external/2024/06/27/000377/20240627000712/2024%20%EC%A7%80%EC%86%8D%EA%B0%80%EB%8A%A5%EA%B2%BD%EC%98%81%EB%B3%B4%EA%B3%A0%EC%84%9C.pdf",
        "used_for": "시멘트 클링커 한국 평균 0.81",
    },
    "IFA_Fertilizer": {
        "cat": "report",
        "date": "2023",
        "cite": "International Fertilizer Association (IFA) (2023). Energy Efficiency and CO₂ "
                "Emissions in Ammonia Production.",
        "url": "https://www.ifastat.org/",
        "used_for": "비료/NH₃ sector SEE",
    },
    "IEA_Ammonia_2021": {
        "cat": "report",
        "date": "2021-10",
        "cite": "IEA (2021). Ammonia Technology Roadmap — natural gas SMR direct 1.8 tCO₂/t NH₃ "
                "(global average all feedstocks 2.4).",
        "url": "https://www.fertilizer.org/wp-content/uploads/2023/03/2021_IEA_Ammonia-Technology-Roadmap.pdf",
        "used_for": "가스 SMR 암모니아 참고값 (한국은 국내 생산 없음)",
    },
    "IEA_Hydrogen_2024": {
        "cat": "report",
        "date": "2024-09 (Global Hydrogen Review)",
        "cite": "IEA (2024). Global Hydrogen Review 2024. Gray vs Blue H₂ emission intensity, "
                "production cost.",
        "url": "https://www.iea.org/reports/global-hydrogen-review-2024",
        "used_for": "수소 sector SEE",
    },
    "IEA_H2_Definitions_2023": {
        "cat": "report",
        "date": "2023",
        "cite": "IEA (2023). Towards hydrogen definitions based on their emissions intensity — "
                "unabated gas 10–14 kgCO₂e/kgH₂, of which upstream/midstream 1–5.",
        "url": "https://www.iea.org/reports/towards-hydrogen-definitions-based-on-their-emissions-intensity/executive-summary",
        "used_for": "회색수소 생산 공정 배출 ~9 (상류 제외)",
    },
    "SK_ES_H2": {
        "cat": "report",
        "date": "2024",
        "cite": "SK E&S (2024). Blue Hydrogen Roadmap. Boryeong LNG terminal + CCS · "
                "EU 수출 잠재력.",
        "url": "https://eng.skens.com/",
        "used_for": "한국 수소 EU 수출 전망",
    },
    "Northern_Lights_2024": {
        "cat": "report",
        "date": "2024 (operational)",
        "cite": "Northern Lights JV (Equinor/Shell/TotalEnergies, 2024). 1.5 Mt/yr transport & "
                "storage, ~€800M CAPEX. Greenfield blue H₂ benchmark.",
        "url": "https://norlights.com/",
        "used_for": "Blue H₂ + CCS 검증",
    },
    "IEA_Elec_Maps_2024": {
        "cat": "report",
        "date": "2024 (live database)",
        "cite": "IEA / Electricity Maps (2024). Grid Carbon Intensity Database (live).",
        "url": "https://app.electricitymaps.com/",
        "used_for": "Grid 배출계수",
    },
    "KR_GRID_2023": {
        "cat": "regulation",
        "date": "2025-12 (2023년 값 확정)",
        "cite": "기후에너지환경부 (2025). 국가 전력 배출계수 2023년 0.4173 tCO₂eq/MWh (소비단 기준, "
                "2020~22 평균 0.4541 대비 −8.1%).",
        "url": "https://www.korea.kr/briefing/pressReleaseView.do?newsId=156735726",
        "used_for": "한국 전력 평균 0.417",
    },
    "EEX_EUA": {
        "cat": "market",
        "date": "live (daily)",
        "cite": "EEX — European Energy Exchange. EU ETS Spot, Futures & Options. "
                "EUA 가격 데이터 (€/tCO₂).",
        "url": "https://www.eex.com/en/markets/environmental-markets/eu-ets-spot-futures-options",
        "used_for": "EUA 가격",
    },
    "Sandbag_Carbon": {
        "cat": "market",
        "date": "live (daily price viewer)",
        "cite": "Sandbag — Carbon Price Viewer. EUA 일별 가격 추적.",
        "url": "https://sandbag.be/carbon-price-viewer/",
        "used_for": "EUA 자동 fetch (GitHub Actions)",
    },
    "GMK_EUA_2030": {
        "cat": "report",
        "date": "2025",
        "cite": "GMK Center (2025). Carbon price in the EU ETS to hit €126/t by 2030 "
                "(consensus forecast range €80~147).",
        "url": "https://gmk.center/en/infographic/carbon-price-in-the-eu-ets-to-hit-e126-t-by-2030/",
        "used_for": "EUA 장기 전망",
    },
    "TradingEcon_EUA": {
        "cat": "market",
        "date": "live (daily)",
        "cite": "Trading Economics — EU Carbon Permits historical data.",
        "url": "https://tradingeconomics.com/commodity/carbon",
        "used_for": "EUA 시계열",
    },
    "MOTIE_CBAM": {
        "cat": "report",
        "date": "2024 (범부처 TF)",
        "cite": "산업통상자원부 (2024). CBAM 대응 범부처 TF — 한국 영향 분석 및 지원방안.",
        "url": "https://www.motie.go.kr/",
        "used_for": "한국 정부 CBAM 대응",
    },
    "EU_IR_2026_2498": {
        "cat": "regulation",
        "date": "2026-11-16 (OJ L 2026/2498)",
        "cite": "Commission Implementing Regulation (EU) 2026/2498 — deduction of carbon prices effectively paid "
                "in third countries (CBAM Art.9). Annex II lists K-ETS (rebate form: free allowances). "
                "Reduction = €EFF_CP × Q ÷ yearly reference CBAM certificate price; yearly average FX; "
                "international credits only Art.6-authorised, max 10%.",
        "url": "https://eur-lex.europa.eu/legal-content/EN/TXT/HTML/?uri=OJ:L_202602498",
        "used_for": "K-ETS 차감 방법",
    },
    "ME_K_ETS": {
        "cat": "report",
        "date": "2024 (운영 현황) · 가격 2026-10",
        "cite": "환경부 (2024). 「온실가스 배출권의 할당 및 거래에 관한 법률」 K-ETS 운영 현황. "
                "K-ETS 가격: KAU25 2026-08-20 종가 ₩30,100 · 9/7 ₩29,950, "
                "KAU26 2026-09-23 ₩30,150 · 10/2 ₩29,600/tCO₂ "
                "(한국거래소; 4차 계획기간 할당 강화로 1년 새 약 3.5배).",
        "url": "https://www.law.go.kr/",
        "used_for": "K-ETS 가격 (CBAM 차감 가능성)",
    },
    "MayerBrown_Omnibus": {
        "cat": "report",
        "date": "2025-10 (post-Omnibus analysis)",
        "cite": "Mayer Brown (Oct 2025). EU Adopts CBAM Simplification Regulation: 10 Key Amendments "
                "and Challenges Ahead.",
        "url": "https://www.mayerbrown.com/en/insights/publications/2025/10/eu-adopts-cbam-simplification-regulation-10-key-amendments-and-challenges-ahead",
        "used_for": "Omnibus 단순화 규정 — 법무법인 분석",
    },
    "ReedSmith_CBAM": {
        "cat": "report",
        "date": "2025-11",
        "cite": "Reed Smith (Nov 2025). What you need to know as CBAM simplification comes into effect.",
        "url": "https://www.reedsmith.com/our-insights/blogs/viewpoints/102lr9t/what-you-need-to-know-as-cbam-simplification-comes-into-effect/",
        "used_for": "Omnibus 시행 실무 가이드",
    },
}


def ref_link(ref_id: str, label: str = None) -> str:
    if ref_id not in REFS:
        return f"[{ref_id}]"
    r = REFS[ref_id]
    text = label or ref_id
    return f"[{text}]({r['url']})" if r.get("url") else text


# 호버 툴팁 사전
TOOLTIPS = {
    "SEE": (
        "Specific Embedded Emissions — 단위 제품당 내재 탄소배출량 [tCO₂/t]\n"
        "■ 직접배출 + 전력 간접배출 — 간접배출은 시멘트·비료만 포함\n"
        "■ EU CBAM은 verified 데이터 우선, 미제출 시 default 값 + mark-up\n"
        "■ 출처: EU Regulation 2023/956 Annex IV, IR 2025/2621"
    ),
    "CBAM": (
        "Carbon Border Adjustment Mechanism — EU 탄소국경조정제도\n"
        "■ 근거법: EU Regulation 2023/956\n"
        "■ 본격 시행: 2026.1.1 (definitive phase)\n"
        "■ 6개 sector: 철강, 시멘트, 알루미늄, 비료, 수소, 전력"
    ),
    "EUA": (
        "EU Emissions Allowance — EU ETS 탄소배출권 가격 [€/tCO₂]\n"
        "■ CBAM 인증서 가격 = EUA 주간 평균\n"
        "■ 2025 평균 ~€75, 2026 예상 ~€85, 2030 컨센서스 €126\n"
        "■ 출처: ICE / EEX, Sandbag, GMK Center"
    ),
    "Phase-in": (
        "CBAM Phase-in — benchmark분 무상할당 공제가 줄어드는 비율\n"
        "■ 2026: 2.5%, 2027: 5%, 2028: 10%, 2029: 22.5%\n"
        "■ 2030: 48.5%, 2031: 61%, 2032: 73.5%, 2033: 86%, 2034: 100%\n"
        "■ 공제 = benchmark × (1 − phase-in). benchmark 초과분은 처음부터 전액 부과"
    ),
    "Free benchmark": (
        "EU Free Allocation Benchmark — EU 무상할당 기준값 [tCO₂/t]\n"
        "■ Sector·공정별 상위 10% 효율 평균 기반\n"
        "■ 무상할당 공제 = benchmark × CBAM factor. SEE가 공제보다 크면 그 차이에 CBAM 부과\n"
        "■ 철강 BF-BOF: 1.370, DRI-EAF: 0.481, Scrap-EAF: 0.072 (HRC 기준)"
    ),
    "ETS": (
        "Emissions Trading System — 배출권 거래제\n"
        "■ EU ETS: EUA 거래\n"
        "■ K-ETS: 한국 배출권 거래제 (2026-10 약 ₩3만/tCO₂)\n"
        "■ CBAM은 EU ETS 가격을 기준값으로 사용"
    ),
    "Phase-in factor": (
        "연도별 phase-in (= 100% − CBAM factor)\n"
        "■ 2026 2.5%, 2030 48.5%, 2034 100%\n"
        "■ benchmark분 무상할당 공제에만 적용 — benchmark 초과분은 전액 부과"
    ),
    "Embedded emissions": (
        "내재 배출량 — 제품 생산 과정에서 발생한 누적 CO₂\n"
        "■ 직접배출 (Scope 1) — 철강·알루미늄·수소는 이것만\n"
        "■ 시멘트·비료는 전력 간접배출 (Scope 2)도 포함"
    ),
    "BF-BOF": (
        "Blast Furnace + Basic Oxygen Furnace — 고로-전로 일관제철법\n"
        "■ 코크스 + 철광석 → 용선 → 강. 가장 보편적·고배출\n"
        "■ POSCO·현대제철 주력 공정. SEE ~2.0 tCO₂/t"
    ),
    "DRI-EAF": (
        "Direct Reduced Iron + Electric Arc Furnace — 직접환원철 + 전기로\n"
        "■ 천연가스 또는 수소로 직접 환원 → 전기로 용해\n"
        "■ H2-DRI는 차세대 친환경 철강. SEE ~0.4~0.85"
    ),
    "Scrap-EAF": (
        "Scrap-based Electric Arc Furnace — 고철 기반 전기로\n"
        "■ 고철 + 전기 → 강. 가장 친환경 (재활용)\n"
        "■ 현대제철 EAF 라인. SEE ~0.40 tCO₂/t"
    ),
    "CCS": (
        "Carbon Capture and Storage — 탄소 포집·저장\n"
        "■ 후연소(post), 전연소(pre), 산소연소(oxy)\n"
        "■ 90~99% 포집율. SEE를 직접 감축\n"
        "■ 자매 도구: CCUS_benchmark에서 기술별 비용 비교"
    ),
    "COCA": (
        "Cost Of Carbon Avoided — 회피된 CO₂ 톤당 비용 [USD/tCO₂]\n"
        "■ CCS 도입 비용을 격리량으로 나눈 값\n"
        "■ 자매 CCUS 도구의 핵심 KPI"
    ),
    "Free allowance": (
        "EU ETS Free Allocation — 무상할당량\n"
        "■ Carbon leakage 우려 sector에 EU 사업자에게 무상 부여\n"
        "■ CBAM 시행과 함께 phase-out (2026 97.5% → 2034 0%)"
    ),
}


# ======================================================================
# 핵심 계산 함수
# ======================================================================

def get_markup(sector_key: str, year: int) -> float:
    """기본값 mark-up (IR 2025/2621, IR 2026/1740로 정정).
    철강·시멘트·알루미늄·수소: 2026 10% → 2027 20% → 2028+ 30%
    비료: 1% (계속)
    전력: 0% (mark-up 없음)
    """
    if sector_key == "fertilizer":
        return 1.0
    if sector_key == "electricity":
        return 0.0
    if year <= 2026:
        return 10.0
    return 20.0 if year == 2027 else 30.0


def calc_unit_cbam(SEE: float, benchmark: float, eua_price_eur: float,
                   year: int, mark_up_pct: float = 0.0,
                   k_ets_credit_eur: float = 0.0,
                   scenario: str = "current") -> dict:
    """
    단위 제품당 CBAM 부담 (IR 2025/2620, 집행위 CBAM Q&A 3.7–3.8).
    인증서 수 = 내재배출 SEE×(1+mark-up) − 무상할당 공제 benchmark×CBAM factor×CSCF.
    → benchmark 초과분은 2026년부터 전액 부과되고, phase-in으로 늘어나는 건
      benchmark분 공제가 줄어드는 몫이다. 2034년부터는 내재배출 전량에 부과.
    k_ets_credit_eur: 한국 K-ETS 등 수출국 carbon price 차감액 (€/t product).
                     EU CBAM Reg 2023/956 Art.9에 따라 verified 지불액 차감 가능.
    결과가 음수면 0 (제품별 — Q&A 4.32).
    인증서 가격은 certificate_price() — 2026년분은 분기 평균, 2027년부터 EUA 입력값.
    scenario: 'current'(현행법) 또는 'reform_2040'(ETS 개편안, 제안).
    """
    pi = phase_in(year, scenario)
    price = certificate_price(year, eua_price_eur)
    effective_SEE = SEE * (1.0 + mark_up_pct / 100.0)
    free_allocation = benchmark * cbam_factor(year, scenario) * CSCF
    obligation = max(0.0, effective_SEE - free_allocation)   # 인증서 수 [tCO₂/t product]
    gross_unit_cost_eur = obligation * price
    # K-ETS 차감 (음수 방지)
    net_unit_cost_eur = max(0.0, gross_unit_cost_eur - k_ets_credit_eur)
    return {
        "gap": max(0.0, SEE - benchmark),   # benchmark 초과분 (참고 지표)
        "phase_in": pi,
        "cert_price": price,
        "free_allocation": free_allocation,
        "effective_SEE": effective_SEE,
        "obligation": obligation,
        "gross_unit_cost_eur": gross_unit_cost_eur,
        "k_ets_credit_eur": k_ets_credit_eur,
        "unit_cost_eur": net_unit_cost_eur,    # K-ETS 차감 후
        "below_benchmark": SEE <= benchmark,
    }


def calc_kets_credit(SEE: float, kets_price_krw: float, fx_eur_krw: float,
                     credit_share_pct: float = 100.0) -> float:
    """K-ETS 차감액 (€/t product) = SEE × K-ETS 가격 × verified 비율
    fx_eur_krw: KRW/EUR 환율
    credit_share_pct: verified 100% / partial 50% / none 0%
    """
    kets_price_eur = kets_price_krw / fx_eur_krw   # KRW/tCO₂ → EUR/tCO₂
    return SEE * kets_price_eur * (credit_share_pct / 100.0)


def calc_total_cbam(annual_production_mt: float, eu_export_share_pct: float,
                    SEE: float, benchmark: float, eua_price_eur: float,
                    year: int, mark_up_pct: float = 0.0,
                    k_ets_credit_eur: float = 0.0,
                    scenario: str = "current") -> dict:
    """연간 CBAM 총 부담."""
    eu_export_t = annual_production_mt * 1e6 * (eu_export_share_pct / 100.0)
    unit = calc_unit_cbam(SEE, benchmark, eua_price_eur, year, mark_up_pct, k_ets_credit_eur,
                          scenario=scenario)
    annual_eur = unit["unit_cost_eur"] * eu_export_t
    annual_gross_eur = unit["gross_unit_cost_eur"] * eu_export_t
    annual_kets_credit_eur = unit["k_ets_credit_eur"] * eu_export_t
    return {
        **unit,
        "eu_export_t": eu_export_t,
        "annual_cost_eur": annual_eur,             # K-ETS 차감 후 net
        "annual_gross_cost_eur": annual_gross_eur, # K-ETS 차감 전 gross
        "annual_kets_credit_eur": annual_kets_credit_eur,
    }


SENS_VARS = ("SEE", "eua", "export", "fx", "kets")


def cbam_sensitivity(annual_production_mt: float, eu_export_share_pct: float,
                     SEE: float, benchmark: float, eua_price_eur: float, year: int,
                     mark_up_pct: float, fx_eur_krw: float, kets_price_krw: float,
                     kets_share_pct: float, use_kets: bool, scenario: str,
                     pct: float = 20.0, vary_see: bool = True, krw_output: bool = True,
                     n: int = 2000, seed: int = 0) -> dict:
    """입력을 ±pct% 흔들 때 연간 CBAM 부담이 얼마나 움직이는가.

    토네이도: 변수 하나만 −pct% / +pct%로 바꾼 값. 몬테카를로: 모든 변수를 서로 독립인
    삼각분포(최빈값 = 현재 입력, 범위 ±pct%)로 동시에 뽑아 P10·P50·P90.
    변수: SEE, EUA, EU 수출 비중(100% 상한), 원/유로 환율, K-ETS 차감(가격×비율 — 둘은 곱으로만 들어가
    효과가 같다). 환율은 K-ETS 차감(원→유로)과 원화 표시 금액에 작용한다.
    krw_output: True면 결과를 원화로, False면 유로로 낸다. vary_see: 기본값 모드처럼 SEE가 법정값이면 False.
    """
    import random

    keys = [k for k in SENS_VARS
            if not (k == "SEE" and not vary_see)
            and not (k == "kets" and not use_kets)
            and not (k == "fx" and not use_kets and not krw_output)]

    def run(m):
        see = SEE * m.get("SEE", 1.0)
        fx = fx_eur_krw * m.get("fx", 1.0)
        credit = (calc_kets_credit(see, kets_price_krw * m.get("kets", 1.0), fx, kets_share_pct)
                  if use_kets else 0.0)
        r = calc_total_cbam(
            annual_production_mt=annual_production_mt,
            eu_export_share_pct=min(100.0, eu_export_share_pct * m.get("export", 1.0)),
            SEE=see, benchmark=benchmark,
            eua_price_eur=eua_price_eur * m.get("eua", 1.0), year=year,
            mark_up_pct=mark_up_pct, k_ets_credit_eur=credit, scenario=scenario,
        )
        return r["annual_cost_eur"] * (fx if krw_output else 1.0)

    f = pct / 100.0
    base = run({})
    rows = [{"key": k, "low": run({k: 1.0 - f}), "high": run({k: 1.0 + f})} for k in keys]
    rows.sort(key=lambda r: abs(r["high"] - r["low"]), reverse=True)

    rng = random.Random(seed)
    sims = sorted(run({k: rng.triangular(1.0 - f, 1.0 + f, 1.0) for k in keys}) for _ in range(n))

    def q(x):
        return sims[min(n - 1, int(round(x * (n - 1))))]

    return {"base": base, "rows": rows, "keys": keys, "p10": q(0.10), "p50": q(0.50), "p90": q(0.90)}


def required_SEE_reduction(SEE: float, benchmark: float, year: int,
                           scenario: str = "current") -> dict:
    """해당 연도 CBAM을 0으로 만들려면 SEE를 무상할당 공제(benchmark × CBAM factor) 이하로."""
    target = benchmark * cbam_factor(year, scenario) * CSCF
    if SEE <= target:
        return {"target": target, "required": 0.0, "required_pct": 0.0, "already_zero": True}
    gap = SEE - target
    return {
        "target": target,
        "required": gap,
        "required_pct": gap / SEE * 100.0,
        "already_zero": False,
    }


def ccs_avoided_cbam(SEE: float, benchmark: float, capture_rate: float,
                     eua_price_eur: float, year: int,
                     eu_export_t: float, mark_up_pct: float = 0.0,
                     k_ets_credit_eur: float = 0.0,
                     scenario: str = "current") -> dict:
    """CCS 도입 시 CBAM 회피액. K-ETS 차감 후 net 비교."""
    new_SEE = SEE * (1.0 - capture_rate)
    base = calc_unit_cbam(SEE, benchmark, eua_price_eur, year, mark_up_pct, k_ets_credit_eur,
                          scenario=scenario)
    new = calc_unit_cbam(new_SEE, benchmark, eua_price_eur, year, mark_up_pct, k_ets_credit_eur,
                         scenario=scenario)
    avoided_unit = base["unit_cost_eur"] - new["unit_cost_eur"]
    avoided_annual = avoided_unit * eu_export_t
    return {
        "new_SEE": new_SEE,
        "base_unit_cost": base["unit_cost_eur"],
        "new_unit_cost": new["unit_cost_eur"],
        "avoided_unit": avoided_unit,
        "avoided_annual_eur": avoided_annual,
        "captured_co2_t": SEE * capture_rate * eu_export_t,
    }


def ccs_npv_analysis(SEE: float, benchmark: float, capture_rate: float,
                     eua_price_eur: float, eu_export_t: float,
                     ccs_capex_usd_per_tpy: float, ccs_opex_usd_per_tco2: float,
                     fx_eur_usd: float,
                     start_year: int = 2026, ccs_online_year: int = 2030,
                     ccs_lifetime_yr: int = 20, discount_rate: float = 0.08,
                     ramping_curve: list = None,
                     mark_up_pct: float = 10.0,
                     k_ets_credit_eur: float = 0.0,
                     scenario: str = "current") -> dict:
    """CCS 도입 NPV 분석 — 가동개시 연도 + ramping + 할인율 반영.

    가정:
      - CCS 가동 전(start_year~ccs_online_year-1): 회피액 0, CAPEX 분할 지출 없음
        (단순화 — CAPEX는 ccs_online_year에 일시 집중)
      - 가동 후: ramping_curve에 따라 점진 capture rate
      - 수명 종료(ccs_online_year + ccs_lifetime_yr) 후 분석 종료
    """
    if ramping_curve is None:
        # 기본 ramping: 1년차 70%, 2년차 85%, 3년차+ 100% capture (target 대비)
        ramping_curve = [0.70, 0.85, 1.00]

    # 포집 plant 규모 = 이론 최대 = SEE × 수출량 × capture_rate (target)
    target_capture_t_yr = SEE * capture_rate * eu_export_t
    capex_total_usd = ccs_capex_usd_per_tpy * target_capture_t_yr
    capex_total_eur = capex_total_usd / fx_eur_usd

    end_year = ccs_online_year + ccs_lifetime_yr
    yearly = []
    npv_avoided = 0.0
    npv_cost = 0.0

    for y in range(start_year, end_year + 1):
        t = y - start_year
        df = 1.0 / ((1.0 + discount_rate) ** t)

        if y < ccs_online_year:
            avoided = 0.0
            cost = 0.0
        elif y == ccs_online_year:
            # CAPEX 일시 집중 (단순화)
            ramp_idx = 0
            ramp = ramping_curve[ramp_idx]
            actual_capture_rate = capture_rate * ramp
            avoided_dict = ccs_avoided_cbam(
                SEE, benchmark, actual_capture_rate, eua_price_eur, y,
                eu_export_t, mark_up_pct, k_ets_credit_eur,
                scenario=scenario,
            )
            avoided = avoided_dict["avoided_annual_eur"]
            opex_usd = ccs_opex_usd_per_tco2 * avoided_dict["captured_co2_t"]
            cost = capex_total_eur + opex_usd / fx_eur_usd
        else:
            # 가동 중
            ramp_idx = min(y - ccs_online_year, len(ramping_curve) - 1)
            ramp = ramping_curve[ramp_idx]
            actual_capture_rate = capture_rate * ramp
            avoided_dict = ccs_avoided_cbam(
                SEE, benchmark, actual_capture_rate, eua_price_eur, y,
                eu_export_t, mark_up_pct, k_ets_credit_eur,
                scenario=scenario,
            )
            avoided = avoided_dict["avoided_annual_eur"]
            opex_usd = ccs_opex_usd_per_tco2 * avoided_dict["captured_co2_t"]
            cost = opex_usd / fx_eur_usd

        npv_avoided += avoided * df
        npv_cost += cost * df
        yearly.append({
            "year": y,
            "phase_in": phase_in(y, scenario),
            "avoided_eur": avoided,
            "cost_eur": cost,
            "df": df,
        })

    npv_net = npv_avoided - npv_cost
    bep_year = None
    cum_avoided = 0.0
    cum_cost = 0.0
    for row in yearly:
        cum_avoided += row["avoided_eur"]
        cum_cost += row["cost_eur"]
        if cum_avoided >= cum_cost and bep_year is None and row["year"] > ccs_online_year:
            bep_year = row["year"]

    return {
        "yearly": yearly,
        "capex_total_eur": capex_total_eur,
        "npv_avoided_eur": npv_avoided,
        "npv_cost_eur": npv_cost,
        "npv_net_eur": npv_net,
        "bep_year": bep_year,
        "ccs_online_year": ccs_online_year,
        "lifetime": ccs_lifetime_yr,
        "discount_rate": discount_rate,
    }


# 감축 수단 라이브러리 (탭 ④ 시뮬레이터용)
ABATEMENT_OPTIONS = [
    {
        "key": "ccs_90",
        "label": "🟦 CCS 90% (자매 CCUS 도구)",
        "applies_to": ["steel_BF_BOF", "cement_clinker", "fertilizer_NH3",
                        "hydrogen_gray", "electricity", "aluminum_primary"],
        "reduction_pct": 90.0,
        "trl": 9,
        "note": "Post-combustion amine 표준. 자매 CCUS 도구의 기술 비교 가능.",
    },
    {
        "key": "ccs_95",
        "label": "🟦 CCS 95% (Calcium Looping)",
        "applies_to": ["cement_clinker", "steel_BF_BOF", "electricity"],
        "reduction_pct": 95.0,
        "trl": 7,
        "note": "Calcium Looping은 시멘트와 자연 통합 (CaO 공유). 자매 도구 참조.",
    },
    # ─── DRI-H₂ 3분할 (수소 색깔별) ───
    {
        "key": "dri_h2_gray",
        "label": "🟧 DRI-H₂ Gray (-30%)",
        "applies_to": ["steel_BF_BOF"],
        "reduction_pct": 30.0,
        "trl": 9,
        "note": "Gray H₂(SMR) 기반 DRI. SMR 자체 배출 때문에 감축 효과 제한적.",
    },
    {
        "key": "dri_h2_blue",
        "label": "🟦 DRI-H₂ Blue (-76%)",
        "applies_to": ["steel_BF_BOF"],
        "reduction_pct": 76.0,
        "trl": 7,
        "note": "Blue H₂(SMR + CCS 90%) 기반 DRI. 중간 단계 솔루션.",
    },
    {
        "key": "dri_h2_green",
        "label": "🟢 DRI-H₂ Green (-95%)",
        "applies_to": ["steel_BF_BOF"],
        "reduction_pct": 95.0,
        "trl": 6,
        "note": "Green H₂(전해, RE 기반) 기반 DRI. Stegra(구 H2 Green Steel) 모델. 그린수소 가용성·가격 의존.",
    },
    {
        "key": "eaf_full",
        "label": "🟢 BF→Scrap-EAF 전환 (-78%)",
        "applies_to": ["steel_BF_BOF"],
        "reduction_pct": 78.0,
        "trl": 9,
        "note": "고철 기반 전기로. 현대제철 EAF 모델. 고철 수급 중요.",
    },
    {
        "key": "re100",
        "label": "🟡 RE100 / Grid 청정화 (-15%)",
        # CBAM은 철강·알루미늄·수소의 전력 간접배출을 세지 않으므로 전력 sector에만 적용
        "applies_to": ["electricity"],
        "reduction_pct": 15.0,
        "trl": 9,
        "note": "전력 grid factor 감축. CBAM 대상 배출이 줄어드는 건 전력 sector뿐 "
                "(철강·알루미늄·수소는 간접배출 미포함).",
    },
    # ─── Bio-CCS sector 확장 (시멘트·철강 추가) ───
    {
        "key": "beccs",
        "label": "🌱 Bio-CCS (-110%, 음의 배출)",
        "applies_to": ["fertilizer_NH3", "electricity",
                        "cement_clinker", "steel_BF_BOF"],
        "reduction_pct": 110.0,
        "trl": 6,
        "note": "Biomass + CCS. 음의 배출 가능. 시멘트(LafargeHolcim CHRYSALIS), "
                "철강(Vale charcoal) 사례. 바이오매스 공급 제약.",
    },
    {
        "key": "energy_eff",
        "label": "🟧 에너지 효율 개선 (-10%)",
        "applies_to": ["steel_BF_BOF", "cement_clinker", "fertilizer_NH3",
                        "aluminum_primary", "hydrogen_gray"],
        "reduction_pct": 10.0,
        "trl": 9,
        "note": "공정 최적화·열회수. 단기 적용 가능. 가장 빠른 개선책.",
    },
]


# ======================================================================
# 사이드바
# ======================================================================
with st.sidebar:
    st.markdown("<div class='sidebar-brand'><b>입력</b> · 바꾸면 모든 탭이 다시 계산됩니다</div>",
                unsafe_allow_html=True)
    with st.expander("1. 회사·제품", expanded=True):
        preset_keys = list(PRESETS.keys())
        preset_labels = [PRESETS[k]["label"] for k in preset_keys]

        if "preset_select" not in st.session_state:
            st.session_state["preset_select"] = "kr_posco_BF"
            apply_preset()   # 첫 화면에도 기본 프리셋 값(회사명 등)을 채운다

        preset_choice = st.selectbox(
            "프리셋 선택",
            options=preset_keys,
            format_func=lambda k: PRESETS[k]["label"],
            key="preset_select",
            on_change=apply_preset,
            help="한국 주요 기업 시나리오를 자동 채움. 선택 후 개별 입력 미세조정 가능.",
        )
        st.caption(f"_{PRESETS[preset_choice]['description']}_")
        if preset_choice != "custom":
            _pid = f"preset.{preset_choice}"
            st.caption("값 근거 — " + " · ".join(
                f"{lab}: **{status_label(f'{_pid}.{fld}')}**"
                for lab, fld in (("생산량", "annual_production_mt"), ("EU 비중", "eu_export_share_pct"),
                                 ("SEE", "user_SEE"))) + " (자료 > 출처의 근거표 참조)")

        # 도메인 입력

        # Sector 선택
        sector_keys = list(LIT.keys())
        if "sector_lit" not in st.session_state:
            st.session_state["sector_lit"] = PRESETS[preset_choice]["sector_lit"]
        sector_lit = st.selectbox(
            "Sector / 공정",
            options=sector_keys,
            format_func=lambda k: f"{LIT[k]['name']}",
            key="sector_lit",
            help="EU CBAM 6개 sector 중 선택. 공정별 default benchmark 자동 적용.",
        )
        _prods = PRODUCTS.get(LIT[sector_lit]["sector_key"])
        product_cn = None
        if _prods:
            if st.session_state.get("product_cn") not in _prods:
                st.session_state["product_cn"] = next(iter(_prods))
            product_cn = st.selectbox(
                "제품 (CN 코드)",
                options=list(_prods),
                format_func=lambda c: _prods[c]["name"],
                key="product_cn",
                help=("제품마다 EU benchmark(IR 2025/2620)와 한국 기본값(IR 2026/1740)이 다르다. "
                      "냉연·도금재는 열연보다 benchmark가 크고, 알루미늄 판·박은 한국 기본값이 괴보다 훨씬 크다. "
                      "Verified SEE는 고른 제품 1톤 기준으로 넣을 것."),
            )
        recycled_pct = 0.0
        if LIT[sector_lit].get("bm_route") == "K":
            st.session_state.setdefault("al_recycled_pct", 0.0)
            recycled_pct = st.number_input(
                "재생(2차) 원료 비율 (%)",
                min_value=0.0, max_value=100.0, step=5.0, format="%.0f",
                key="al_recycled_pct",
                help=("투입 알루미늄 중 스크랩 재용해(2차) 괴의 비율. 실측(Verified) SEE를 쓸 때 무상할당 공제 "
                      "benchmark를 primary (K)와 재생 (L) 값의 가중평균으로 계산 (IR 2025/2620 식 4). "
                      "SEE도 같은 원료 구성 기준이어야 한다. 기본값 모드에는 영향 없음."),
            )
        sector = product_sector(sector_lit, product_cn, recycled_pct)

        # 회사명 (자동·직접 입력) — key 위젯은 session_state로만 값을 준다 (value= 동시 지정 시 경고)
        st.session_state.setdefault("company_name", "Custom Company")
        company_name = st.text_input(
            "회사명 (선택)",
            key="company_name",
            help="결과·차트에 표시될 라벨",
        )

        # 연 생산량 — sector별 단위 분기
        if sector_lit == "electricity":
            prod_unit_label = "GWh/yr"
            prod_unit_caption = "MWh/yr"
        else:
            prod_unit_label = "Mt/yr (백만톤)"
            prod_unit_caption = "t/yr"
        st.session_state.setdefault("annual_production_mt", rv("preset.kr_posco_BF.annual_production_mt"))
        annual_production_mt = st.number_input(
            f"연 생산량 ({prod_unit_label})",
            min_value=0.001, max_value=500.0,
            step=0.1, format="%.3f",
            key="annual_production_mt",
            help=("단위: 백만 톤(Mt). 전력 sector의 경우 GWh로 입력 "
                  "(내부적으로 1 GWh = 1,000 MWh = 0.001 Mt-equivalent로 환산)."),
        )
        # Bug fix #1 (2026-05): electricity sector는 GWh → Mt-MWh 동등치(/1000)로 환산.
        # calc_total_cbam이 *1e6을 곱하므로 GWh/1000 * 1e6 = MWh가 되어 일관성 유지.
        # session_state는 raw 입력값 유지, local 변수만 환산.
        if sector_lit == "electricity":
            st.caption(
                f"≈ {annual_production_mt * 1000:,.0f} {prod_unit_caption} "
                f"(내부 환산: {annual_production_mt:.3f} GWh → "
                f"{annual_production_mt / 1000.0:.6f} Mt-MWh 등가)"
            )
            annual_production_mt = annual_production_mt / 1000.0   # GWh → Mt-MWh
        else:
            st.caption(f"≈ {annual_production_mt * 1e6:,.0f} {prod_unit_caption}")

        # EU 수출 비중
        st.session_state.setdefault("eu_export_share_pct", rv("preset.kr_posco_BF.eu_export_share_pct"))
        eu_export_share_pct = st.number_input(
            "EU 수출 비중 (%)",
            min_value=0.0, max_value=100.0,
            step=0.5, format="%.2f",
            key="eu_export_share_pct",
            help=("총 생산량 중 EU 수출분 비율 (0 ~ 100). CBAM 부과 대상 base. "
                  "2027년부터 노르웨이·아이슬란드 수출분도 포함 (EEA 결정 283/2026)."),
        )

        # SEE (사용자 자체 데이터 우선)
        # key 위젯 기본값은 session_state로만 준다 (SEE 산정기 적용 버튼이 이 값을 바꿈)
        st.session_state.setdefault("see_mode_radio", "Verified 자체 데이터")
        see_mode = st.radio(
            "SEE 입력 방식",
            ["EU Default 사용 (mark-up 적용)", "한국 평균 사용", "Verified 자체 데이터"],
            key="see_mode_radio",
            help=("SEE = Specific Embedded Emissions, 단위 제품당 내재 탄소배출량 [tCO₂/t]. "
                  "직접배출(Scope 1) 기준, 시멘트·비료만 전력 간접배출(Scope 2) 포함. "
                  "2024.7 이후 verified 데이터 의무, 미제출 시 default + mark-up. "
                  "출처: EU Reg 2023/956 Annex IV, IR 2025/2621"),
        )
        # Mark-up은 사이드바 하단의 analysis_year 결정 후 자동 적용 (get_markup)
        if see_mode == "EU Default 사용 (mark-up 적용)":
            user_SEE = sector["default_SEE"]
            mark_up_pct = 10.0   # 임시값 — analysis_year 입력 후 자동 갱신
            st.caption(f"⚠️ Default {user_SEE:.3f} {sector['unit']} (mark-up은 분석연도 따라 자동)")
        elif see_mode == "한국 평균 사용":
            user_SEE = sector["kr_avg_SEE"]
            mark_up_pct = 0.0
            _m = rv_meta(f"sector.{sector_lit}.kr_avg_SEE")
            st.caption(f"한국 평균 {user_SEE:.3f} {sector['unit']} — "
                       f"**{status_label(f'sector.{sector_lit}.kr_avg_SEE')}**: {_m['note']}")
        else:
            st.session_state.setdefault("user_SEE", float(sector["kr_avg_SEE"]))
            user_SEE = st.number_input(
                f"Verified SEE ({sector['unit']})",
                min_value=0.0, max_value=20.0,
                step=0.01, format="%.3f",
                key="user_SEE",
                help="제3자 검증된 자체 SEE 데이터. CBAM 본격 시행 후 의무.",
            )
            mark_up_pct = 0.0

        # 무상할당 공제 benchmark — 기본값을 쓰면 기본값 생산경로의 benchmark를 쓴다
        active_benchmark = sector["eu_benchmark"]
        # SEE 산정 탭 값을 적용했고 sector·SEE가 그대로면 실측 공제(Column A 연쇄)를 쓴다
        see_calc = st.session_state.get("see_calc_applied")
        if (see_calc and see_mode == "Verified 자체 데이터"
                and sector_lit == see_calc["sector_lit"] and abs(user_SEE - see_calc["see"]) < 1e-9):
            active_benchmark = see_calc["benchmark"]
            st.caption(f"SEE 산정기 값 사용 중 — 실측 공제 benchmark **{active_benchmark:.3f}** "
                       f"(Column B {sector['eu_benchmark']:.3f} 대신)")
            st.button("산정기 값 해제", key="see_calc_clear", on_click=clear_see_calc)
        elif see_mode == "EU Default 사용 (mark-up 적용)" and "default_benchmark" in sector:
            active_benchmark = sector["default_benchmark"]
            st.caption(f"EU benchmark: **{active_benchmark:.3f}** {sector['unit']} "
                       f"(기본값 생산경로 기준 — 공정별 값은 {sector['eu_benchmark']:.3f})")
        elif "bm_mix_note" in sector:
            st.caption(f"EU benchmark: **{active_benchmark:.3f}** {sector['unit']} "
                       f"({sector['bm_mix_note']})")
        else:
            st.caption(f"EU benchmark: **{active_benchmark:.3f}** {sector['unit']}")

        # CBAM 내재배출 범위 — 철강·알루미늄·수소는 직접배출만 (기본값표의 간접배출 "N/A")
        if sector["sector_key"] in ("steel", "aluminum", "hydrogen"):
            st.caption("철강·알루미늄·수소는 CBAM이 **직접배출만** 셉니다. "
                       "전력 간접배출(Scope 2)은 SEE에 넣지 마세요.")

    with st.expander("2. 가격·연도·시나리오", expanded=True):
        # 경제성 가정

        # EUA 자동 fetch
        eua_default, eua_date, eua_mode = load_eua_price()
        eua_price = st.number_input(
            "EUA 가격 (€/tCO₂)",
            min_value=20.0, max_value=300.0,
            value=float(eua_default), step=1.0, format="%.1f",
            help=("EU Emissions Allowance — EU ETS 탄소배출권 가격 [€/tCO₂]. "
                  "CBAM 인증서 가격: 2026년분은 분기 평균(발표값 반영), 2027년부터 EUA 주간 평균 — "
                  "이 입력값은 미발표 분기와 2027년 이후 가격 가정으로 쓰임. "
                  "2025 평균 ~€75, 2026 예상 ~€85, 2030 컨센서스 €126. "
                  "출처: ICE / EEX, Sandbag, GMK Center"),
        )
        if eua_mode == "auto":
            st.caption(f"자동 fetch (`{eua_date}`)")
        elif eua_mode == "fallback":
            st.caption(f"⚠️ JSON 미존재 — 기본값 €{rv('param.eua_fallback'):.0f} 사용 중")
        else:
            st.caption(f"GitHub Actions 주1회 갱신 예정 (`data/eua_price.json`)")
        _published = " · ".join(f"{q} €{p:.2f}" for q, p in CBAM_CERT_PRICE_2026.items())
        st.caption(f"2026년분 인증서 가격 **€{certificate_price(2026, eua_price):.2f}** "
                   f"(발표 {_published}, 미발표 분기는 위 EUA)")

        # 환율
        fx_eur_usd = st.number_input(
            "환율 (USD/EUR)",
            min_value=0.8, max_value=1.5,
            value=rv("param.fx_usd_per_eur"), step=0.01, format="%.3f",
            help=(f"{rv_meta('param.fx_usd_per_eur')['as_of']} 시장 환율 기준 (1유로 = "
                  f"{rv('param.fx_usd_per_eur')} 달러). 본인 회계 환율로 수정 가능."),
        )
        fx_usd_krw = st.number_input(
            "환율 (KRW/USD)",
            min_value=800, max_value=2000,
            value=int(rv("param.fx_krw_per_usd")), step=10,
            help=(f"{rv_meta('param.fx_krw_per_usd')['as_of']} 시장 환율 기준 (1달러 = "
                  f"{rv('param.fx_krw_per_usd'):,}원). 본인 헤지/회계 환율로 수정 가능."),
        )
        fx_eur_krw = fx_eur_usd * fx_usd_krw   # 파생값

        # 규제 시나리오 — 기본은 현행법. 개편안은 제안 단계라 선택형으로만 제공
        reg_scenario = st.radio(
            "규제 시나리오",
            list(SCENARIOS.keys()),
            format_func=lambda k: SCENARIOS[k],
            index=0,
            key="reg_scenario",
            help=("현행법: 2034년 무상할당 공제 0%. 2040 개편안(2026-07-17 집행위 제안): "
                  "2028년부터 공제가 완만히 줄고 2034~2037년 15% 유지, 2038년 0%. "
                  "2026-12 이사회 입장 합의 무산, 의회 본회의 표결은 2027년으로 미뤄짐 — 집행위안 그대로 계산."),
        )
        full_year = 2034 if reg_scenario == "current" else 2038   # 무상할당 공제가 0이 되는 해
        if reg_scenario != "current":
            st.warning("⚠️ 2040 개편안은 집행위 **제안** 단계로 확정되지 않았습니다 "
                       "(COM(2026) 616). 참고용으로만 쓰세요.")

        # 분석 연도 — 항목 이름·도움말은 시나리오와 무관해야 한다
        # (위젯 식별에 쓰여서, 바뀌면 선택이 2026으로 초기화됨)
        analysis_year = st.selectbox(
            "분석 연도 (Phase-in 적용)",
            options=list(range(2026, 2039)),
            index=0,
            format_func=lambda y: f"{y}년",
            help=("phase-in만큼 benchmark분 무상할당 공제가 줄어듦. "
                  "현행법 2034년, 2040 개편안 2038년에 100%(공제 0)"),
        )
        st.caption(f"{analysis_year}년 phase-in **{phase_in(analysis_year, reg_scenario)*100:.1f}%** "
                   f"· 무상할당 공제 {cbam_factor(analysis_year, reg_scenario)*100:.1f}%")

        # ─── Mark-up 자동 결정 (sector × year) ─────────────────────
        # 철강·시멘트·알루미늄·수소 2026 10% → 2027 20% → 2028+ 30%, 비료 1%
        auto_markup = get_markup(sector["sector_key"], analysis_year)
        if see_mode == "EU Default 사용 (mark-up 적용)":
            mark_up_pct = auto_markup
            st.caption(f"자동 mark-up: **{mark_up_pct:.0f}%** "
                       f"({sector['sector_key']}, {analysis_year}년 기준 — IR 2025/2621)")

        # 표시 통화 — 계산은 EUR(CBAM 인증서 통화)로 하고 화면 금액만 바꾼다
        CURRENCIES = {"KRW": "원화", "USD": "달러", "EUR": "유로"}
        st.session_state.setdefault("display_currency", "KRW")
        CUR = st.radio(
            "표시 통화",
            list(CURRENCIES),
            format_func=CURRENCIES.get,
            horizontal=True,
            key="display_currency",
            help="모든 금액(KPI·표·차트)을 이 통화로 표시. EUA·인증서 가격처럼 원래 유로로 정해지는 "
                 "가격은 유로 그대로 둡니다. 환율은 위 입력값.",
        )

    with st.expander("3. K-ETS 차감 · 수출가", expanded=False):
        # ─── K-ETS 차감 (한국 할당대상업체) ─────────────────────
        use_kets = st.checkbox(
            "K-ETS 지불액 차감 (Art.9 · IR 2026/2498)",
            value=False,
            help=("K-ETS에서 실제로 낸 탄소가격은 인증을 받아 CBAM 인증서 수에서 뺄 수 있음 "
                  "(Reg 2023/956 Art.9, 세부 규칙 IR 2026/2498 — K-ETS는 인정 제도 목록에 포함). "
                  "무상할당분은 빠지고, 원화는 연평균 환율로 환산. 신고서에 자동 반영되지 않아 납부 증빙과 "
                  "독립 인증을 갖춰 직접 청구해야 함. 기본값 SEE를 쓰면 실제 지불액 대신 집행위가 레지스트리에 "
                  "올릴 한국 기본 탄소가격을 쓴다 (미공표 — 이 계산기는 입력 가격으로 근사)."),
        )
        if use_kets:
            kets_price_krw = st.number_input(
                "K-ETS 가격 (₩/tCO₂)",
                min_value=1000, max_value=50000,
                value=int(rv("param.kets_price_krw")), step=500,
                help="K-ETS 시장 가격(KAU26). 2026-10 기준 약 ₩30,000 (10/2 종가 ₩29,600, 1년 전 ₩8,000대).",
            )
            kets_credit_share = st.slider(
                "Verified 차감 비율 (%)",
                min_value=0, max_value=100, value=int(rv("param.kets_credit_share_pct")), step=5,
                help=("배출량 중 실제로 돈을 내고 산 배출권의 비율. IR 2026/2498 Art.9는 무상할당분을 "
                      "차감에서 뺀다. 4차 계획기간(2026~2030) 철강·시멘트·석유화학 등은 100% 무상할당이라 "
                      "할당량을 넘겨 사들인 몫만 인정됨 — 회사 실제 구매 비율로 바꿔 쓰세요. "
                      "기본 10%는 할당량을 조금 넘겨 사는 경우의 가정치."),
            )
            k_ets_credit_eur = calc_kets_credit(
                user_SEE, kets_price_krw,
                fx_eur_krw, kets_credit_share,
            )
            st.caption(f"차감액: **€{k_ets_credit_eur:.2f}/t product**")
        else:
            k_ets_credit_eur = 0.0
            kets_price_krw = rv("param.kets_price_krw")
            kets_credit_share = 0


        # ─── EU 수출 평균가 (인상률 KPI 계산용) ───────────────────
        st.markdown("**EU 수출 평균가**")
        DEFAULT_REF_PRICES = {k: rv(f"param.export_price_usd.{k}") for k in LIT}
        ref_unit_price = st.number_input(
            f"평균 수출가 (USD/{sector['product_unit']})",
            min_value=10, max_value=10000,
            value=DEFAULT_REF_PRICES.get(sector_lit, 700),
            step=10,
            help=("EU 수출가 인상률 KPI 산정용 분모. LME(알루미늄), "
                  "SBB(철강), CemNet(시멘트) 등 시장가 기준. 본인의 실제 수출가로 조정."),
        )

# ======================================================================
# 메인 화면 — 헤더
# ======================================================================
_news_items, _news_updated, _news_mode = load_cbam_news()
_reg_feed = reg_alerts.fetch_feed()
_reg_ack = reg_alerts.load_ack()
_reg_pending = reg_alerts.pending_alerts(_reg_feed, _reg_ack)
if _reg_feed is None:
    _reg_chip = ""
elif _reg_pending:
    _reg_chip = (f"<span class='reg-chip warn'><a href='#reg-alerts'>규정 변경 알림 "
                 f"{len(_reg_pending)}건</a></span>")
else:
    _reg_chip = (f"<span class='reg-chip'><a href='{reg_alerts.REG_TRACKER_URL}' target='_blank'>"
                 f"규정 추적 최신 · 반영 {reg_alerts.acknowledged_count(_reg_feed, _reg_ack)}건</a></span>")
st.markdown(
    f"""
<div class='app-header'>
    <div class='app-title'>EU CBAM 영향 계산기</div>
    <div class='app-sub'>한국 수출기업의 EU 탄소국경조정제도(CBAM) 비용 추정 · 확정기간 2026–2034 ·
        자매 도구 <a href='{CCUS_APP_URL}' target='_blank'>CCUS 벤치마크 ↗</a></div>
    <div class='app-meta'>
        <span>산정 규칙 IR 2025/2547 · 2620 · 2621</span>
        <span>기본값 IR 2026/1740 정정 반영</span>
        <span>EUA {eua_price:.2f} €/t ({eua_date})</span>
        <span>환율 1€ = {fx_eur_krw:,.0f}원 · {fx_eur_usd:.3f} USD</span>
        <span>공지 갱신 {_news_updated}</span>
        {_reg_chip}
    </div>
</div>
""",
    unsafe_allow_html=True,
)

# 자매 도구 reg_tracker가 찾은 규정 변경 중 아직 반영하지 않은 것 (data/reg_ack.json 으로 확인 처리)
if _reg_pending:
    _imp_label = {"high": ("높음", "bad"), "medium": ("보통", "warn"), "low": ("낮음", "")}
    _rows = []
    for _a in _reg_pending:
        _lbl, _cls = _imp_label.get(_a.get("importance"), ("-", ""))
        _by_path = {}
        for t in _a["targets"]:
            for sym in str(t.get("symbol", "")).split(","):
                if sym.strip() not in ("", "-"):
                    _by_path.setdefault(t["path"], []).append(sym.strip())
        _locs = " · ".join(f"{p} ({', '.join(dict.fromkeys(s))})" for p, s in _by_path.items())
        _rows.append(
            f"<div class='reg-item'><span class='reg-imp {_cls}'>{_lbl}</span>"
            f"<div><a href='{html_escape(_a.get('url', ''))}' target='_blank'>{html_escape(_a.get('title', ''))}</a>"
            f"<div class='reg-head'>{html_escape(_a.get('headline', ''))}</div>"
            f"<div class='reg-loc'>영향 위치: {html_escape(_locs)} · 감지 {html_escape(_a.get('detected', ''))}</div>"
            f"</div></div>"
        )
    st.markdown(
        f"""
<div class='insight-box warn reg-box' id='reg-alerts'>
    <strong>규정 변경 알림 {len(_reg_pending)}건</strong> — 이 계산기의 기본값·계수에 영향을 줄 수 있는 개정이 있습니다.
    반영한 뒤 <code>data/reg_ack.json</code>에 알림 id를 적으면 사라집니다.
    {''.join(_rows)}
</div>
""",
        unsafe_allow_html=True,
    )

# ======================================================================
# 메인 계산 (사이드바 입력 기반) — K-ETS 차감 포함
# ======================================================================
result = calc_total_cbam(
    annual_production_mt=annual_production_mt,
    eu_export_share_pct=eu_export_share_pct,
    SEE=user_SEE,
    benchmark=active_benchmark,
    eua_price_eur=eua_price,
    year=analysis_year,
    mark_up_pct=mark_up_pct,
    k_ets_credit_eur=k_ets_credit_eur, scenario=reg_scenario,
)

# 통화 변환 helper
# ── 표시 통화 환산 — 환율 입력: fx_eur_usd = 1유로당 달러, fx_usd_krw = 1달러당 원 ──
CUR_RATE = {"KRW": fx_eur_krw, "USD": fx_eur_usd, "EUR": 1.0}[CUR]
MONEY_UNIT = {"KRW": "억원", "USD": "$M", "EUR": "€M"}[CUR]     # 총액 차트·표 단위
PER_T_UNIT = {"KRW": "원/t", "USD": "$/t", "EUR": "€/t"}[CUR]


def money(eur: float, per_t: bool = False, sign: bool = False) -> str:
    """유로 금액 → 선택 통화 문자열."""
    v = eur * CUR_RATE
    if CUR == "KRW":
        if per_t:
            return f"{v:+,.0f}원/t" if sign else f"{v:,.0f}원/t"
        return fmt_krw_amt(v, sign=sign)
    sym = "$" if CUR == "USD" else "€"
    num = (f"{v:+,.2f}" if sign else f"{v:,.2f}") if per_t else (
        f"{v / 1e9:+,.2f}B" if sign and abs(v) >= 1e9 else f"{v / 1e9:,.2f}B" if abs(v) >= 1e9
        else f"{v / 1e6:+,.2f}M" if sign else f"{v / 1e6:,.2f}M")
    if num.startswith(("+", "-")):
        return f"{num[0]}{sym}{num[1:]}" + ("/t" if per_t else "")
    return f"{sym}{num}" + ("/t" if per_t else "")


def money_md(eur: float, per_t: bool = False, sign: bool = False) -> str:
    """마크다운용 — '$' 두 개가 수식으로 해석되지 않게 이스케이프."""
    return money(eur, per_t, sign).replace("$", "\\$")


def money_axis(eur_total: float) -> float:
    """총액 → 차트 숫자 (억원 / $M / €M)."""
    v = eur_total * CUR_RATE
    return v / 1e8 if CUR == "KRW" else v / 1e6


def money_per_t(eur: float) -> float:
    return eur * CUR_RATE

# ======================================================================
# 자동 인사이트 박스
# ======================================================================
gap_pct = (result["gap"] / max(user_SEE, 0.001)) * 100.0
already_zero = result["gross_unit_cost_eur"] == 0

if already_zero:
    # 무상할당 공제는 매년 줄어든다 — 부담이 처음 생기는 해를 함께 안내
    first_cost_year = next(
        (y for y in range(analysis_year + 1, 2039)
         if result["effective_SEE"] > active_benchmark * cbam_factor(y, reg_scenario) * CSCF),
        None,
    )
    later_msg = (f" 다만 공제가 매년 줄어 <strong>{first_cost_year}년</strong>부터 부담이 생깁니다."
                 if first_cost_year else "")
    insight_class = "good"
    insight_header = f"✓ {company_name} ({sector['name']})"
    insight_badge = f"<span class='good'>CBAM 0</span>"
    insight_msg = (
        f"SEE <strong>{user_SEE:.3f}</strong> ≤ {analysis_year}년 무상할당 공제 "
        f"<strong>{result['free_allocation']:.3f}</strong> {sector['unit']} "
        f"(benchmark {active_benchmark:.3f} × {cbam_factor(analysis_year, reg_scenario)*100:.1f}%) — "
        f"{analysis_year}년 CBAM 부담 없음.{later_msg}"
    )
elif result["gap"] == 0:
    insight_class = "warn"
    insight_header = f"⚠ {company_name}"
    insight_badge = f"<span class='warn'>benchmark 이하</span>"
    insight_msg = (
        f"SEE <strong>{user_SEE:.3f}</strong> ≤ benchmark "
        f"<strong>{active_benchmark:.3f}</strong>이지만 {analysis_year}년 무상할당 공제가 "
        f"{cbam_factor(analysis_year, reg_scenario)*100:.1f}%로 줄어 연간 부담 "
        f"<span class='warn'>{money_md(result['annual_cost_eur'])}</span>"
        f" 발생."
    )
elif gap_pct < 20:
    insight_class = "warn"
    insight_header = f"⚠ {company_name}"
    insight_badge = f"<span class='warn'>+{gap_pct:.1f}% 초과</span>"
    insight_msg = (
        f"SEE <strong>{user_SEE:.3f}</strong> vs benchmark "
        f"<strong>{active_benchmark:.3f}</strong>. "
        f"{analysis_year}년 연간 부담 <span class='warn'>{money_md(result['annual_cost_eur'])}</span>"
        f". "
        f"benchmark 초과분은 전액 부과되므로 <span class='warn'>에너지 효율 개선</span> · "
        f"<span class='warn'>부분 CCS</span>로 초과분부터 줄이는 게 효과적."
    )
else:
    insight_class = "bad"
    insight_header = f"⚠ {company_name}"
    insight_badge = f"<span class='bad'>+{gap_pct:.1f}% 초과</span>"
    insight_msg = (
        f"SEE <strong>{user_SEE:.3f}</strong> vs benchmark "
        f"<strong>{active_benchmark:.3f}</strong>. "
        f"{analysis_year}년 연간 부담 <span class='bad'>{money_md(result['annual_cost_eur'])}</span>"
        f". "
        f"<span class='warn'>CCS 90%</span> 또는 <span class='warn'>공정 전환(DRI-H₂/EAF)</span> 권장 → "
        f"<strong>감축·CCUS</strong> 탭에서 회피액을 계산해 보세요."
    )

st.markdown(
    f"""
<div class='insight-box {insight_class}'>
    <div style='display: flex; align-items: center; gap: 10px; margin-bottom: 6px;'>
        <div style='font-weight: 500; font-size: 0.95rem; color: #111827;'>{insight_header}</div>
        <div style='margin-left: auto; background: #F1F3F6; font-size: 0.7rem; padding: 2px 8px; border-radius: 4px;'>{insight_badge}</div>
    </div>
    <div>{insight_msg}</div>
</div>
""",
    unsafe_allow_html=True,
)

# ======================================================================
# 핵심 KPI 카드 (4대)
# ======================================================================
col1, col2, col3, col4 = st.columns(4)

with col1:
    st.metric(
        f"연간 CBAM ({analysis_year})",
        money(result["annual_cost_eur"]),
        delta=f"인증서 {result['obligation'] * result['eu_export_t']:,.0f} tCO₂",
        delta_color="off",
    )

with col2:
    st.metric(
        "단위 제품당 CBAM",
        money(result["unit_cost_eur"], per_t=True),
        delta=f"인증서 {result['obligation']:.3f} tCO₂/t",
        delta_color="off",
    )

with col3:
    # EU 수출가 인상률 — 사이드바에서 받은 사용자 입력 ref_unit_price 사용
    cbam_unit_usd = result["unit_cost_eur"] * fx_eur_usd   # 1유로 = fx_eur_usd 달러
    price_uplift_pct = (cbam_unit_usd / max(ref_unit_price, 1)) * 100.0
    st.metric(
        "EU 수출가 인상률",
        f"{price_uplift_pct:+.2f}%",
        delta=f"≈ {cbam_unit_usd:.1f} USD/t ÷ 수출가 {ref_unit_price:,} USD",   # '$'는 수식 기호로 해석돼 쓰지 않음
        delta_color="off",
        help=f"기준: 사이드바에서 입력한 EU 수출가 {ref_unit_price:,} USD/{sector['product_unit']}",
    )

with col4:
    # CCS 90% 도입 시 회피액 — K-ETS 차감 후 net 비교
    avoided = ccs_avoided_cbam(
        SEE=user_SEE, benchmark=active_benchmark,
        capture_rate=0.90, eua_price_eur=eua_price,
        year=analysis_year, eu_export_t=result["eu_export_t"],
        mark_up_pct=mark_up_pct,
        k_ets_credit_eur=k_ets_credit_eur, scenario=reg_scenario,
    )
    st.metric(
        "CCS 90% 회피 가능",
        money(avoided["avoided_annual_eur"]),
        delta="포집률 90% 가정 · 연간",
        delta_color="off",
        help="감축·CCUS 탭에서 기술별 비교",
    )

# ======================================================================
# 탭 5개 — 결과 / 업종·기업 비교 / SEE 산정 / 감축·CCUS / 자료
# ======================================================================
TAB_RESULT, TAB_COMPARE, TAB_SEE, TAB_ACTION, TAB_DOCS = st.tabs(
    ["결과", "업종·기업 비교", "SEE 산정 (철강)", "감축·CCUS", "자료"]
)
with TAB_DOCS:
    DOC_METHOD, DOC_REFS, DOC_NEWS, DOC_GUIDE = st.tabs(["방법론", "출처", "CBAM 공지", "설명서"])


# ────────────── 탭 ① 종합 영향 ──────────────
with TAB_COMPARE:
    st.subheader("업종별 비교 — 한국 평균 SEE 기준")

    # 4대 KPI 2x2 비교 (모든 sector × user 입력 시나리오)
    rows = []
    for k, v in LIT.items():
        unit_calc = calc_unit_cbam(
            SEE=v["kr_avg_SEE"], benchmark=v["eu_benchmark"],
            eua_price_eur=eua_price, year=analysis_year, mark_up_pct=0, scenario=reg_scenario,
        )
        rows.append({
            "Sector": v["name"],
            "Short": SHORT_NAMES[k],
            "SEE (kr)": v["kr_avg_SEE"],
            "Benchmark": v["eu_benchmark"],
            "Gap": unit_calc["gap"],
            "Unit cost (€/t)": unit_calc["unit_cost_eur"],
            "color": v["color"],
        })
    df_overview = pd.DataFrame(rows).sort_values("Unit cost (€/t)", ascending=False)

    # ────────────── 차트: SEE vs Benchmark ──────────────
    st.markdown("##### 한국 평균 SEE vs EU Benchmark")
    fig1 = go.Figure()
    fig1.add_trace(go.Bar(
        y=df_overview["Short"], x=df_overview["SEE (kr)"],
        name="한국 평균 SEE", orientation="h",
        marker_color=C_PRIMARY,
    ))
    fig1.add_trace(go.Bar(
        y=df_overview["Short"], x=df_overview["Benchmark"],
        name="EU Benchmark", orientation="h",
        marker_color="#A3AEC2",
    ))
    fig1.update_layout(
        title=None,                   # 'undefined' 텍스트 노출 방지
        barmode="group", template=PLOTLY_TEMPLATE,
        height=440,
        margin=dict(l=10, r=10, t=20, b=70),
        paper_bgcolor=C_BG, plot_bgcolor=C_BG,
        xaxis=dict(title=dict(text="tCO₂/단위제품", standoff=12)),
        yaxis=dict(title=None),
        legend=dict(
            orientation="h",
            yanchor="bottom", y=-0.28,
            xanchor="center", x=0.5,
            bgcolor="rgba(0,0,0,0)",
        ),
    )
    lock_static(fig1)
    st.plotly_chart(fig1, width="stretch", config=PLOTLY_CONFIG)

    # ────────────── 표: 9개 sector 단위 CBAM cost ──────────────
    st.markdown("<br>", unsafe_allow_html=True)
    st.markdown(
        f"<h5 style='color:#111827; margin: 12px 0 8px 0;'>"
        f"{analysis_year}년 단위 CBAM cost — 9개 sector 상세 비교"
        f"</h5>",
        unsafe_allow_html=True,
    )
    df_show = df_overview[[
        "Sector", "SEE (kr)", "Benchmark", "Gap",
        "Unit cost (€/t)"
    ]].copy()
    df_show["SEE (kr)"] = df_show["SEE (kr)"].map(lambda x: f"{x:.3f}")
    df_show["Benchmark"] = df_show["Benchmark"].map(lambda x: f"{x:.3f}")
    df_show["Gap"] = df_show["Gap"].map(lambda x: f"{x:.3f}")
    df_show["Unit cost (€/t)"] = df_show["Unit cost (€/t)"].map(lambda x: money(x, per_t=True))
    df_show.columns = ["Sector", "한국 SEE", "EU benchmark", "Gap", f"단가 {PER_T_UNIT} ({analysis_year})"]
    st.dataframe(df_show, hide_index=True, width="stretch")
    st.caption(
        f"↑ {analysis_year}년 무상할당 공제 = benchmark × {cbam_factor(analysis_year, reg_scenario)*100:.1f}% · "
        f"인증서 가격 €{certificate_price(analysis_year, eua_price):.2f}/tCO₂ 적용. "
        f"Unit cost 내림차순 정렬 — 부담 큰 sector가 위."
    )


# ────────────── 탭 ② Sector별 분석 ──────────────
with TAB_COMPARE:
    st.divider()
    st.subheader(f"선택 업종 상세 — {sector['name']}")

    col_a, col_b, col_c = st.columns([1, 1, 1])
    with col_a:
        st.metric("Default SEE (CBAM)", f"{sector['default_SEE']:.3f}", help="한국 기본값 — IR 2025/2621 (IR 2026/1740 정정)")
    with col_b:
        st.metric("한국 평균 SEE", f"{sector['kr_avg_SEE']:.3f}", help="한국 산업 평균")
    with col_c:
        st.metric("EU Free benchmark", f"{sector['eu_benchmark']:.3f}", help="EU 무상할당 기준")

    st.markdown("---")
    st.markdown(f"**공정**: {sector['process']}")
    st.markdown(f"**제품**: {sector['product']} · 단위: {sector['unit']}")
    st.markdown(f"**한국 EU 수출액 (2021)**: ${sector['kr_eu_export_usd_2021']/1e9:.2f}B")

    # Gap 시각화
    fig_gap = go.Figure()
    categories = ["EU Best (free)", "EU Benchmark", "Default (mark-up)", "한국 평균", "Gray/old proc"]
    values = [
        sector["eu_benchmark"] * 0.5,
        sector["eu_benchmark"],
        sector["default_SEE"] * 1.10,
        sector["kr_avg_SEE"],
        sector["default_SEE"] * 1.30,
    ]
    colors = [C_GOOD, C_PRIMARY, C_WARN, C_BAD, "#6D28D9"]
    fig_gap.add_trace(go.Bar(
        x=categories, y=values, marker_color=colors,
        text=[f"{v:.2f}" for v in values], textposition="outside",
    ))
    fig_gap.add_hline(
        y=sector["eu_benchmark"], line_dash="dash", line_color="#B45309",
        annotation_text=f"Free benchmark {sector['eu_benchmark']:.2f}",
    )
    fig_gap.update_layout(
        title=f"{sector['name']} — SEE 스펙트럼",
        template=PLOTLY_TEMPLATE, height=380,
        yaxis_title=sector["unit"],
        paper_bgcolor=C_BG, plot_bgcolor=C_BG, showlegend=False,
        margin=dict(l=10, r=10, t=50, b=30),
    )
    lock_static(fig_gap)
    st.plotly_chart(fig_gap, width="stretch", config=PLOTLY_CONFIG)

    # 출처 link
    st.markdown("**이 sector 출처:**")
    for ref_id in sector.get("refs", []):
        if ref_id in REFS:
            r = REFS[ref_id]
            st.markdown(f"- {ref_link(ref_id, r['cite'][:80] + '...')}")


# ────────────── 탭 ③ 한국 기업 영향 ──────────────
with TAB_COMPARE:
    st.divider()
    st.subheader("주요 기업 프리셋 비교")
    st.caption("프리셋 기반 시뮬레이션. 사이드바에서 입력값 조정 가능. "
               "'한국 철강업계 전체' 프리셋은 기업 합계라 이 비교에서 뺐습니다.")

    company_rows = []
    for pkey, pdata in PRESETS.items():
        if pkey in ("custom", "kr_industry_steel"):
            continue
        slit = pdata["sector_lit"]
        s = product_sector(slit, pdata.get("product"), pdata["settings"].get("al_recycled_pct", 0.0))
        settings = pdata["settings"]
        prod_mt = settings.get("annual_production_mt", 1.0)
        # Bug fix #1: electricity sector는 GWh → Mt-MWh 등가로 환산
        if slit == "electricity":
            prod_mt = prod_mt / 1000.0
        share = settings.get("eu_export_share_pct", 5.0)
        see_use = settings.get("user_SEE", s["kr_avg_SEE"])
        cname = settings.get("company_name", pdata["label"])

        # Bug fix #2A v2 (2026-05-18): see_mode 조건 추가 — Verified 모드면 mark-up 0%
        # (탭 ⑥/⑦와 동일 로직. 각 preset의 user_SEE는 verified 공시값이므로 mark-up은 사용자가
        # "EU Default 사용"으로 선택했을 때만 sector × year 기준으로 자동 적용)
        company_kets = (
            calc_kets_credit(see_use, kets_price_krw, fx_eur_krw, kets_credit_share)
            if use_kets else 0.0
        )
        company_markup = (
            get_markup(s["sector_key"], analysis_year)
            if see_mode == "EU Default 사용 (mark-up 적용)" else 0.0
        )

        r = calc_total_cbam(
            annual_production_mt=prod_mt,
            eu_export_share_pct=share,
            SEE=see_use, benchmark=s["eu_benchmark"],
            eua_price_eur=eua_price, year=analysis_year,
            mark_up_pct=company_markup,
            k_ets_credit_eur=company_kets, scenario=reg_scenario,
        )
        company_rows.append({
            "Company": cname,
            "Sector": s["name"],
            "Production (Mt/yr)": prod_mt,
            "EU export (%)": share,
            "SEE": see_use,
            "Benchmark": s["eu_benchmark"],
            "_annual_eur": r["annual_cost_eur"],
            "연간 CBAM": money_axis(r["annual_cost_eur"]),
        })

    df_co = pd.DataFrame(company_rows).sort_values("_annual_eur", ascending=False)

    # Bar chart
    fig_co = px.bar(
        df_co, x="Company", y="연간 CBAM",
        text=df_co["_annual_eur"].map(money),
        color="Sector", color_discrete_sequence=["#1F3A8A", "#3B5BB5", "#64748B", "#93A5D6", "#B45309", "#0E7490", "#7C3AED", "#A3AEC2"],
    )
    fig_co.update_layout(
        title=f"{analysis_year}년 한국 주요 기업 CBAM 부담 ({MONEY_UNIT})",
        yaxis_title=f"연간 CBAM ({MONEY_UNIT})",
        template=PLOTLY_TEMPLATE, height=460,
        paper_bgcolor=C_BG, plot_bgcolor=C_BG,
        xaxis_tickangle=-25,
        margin=dict(l=10, r=10, t=50, b=80),
    )
    fig_co.update_traces(textposition="outside")
    lock_static(fig_co)
    st.plotly_chart(fig_co, width="stretch", config=PLOTLY_CONFIG)

    # 테이블
    df_co_show = df_co.copy()
    df_co_show["Production (Mt/yr)"] = df_co_show["Production (Mt/yr)"].map(lambda x: f"{x:.2f}")
    df_co_show["EU export (%)"] = df_co_show["EU export (%)"].map(lambda x: f"{x:.1f}%")
    df_co_show["SEE"] = df_co_show["SEE"].map(lambda x: f"{x:.3f}")
    df_co_show["Benchmark"] = df_co_show["Benchmark"].map(lambda x: f"{x:.3f}")
    df_co_show["연간 CBAM"] = df_co_show["_annual_eur"].map(money)
    df_co_show = df_co_show.drop(columns=["_annual_eur"])
    st.dataframe(df_co_show, hide_index=True, width="stretch")

    # 2034년 안내 — 무상할당 공제가 0이 되면 내재배출 전량에 부과
    pi_now = phase_in(analysis_year, reg_scenario)
    if pi_now < 1.0:
        ratio_msg = (f"> {full_year}년에는 무상할당 공제가 0이 되어 **내재배출 전량**에 부과됩니다 "
                     "(결과 탭에서 연도별 추이 확인).\n")
    else:
        ratio_msg = "> 이미 완전 시행(무상할당 공제 0%)으로 분석 중입니다.\n"
    st.markdown(
        f"""
> 위 표는 **{analysis_year}년 무상할당 공제 {cbam_factor(analysis_year, reg_scenario)*100:.1f}%** (phase-in {pi_now*100:.1f}%) 적용.
{ratio_msg}> 출처: {ref_link("KOTRA_CBAM")}, {ref_link("KCCI_SGI_22")}, {ref_link("InfluenceMap_KR_Steel")}
"""
    )


# ────────────── 탭 ④ 감축 시뮬레이터 ──────────────
with TAB_ACTION:
    st.subheader(f"감축 시뮬레이터 — {company_name}")

    # 4-A: 역산
    st.markdown("##### 4-A. CBAM 부담 0으로 만들려면?")

    req = required_SEE_reduction(user_SEE, active_benchmark, analysis_year,
                                 scenario=reg_scenario)
    if req["already_zero"]:
        st.success(
            f"현재 SEE {user_SEE:.3f} ≤ {analysis_year}년 무상할당 공제 {req['target']:.3f} — "
            f"**CBAM 0** 이미 달성 중입니다. 공제는 매년 줄어 {full_year}년에는 0이 됩니다."
        )
    else:
        st.markdown(
            f"""
- 현재 SEE: <strong>{user_SEE:.3f}</strong> {sector['unit']}
- {analysis_year}년 무상할당 공제: <strong>{req['target']:.3f}</strong> {sector['unit']}
  (= benchmark {active_benchmark:.3f} × CBAM factor {cbam_factor(analysis_year, reg_scenario)*100:.1f}%)
- 필요 감축량: <strong style='color:{C_BAD}'>{req['required']:.3f}</strong>
  (= <strong style='color:{C_BAD}'>−{req['required_pct']:.1f}%</strong>)
""",
            unsafe_allow_html=True,
        )

    # 4-B: 감축 수단 비교
    st.markdown("##### 4-B. 감축 수단별 효과")

    rows = []
    for opt in ABATEMENT_OPTIONS:
        applies = sector_lit in opt["applies_to"]
        new_SEE = max(0.0, user_SEE * (1.0 - opt["reduction_pct"] / 100.0))
        achieves = new_SEE <= req["target"]
        rows.append({
            "수단": opt["label"],
            "감축율": f"-{opt['reduction_pct']:.0f}%",
            "잔존 SEE": f"{new_SEE:.3f}",
            f"CBAM 0 ({analysis_year})": "✅" if achieves else "❌",
            "Sector 적합": "✅" if applies else "△",
            "TRL": opt["trl"],
            "비고": opt["note"],
        })
    df_abate = pd.DataFrame(rows)
    st.dataframe(df_abate, hide_index=True, width="stretch")

    # 4-C: CCS BEP — 자매 CCUS 도구의 모든 기술 평가 (Phase 2 live fetch)
    ccus_data, ccus_mode = load_ccus_metrics()
    fit_techs = set(CCUS_SECTOR_FIT.get(sector["ccus_sector"], []))
    all_techs = [k for k, v in ccus_data["technologies"].items()
                 if ccus_tech_applies(v, sector["ccus_sector"])]
    n_total_techs = len(all_techs)

    # 데이터 모드 표시 (live vs fallback)
    mode_badge_color = "#15803D" if ccus_mode == "live" else "#B45309"
    mode_badge_label = "LIVE (자매 도구)" if ccus_mode == "live" else "⚠️ FALLBACK (네트워크 실패)"
    st.markdown(
        f"##### 4-C. CCS 도입 시 BEP 분석 — 전체 {n_total_techs}개 기술 비교 "
        f"<span style='background:{mode_badge_color}22;color:{mode_badge_color};"
        f"font-size:0.7rem;padding:2px 8px;border-radius:4px;font-weight:500;'>"
        f"{mode_badge_label}</span>",
        unsafe_allow_html=True,
    )

    # CCS 비용 가정 — 자매 CCUS 도구와 같은 계산 (ccs_unit_cost)
    ccs_c1, ccs_c2, ccs_c3 = st.columns(3)
    with ccs_c1:
        ccs_maturity = st.selectbox(
            "CCS 플랜트 성숙도", ["NOAK", "FOAK"], key="ccs_maturity",
            format_func=lambda k: {"NOAK": "NOAK — 성숙 기술 비용 (기본)",
                                   "FOAK": f"FOAK — 첫 상용 플랜트 (CAPEX ×{rv('param.ccs_foak_mult'):g})"}[k],
            help=("기준 CAPEX는 NETL 기준 NOAK(같은 설비를 여러 번 지은 뒤의 비용). "
                  "국내 첫 CCS처럼 첫 상용 플랜트라면 FOAK를 고르세요 — 배수는 자매 도구가 "
                  "실제 플랜트 4곳 사업비에 맞춘 값."),
        )
    with ccs_c2:
        ccs_elec_krw_kwh = st.number_input(
            "포집 설비 전기 (원/kWh)", min_value=50.0, max_value=400.0,
            value=rv("param.ccs_elec_krw_kwh"), step=5.0, format="%.1f", key="ccs_elec_krw_kwh",
            help=f"펌프·압축·보조 전력 단가. 기본값: {rv_meta('param.ccs_elec_krw_kwh')['note']}",
        )
    with ccs_c3:
        ccs_gas_krw_mj = st.number_input(
            "재생 증기 연료 — 가스 (원/MJ)", min_value=5.0, max_value=60.0,
            value=rv("param.ccs_gas_krw_mj"), step=0.5, format="%.1f", key="ccs_gas_krw_mj",
            help=("흡수제 재생 증기를 가스 보일러로 만든다고 보고, 증기 단가 = 가스 ÷ 0.85 + O&M $0.5/GJ. "
                  "폐열을 쓸 수 있으면 낮춰 입력."),
        )
    ccs_foak = rv("param.ccs_foak_mult") if ccs_maturity == "FOAK" else 1.0
    ccs_elec_usd_mwh = ccs_elec_krw_kwh * 1000 / fx_usd_krw
    ccs_steam_usd_gj = ccs_steam_price_usd_gj(ccs_gas_krw_mj * 1000 / fx_usd_krw)

    def ccs_cost_for(tk: str) -> dict:
        """사업장 전체 포집량 규모로 지은 CCS의 톤당 비용 (EU 수출분에 배분해 씀)."""
        _plant_t = user_SEE * get_tech_capture_rate(ccus_data, tk) * annual_production_mt * 1e6
        return ccs_unit_cost(ccus_data["technologies"][tk], sector["ccus_sector"], _plant_t,
                             foak_mult=ccs_foak, elec_usd_mwh=ccs_elec_usd_mwh,
                             steam_usd_gj=ccs_steam_usd_gj)

    bep_rows = []
    for tk in all_techs:
        tdata = ccus_data["technologies"].get(tk)
        if not tdata:
            continue
        cap_rate = get_tech_capture_rate(ccus_data, tk)
        is_recommended = tk in fit_techs
        avoided = ccs_avoided_cbam(
            SEE=user_SEE, benchmark=active_benchmark,
            capture_rate=cap_rate, eua_price_eur=eua_price,
            year=analysis_year, eu_export_t=result["eu_export_t"],
            mark_up_pct=mark_up_pct,
            k_ets_credit_eur=k_ets_credit_eur, scenario=reg_scenario,
        )
        # 포집 톤당 비용 LCOC = CAPEX × CRF + OPEX(용매·기타·전기·증기)
        coca_usd_per_t = ccs_cost_for(tk)["lcoc"]
        ccs_cost_usd = coca_usd_per_t * avoided["captured_co2_t"]
        ccs_cost_eur = ccs_cost_usd / fx_eur_usd               # 달러 → 유로 (1유로 = fx_eur_usd 달러)
        net_eur = avoided["avoided_annual_eur"] - ccs_cost_eur
        bep_rows.append({
            "추천": "⭐" if is_recommended else "",
            "CCUS 기술": tdata.get("name", tk),
            "Short": tdata.get("short_name", ""),
            "Capture η": f"{cap_rate*100:.0f}%",
            "LCOC (USD/t)": f"${coca_usd_per_t:.0f}",
            "포집 CO₂ (t/yr)": f"{avoided['captured_co2_t']:,.0f}",
            "CCS 비용 (연)": money(ccs_cost_eur),
            "CBAM 회피 (연)": money(avoided["avoided_annual_eur"]),
            "_net": net_eur,
            "순익 (연)": money(net_eur, sign=True),
            "TRL": tdata.get("TRL", "-"),
        })
    df_bep = pd.DataFrame(bep_rows)
    df_bep = df_bep.sort_values("_net", ascending=False).drop(columns=["_net"])
    st.dataframe(df_bep, hide_index=True, width="stretch")

    n_recommended = len(fit_techs)
    last_updated = ccus_data.get("last_updated", "n/a")
    st.markdown(
        f"""
> **해석**: 자매 CCUS 도구의 **{n_total_techs}개 기술 모두** live fetch (마지막 갱신: `{last_updated}`).
> ⭐는 본 sector 적합 기술 ({n_recommended}개). 순익 내림차순 정렬 — 가장 위가 가장 경제적.
> LCOC(포집 톤당 비용) = CAPEX × CRF(8%, 25년) + OPEX(용매·기타 + 전기 + 재생 증기) — [자매 도구 ↗]({CCUS_APP_URL})와 같은 계산.
> CAPEX는 업종·기존 공장 retrofit·성숙도({ccs_maturity})·설비 규모를 보정하며, 규모는 **사업장 전체 포집량**
> (포집률 90%면 {user_SEE * 0.9 * annual_production_mt:,.2f} Mt/yr)으로 잡고 비용은 EU 수출분 포집량에만 배분합니다.
> 수송·저장(한국은 선박 수출 저장) 비용은 넣지 않았습니다.
> 단, 위 분석은 **단년도 정태 분석** — 가동개시·ramping·할인율은 아래 4-D 참조.
"""
    )

    # 4-D: NPV 기반 동태 BEP 분석 (CCS ramping + 할인율)
    st.markdown("##### 4-D. NPV 기반 동태 BEP 분석 (CCS 가동개시·ramping·할인율 반영)")
    st.caption(
        "단년도 정태(static) 분석은 'CCS가 분석 연도에 즉시 100% 가동 중'을 가정합니다. "
        "현실은 FID → 건설 → 가동까지 4~6년이 걸리고, 가동 후에도 ramping이 필요합니다. "
        "여기서는 가동 개시 연도와 ramping 곡선을 반영한 NPV 분석을 제공합니다."
    )

    npv_c1, npv_c2, npv_c3 = st.columns(3)
    with npv_c1:
        ccs_online_year = st.number_input(
            "CCS 가동 개시 연도",
            min_value=2027, max_value=2034, value=2030, step=1,
            key="ccs_online_year",
            help="FID 후 EPC 4~6년. POSCO·Norcem 사례상 2030년이 현실적.",
        )
    with npv_c2:
        discount_rate_pct = st.number_input(
            "할인율 (%)",
            min_value=3.0, max_value=15.0, value=8.0, step=0.5, format="%.1f",
            key="discount_rate_pct",
            help="WACC 기반. 한국 산업평균 7~9%, 보수적 평가는 10%+.",
        )
    with npv_c3:
        ccs_lifetime = st.number_input(
            "CCS 수명 (년)",
            min_value=10, max_value=30, value=20, step=1,
            key="ccs_lifetime",
            help="회계 감가상각 기준. 일반 화학플랜트 25년, CCS retrofit 15~20년 일반.",
        )

    npv_tech = st.selectbox(
        "NPV 분석할 기술 선택",
        options=all_techs,
        index=0,
        format_func=lambda k: ccus_data["technologies"][k].get("name", k),
        key="npv_tech_select",
    )
    npv_tdata = ccus_data["technologies"][npv_tech]
    npv_cost = ccs_cost_for(npv_tech)
    npv_result = ccs_npv_analysis(
        SEE=user_SEE, benchmark=active_benchmark,
        capture_rate=get_tech_capture_rate(ccus_data, npv_tech),
        eua_price_eur=eua_price,
        eu_export_t=result["eu_export_t"],
        ccs_capex_usd_per_tpy=npv_cost["capex_per_tpy"],
        ccs_opex_usd_per_tco2=npv_cost["opex"],
        fx_eur_usd=fx_eur_usd,
        start_year=2026,
        ccs_online_year=int(ccs_online_year),
        ccs_lifetime_yr=int(ccs_lifetime),
        discount_rate=discount_rate_pct / 100.0,
        mark_up_pct=mark_up_pct,
        k_ets_credit_eur=k_ets_credit_eur, scenario=reg_scenario,
    )

    # NPV KPI 4개
    npv_k1, npv_k2, npv_k3, npv_k4 = st.columns(4)
    with npv_k1:
        st.metric("CCS CAPEX (총)",
                  money(npv_result["capex_total_eur"]))
    with npv_k2:
        st.metric("NPV 회피액 (수명누적)",
                  money(npv_result["npv_avoided_eur"]))
    with npv_k3:
        st.metric("NPV 비용 (CAPEX+OPEX)",
                  money(npv_result["npv_cost_eur"]))
    with npv_k4:
        net_color = "normal" if npv_result["npv_net_eur"] > 0 else "inverse"
        st.metric("NPV 순익", money(npv_result["npv_net_eur"], sign=True),
                  delta=f"BEP {npv_result['bep_year'] or 'N/A'}",
                  delta_color="off")

    # 연도별 trajectory 차트
    df_npv = pd.DataFrame(npv_result["yearly"])
    df_npv["avoided_M_eur"] = df_npv["avoided_eur"].map(money_axis)   # 선택 통화 (억원 / $M / €M)
    df_npv["cost_M_eur"] = df_npv["cost_eur"].map(money_axis)
    df_npv["cum_avoided_M"] = df_npv["avoided_M_eur"].cumsum()
    df_npv["cum_cost_M"] = df_npv["cost_M_eur"].cumsum()
    df_npv["cum_net_M"] = df_npv["cum_avoided_M"] - df_npv["cum_cost_M"]

    fig_npv = go.Figure()
    fig_npv.add_trace(go.Scatter(x=df_npv["year"], y=df_npv["cum_avoided_M"],
                                  mode="lines+markers", name="누적 CBAM 회피",
                                  line=dict(color=C_GOOD, width=2.5)))
    fig_npv.add_trace(go.Scatter(x=df_npv["year"], y=df_npv["cum_cost_M"],
                                  mode="lines+markers", name="누적 CCS 비용",
                                  line=dict(color=C_BAD, width=2.5)))
    fig_npv.add_trace(go.Scatter(x=df_npv["year"], y=df_npv["cum_net_M"],
                                  mode="lines+markers", name="누적 순익",
                                  line=dict(color=C_PRIMARY, width=3, dash="solid")))
    fig_npv.add_hline(y=0, line_dash="dash", line_color=C_TEXT4)
    fig_npv.add_vline(x=int(ccs_online_year), line_dash="dot", line_color=C_HIGH,
                      annotation_text=f"가동 {int(ccs_online_year)}", annotation_position="top right")
    fig_npv.update_layout(
        title=None, template=PLOTLY_TEMPLATE, height=380,
        margin=dict(l=10, r=10, t=20, b=40),
        xaxis_title="연도", yaxis_title=f"누적 {MONEY_UNIT} (할인 미적용)",
        legend=dict(orientation="h", yanchor="bottom", y=-0.25, xanchor="center", x=0.5),
    )
    lock_static(fig_npv)
    st.plotly_chart(fig_npv, width="stretch", config=PLOTLY_CONFIG)

    if npv_result["npv_net_eur"] > 0:
        st.success(
            f"{npv_tdata.get('name', npv_tech)} 도입 권장 — "
            f"NPV 순익 {money_md(npv_result['npv_net_eur'], sign=True)}, "
            f"BEP {npv_result['bep_year'] or 'N/A'}년."
        )
    else:
        st.warning(
            f"⚠️ {npv_tdata.get('name', npv_tech)} 도입 시 NPV 적자 "
            f"{money_md(npv_result['npv_net_eur'])}. "
            f"다른 기술 선택 또는 EUA 가격·할인율 가정 점검 필요."
        )

    st.caption(
        f"가정: 분석기간 2026 ~ {int(ccs_online_year) + int(ccs_lifetime)}년 · "
        f"가동개시 일시 CAPEX \\${npv_cost['capex_per_tpy']:,.0f}/(t/yr) ({ccs_maturity}, 단순화) · "
        f"OPEX \\${npv_cost['opex']:.1f}/t (전기 {npv_cost['elec_cost']:.1f} · 증기 {npv_cost['steam_cost']:.1f} 포함) · "
        f"ramping 1년차 70% / 2년차 85% / 3년차+ 100% · "
        f"phase-in factor 연도별 자동 적용 · "
        f"K-ETS 차감 {'적용' if use_kets else '미적용'} · "
        f"할인율 {discount_rate_pct:.1f}%."
    )


# ────────────── 탭 ⑤ CCUS 연계 (stub) ──────────────
with TAB_ACTION:
    st.divider()
    st.subheader("CCUS 기술 비교 — 자매 도구 연계")

    ccus_data, ccus_mode = load_ccus_metrics()

    st.markdown(
        f"""
<div class='sister-card'>
<h4 style='margin:0 0 8px 0;'>🌫️ 자매 도구: CCUS 기술 벤치마크 (Phase 2 활성화)</h4>
한국·미국·EU의 9개 CCUS 흡수제·공정 기술의 COCA·SPECCA·CAPEX 비교 도구.<br>
이 CBAM 계산기와 <strong>live fetch 연계</strong>되어 sector별 적합 기술 자동 추천 + BEP 분석 제공.<br>
자매 도구의 <code>data/ccus_metrics.json</code>이 single source of truth.<br><br>
<strong>🚀 <a href='{CCUS_APP_URL}' target='_blank'>라이브 앱에서 직접 시뮬레이션 ↗</a></strong>
&nbsp;·&nbsp;
<a href='{CCUS_REPO_URL}' target='_blank' style='font-size:0.82rem;'>📦 GitHub repo ↗</a>
<br><br>
<small>📡 데이터 모드: <code>{ccus_mode}</code> ·
마지막 갱신: <code>{ccus_data.get('last_updated', 'n/a')}</code> ·
24h 캐시 (자동 동기화)</small>
</div>
""",
        unsafe_allow_html=True,
    )

    all_techs = [k for k, v in ccus_data["technologies"].items()
                 if ccus_tech_applies(v, sector["ccus_sector"])]
    n_total_techs_5 = len(all_techs)
    st.markdown(f"##### 자매 CCUS 도구의 {n_total_techs_5}개 기술 — 전체 비교 (현재 sector: {sector['name']})")

    fit_techs = set(CCUS_SECTOR_FIT.get(sector["ccus_sector"], []))

    rec_rows = []
    for tk in all_techs:
        tdata = ccus_data["technologies"].get(tk)
        if not tdata:
            continue
        is_recommended = tk in fit_techs
        _cc = ccs_cost_for(tk)
        coca, capex, opex = _cc["lcoc"], _cc["capex_per_tpy"], _cc["opex"]
        cap_rate = get_tech_capture_rate(ccus_data, tk)
        rec_rows.append({
            "추천": "⭐" if is_recommended else "",
            "기술": tdata.get("name", tk),
            "Short": tdata.get("short_name", ""),
            "Category": tdata.get("category", "-"),
            "LCOC (USD/t)": f"${coca:.0f}",
            "CAPEX (USD/tpy)": f"${capex:.0f}",
            "OPEX (USD/t)": f"${opex:.1f}",
            "Capture η": f"{cap_rate*100:.0f}%",
            "TRL": tdata.get("TRL", "-"),
            "_coca": coca,
        })
    df_rec = pd.DataFrame(rec_rows).sort_values("_coca", ascending=True).drop(columns=["_coca"])
    st.dataframe(df_rec, hide_index=True, width="stretch")
    n_recommended = len(fit_techs)
    st.caption(
        f"⭐ 표시: 현재 sector({sector['name']})에 적합한 기술 {n_recommended}개. "
        f"LCOC 오름차순 정렬 — 가장 저렴한 기술이 위. CAPEX·OPEX는 ④ 4-C와 같은 보정값 "
        f"({ccs_maturity} · 업종·retrofit·사업장 규모 · 전기·증기 포함). "
        f"적합도는 sector별 flue gas 농도·온도·열원 가용성 기반."
    )

    st.markdown("---")
    st.markdown(
        f"""
##### Phase 2 활성화 완료 (2026-05)

| 항목 | 상태 |
|---|---|
| 자매 도구 repo의 `data/ccus_metrics.json` (single source of truth) | |
| `load_ccus_metrics()` GitHub raw URL fetch | live |
| 24h 캐시 (`@st.cache_data ttl=86400`) | |
| CBAM 계산기의 sector_fit 매핑 (CBAM-specific) | 본 도구 유지 |
| Network 실패 시 fallback dict | |
| 자매 도구의 LIT 변경 시 24h 내 자동 반영 | |

**데이터 모드**: `{ccus_mode}` · **마지막 갱신**: `{ccus_data.get('last_updated', 'n/a')}` ·
**source**: <a href='{CCUS_JSON_URL}' target='_blank'>raw JSON ↗</a>

##### Phase 3 로드맵 (향후)

- [ ] 양 도구의 cross-validation (POSCO·시멘트 retrofit cost)
- [ ] 한국 sector × CCUS 기술 매트릭스 히트맵
- [ ] Multi-sector 포트폴리오 분석
"""
    )


# ────────────── 탭 ⑥ 시간 흐름 (2023~2038) ──────────────
with TAB_RESULT:
    st.subheader(f"{company_name} — 연도별 CBAM 부담")
    # 회사별 연도별 부담 trajectory
    fig_traj = go.Figure()
    yrs = list(range(2026, 2039))
    annual_costs_eur = []
    for y in yrs:
        # Bug fix #2B: K-ETS 차감 적용 + 연도별 mark-up 동적 적용 (2028+ 30%)
        y_markup = (
            get_markup(sector["sector_key"], y)
            if see_mode == "EU Default 사용 (mark-up 적용)" else mark_up_pct
        )
        r = calc_total_cbam(
            annual_production_mt=annual_production_mt,
            eu_export_share_pct=eu_export_share_pct,
            SEE=user_SEE, benchmark=active_benchmark,
            eua_price_eur=eua_price, year=y, mark_up_pct=y_markup,
            k_ets_credit_eur=k_ets_credit_eur, scenario=reg_scenario,
        )
        annual_costs_eur.append(r["annual_cost_eur"])
    fig_traj.add_trace(go.Bar(
        x=yrs, y=[money_axis(c) for c in annual_costs_eur],
        marker_color=[C_PRIMARY if y < 2030 else "#3B5BB5" if y < 2033 else "#93A5D6" for y in yrs],
        text=[money(c) for c in annual_costs_eur], textposition="outside",
    ))
    fig_traj.update_layout(
        title=f"{company_name} — 연간 CBAM 부담 ({MONEY_UNIT})",
        template=PLOTLY_TEMPLATE, height=420,
        paper_bgcolor=C_BG, plot_bgcolor=C_BG,
        yaxis_title=f"{MONEY_UNIT} / 년",
        margin=dict(l=10, r=10, t=50, b=30), showlegend=False,
    )
    lock_static(fig_traj)
    st.plotly_chart(fig_traj, width="stretch", config=PLOTLY_CONFIG)

    st.markdown(
        f"""
> benchmark 초과분은 **2026년부터 전액** 부과됩니다. 이후 무상할당 공제가 줄어드는 만큼 부담이 늘고, **{full_year}년**에는 공제 0 → 내재배출 전량 부과 (현행법 변곡점은 2030년: 공제 77.5% → 51.5%).
> 출처: {ref_link("Climat_be_PhaseIn")}, {ref_link("ICAP_CBAM_2026")}, {ref_link("Coolset_CBAM")}
"""
    )

    st.markdown("##### 무상할당 공제 축소 일정 (Phase-in)")

    # 선택한 시나리오는 막대, 다른 시나리오는 점선으로 비교
    years = list(range(2023, 2039))
    other_scenario = "reform_2040" if reg_scenario == "current" else "current"
    factors = [phase_in(y, reg_scenario) * 100 for y in years]
    other_factors = [phase_in(y, other_scenario) * 100 for y in years]

    fig_time = go.Figure()
    fig_time.add_trace(go.Bar(
        x=years, y=factors, name=f"Phase-in — {SCENARIOS[reg_scenario]}",
        marker_color=C_PRIMARY, text=[f"{f:.1f}%" for f in factors], textposition="outside",
    ))
    fig_time.add_trace(go.Scatter(
        x=years, y=other_factors, name=f"Phase-in — {SCENARIOS[other_scenario]}",
        mode="lines+markers", line=dict(color=C_WARN, width=2, dash="dash"),
    ))
    fig_time.update_layout(
        title="CBAM Phase-in (= 100% − 무상할당 공제 비율)",
        template=PLOTLY_TEMPLATE, height=460,
        paper_bgcolor=C_BG, plot_bgcolor=C_BG,
        yaxis=dict(title="Phase-in (%)", range=[0, 110]),
        legend=dict(orientation="h", yanchor="bottom", y=-0.18),
        margin=dict(l=10, r=10, t=50, b=60),
    )
    fig_time.add_vrect(x0=2022.5, x1=2025.5, fillcolor=C_TEXT4, opacity=0.15,
                      annotation_text="전이기간 (보고만)", annotation_position="top left")
    fig_time.add_vline(x=2026, line_dash="dash", line_color=C_HIGH,
                      annotation_text="본격 시행 시작")
    lock_static(fig_time)
    st.plotly_chart(fig_time, width="stretch", config=PLOTLY_CONFIG)


# ────────────── 탭 ⑦ Custom 입력 ──────────────
with TAB_RESULT:
    st.divider()
    st.subheader("불확실성 범위 · 어떤 입력이 가장 크게 흔드나")
    sens_pct = st.slider(
        "입력 변동 폭 (±%)", min_value=5, max_value=50, value=20, step=5, key="sens_pct",
        help=("아래 입력을 각각 현재값의 ±이 비율 안에서 바꿔 본다. 범위는 모든 입력을 동시에 "
              "삼각분포(가운데 = 현재값)로 2,000번 뽑은 P10–P90, 막대는 하나씩만 바꾼 결과."),
    )
    _sens_default = see_mode == "EU Default 사용 (mark-up 적용)"
    sens = cbam_sensitivity(
        annual_production_mt, eu_export_share_pct, user_SEE, active_benchmark, eua_price,
        analysis_year, mark_up_pct, fx_eur_krw, kets_price_krw, kets_credit_share, use_kets,
        reg_scenario, pct=sens_pct, vary_see=not _sens_default, krw_output=(CUR == "KRW"),
    )
    if CUR == "KRW":
        _s_axis, _s_fmt = (lambda v: v / 1e8), fmt_krw_amt
    else:
        _s_axis, _s_fmt = money_axis, money
    if sens["p90"] <= 0:
        st.info(f"입력이 ±{sens_pct}% 흔들려도 {analysis_year}년 부담은 0입니다 (SEE가 무상할당 공제 이하).")
    else:
        st.markdown(
            f"{analysis_year}년 연간 부담 **{_s_fmt(sens['p10'])} ~ {_s_fmt(sens['p90'])}** "
            f"(P10–P90, 현재 입력 {_s_fmt(sens['base'])})"
        )
        _f = sens_pct / 100.0
        _eu_lo = eu_export_share_pct * (1 - _f)
        _eu_hi = min(100.0, eu_export_share_pct * (1 + _f))
        _sens_label = {
            "SEE": f"SEE {user_SEE * (1 - _f):.2f}–{user_SEE * (1 + _f):.2f}",
            "eua": f"EUA €{eua_price * (1 - _f):.0f}–{eua_price * (1 + _f):.0f}",
            "export": f"EU 수출 비중 {_eu_lo:.1f}–{_eu_hi:.1f}%",
            "fx": f"환율 {fx_eur_krw * (1 - _f):,.0f}–{fx_eur_krw * (1 + _f):,.0f}원/€",
            "kets": f"K-ETS 차감 −{sens_pct}%~+{sens_pct}%",
        }
        _rows = list(reversed(sens["rows"]))   # 가장 큰 막대가 위
        _ylab = [_sens_label[r["key"]] for r in _rows]
        _b = _s_axis(sens["base"])
        _all = [_b] + [_s_axis(r[k]) for r in _rows for k in ("low", "high")]
        _pad = (max(_all) - min(_all)) * 0.22 or 1.0
        _tfmt = "{:,.0f}" if CUR == "KRW" else "{:,.1f}"
        fig_tor = go.Figure()
        for _side, _name, _color in (("low", f"입력 −{sens_pct}%", C_ACCENT),
                                     ("high", f"입력 +{sens_pct}%", C_PRIMARY)):
            _vals = [_s_axis(r[_side]) for r in _rows]
            fig_tor.add_trace(go.Bar(
                y=_ylab, x=[v - _b for v in _vals], base=_b, orientation="h",
                name=_name, marker_color=_color,
                text=[_tfmt.format(v) for v in _vals], textposition="outside", cliponaxis=False,
            ))
        fig_tor.add_vline(x=_b, line_color=C_TEXT3, line_dash="dot")
        fig_tor.update_layout(
            template=PLOTLY_TEMPLATE, barmode="overlay", height=90 + 56 * len(_rows),
            paper_bgcolor=C_BG, plot_bgcolor=C_BG,
            margin=dict(l=10, r=40, t=30, b=30),
            xaxis=dict(title=f"연간 부담 ({MONEY_UNIT})",
                       range=[min(_all) - _pad, max(_all) + _pad]),
            legend=dict(orientation="h", y=1.08, x=0),
        )
        lock_static(fig_tor)
        st.plotly_chart(fig_tor, width="stretch", config=PLOTLY_CONFIG)
        _notes = []
        if _sens_default:
            _notes.append("기본값 모드라 SEE는 법정값으로 고정")
        if not use_kets:
            _notes.append("K-ETS 차감이 꺼져 있어 해당 항목은 빠짐")
        if analysis_year == 2026:
            _notes.append("2026년분 인증서 가격은 Q1–Q3가 확정돼 EUA는 Q4 몫만 흔든다")
        if _notes:
            st.caption(" · ".join(_notes))

    st.divider()
    st.subheader("연도·EUA 가격 민감도")
    st.caption("사이드바 입력값을 그대로 사용합니다. 추가로 multi-year 비교가 가능합니다.")

    st.markdown("##### Multi-year 비교 (현재 sector·SEE 기준)")
    custom_years = st.multiselect(
        "비교할 연도 선택", options=list(range(2026, 2039)),
        default=[2026, 2030, 2034],
    )
    if custom_years:
        cust_rows = []
        for y in custom_years:
            # Bug fix #2C: K-ETS 차감 + 연도별 mark-up 동적
            y_markup = (
                get_markup(sector["sector_key"], y)
                if see_mode == "EU Default 사용 (mark-up 적용)" else mark_up_pct
            )
            r = calc_total_cbam(
                annual_production_mt=annual_production_mt,
                eu_export_share_pct=eu_export_share_pct,
                SEE=user_SEE, benchmark=active_benchmark,
                eua_price_eur=eua_price, year=y, mark_up_pct=y_markup,
                k_ets_credit_eur=k_ets_credit_eur, scenario=reg_scenario,
            )
            cust_rows.append({
                "Year": y,
                "Phase-in": f"{phase_in(y, reg_scenario)*100:.1f}%",
                "무상할당 공제": f"{cbam_factor(y, reg_scenario)*100:.1f}%",
                "인증서 가격": f"€{r['cert_price']:.2f}",
                "톤당 부담": money(r["unit_cost_eur"], per_t=True),
                "연간 부담": money(r["annual_cost_eur"]),
            })
        st.dataframe(pd.DataFrame(cust_rows), hide_index=True, width="stretch")

    st.markdown("---")
    st.markdown("##### EUA 가격 민감도")
    st.markdown("**EUA 가격 범위 (€/tCO₂)** — 민감도 분석")
    cmin, cmax = st.columns(2)
    with cmin:
        eua_min = st.number_input(
            "최저", min_value=20, max_value=300, value=60, step=5,
            key="eua_min_input",
        )
    with cmax:
        eua_max = st.number_input(
            "최고", min_value=20, max_value=300, value=130, step=5,
            key="eua_max_input",
        )
    if eua_min >= eua_max:
        st.warning("최저값은 최고값보다 작아야 합니다.")
        eua_min, eua_max = 60, 130
    eua_grid = list(range(int(eua_min), int(eua_max) + 1, 10))
    sens_rows = []
    for ep in eua_grid:
        # Bug fix #2D: K-ETS 차감 적용. EUA 변동 시에도 K-ETS는 SEE×K-ETS 가격으로 고정.
        # (K-ETS 차감은 EUA와 무관하게 한국에서 이미 지불한 금액 기준)
        r = calc_total_cbam(
            annual_production_mt=annual_production_mt,
            eu_export_share_pct=eu_export_share_pct,
            SEE=user_SEE, benchmark=active_benchmark,
            eua_price_eur=ep, year=analysis_year, mark_up_pct=mark_up_pct,
            k_ets_credit_eur=k_ets_credit_eur, scenario=reg_scenario,
        )
        sens_rows.append({"EUA (€/t)": ep, f"연간 부담 ({MONEY_UNIT})": money_axis(r["annual_cost_eur"])})
    df_sens = pd.DataFrame(sens_rows)
    fig_sens = px.line(
        df_sens, x="EUA (€/t)", y=f"연간 부담 ({MONEY_UNIT})", markers=True,
        title=f"{company_name} — EUA 가격에 따른 연간 CBAM 부담 ({analysis_year})",
    )
    fig_sens.update_traces(line_color=C_PRIMARY, marker=dict(size=8))
    fig_sens.update_layout(
        template=PLOTLY_TEMPLATE, height=400,
        paper_bgcolor=C_BG, plot_bgcolor=C_BG,
        margin=dict(l=10, r=10, t=50, b=30),
    )
    lock_static(fig_sens)
    st.plotly_chart(fig_sens, width="stretch", config=PLOTLY_CONFIG)


# ────────────── 탭 ⑧ 방법론 ──────────────
with DOC_METHOD:
    st.subheader("방법론 — 계산식과 가정")
    with st.expander("현재 입력 기준 계산 내역 · KPI 정의", expanded=False):
        st.markdown(
            f"""
**연간 CBAM 부담** = (SEE × (1+mark-up) − benchmark × CBAM factor) × 인증서 가격 × EU 수출량 − K-ETS 차감
- 현재 SEE: **{user_SEE:.3f}** {sector['unit']}
- EU benchmark: **{active_benchmark:.3f}** {sector['unit']} (초과분 {result['gap']:.3f}, {gap_pct:.1f}%)
- {analysis_year}년 무상할당 공제: **{result['free_allocation']:.3f}** (= benchmark × CBAM factor {cbam_factor(analysis_year, reg_scenario)*100:.1f}%, phase-in {result['phase_in']*100:.1f}%)
- 인증서 수: **{result['obligation']:.3f}** tCO₂/t
- 인증서 가격: **€{result['cert_price']:.2f}/tCO₂** ({'2026년분 분기 평균 반영' if analysis_year == 2026 else 'EUA 입력값'}) · 규제 시나리오: {SCENARIOS[reg_scenario]}
- EU 수출량: **{result['eu_export_t']:,.0f} t/yr**

**단위 제품당 CBAM** = unit cost (€/t) × FX
**EU 수출가 인상률** = CBAM 단가 / 평균 수출가 × 100%
**CCS 회피액** = CCS 도입 전후 CBAM 부담 차이 (포집률 η=90%)

출처:
- {ref_link("EU_REG_2023_956", "EU Regulation 2023/956")} — CBAM 본법
- {ref_link("EU_IR_2025_2620", "EU IR 2025/2620")} — 무상할당 공제 계산
- {ref_link("EU_IR_2025_2621", "EU IR 2025/2621")} — Default values + benchmark
- {ref_link("Climat_be_PhaseIn", "Phase-in factor table")}
- {ref_link("EUROMETAL_Bench", "Steel benchmark 1.370/0.481/0.072")}
    """
        )


    st.markdown(
        f"""
##### 핵심 수식

```
[Step 1] 인증서 수 (제품 1톤당)
  Free_alloc [tCO₂/t] = EU_benchmark × CBAM_factor(연도) × CSCF
  CBAM_factor = 1 − Phase_in   (2026 97.5% → 2030 51.5% → 2034 0%)
    · '2040 개편안(제안)' 선택 시: 2030 59% → 2034~2037 15% → 2038 0%
  Obligation [tCO₂/t] = max(0, SEE × (1 + markup) − Free_alloc)

[Step 2] 단위 제품당 CBAM 부담
  Unit_cost [€/t] = max(0, Obligation × Cert_price − K-ETS 차감)
  Cert_price = 2026년분: 분기 평균 (발표값, 미발표 분기는 EUA) / 2027년~: EUA 주간 평균

[Step 3] 연간 부담
  Annual [€/yr] = Unit_cost × Annual_Production × EU_share

[Step 4] 통화 변환
  USD = € / FX(EUR/USD)
  KRW = USD × FX(KRW/USD)
```

> benchmark 초과분은 **2026년부터 전액** 부과되고, phase-in으로 늘어나는 건 benchmark분에 대한 무상할당 공제가 줄어드는 몫입니다.
> 근거: {ref_link("EU_IR_2025_2620", "IR 2025/2620")}, {ref_link("EC_CBAM_QA", "집행위 CBAM Q&A 3.7–3.8")}
> 2040 개편안 수치: {ref_link("EU_COM_2026_616", "COM(2026) 616")} (제안 단계·미확정 — 기본값은 현행법)

##### 핵심 가정

| 항목 | 값 | 출처 |
|---|---|---|
| CBAM factor — 무상할당 공제 (2026) | 97.5% (phase-in 2.5%) | {ref_link("Climat_be_PhaseIn")} |
| CBAM factor (2030) | 51.5% (phase-in 48.5%) | 동일 |
| CBAM factor (2034) | 0% (phase-in 100%) | 동일 |
| CSCF (교차부문 보정계수) | 1.0 (2026~2030 100% 확정) | {ref_link("EU_DEC_2026_1862")} |
| 인증서 가격 (2026년분) | Q1 €75.36 · Q2 €75.28 · Q3 €82.32 (Q4는 EUA) | {ref_link("EC_CBAM_PRICE")} |
| EUA 가격 (2027~ 가정) | 자동 fetch (주 1회) | {ref_link("EEX_EUA")} |
| Mark-up (default 사용 시) | 10% (2026) · 20% (2027) · 30% (2028~), 비료 1%, 전력 0% | {ref_link("EU_IR_2025_2621")} |
| 기본값 (한국) | 철강 HRC 2.118 · clinker 0.92 · 알루미늄 0.36 · 수소 14.03 (NH₃는 기타국가 3.13) | {ref_link("EU_IR_2026_1740")} |
| Steel benchmark (HRC) | BF-BOF 1.370 · DRI-EAF 0.481 · Scrap-EAF 0.072 | {ref_link("EC_CBAM_BENCHMARKS")} |
| 기본값 사용 시 benchmark | 기본값 생산경로 기준 (한국 HRC 기본값은 경로 (C) → 1.370) | 동일 |
| Cement clinker benchmark | 0.666 | 동일 |
| Aluminium benchmark | primary 1.423 · 재생 0.091 | 동일 |
| NH₃ / H₂ benchmark | 1.522 / 5.089 | 동일 |
| 전력 무상할당 공제 | 없음 (benchmark 0) | {ref_link("EU_IR_2025_2620")} |
| 한국 전력 배출계수 | 0.417 tCO₂/MWh (2023 국가) | {ref_link("KR_GRID_2023")} |

##### 한계와 가정

1. **SEE는 verified 우선**: 2024.7 이후 default 사용 시 mark-up. 본 도구는 사용자 입력을 우선.
2. **Indirect emissions**: 시멘트·비료만 전력 간접배출 포함 (CBAM 규정). 철강·알루미늄·수소는 직접배출만 셉니다.
3. **EUA 가격 변동성**: 매주 평균 변동. 본 도구는 사용자 슬라이더 + 자동 fetch 옵션 제공.
4. **기본값·benchmark 갱신**: 기본값은 IR 2026/1740 정정본(2026-08 Excel), benchmark는 2026-02 집행위 Excel 기준. 향후 EU 갱신 시 LIT 업데이트 필요.
5. **Mark-up 진화**: 철강·시멘트·알루미늄·수소 2026 10% → 2027 20% → 2028 30%. 본 도구는 'EU Default 사용' 선택 시 분석 연도에 맞춰 자동 적용.
6. **K-ETS 차감**: 사이드바에서 선택 적용 (Art.9). 차감액 = SEE × K-ETS 가격 × 차감 비율(무상할당분 제외)로 단순화. 실제 규칙({ref_link("EU_IR_2026_2498", "IR 2026/2498")})은 인증서 감면량 = 실제 지불 탄소가격(€/t 제품, 연평균 환율 환산) × 수량 ÷ 연 기준 인증서 가격이며, 무상할당분은 빠지고 인증기관 확인이 필요. {ref_link("ME_K_ETS")} 참조.
7. **CSCF**: 2026~2030은 100%(1.0)로 확정 ({ref_link("EU_DEC_2026_1862")}). 2031년 이후(개편안 시나리오의 15% 잔여 공제 구간)는 달라질 수 있으나 미반영.

##### 자동 데이터 갱신

- **EUA 가격**: GitHub Actions cron (주 1회 월요일) → `data/eua_price.json` commit. Streamlit `@st.cache_data(ttl=86400)` 사용.
- **POSCO SEE**: 정적 + `last_verified_date` + 출처 link. POSCO ESG 보고서 갱신 시 (연 1회) 수동 업데이트.
- **CCUS 데이터**: Phase 2에서 자매 도구 `ccus_metrics.json` raw fetch 예정.

##### 2025년 CBAM Omnibus 변경사항 (반영됨)

| 항목 | 변경 전 | 변경 후 (Omnibus 2025-10-17) |
|---|---|---|
| 소액 면제 | 재무가치 €150 | **연 50톤** (mass-based, H₂·전력 제외) |
| 인증서 판매 개시 | 2026-01-01 | **2027-02-01** (2026 분 소급) |
| 연간 declaration 마감 | 매년 5-31 | **매년 9-30** |
| 분기말 holding | 80% | **50%** |
| Authorized declarant 권한 | 사전 등록 필요 | 2026-03-31까지 신청 시 grace period |
| 2026 인증서 가격 산정 | (미정) | **분기 평균 EUA**, 2027부터 주간 평균 |

출처: {ref_link("EU_OMNIBUS_2025")}, {ref_link("MayerBrown_Omnibus")}, {ref_link("ReedSmith_CBAM")}

##### 향후 확장 로드맵

- **8 Implementing Acts + 1 Delegated Act** (2025-12-17 채택) — verifier 인증, registry 운영, 인증서 가격 산정 등
- **Downstream products 확장** (적용 개시안 2028-01-01) — 가공된 철강·알루미늄 제품 (예: 자동차부품, 가전). 2026-11-30 의회·이사회 잠정 합의: 하류제품 417개 CN 코드(초안 목록은 이사회 문서 16912/26 부속서 I), 원거리판매는 2028-07-01부터 금액 무관 인증서 제출. 12/9 상주대표위원회 승인, 의회 본회의·이사회 정식 채택 전(2027년 초 예정). 본 도구는 Phase 1 sector(원자재)만 다룸.
- **추가 sector** (2030+) — 화학·플라스틱·polymers 검토 중

출처: {ref_link("EU_PACKAGE_2025_12")}
"""
    )


# ────────────── 탭 ⑨ 참고문헌 ──────────────
with DOC_REFS:
    st.subheader("기본값 근거표")
    st.caption("앱에 들어 있는 기본 숫자마다 출처와 확인 수준을 적었습니다. "
               "'가정'·'미확인' 값은 회사 실제 값으로 바꿔 쓰거나 점검이 필요한 값입니다. "
               "원본: `data/reference_values.json`")
    _rv_counts = {k: sum(1 for v in RV_VALUES.values() if v["status"] == k) for k in RV_STATUS}
    _rv_cols = st.columns(len(RV_STATUS))
    for _col, (_k, (_lab, _desc)) in zip(_rv_cols, RV_STATUS.items()):
        _col.metric(_lab, f"{_rv_counts[_k]}개", help=_desc)
    _rv_pick = st.multiselect("확인 수준", options=list(RV_STATUS), default=list(RV_STATUS),
                              format_func=lambda k: RV_STATUS[k][0], key="rv_status_filter")
    _GROUP = {"sector": "업종", "preset": "프리셋", "param": "파라미터"}
    _rv_rows = []
    for _id, _v in RV_VALUES.items():
        if _v["status"] not in _rv_pick:
            continue
        _parts = _id.split(".")
        _src = REFS.get(_v["source"] or "", {})
        _rv_rows.append({
            "구분": _GROUP.get(_parts[0], _parts[0]),
            "항목": " · ".join(_parts[1:]),
            "값": _v["value"],
            "단위": _v["unit"],
            "확인 수준": RV_STATUS[_v["status"]][0],
            "출처": (_src.get("cite", "")[:60] + "…") if _src else "—",
            "출처 링크": _src.get("url", ""),
            "기준일": _v["as_of"] or "—",
            "메모": _v["note"],
        })
    st.dataframe(pd.DataFrame(_rv_rows), hide_index=True, width="stretch",
                 column_config={"출처 링크": st.column_config.LinkColumn(display_text="열기"),
                                "값": st.column_config.NumberColumn(format="%.4g")})
    st.divider()
    st.subheader("참고문헌")

    cat_filter = st.multiselect(
        "카테고리 필터",
        options=sorted(list(set(r["cat"] for r in REFS.values()))),
        default=sorted(list(set(r["cat"] for r in REFS.values()))),
    )

    for ref_id, r in REFS.items():
        if r["cat"] not in cat_filter:
            continue
        cat_emoji = {
            "regulation": "⚖️", "report": "📄", "paper": "📚",
            "methodology": "🔬", "market": "💹",
        }.get(r["cat"], "📌")
        url_str = f" — [link]({r['url']})" if r.get("url") else ""
        date_str = (f"<span style='color:#B45309; font-size:0.82em;'>{r['date']}</span>  \n"
                    if r.get("date") else "")
        st.markdown(
            f"**{cat_emoji} `{ref_id}`** _{r['cat']}_  \n"
            f"{date_str}"
            f"{r['cite']}{url_str}  \n"
            f"<span style='color:#6B7280; font-size:0.85em;'>📍 사용처: {r['used_for']}</span>",
            unsafe_allow_html=True,
        )
        st.markdown("---")


# ────────────── 탭 ⑩ EU CBAM 뉴스 ──────────────
with DOC_NEWS:
    st.subheader("EU CBAM 공지")

    news_items, news_updated, news_mode = load_cbam_news()

    if not news_items:
        st.info("⚠️ 뉴스 데이터를 불러올 수 없습니다 (`data/cbam_news.json` 미존재). "
                "GitHub Actions의 `cbam_news_fetch.yml` workflow가 매월 1일 자동 fetch합니다.")
    else:
        # 상태 안내 — 수동 큐레이션 / 자동 수집 건수 구분
        n_total = len(news_items)
        n_high = len([n for n in news_items if n.get("importance") == "high"])
        n_auto = len([n for n in news_items if n.get("auto_fetched")])
        news_badge = (f"✍️ 수동 {n_total - n_auto} · 🤖 자동 {n_auto}" if n_auto
                      else "✍️ 수동 큐레이션")
        st.markdown(
            f"""
<div style='display: flex; gap: 14px; align-items: center; margin-bottom: 14px;
            padding: 10px 14px; background: #FFFFFF; border: 1px solid #E2E6EC;
            border-radius: 8px; font-size: 0.84rem; color: #374151; flex-wrap: wrap;'>
    <span>마지막 갱신: <strong style='color:#111827;'>{news_updated}</strong></span>
    <span style='color: #6B7280;'>·</span>
    <span>전체 <strong style='color:#111827;'>{n_total}</strong>건</span>
    <span style='color: #6B7280;'>·</span>
    <span>⚠️ 중요도 high <strong style='color:#B91C1C;'>{n_high}</strong>건</span>
    <span style='margin-left: auto; background: #ECFDF3; color: #15803D;
                  font-size: 0.7rem; padding: 2px 8px; border-radius: 4px; font-weight: 500;'>
        {news_badge}
    </span>
</div>
""",
            unsafe_allow_html=True,
        )

        # 카테고리 필터만 (중요/전체 필터는 모두 important이므로 제거)
        cats_in_data = sorted({n.get("category", "other") for n in news_items})
        cat_options = [
            f"{NEWS_CATEGORY_META.get(c, NEWS_CATEGORY_META['other'])['emoji']} "
            f"{NEWS_CATEGORY_META.get(c, NEWS_CATEGORY_META['other'])['label']}"
            for c in cats_in_data
        ]
        selected_cat_labels = st.multiselect(
            "카테고리 필터 (전체 표시 중)",
            options=cat_options,
            default=cat_options,
            key="news_cat_multi",
        )
        selected_cats = [
            cats_in_data[i]
            for i, lbl in enumerate(cat_options)
            if lbl in selected_cat_labels
        ]

        filtered = [n for n in news_items if n.get("category", "other") in selected_cats]

        if not filtered:
            st.info("선택한 카테고리에 해당하는 공지가 없습니다.")
        else:
            st.markdown(f"#### {len(filtered)}건")
            for it in filtered:
                st.markdown(render_news_card(it, compact=False), unsafe_allow_html=True)

        # 수집 방식 안내
        st.markdown("---")
        st.markdown(
            """
##### 수집 방식

**수동 큐레이션 + 매월 자동 수집**으로 운영합니다:

| 단계 | 동작 |
|---|---|
| 1 | 주요 공지는 직접 선별해 등록 (✍️ 수동 — 기간이 지나도 삭제하지 않음) |
| 2 | 매월 1일 09:00 KST, GitHub Actions가 공식 소스에서 새 공지 수집 시도 |
| 3 | 카테고리 자동 분류 (제목 키워드) + 한글 제목 자동 생성 (단어 치환) |
| 4 | 자동 수집 항목(🤖)은 12개월 보존 후 정리 |
| 5 | 새 항목이 들어온 경우에만 '마지막 갱신' 날짜가 바뀜 |

**자동 수집 소스**: [EU Taxation & Customs 뉴스 RSS](https://taxation-customs.ec.europa.eu/node/2/rss_en) · [EU Commission Press Corner](https://ec.europa.eu/commission/presscorner/) (CC BY 4.0)
**한글 번역**: 자동 수집 항목은 영문 단어를 한글로 부분 치환 (100% 자연스럽지 않을 수 있음).
정확한 의미는 원문 링크 클릭하여 확인.

큐레이션 제안: [GitHub issue](https://github.com/cafeon90-oss/CBAM_calculator/issues)
또는 [email](mailto:cafeon90@gmail.com).
"""
        )


# ────────────── 탭 ⑪ SEE 산정 (철강) ──────────────
with TAB_SEE:
    st.subheader("SEE 산정 (철강) — 공장 자료로 내재배출량 계산")
    st.caption(
        "EU 산정규칙(IR 2025/2547)의 **물질수지** 방식으로 제철소 전체를 한 공정으로 묶어(bubble) "
        "계산합니다. 철강은 **직접배출만** 셉니다(전력 제외, 소결광 간접배출만 포함). "
        "사전 추정용이며 검증보고서를 대체하지 않습니다. 입력값은 이 화면에서만 쓰이고 저장되지 않습니다."
    )

    sc1, sc2, sc3 = st.columns(3)
    with sc1:
        see_route = st.selectbox("생산경로", list(ss.ROUTES), format_func=ss.ROUTES.get,
                                 key="see_route",
                                 help="CBAM benchmark 경로. 가이던스상 고철 비중 같은 수치 기준은 없고 사업자가 지정합니다.")
    with sc2:
        see_product = st.selectbox("제품", list(ss.PRODUCTS), format_func=ss.PRODUCTS.get,
                                   key="see_product")
    see_ex = ss.EXAMPLES[see_route]
    st.session_state.setdefault(f"see_al_{see_route}", float(see_ex["al"]))
    with sc3:
        see_al = st.number_input("판매 가능 생산량 AL (t/년)", min_value=1.0, step=1000.0,
                                 format="%.0f", key=f"see_al_{see_route}",
                                 help="판매 가능한 제품만. 공정에 되돌린 양·스크랩·폐기물 제외 (Annex II F).")
    st.info(f"예시값으로 채워져 있습니다 — {see_ex['note']}")

    st.markdown("##### 1. 탄소 투입·산출 (연간)")
    st.caption("표준계수가 기본으로 들어갑니다. 실측 탄소함량이 있으면 **계수 = 탄소함량(%) × 0.03664**로 "
               "바꿔 넣으세요. 산출(제품·슬래그 등)은 자동으로 차감됩니다. 엑셀에서 복사해 붙여넣을 수 있습니다. "
               "코크스 공장 배출은 경계 밖이고, 코크스로가스(COG)는 아래 '폐가스 수입'에 넣습니다.")
    see_mat_df = pd.DataFrame([
        {"물질": ss.material_label(k), "양": float(q),
         "계수 (tCO₂/단위)": (float("nan") if f is None else float(f)), "바이오 %": float(b)}
        for k, q, f, b in see_ex["materials"]
    ])
    see_mat_edit = st.data_editor(
        see_mat_df, key=f"see_mb_{see_route}", num_rows="dynamic", hide_index=True,
        width="stretch",
        column_config={
            "물질": st.column_config.SelectboxColumn(options=list(ss.LABEL_TO_KEY), required=True,
                                                    width="large"),
            "양": st.column_config.NumberColumn(min_value=0.0, format="localized"),
            "계수 (tCO₂/단위)": st.column_config.NumberColumn(
                format="%.5f", help="비워두면 표준계수 (아래 표). 탄소함량 % × 0.03664"),
            "바이오 %": st.column_config.NumberColumn(
                min_value=0.0, max_value=100.0, format="%.0f",
                help="바이오매스 비율 — 그만큼 배출 0 (투입만)"),
        },
    )
    with st.expander("표준계수 표 (가이던스 No.3 표 4-7·4-9·4-11)"):
        st.dataframe(pd.DataFrame([
            {"물질": ss.material_label(k), "기본 계수 (tCO₂/단위)": v[2], "근거": v[3]}
            for k, v in ss.MATERIALS.items()
        ]), hide_index=True, width="stretch")

    st.markdown("##### 2. 구매 전구체")
    st.caption("다른 공장에서 산 선철·DRI·슬래브·페로합금 등. 공급사 검증 SEE가 없으면 원산지 기본값 + "
               f"mark-up({ss.steel_markup(analysis_year):.0f}%, {analysis_year}년)이 자동 적용되고, "
               "공제는 Column B 값을 씁니다. EU 산은 0. 고철·코크스는 전구체가 아닙니다(내재배출 0).")
    see_pre_df = pd.DataFrame({
        "품목": pd.Series(dtype="object"), "원산지": pd.Series(dtype="object"),
        "양 (t)": pd.Series(dtype="float"), "실측 SEE": pd.Series(dtype="float"),
        "실측 SEFA": pd.Series(dtype="float"), "탄소 (tCO₂/t)": pd.Series(dtype="float"),
    })
    see_pre_edit = st.data_editor(
        see_pre_df, key=f"see_pre_{see_route}", num_rows="dynamic", hide_index=True,
        width="stretch",
        column_config={
            "품목": st.column_config.SelectboxColumn(
                options=list(ss.PRECURSOR_LABEL_TO_KEY), required=True, width="medium"),
            "원산지": st.column_config.SelectboxColumn(options=ss.ORIGINS, default="한국"),
            "양 (t)": st.column_config.NumberColumn(min_value=0.0, format="localized"),
            "실측 SEE": st.column_config.NumberColumn(
                format="%.3f", help="공급사 검증보고서 값 (tCO₂/t). 비우면 기본값 + mark-up"),
            "실측 SEFA": st.column_config.NumberColumn(
                format="%.3f", help="공급사가 준 공제값. 비우면 Column B"),
            "탄소 (tCO₂/t)": st.column_config.NumberColumn(
                format="%.3f", help="전구체에 든 탄소 (물질수지 투입). 비우면 표준값"),
        },
    )

    with st.expander("3. 폐가스·열·자체 발전 보정 (식 53–55)", expanded=see_route == "C"):
        wc1, wc2, wc3 = st.columns(3)
        st.session_state.setdefault(f"see_wg_exp_{see_route}", float(see_ex.get("wg_exported_gj", 0.0)))
        with wc1:
            see_wg_exp = st.number_input(
                "폐가스 수출 (GJ/년)", min_value=0.0, step=1000.0, format="%.0f",
                key=f"see_wg_exp_{see_route}",
                help="발전소 등 경계 밖으로 보낸 고로·전로가스 에너지(순발열량). × 56.1 × 0.667 차감")
            see_wg_imp = st.number_input(
                "폐가스 수입 (GJ/년)", min_value=0.0, step=1000.0, format="%.0f",
                key=f"see_wg_imp_{see_route}",
                help="경계 밖에서 들여온 코크스로가스 등. 연소 배출 대신 천연가스 환산(× 56.1)으로 계산")
        with wc2:
            see_heat_imp = st.number_input("열 수입 (GJ/년)", min_value=0.0, step=1000.0,
                                           format="%.0f", key=f"see_heat_imp_{see_route}")
            see_heat_exp = st.number_input("열 수출 (GJ/년)", min_value=0.0, step=1000.0,
                                           format="%.0f", key=f"see_heat_exp_{see_route}")
        with wc3:
            see_ef_heat = st.number_input(
                "열 배출계수 (tCO₂/TJ)", min_value=0.0, value=ss.EF_HEAT_DEFAULT, step=1.0,
                key=f"see_ef_heat_{see_route}",
                help="모르면 천연가스 보일러 효율 90% 가정 = 56.1 / 0.9")
            see_el_prod = st.number_input(
                "공정 안 자체 발전 배출 (tCO₂/년)", min_value=0.0, step=100.0, format="%.0f",
                key=f"see_el_prod_{see_route}", help="공정 안에서 전기를 만들며 낸 배출 — 차감")
        see_sinter_mwh, see_grid_ef = 0.0, ss.KR_GRID_EF
        if see_route == "C":
            st.session_state.setdefault("see_sinter_mwh", float(see_ex.get("sinter_mwh", 0.0)))
            st.session_state.setdefault("see_grid_ef", float(see_ex.get("grid_ef", ss.KR_GRID_EF)))
            gc1, gc2 = st.columns(2)
            with gc1:
                see_sinter_mwh = st.number_input(
                    "소결 공장 전력 (MWh/년)", min_value=0.0, step=1000.0, format="%.0f",
                    key="see_sinter_mwh", help="소결광(2601 12 00)만 간접배출을 셉니다")
            with gc2:
                see_grid_ef = st.number_input(
                    "전력 배출계수 (tCO₂/MWh)", min_value=0.0, step=0.01, format="%.4f",
                    key="see_grid_ef",
                    help=f"한국 기본값 {ss.KR_GRID_EF} (기본값법 Annex II). 자가발전 섞이면 가중평균")

    with st.expander("4. 무상할당 공제(SEFA) 계산용 — 자체 생산 중간재 사용량", expanded=False):
        st.caption("실측을 쓰면 공제 = 제품 공정 Column A + 자체 중간재(사용량 ÷ AL) × Column A + "
                   "구매 전구체(양 ÷ AL) × SEFA (IR 2025/2620 Annex 3.3). 자체 생산분만 넣으세요.")
        see_own = {}
        own_fields = []
        if see_product == "7208":
            own_fields.append(("crude", "자체 조강(슬래브) 사용량 (t/년)"))
        if see_route == "C":
            own_fields += [("pig_iron", "자체 선철 사용량 (t/년)"), ("sinter", "자체 소결광 사용량 (t/년)")]
        if see_route == "D":
            own_fields.append(("dri", "자체 DRI 사용량 (t/년)"))
        oc = st.columns(max(1, len(own_fields)))
        for col, (k, lab) in zip(oc, own_fields):
            st.session_state.setdefault(f"see_own_{k}_{see_route}", float(see_ex["own"].get(k, 0.0)))
            with col:
                see_own[k] = st.number_input(lab, min_value=0.0, step=1000.0, format="%.0f",
                                             key=f"see_own_{k}_{see_route}")

    see_mat_rows = [
        {"material": ss.LABEL_TO_KEY.get(r["물질"]), "qty": r["양"],
         "factor": r["계수 (tCO₂/단위)"], "bio": r["바이오 %"]}
        for r in see_mat_edit.to_dict("records")
    ]
    see_pre_rows = [
        {"item": ss.PRECURSOR_LABEL_TO_KEY.get(r["품목"]), "origin": r["원산지"],
         "qty": r["양 (t)"], "see": r["실측 SEE"], "sefa": r["실측 SEFA"],
         "carbon": r["탄소 (tCO₂/t)"]}
        for r in see_pre_edit.to_dict("records")
    ]
    see_res = ss.calc_bubble(
        product=see_product, route=see_route, al=see_al, year=analysis_year,
        materials=see_mat_rows, precursors=see_pre_rows,
        wg_exported_gj=see_wg_exp, wg_imported_gj=see_wg_imp,
        heat_imp_gj=see_heat_imp, heat_exp_gj=see_heat_exp, ef_heat=see_ef_heat,
        em_el_prod=see_el_prod, sinter_mwh=see_sinter_mwh, grid_ef=see_grid_ef, own=see_own,
    )

    # ── 결과 ──
    st.markdown("---")
    st.markdown(f"##### 결과 — {analysis_year}년, EUA €{eua_price:.1f}, K-ETS 차감 전")
    see_val, see_bm = see_res["see"], see_res["sefa_basis"]
    kr_def = ss.KR_DEFAULT_PRODUCT[see_product]
    kr_def_mu = get_markup("steel", analysis_year)
    kr_def_bm = ss.COLUMN_B_PRODUCT[see_product]["C"]    # 한국 기본값은 경로 (C)
    see_unit = calc_unit_cbam(see_val, see_bm, eua_price, analysis_year,
                              mark_up_pct=0.0, scenario=reg_scenario)["unit_cost_eur"]
    def_unit = calc_unit_cbam(kr_def, kr_def_bm, eua_price, analysis_year,
                              mark_up_pct=kr_def_mu, scenario=reg_scenario)["unit_cost_eur"]
    k1, k2, k3, k4 = st.columns(4)
    k1.metric("산정 SEE (tCO₂/t)", f"{see_val:.3f}",
              help="직접배출 + 구매 전구체 내재배출 (+ 경로 C 소결 간접배출)")
    k2.metric("EU 기본값 대비", f"{kr_def * (1 + kr_def_mu / 100):.3f}",
              delta=f"{(see_val / (kr_def * (1 + kr_def_mu / 100)) - 1) * 100:+.1f}%",
              delta_color="inverse",
              help=f"한국 기본값 {kr_def} + mark-up {kr_def_mu:.0f}% (경로 C)")
    k3.metric("실측 공제 benchmark", f"{see_bm:.3f}",
              delta=f"Column B {ss.COLUMN_B_PRODUCT[see_product][see_route]:.3f}",
              delta_color="off",
              help="CBAM factor·CSCF 곱하기 전. 사이드바에 적용하면 이 값으로 계산")
    k4.metric(f"산정값 단가 ({analysis_year})", money(see_unit, per_t=True),
              delta=f"기본값 {money(def_unit, per_t=True)} 대비 {money(see_unit - def_unit, per_t=True, sign=True)}",
              delta_color="inverse")

    see_contrib = sorted(ss.contributions(see_res), key=lambda x: x[1])
    fig_see = go.Figure(go.Bar(
        x=[v for _, v in see_contrib], y=[n for n, _ in see_contrib], orientation="h",
        marker_color=[C_PRIMARY if v > 0 else C_GOOD for _, v in see_contrib],
        text=[f"{v:+.3f}" for _, v in see_contrib], textposition="outside", cliponaxis=False,
    ))
    fig_see.update_layout(
        title="제품 1t당 항목별 기여 (tCO₂/t)", template=PLOTLY_TEMPLATE,
        height=max(320, 28 * len(see_contrib) + 120),
        paper_bgcolor=C_BG, plot_bgcolor=C_BG, showlegend=False,
        margin=dict(l=10, r=70, t=50, b=30),
    )
    lock_static(fig_see)
    st.plotly_chart(fig_see, width="stretch", config=PLOTLY_CONFIG)

    see_years = []
    for y in (2026, 2030, 2034):
        u_calc = calc_unit_cbam(see_val, see_bm, eua_price, y, mark_up_pct=0.0,
                                scenario=reg_scenario)["unit_cost_eur"]
        u_def = calc_unit_cbam(kr_def, kr_def_bm, eua_price, y,
                               mark_up_pct=get_markup("steel", y),
                               scenario=reg_scenario)["unit_cost_eur"]
        see_years.append({"연도": y, f"산정값 ({PER_T_UNIT})": money_per_t(u_calc),
                          f"EU 기본값 ({PER_T_UNIT})": money_per_t(u_def),
                          f"차이 ({PER_T_UNIT})": money_per_t(u_calc - u_def)})
    st.dataframe(pd.DataFrame(see_years), hide_index=True, width="stretch",
                 column_config={c: st.column_config.NumberColumn(format="localized" if CUR == "KRW" else "%.2f")
                                for c in (f"산정값 ({PER_T_UNIT})", f"EU 기본값 ({PER_T_UNIT})",
                                          f"차이 ({PER_T_UNIT})")})
    st.caption("SEE·공제는 분석 연도 기준으로 계산했습니다 (전구체 mark-up·페로합금 benchmark가 연도별로 다름).")

    with st.expander("계산 내역"):
        a = see_res["attr"]
        st.dataframe(pd.DataFrame([
            {"항목": "물질수지 직접배출", "tCO₂/년": see_res["dir_mass_balance"]},
            {"항목": "구매 전구체 탄소 (물질수지 투입)", "tCO₂/년": see_res["precursor_carbon"]},
            {"항목": "폐가스 수출 보정 (−)", "tCO₂/년": a["wg_exp"]},
            {"항목": "폐가스 수입 보정 (+)", "tCO₂/년": a["wg_imp"]},
            {"항목": "열 수입 (+) / 수출 (−)", "tCO₂/년": a["heat_imp"] + a["heat_exp"]},
            {"항목": "자체 발전 차감 (−)", "tCO₂/년": a["el_prod"]},
            {"항목": "= 귀속배출 AttrEm", "tCO₂/년": a["attr_em"]},
            {"항목": "구매 전구체 내재배출 Σ M·SEE", "tCO₂/년": see_res["precursor_embedded"]},
            {"항목": "소결 간접배출", "tCO₂/년": see_res["sinter_indirect"]},
        ]).style.format({"tCO₂/년": "{:,.0f}"}), hide_index=True, width="stretch")
        if see_res["precursors"]:
            st.dataframe(pd.DataFrame([
                {"품목": pp["label"], "원산지": pp["origin"], "양 (t)": pp["qty"],
                 "SEE": round(pp["see"], 3), "근거": pp["see_basis"], "SEFA": pp["sefa"]}
                for pp in see_res["precursors"]
            ]), hide_index=True, width="stretch")

    st.button(
        "이 값으로 계산기 적용 (사이드바)", key="see_calc_apply", type="primary",
        on_click=apply_see_calc,
        kwargs={"sector_lit": ss.ROUTE_SECTOR[see_route], "see": see_val, "benchmark": see_bm},
        help="사이드바를 'Verified 자체 데이터'로 바꾸고 SEE와 실측 공제 benchmark를 넘깁니다",
    )
    if st.session_state.get("see_calc_applied"):
        st.caption("사이드바에 적용됨 — 다른 탭의 결과가 이 SEE·공제 기준으로 계산됩니다. "
                   "사이드바의 '산정기 값 해제'로 되돌릴 수 있습니다.")


# ────────────── 탭 ⑫ 📘 사용설명서 ──────────────
with DOC_GUIDE:
    st.subheader("사용설명서")

    usage_md, usage_mode = load_usage_md()
    usage_svg, svg_mode = load_usage_svg()

    # 디버그: 파일 로딩 상태 명시
    with st.expander("파일 로딩 상태 (디버그)", expanded=False):
        st.write(f"**USAGE.md path**: `{USAGE_MD_LOCAL}`")
        st.write(f"**USAGE.md exists**: {USAGE_MD_LOCAL.exists()}")
        st.write(f"**USAGE.md mode**: `{usage_mode}`")
        st.write(f"**SVG path**: `{USAGE_SVG_LOCAL}`")
        st.write(f"**SVG exists**: {USAGE_SVG_LOCAL.exists()}")
        st.write(f"**SVG mode**: `{svg_mode}`")
        st.write(f"**SVG length**: {len(usage_svg) if usage_svg else 'None'} chars")
        st.write(f"**Working dir**: `{Path(__file__).parent}`")

    if usage_mode == "fallback":
        st.warning(
            "⚠️ `USAGE.md` 파일을 찾을 수 없습니다. "
            "GitHub repo에서 직접 보기: "
            "[USAGE.md ↗](https://github.com/cafeon90-oss/CBAM_calculator/blob/main/USAGE.md)"
        )
    else:
        # 1.2 다이어그램 위치에서 SVG로 대체 — markdown은 ![](./xxx.svg) 라서 GitHub에선 보이지만
        # Streamlit에선 직접 SVG render 필요
        usage_md_for_streamlit = usage_md.replace(
            "![CBAM 작동 메커니즘](./cbam_mechanism.svg)\n\n"
            "> 다이어그램이 보이지 않으면 [`cbam_mechanism.svg`](./cbam_mechanism.svg)를 직접 열어보세요.",
            "<!-- SVG는 별도 렌더링 -->",
        )

        # 다이어그램 표시 — st.markdown은 SVG sanitize 차단함
        # 해결: st.iframe으로 iframe 안에 SVG 임베드 (sanitizer 우회)
        if svg_mode == "auto" and usage_svg:
            st.markdown("##### 작동 메커니즘 다이어그램")
            # SVG viewBox: 1100x720 (비율 1.528:1). 컨테이너 폭에 맞춰
            # 자동 리사이즈하여 비율 유지.
            svg_html = f"""
<!DOCTYPE html>
<html>
<head>
<style>
  html, body {{
    margin: 0; padding: 0; background: #F6F7F9;
    width: 100%; overflow: hidden;
  }}
  .svg-wrapper {{
    width: 100%;
    background: #F6F7F9;
    border: 1px solid #E2E6EC;
    border-radius: 8px;
    padding: 4px;
    box-sizing: border-box;
  }}
  .svg-wrapper svg {{
    width: 100%;
    height: auto;
    display: block;
    max-height: none;
  }}
</style>
</head>
<body>
<div class="svg-wrapper">
{usage_svg}
</div>
</body>
</html>
"""
            # 높이는 iframe 내용(폭에 맞춰 줄어든 SVG)에 맞춰 자동 조정
            st.iframe(svg_html, height="content")

        # 본문 매뉴얼
        st.markdown(usage_md_for_streamlit)

    # 추가 link
    st.markdown("---")
    st.markdown(
        """
##### 더 알아보기

- 📄 [USAGE.md GitHub에서 보기](https://github.com/cafeon90-oss/CBAM_calculator/blob/main/USAGE.md)
- [작동 메커니즘 SVG](https://github.com/cafeon90-oss/CBAM_calculator/blob/main/cbam_mechanism.svg)
- 🌫️ [자매 CCUS 도구 라이브 앱](https://ccusbenchmark-rcuf9appppppppykmyeca8nwgk.streamlit.app/)
- [EU CBAM 공식](https://taxation-customs.ec.europa.eu/carbon-border-adjustment-mechanism_en)
- [작성자 블로그](https://cdrmaster.tistory.com/)

문의·기여: [GitHub issue](https://github.com/cafeon90-oss/CBAM_calculator/issues) · [email](mailto:cafeon90@gmail.com)
"""
    )


# ======================================================================
# 풀 footer
# ======================================================================
st.markdown(
    f"""
<div class='footer-card'>
    <div style='display: flex; align-items: center; gap: 12px; margin-bottom: 10px;'>
        <div style='width: 36px; height: 36px; border-radius: 9px;
                    background: linear-gradient(135deg, #1F3A8A 0%, #1F3A8A 100%);
                    display: flex; align-items: center; justify-content: center;
                    font-size: 18px; flex-shrink: 0;'>🌍</div>
        <div>
            <div style='font-size: 1.0rem; font-weight: 500; color:#111827; line-height: 1.2;'>EU CBAM 영향 계산기</div>
            <div style='font-size: 0.78rem; color:#6B7280; margin-top: 2px;'>Built by 송봉관 / Song BK · DAC & CCUS 기술사업화 전문가</div>
        </div>
    </div>
    <div style='font-size:0.84rem; color:#374151; margin: 8px 0 12px 0;'>
        자매 도구:
        <a href='{CCUS_APP_URL}' target='_blank' style='color:#4338CA; text-decoration:none;'>🌫️ CCUS 벤치마크 ↗</a>
    </div>
    <div style='display: flex; flex-wrap: wrap; gap: 14px; font-size:0.84rem; margin-bottom: 12px;'>
        <a href='https://github.com/cafeon90-oss' style='color:#15803D; text-decoration:none;'>↗ GitHub</a>
        <a href='https://www.linkedin.com/in/bongkwan-song-95a0213ba/' style='color:#15803D; text-decoration:none;'>↗ LinkedIn</a>
        <a href='https://cdrmaster.tistory.com/' style='color:#15803D; text-decoration:none;'>↗ Blog</a>
        <a href='mailto:cafeon90@gmail.com' style='color:#15803D; text-decoration:none;'>↗ Email</a>
    </div>
    <div style='padding-top: 12px; border-top: 1px solid #E2E6EC;
                color:#6B7280; font-size:0.72rem; line-height: 1.6;'>
        © 2026 Song BK · MIT License<br>
        Data sources: EU Commission · ICAP · KOTRA · KCCI SGI · IEA · IEAGHG · NETL · World Steel Association
    </div>
</div>
""",
    unsafe_allow_html=True,
)
