"""테스트 공용 fixture.

app.py는 Streamlit 스크립트라 import하면 UI 전체가 실행된다. 핵심 계산 함수는
PHASE_IN_FACTORS·phase_in 외의 전역에 의존하지 않으므로, AST로 해당 정의만
뽑아 실행해 app.py를 고치지 않고 테스트한다. 계산 함수가 새 전역을 쓰게 되면
NameError로 드러나므로 그때 CALC_NAMES에 추가하면 된다.
"""
import ast
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

APP_PATH = Path(__file__).resolve().parent.parent / "app.py"

CALC_NAMES = (
    "PHASE_IN_FACTORS",
    "phase_in",
    "cbam_factor",
    "REFORM_CBAM_FACTORS",
    "CSCF",
    "CBAM_CERT_PRICE_2026",
    "certificate_price",
    "get_markup",
    "calc_unit_cbam",
    "calc_kets_credit",
    "calc_total_cbam",
    "SENS_VARS",
    "cbam_sensitivity",
    "required_SEE_reduction",
    "ccs_avoided_cbam",
    "ccs_npv_analysis",
    "CBAM_TO_CCUS_SOURCE",
    "ccus_tech_applies",
    "CCS_COST",
    "CCS_SECTOR_COST",
    "ccs_steam_price_usd_gj",
    "ccs_unit_cost",
)


def _top_level_name(node):
    if isinstance(node, ast.FunctionDef):
        return node.name
    if (isinstance(node, ast.Assign) and len(node.targets) == 1
            and isinstance(node.targets[0], ast.Name)):
        return node.targets[0].id
    return None


@pytest.fixture(scope="session")
def app_tree():
    return ast.parse(APP_PATH.read_text(encoding="utf-8"), filename=str(APP_PATH))


@pytest.fixture(scope="session")
def calc(app_tree):
    picked = [n for n in app_tree.body if _top_level_name(n) in CALC_NAMES]
    missing = set(CALC_NAMES) - {_top_level_name(n) for n in picked}
    assert not missing, f"app.py에서 찾지 못한 정의: {sorted(missing)}"
    # 상수 일부(CSCF·인증서 가격)는 data/reference_values.json에서 읽으므로 rv를 넣어 둔다
    sys.path.insert(0, str(APP_PATH.parent))
    from reference_values import rv
    import math
    ns = {"rv": rv, "math": math}
    exec(compile(ast.Module(body=picked, type_ignores=[]), str(APP_PATH), "exec"), ns)
    return SimpleNamespace(**{name: ns[name] for name in CALC_NAMES})
