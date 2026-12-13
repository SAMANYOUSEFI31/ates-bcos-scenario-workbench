#!/usr/bin/env python3
"""ATES Screening & Quantitative Run-Guidance Advisor - BCOS v5.4.

Python 3.10+, standard library only (zero external pip dependencies; PowerShell-safe CLI).

BCOS Layered Orthogonal Architecture (v5.4 Production Release):
- Foundation   : Pure SI constants, canonical 12-sig-fig numeric normalization (`canon_num`),
                 IAPWS-95 saturated water density (0-120 C), Vogel viscosity.
- L0Core       : Typed physical storage kernel (`_build_l0_from_typed` + `derive_l0_counterfactual`)
                 with canonical `effective_peak_flow_m3_s` and 3 independently optional physical
                 satellites (AmbientDrift, EnergyBalance, HydraulicThiem).
- L1Proxy      : Pure frozen homogeneous porous-medium recovery proxy (numbers only; zero policy).
- L2Gates      : Pure screening policy (100% invariant to Stage-2 mode/runs) with explicit two-tier
                 root separation (`envelope_vetoes` vs `screening_risk_gates`) and analytical
                 Value-of-Information ranking (`compute_missing_input_voi`).
- Stage 2A     : `EvidenceLedger` - Compare-Before-Evaluate tri-fingerprint provenance
                 (`physics_fingerprint` x `criteria_fingerprint` x `threshold_fingerprint`),
                 zero-imputation raw rethresholding, quantitative `drawdown_m` + `hydraulic_margin`,
                 stamp-verified vs conditional-unstamped epistemic separation, collision-free
                 12-sig-fig layout identity, and row-permutation invariance.
- Stage 2B/2C  : Modular single-responsibility planners, calibrated Thiem drawdown projection,
                 goal-aware parallel `batch_plan` (`batch_size` 1 or 2), scale-invariant continuous
                 search, optional uniform spacing search increment `grid_step_m`, and consistent
                 `provisional_below_floor_test` diagnostic labeling.
- Stage 3      : Unscored orthogonal candidate comparison table.

Usage (PowerShell / Bash):
  python ates_bcos_v5_4.py                                      # Interactive mode (zero hidden defaults)
  python ates_bcos_v5_4.py --input project.json                 # Run on JSON project file
  python ates_bcos_v5_4.py --input project.json --stamp         # Stamp provenance fingerprints safely
  python ates_bcos_v5_4.py --input project.json --rethreshold   # Read-only raw rethresholding
  python ates_bcos_v5_4.py --input project.json --rethreshold --stamp
  python ates_bcos_v5_4.py --input project.json --json
  python ates_bcos_v5_4.py --template                           # Print empty project template JSON
  python ates_bcos_v5_4.py --demo                               # Print synthetic workflow demos
  python ates_bcos_v5_4.py --audit                              # Run full 47-test built-in audit suite
"""
from __future__ import annotations

import argparse
from dataclasses import dataclass
import hashlib
import json
import math
from pathlib import Path
import sys
import unittest
from typing import Any, Callable, Dict, List, Optional, Tuple

# =============================================================================
# 1. FOUNDATION: SI PHYSICAL CONSTANTS & TEXTBOOK WATER PROPERTIES
# =============================================================================
CW = 4.18e6              # Water volumetric heat capacity [J/(m^3*K)]
RHO_REF = 1000.0         # Reference liquid water density [kg/m^3]
DEFAULT_CAQ = 2.50e6     # Generic alluvial sand volumetric heat capacity [J/(m^3*K)]
DEFAULT_LAMBDA = 2.40    # Generic alluvial sand bulk thermal conductivity [W/(m*K)]
DEFAULT_EXPOSURE_DAYS = 180.0
DEFAULT_EFLH_HOURS = 1500.0
DEFAULT_WELL_RADIUS_M = 0.20
SUSPECT_SINGLE_DOUBLET_FLOW_M3_S = 0.50   # >= 1800 m^3/h or 500 L/s suggests unit confusion
SUSPECT_SEASONAL_VOLUME_M3 = 1.0e7        # >= 10 million m^3/season suggests multi-year or liter units
EPS = 1e-12

# Saturated liquid water density [kg/m^3] from IAPWS-95 / NIST (0-120 C; <0.1 kg/m^3 interp error)
_WATER_RHO_TABLE: Tuple[Tuple[float, float], ...] = (
    (0.0, 999.84), (4.0, 999.97), (10.0, 999.70), (20.0, 998.21),
    (30.0, 995.65), (40.0, 992.22), (50.0, 988.04), (60.0, 983.20),
    (70.0, 977.77), (80.0, 971.79), (90.0, 965.31), (100.0, 958.35),
    (110.0, 950.95), (120.0, 943.11),
)

POLICY: Dict[str, Tuple[float, float]] = {
    "conservative": (2.30, 2.75),
    "balanced": (1.75, 2.15),
    "space_constrained": (1.45, 1.75),
}
URBAN_FLOOR = 1.35
MAX_PRACTICAL_DOUBLETS = 4

RESULTS = ("pass", "fail", "unknown")
QUALITY = ("checked", "invalid", "unknown")
FAIL_CAUSES = ("self_interference", "external_boundary", "unknown")
PASS_IF_MODES = ("lte", "gte")
START_BIASES = ("neutral", "wider", "shorter")
GOALS = ("first_acceptable", "meet_spacing_goal", "shortest_listed")
MEDIA = ("unknown", "porous", "fractured")


def water_density_kg_m3(temp_c: float) -> float:
    """Piecewise-linear IAPWS-95 saturated liquid water density [kg/m^3], valid 0-120 C."""
    if not math.isfinite(temp_c) or not 0.0 <= temp_c <= 120.0:
        raise ValueError(f"temperature_c must be in [0, 120] (got {temp_c})")
    for i in range(len(_WATER_RHO_TABLE) - 1):
        t0, r0 = _WATER_RHO_TABLE[i]
        t1, r1 = _WATER_RHO_TABLE[i + 1]
        if t0 <= temp_c <= t1:
            return r0 + ((temp_c - t0) / (t1 - t0)) * (r1 - r0)
    return _WATER_RHO_TABLE[-1][1]


def water_viscosity_pa_s(temp_c: float) -> float:
    """Liquid water dynamic viscosity [Pa*s] (Vogel equation, <1% error 0-120 C)."""
    return 2.414e-5 * (10.0 ** (247.8 / ((temp_c + 273.15) - 140.0)))


MU_20C = water_viscosity_pa_s(20.0)


DIST_MATCH_TOL_M = 1e-6


def canon_num(val: float) -> float:
    """Canonicalizes finite floats to 12 significant digits so hash, comparability, and threshold evaluation are 1-to-1."""
    if val == 0.0:
        return 0.0
    c = float(f"{val:.12g}")
    return 0.0 if c == 0.0 else c


def format_dist_token(dist_m: float) -> str:
    """Formats a distance with 12 significant digits (e.g. 150 -> '150', 150.0004 -> '150.0004') to prevent ID collisions."""
    return f"{canon_num(dist_m):.12g}"


def num(val: Any, key: str, lo: float = 0.001, hi: float = 1e9) -> float:
    if type(val) not in (int, float) or not math.isfinite(val):
        raise ValueError(f"{key}: expected finite number in [{lo}, {hi}]")
    c = canon_num(float(val))
    lo_c = canon_num(float(lo))
    hi_c = canon_num(float(hi))
    if not lo_c <= c <= hi_c:
        raise ValueError(f"{key}: expected finite number in [{lo_c}, {hi_c}]")
    return c


def opt_num(d: Dict[str, Any], key: str, lo: float = 0.001, hi: float = 1e9) -> Optional[float]:
    return None if d.get(key) is None else num(d[key], key, lo, hi)


def req_text(val: Any, key: str) -> str:
    if not isinstance(val, str) or not val.strip():
        raise ValueError(f"{key}: expected nonempty text")
    return val.strip()


def opt_text(d: Dict[str, Any], key: str) -> Optional[str]:
    v = d.get(key)
    if v is None:
        return None
    if isinstance(v, str) and not v.strip():
        return None
    return req_text(v, key)


def opt_list(d: Dict[str, Any], key: str) -> List[Any]:
    arr = d.get(key, [])
    if arr is None:
        return []
    if not isinstance(arr, list):
        raise ValueError(f"{key} must be a list")
    return arr


def adaptive_quant_grid(tol: float) -> float:
    """Scale-invariant quantization grid (<= 2% of step tolerance; scales by exact 10^k)."""
    raw_q = max(1e-9, 0.02 * tol)
    exp10 = math.floor(math.log10(raw_q))
    base = 10.0 ** exp10
    ratio = raw_q / base
    if ratio >= 5.0:
        return 5.0 * base
    if ratio >= 2.0:
        return 2.0 * base
    return base


def quantize_in_bounds(val: float, q_grid: float, lo_b: float, hi_b: float) -> float:
    """Quantizes `val` to `q_grid` without ever stepping outside `[lo_b, hi_b]`."""
    clamped = max(lo_b, min(hi_b, val))
    q_val = round(clamped / q_grid) * q_grid
    if q_val < lo_b - EPS or q_val > hi_b + EPS:
        q_val = clamped
    digits = max(2, min(8, -int(math.floor(math.log10(max(q_grid, 1e-8)))) + 1))
    res = round(q_val, digits)
    if res < lo_b:
        return lo_b
    if res > hi_b:
        return hi_b
    return res


# =============================================================================
# 2. L0 THERMAL CORE + 3 ORTHOGONAL PHYSICAL SATELLITES (PURE NUMERICAL PHYSICS)
# =============================================================================
@dataclass(frozen=True)
class GeometryScenario:
    thickness_m: float
    radius_m: float
    n_conduction: float


@dataclass(frozen=True)
class AmbientDriftSatellite:
    """Satellite 1: Regional advective groundwater flow (failure mode: plume washout)."""
    active: bool
    darcy_m_year: Optional[float]
    flow_angle_deg: Optional[float]
    drift_travel_m: Optional[float]
    drift_ratio_full: Optional[float]
    drift_ratio_screen: Optional[float]
    axial_drift_ratio_full: Optional[float]


@dataclass(frozen=True)
class EnergyBalanceSatellite:
    """Satellite 2: Seasonal heating/cooling symmetry (failure mode: multi-year thermal drift)."""
    active: bool
    balance_ratio: Optional[float]
    imbalance: Optional[float]


@dataclass(frozen=True)
class HydraulicThiemSatellite:
    """Satellite 3: Steady-state Thiem doublet head check (failure mode: excessive drawdown)."""
    active: bool
    kh_m_day: Optional[float]
    drawdown_limit_m: Optional[float]
    peak_flow_m3_s: Optional[float]
    peak_flow_assumed: bool
    eflh_hours_input: Optional[float]
    kh_kv: float
    kh_kv_assumed: bool
    well_radius_m: float
    effective_screen_m: float
    aquifer_thickness_m: float

    def estimate_drawdown_m(self, distance_m: float) -> Optional[float]:
        if not self.active or self.kh_m_day is None or self.peak_flow_m3_s is None:
            return None
        k_m_s = self.kh_m_day / 86400.0
        pen_ratio = max(0.20, min(1.0, self.effective_screen_m / max(self.aquifer_thickness_m, EPS)))
        pp_factor = min(2.5, 1.0 + (1.0 / pen_ratio - 1.0) * 0.25 * math.sqrt(max(self.kh_kv, 1.0)) / 2.0)
        ln_term = math.log(max(distance_m / self.well_radius_m, 2.0))
        return (self.peak_flow_m3_s / (2.0 * math.pi * k_m_s * self.effective_screen_m)) * ln_term * pp_factor


@dataclass(frozen=True)
class L0Core:
    volume_m3: float
    flow_m3_s_input: Optional[float]
    injection_days_input: Optional[float]
    load_factor_input: Optional[float]
    peak_flow_m3_s_input: Optional[float]
    effective_peak_flow_m3_s: float
    effective_peak_flow_assumed: bool
    well_radius_m: float
    thickness_m: float
    screen_m: Optional[float]
    exposure_days: float
    exposure_assumed: bool
    caq_used: float
    caq_assumed: bool
    lambda_used: float
    lambda_assumed: bool
    injection_c: Optional[float]
    ambient_c: Optional[float]
    contrast_k: Optional[float]
    b_buoy: Optional[float]
    medium: str
    l_diff_m: float
    full: GeometryScenario
    screen_only: Optional[GeometryScenario]
    drift: AmbientDriftSatellite
    balance: EnergyBalanceSatellite
    hydraulic: HydraulicThiemSatellite

    @property
    def conservative_radius_m(self) -> float:
        return max(self.full.radius_m, self.screen_only.radius_m if self.screen_only else 0.0)

    @property
    def penetration_ratio(self) -> float:
        eff_s = self.screen_m if self.screen_m is not None else self.thickness_m
        return max(EPS, min(1.0, eff_s / max(self.thickness_m, EPS)))


def _build_l0_from_typed(
    *,
    volume_m3: float,
    flow_m3_s_input: Optional[float],
    injection_days_input: Optional[float],
    load_factor_input: Optional[float],
    peak_flow_m3_s_input: Optional[float],
    effective_peak_flow_m3_s: float,
    effective_peak_flow_assumed: bool,
    thickness_m: float,
    screen_m: Optional[float],
    well_radius_m: float,
    exposure_days: float,
    exposure_assumed: bool,
    caq_used: float,
    caq_assumed: bool,
    lambda_used: float,
    lambda_assumed: bool,
    injection_c: Optional[float],
    ambient_c: Optional[float],
    darcy_m_year: Optional[float],
    flow_angle_deg: Optional[float],
    balance_ratio: Optional[float],
    medium: str,
    kh_m_day: Optional[float],
    drawdown_limit_m: Optional[float],
    eflh_hours_input: Optional[float],
    kh_kv_val: float,
    kh_kv_assumed: bool,
) -> L0Core:
    """Pure internal physical kernel operating on validated typed quantities (no raw-JSON re-parsing)."""
    t_sec = exposure_days * 86400.0
    l_diff = math.sqrt((lambda_used / caq_used) * t_sec)

    def make_scen(h_val: float) -> GeometryScenario:
        r = math.sqrt(volume_m3 * CW / (math.pi * h_val * caq_used))
        n_cond = ((2.0 / max(r, EPS)) + (2.0 / max(h_val, EPS))) * l_diff
        return GeometryScenario(thickness_m=h_val, radius_m=r, n_conduction=n_cond)

    full = make_scen(thickness_m)
    screen_only = None if (screen_m is None or math.isclose(screen_m, thickness_m, abs_tol=EPS)) else make_scen(screen_m)

    contrast_k: Optional[float] = None
    b_buoy: Optional[float] = None
    if injection_c is not None and ambient_c is not None:
        contrast_k = abs(injection_c - ambient_c)
        drho = abs(water_density_kg_m3(injection_c) - water_density_kg_m3(ambient_c))
        b_buoy = (drho / RHO_REF) * (MU_20C / water_viscosity_pa_s(0.5 * (injection_c + ambient_c))) * 100.0

    if darcy_m_year is not None:
        travel = darcy_m_year * (CW / caq_used) * (exposure_days / 365.0)
        df_full = travel / max(full.radius_m, EPS)
        df_scr = (travel / max(screen_only.radius_m, EPS)) if screen_only else None
        df_axial = df_full * abs(math.cos(math.radians(flow_angle_deg))) if flow_angle_deg is not None else None
        drift_sat = AmbientDriftSatellite(True, darcy_m_year, flow_angle_deg, travel, df_full, df_scr, df_axial)
    else:
        drift_sat = AmbientDriftSatellite(False, None, flow_angle_deg, None, None, None, None)

    if balance_ratio is not None:
        bal_sat = EnergyBalanceSatellite(True, balance_ratio, max(balance_ratio, 1.0 / balance_ratio) - 1.0)
    else:
        bal_sat = EnergyBalanceSatellite(False, None, None)

    eff_scr = screen_m if screen_m is not None else thickness_m
    hyd_active = (kh_m_day is not None and drawdown_limit_m is not None)
    hyd_sat = HydraulicThiemSatellite(
        hyd_active,
        kh_m_day,
        drawdown_limit_m,
        effective_peak_flow_m3_s,
        effective_peak_flow_assumed,
        eflh_hours_input,
        kh_kv_val,
        kh_kv_assumed,
        well_radius_m,
        eff_scr,
        thickness_m,
    )

    return L0Core(
        volume_m3=canon_num(volume_m3),
        flow_m3_s_input=flow_m3_s_input,
        injection_days_input=injection_days_input,
        load_factor_input=load_factor_input,
        peak_flow_m3_s_input=peak_flow_m3_s_input,
        effective_peak_flow_m3_s=canon_num(effective_peak_flow_m3_s),
        effective_peak_flow_assumed=effective_peak_flow_assumed,
        well_radius_m=well_radius_m,
        thickness_m=thickness_m,
        screen_m=screen_m,
        exposure_days=exposure_days,
        exposure_assumed=exposure_assumed,
        caq_used=caq_used,
        caq_assumed=caq_assumed,
        lambda_used=lambda_used,
        lambda_assumed=lambda_assumed,
        injection_c=injection_c,
        ambient_c=ambient_c,
        contrast_k=contrast_k,
        b_buoy=b_buoy,
        medium=medium,
        l_diff_m=l_diff,
        full=full,
        screen_only=screen_only,
        drift=drift_sat,
        balance=bal_sat,
        hydraulic=hyd_sat,
    )


_UNSET = object()


def derive_l0_counterfactual(l0: L0Core, **overrides: Any) -> Optional[L0Core]:
    """
    Constructs an internal counterfactual `L0Core` directly from `l0` without raw-JSON round-tripping:
    - Preserves `l0.effective_peak_flow_m3_s` (and all assumed flags) unless explicitly overridden!
    - Never crashes `advise()` if an auxiliary perturbation lands outside physical domain bounds; returns `None`.
    """
    def _pick(key: str, default: Any) -> Any:
        v = overrides.get(key, _UNSET)
        return default if v is _UNSET else v

    vol = _pick("volume_m3", l0.volume_m3)
    eff_pq = _pick("effective_peak_flow_m3_s", l0.effective_peak_flow_m3_s)
    eff_pq_assumed = _pick("effective_peak_flow_assumed", l0.effective_peak_flow_assumed)
    h = _pick("thickness_m", l0.thickness_m)
    scr = _pick("screen_m", l0.screen_m)
    rw = _pick("well_radius_m", l0.well_radius_m)
    exp_d = _pick("exposure_days", l0.exposure_days)
    exp_ass = _pick("exposure_assumed", l0.exposure_assumed)
    caq = _pick("caq_j_m3_k", l0.caq_used)
    caq_ass = False if "caq_j_m3_k" in overrides else l0.caq_assumed
    lam = _pick("conductivity_w_m_k", l0.lambda_used)
    lam_ass = False if "conductivity_w_m_k" in overrides else l0.lambda_assumed
    ti = _pick("injection_c", l0.injection_c)
    ta = _pick("ambient_c", l0.ambient_c)
    darcy = _pick("darcy_m_year", l0.drift.darcy_m_year)
    ang = _pick("flow_angle_deg", l0.drift.flow_angle_deg)
    bal = _pick("balance_ratio", l0.balance.balance_ratio)
    med = _pick("medium", l0.medium)
    kh = _pick("kh_m_day", l0.hydraulic.kh_m_day)
    dd_lim = _pick("drawdown_limit_m", l0.hydraulic.drawdown_limit_m)

    # Enforce exact public `compute_l0` domain bounds on every counterfactual perturbation!
    if not all(isinstance(x, (int, float)) and math.isfinite(x) for x in (vol, eff_pq, h, rw, exp_d, caq, lam)):
        return None
    if not (0.001 <= vol <= 1e11 and eff_pq > 0.0 and 0.05 <= h <= 1e4 and 0.001 <= rw <= 5.0):
        return None
    if not (0.01 <= exp_d <= 365.0 and 1e5 <= caq <= 1e7 and 0.01 <= lam <= 20.0):
        return None
    if scr is not None and (not math.isfinite(scr) or scr < 0.05 - EPS or scr > h + EPS):
        return None
    for tv in (ti, ta):
        if tv is not None and (not math.isfinite(tv) or not (0.0 <= tv <= 120.0)):
            return None
    if darcy is not None and (not math.isfinite(darcy) or not (0.0 <= darcy <= 1e5)):
        return None
    if ang is not None and (not math.isfinite(ang) or not (0.0 <= ang <= 90.0)):
        return None
    if bal is not None and (not math.isfinite(bal) or not (0.01 <= bal <= 100.0)):
        return None
    if med not in MEDIA:
        return None
    if kh is not None and (not math.isfinite(kh) or not (0.01 <= kh <= 1000.0)):
        return None
    if dd_lim is not None and (not math.isfinite(dd_lim) or not (0.05 <= dd_lim <= 200.0)):
        return None

    return _build_l0_from_typed(
        volume_m3=float(vol),
        flow_m3_s_input=l0.flow_m3_s_input,
        injection_days_input=l0.injection_days_input,
        load_factor_input=l0.load_factor_input,
        peak_flow_m3_s_input=l0.peak_flow_m3_s_input,
        effective_peak_flow_m3_s=float(eff_pq),
        effective_peak_flow_assumed=bool(eff_pq_assumed),
        thickness_m=float(h),
        screen_m=None if scr is None else max(0.05, min(float(scr), float(h))),
        well_radius_m=float(rw),
        exposure_days=float(exp_d),
        exposure_assumed=bool(exp_ass),
        caq_used=float(caq),
        caq_assumed=bool(caq_ass),
        lambda_used=float(lam),
        lambda_assumed=bool(lam_ass),
        injection_c=None if ti is None else float(ti),
        ambient_c=None if ta is None else float(ta),
        darcy_m_year=None if darcy is None else float(darcy),
        flow_angle_deg=None if ang is None else float(ang),
        balance_ratio=None if bal is None else float(bal),
        medium=med,
        kh_m_day=None if kh is None else float(kh),
        drawdown_limit_m=None if dd_lim is None else float(dd_lim),
        eflh_hours_input=l0.hydraulic.eflh_hours_input,
        kh_kv_val=l0.hydraulic.kh_kv,
        kh_kv_assumed=l0.hydraulic.kh_kv_assumed,
    )


def compute_l0(d: Dict[str, Any]) -> L0Core:
    # Unified seasonal volume domain [0.001, 1e11] across direct volume_m3 and flow_m3_s * injection_days
    volume = opt_num(d, "volume_m3", 0.001, 1e11)
    flow = opt_num(d, "flow_m3_s", 1e-10, 1000.0)
    inj_days = opt_num(d, "injection_days", 0.001, 365.0)
    load_factor = opt_num(d, "load_factor", 0.05, 1.0)

    if volume is not None:
        if flow is not None or inj_days is not None or load_factor is not None:
            raise ValueError("Supply volume_m3 OR flow_m3_s + injection_days (with optional load_factor), not both.")
    elif flow is not None and inj_days is not None:
        lf = 1.0 if load_factor is None else load_factor
        volume = num(flow * inj_days * 86400.0 * lf, "computed volume_m3", 0.001, 1e11)
    else:
        raise ValueError("Supply volume_m3 OR both flow_m3_s and injection_days.")

    thickness = num(d.get("thickness_m"), "thickness_m", 0.05, 1e4)
    screen = opt_num(d, "screen_m", 0.05, thickness)
    rw = opt_num(d, "well_radius_m", 0.001, 5.0) or DEFAULT_WELL_RADIUS_M

    exp_in = opt_num(d, "exposure_days", 0.01, 365.0)
    if exp_in is not None:
        exposure_days, exposure_assumed = exp_in, False
    elif inj_days is not None:
        exposure_days, exposure_assumed = inj_days, False
    else:
        exposure_days, exposure_assumed = DEFAULT_EXPOSURE_DAYS, True

    caq_in = opt_num(d, "caq_j_m3_k", 1e5, 1e7)
    caq_used, caq_assumed = (DEFAULT_CAQ, True) if caq_in is None else (caq_in, False)

    lam_in = opt_num(d, "conductivity_w_m_k", 0.01, 20.0)
    lam_used, lam_assumed = (DEFAULT_LAMBDA, True) if lam_in is None else (lam_in, False)

    medium = d.get("medium") or "unknown"
    if medium not in MEDIA:
        raise ValueError(f"medium must be one of {MEDIA}")

    ti = opt_num(d, "injection_c", 0.0, 120.0)
    ta = opt_num(d, "ambient_c", 0.0, 120.0)
    darcy = opt_num(d, "darcy_m_year", 0.0, 1e5)
    flow_angle = opt_num(d, "flow_angle_deg", 0.0, 90.0)
    balance = opt_num(d, "balance_ratio", 0.01, 100.0)

    kh = opt_num(d, "kh_m_day", 0.01, 1000.0)
    dd_lim = opt_num(d, "drawdown_limit_m", 0.05, 200.0)
    peak_q_in = opt_num(d, "peak_flow_m3_s", 1e-8, 1000.0)
    eflh = opt_num(d, "eflh_hours", 100.0, 8760.0)
    kh_kv_in = opt_num(d, "kh_kv", 0.1, 1000.0)
    kh_kv_val, kh_kv_assumed = (3.0, True) if kh_kv_in is None else (kh_kv_in, False)

    # Canonical effective peak pumping rate [m^3/s] computed unconditionally for fingerprinting & VoI!
    if peak_q_in is not None:
        eff_peak_q, eff_pq_assumed = peak_q_in, False
    elif flow is not None:
        eff_peak_q, eff_pq_assumed = flow, False
    else:
        hrs = DEFAULT_EFLH_HOURS if eflh is None else eflh
        eff_peak_q, eff_pq_assumed = volume / (hrs * 3600.0), (eflh is None)

    return _build_l0_from_typed(
        volume_m3=volume,
        flow_m3_s_input=flow,
        injection_days_input=inj_days,
        load_factor_input=load_factor,
        peak_flow_m3_s_input=peak_q_in,
        effective_peak_flow_m3_s=eff_peak_q,
        effective_peak_flow_assumed=eff_pq_assumed,
        thickness_m=thickness,
        screen_m=screen,
        well_radius_m=rw,
        exposure_days=exposure_days,
        exposure_assumed=exposure_assumed,
        caq_used=caq_used,
        caq_assumed=caq_assumed,
        lambda_used=lam_used,
        lambda_assumed=lam_assumed,
        injection_c=ti,
        ambient_c=ta,
        darcy_m_year=darcy,
        flow_angle_deg=flow_angle,
        balance_ratio=balance,
        medium=medium,
        kh_m_day=kh,
        drawdown_limit_m=dd_lim,
        eflh_hours_input=eflh,
        kh_kv_val=kh_kv_val,
        kh_kv_assumed=kh_kv_assumed,
    )


# =============================================================================
# 3. L1: PURE FROZEN POROUS-MEDIUM RECOVERY PROXY (NUMBERS ONLY - ZERO POLICY)
# =============================================================================
@dataclass(frozen=True)
class L1Proxy:
    eta_single_base: float
    m_drift: float
    m_buoy: float
    m_bal: float
    eta_single: float
    f_spacing: float
    eta: float
    drift_assumed_zero: bool
    buoyancy_assumed_low: bool
    balance_assumed_neutral: bool


def compute_l1_proxy(l0: L0Core, scen: GeometryScenario, ratio: float, is_screen_only: bool = False) -> Optional[L1Proxy]:
    """Pure dimensionless recovery mapping for an idealized homogeneous porous medium."""
    if l0.contrast_k is not None and l0.contrast_k <= EPS:
        return None

    eta_base = 0.90 * math.exp(-0.40 * scen.n_conduction)

    df = l0.drift.drift_ratio_screen if is_screen_only else l0.drift.drift_ratio_full
    drift_assumed = df is None
    m_drift = 1.0 if drift_assumed else math.exp(-0.5 * (df ** 2))

    buoy_assumed = l0.b_buoy is None
    m_buoy = 1.0 if buoy_assumed else 1.0 / (1.0 + 0.04 * l0.b_buoy)

    bal_assumed = l0.balance.imbalance is None
    m_bal = 1.0 if bal_assumed else 1.0 / (1.0 + 0.30 * max(0.0, l0.balance.imbalance - 0.10))

    r = max(0.0, ratio)
    f_sp = -math.expm1(-math.log(2.0) * (r * r))
    eta_single = eta_base * m_drift * m_buoy * m_bal
    eta = max(0.0, min(0.90, eta_single * f_sp))

    return L1Proxy(
        eta_single_base=eta_base, m_drift=m_drift, m_buoy=m_buoy, m_bal=m_bal,
        eta_single=eta_single, f_spacing=f_sp, eta=eta,
        drift_assumed_zero=drift_assumed, buoyancy_assumed_low=buoy_assumed,
        balance_assumed_neutral=bal_assumed,
    )


# =============================================================================
# 4. L2: TWO-TIER ROOT GATES (ENVELOPE VETOES vs SCREENING RISK GATES) & LEVERS
# =============================================================================
@dataclass(frozen=True)
class L2Gates:
    envelope_vetoes: Tuple[str, ...]       # Tier 1: Hard physical/domain vetoes (NEVER overridable)
    screening_risk_gates: Tuple[str, ...]  # Tier 2: 1D analytical screening risks (blocking by default)
    advisory_alerts: Tuple[str, ...]
    unverified_inputs: Tuple[str, ...]
    assumptions: Tuple[str, ...]
    policy_floor_r: float
    policy_target_r: float
    policy_floor_m: float
    policy_target_m: float
    policy_wider_m: float
    cold_start_neutral_m: float
    site_viability: str
    hydraulic_precheck_at_target: Optional[Dict[str, Any]]

    @property
    def blocking_alerts(self) -> Tuple[str, ...]:
        return self.envelope_vetoes + self.screening_risk_gates


def compute_l2_screening_band(
    l0: L0Core,
    l1: L1Proxy,
    is_screen_only: bool = False,
) -> Tuple[Tuple[float, float], Tuple[str, ...]]:
    """L2 heuristic screening band around the L1 porous proxy (NOT a statistical CI)."""
    cond: List[str] = []
    if l1.drift_assumed_zero:
        cond.append("zero_ambient_drift_assumed")
    if l1.buoyancy_assumed_low:
        cond.append("low_buoyancy_assumed")
    if l1.balance_assumed_neutral:
        cond.append("balanced_energy_assumed")

    unc = 0.10
    if l0.b_buoy is not None and l0.b_buoy > 2.0:
        unc += 0.06
    df = l0.drift.drift_ratio_screen if is_screen_only else l0.drift.drift_ratio_full
    if df is not None and df > 0.60:
        unc += 0.05
    if cond:
        unc += 0.03 * min(len(cond), 2)

    if l0.medium == "fractured":
        low = round(max(0.0, l1.eta - max(unc, 0.55 * l1.eta)), 2)
        high = round(min(0.95, l1.eta + 0.05), 2)
    else:
        low = round(max(0.0, l1.eta - unc), 2)
        high = round(min(0.95, l1.eta + unc), 2)

    eta_r = round(l1.eta, 2)
    return (min(low, eta_r), max(high, eta_r)), tuple(cond)


def evaluate_l2_gates(l0: L0Core, profile: str) -> L2Gates:
    """Pure L2 evaluation: depends strictly on (L0Core, profile) with zero Stage-2 leakage."""
    if profile not in POLICY:
        raise ValueError(f"Unknown profile '{profile}'; expected one of {tuple(POLICY)}")

    envelope_vetoes: List[str] = []
    risk_gates: List[str] = []
    advisory: List[str] = []
    unverified: List[str] = []
    assumptions: List[str] = []

    # Tier 1: Model-domain / physical envelope vetoes (NEVER overridable)
    if l0.medium == "fractured":
        envelope_vetoes.append("fractured_outside_porous_cylinder_envelope")
    elif l0.medium == "unknown":
        unverified.append("medium_unverified_porous_assumed")

    ti, ta = l0.injection_c, l0.ambient_c
    if ti is None or ta is None:
        unverified.append("temperatures_missing_contrast_and_buoyancy_unverified")
    elif l0.contrast_k is not None and l0.contrast_k <= EPS:
        envelope_vetoes.append("zero_temperature_contrast")

    if any(v is not None and v < 4.0 for v in (ti, ta)):
        envelope_vetoes.append("temperature_below_4c_freezing_or_density_inversion")

    if any(v is not None and v > 40.0 for v in (ti, ta)):
        advisory.append("mt_ht_regime_above_40c_buoyancy_k_sensitive")
    if any(v is not None and v > 95.0 for v in (ti, ta)):
        advisory.append("pressurized_ht_above_95c_specialist_review")

    # Unit-sanity advisories
    if l0.flow_m3_s_input is not None and l0.flow_m3_s_input >= SUSPECT_SINGLE_DOUBLET_FLOW_M3_S:
        advisory.append(
            f"suspect_flow_unit_flow_m3_s({l0.flow_m3_s_input:g}_m3_s)_is_very_high_verify_not_m3_h_or_L_s_or_m3_day"
        )
    if l0.peak_flow_m3_s_input is not None and l0.peak_flow_m3_s_input >= SUSPECT_SINGLE_DOUBLET_FLOW_M3_S:
        advisory.append(
            f"suspect_peak_flow_unit({l0.peak_flow_m3_s_input:g}_m3_s)_verify_not_m3_h_or_L_s"
        )
    if l0.volume_m3 >= SUSPECT_SEASONAL_VOLUME_M3:
        advisory.append(
            f"extreme_seasonal_volume({l0.volume_m3:.2e}_m3)_verify_single_season_m3_not_multiyear_or_liters"
        )

    # Tier 2: 1D analytical screening risk gates
    df_full = l0.drift.drift_ratio_full
    df_axial = l0.drift.axial_drift_ratio_full
    if df_full is None:
        unverified.append("ambient_darcy_flux_missing")
    elif df_full >= 1.0:
        if df_axial is not None and df_axial < 0.35 and df_full < 1.8:
            advisory.append("high_total_drift_mitigated_by_perpendicular_angle_verify_single_well_eta")
        else:
            risk_gates.append("extreme_ambient_drift_review_site_and_orientation")
    elif df_full >= 0.50:
        advisory.append("elevated_ambient_drift_orient_perpendicular_to_flow")

    imb = l0.balance.imbalance
    if imb is None:
        unverified.append("seasonal_balance_ratio_missing")
    elif imb >= 1.50:
        risk_gates.append("severe_seasonal_imbalance_review_schedule")
    elif imb >= 0.50:
        advisory.append("moderate_seasonal_imbalance")

    if l0.full.radius_m < 3.0 or l0.full.n_conduction > 1.8:
        advisory.append("high_conductive_loss_small_or_thin_plume")
    if l0.caq_assumed:
        assumptions.append(f"caq_default_{l0.caq_used/1e6:.2f}_MJ_m3_K")
    if l0.lambda_assumed:
        assumptions.append(f"lambda_default_{l0.lambda_used:.2f}_W_m_K")
    if l0.exposure_assumed:
        assumptions.append(f"exposure_default_{l0.exposure_days:.0f}_days")
    if l0.screen_m is None:
        unverified.append("screen_length_missing_full_thickness_assumed")
    elif l0.screen_only is not None:
        advisory.append("partial_screen_dual_geometry_sensitivity")

    b_scale = 1.0 + 0.15 * min(1.0, max(0.0, ((l0.b_buoy or 0.0) - 1.0) / 3.5))
    drift_for_scale = df_axial if df_axial is not None else df_full
    d_scale = (
        1.0 + 0.12 * min(1.0, max(0.0, (drift_for_scale - 0.30) / 0.70))
        if drift_for_scale is not None else 1.0
    )
    e_scale = 1.0 + 0.20 * min(1.0, max(0.0, (imb - 0.25) / 1.25)) if imb is not None else 1.0
    scale = b_scale * d_scale * e_scale

    base_floor, base_target = POLICY[profile]
    floor_r = base_floor * scale
    target_r = base_target * scale
    r_cons = l0.conservative_radius_m
    floor_m = floor_r * r_cons
    target_m = target_r * r_cons
    wider_m = (target_r + 0.40) * r_cons
    neutral_start_m = floor_m + l0.penetration_ratio * (target_m - floor_m)

    hyd_precheck: Optional[Dict[str, Any]] = None
    if l0.hydraulic.active:
        dh_est = l0.hydraulic.estimate_drawdown_m(target_m)
        dd_lim = l0.hydraulic.drawdown_limit_m
        assert dh_est is not None and dd_lim is not None
        hyd_ratio = dh_est / dd_lim
        hyd_status = "exceeds_limit_est" if hyd_ratio > 1.05 else ("near_limit_est" if hyd_ratio >= 0.85 else "within_limit_est")
        hyd_precheck = {
            "method": "thiem_doublet_with_partial_penetration_screening_estimate",
            "evaluated_at_distance_m": round(target_m, 2),
            "estimated_drawdown_m": round(dh_est, 2),
            "drawdown_limit_m": dd_lim,
            "drawdown_ratio": round(hyd_ratio, 2),
            "status": hyd_status,
            "peak_flow_assumed": l0.hydraulic.peak_flow_assumed,
            "kh_kv_assumed": l0.hydraulic.kh_kv_assumed,
        }
        if hyd_ratio > 1.05:
            advisory.append(
                f"thiem_hydraulic_precheck_exceeds_limit({dh_est:.1f}m>{dd_lim:.1f}m)_review_screen_or_doublet_count_before_spacing"
            )
        elif hyd_ratio >= 0.85:
            advisory.append(f"thiem_hydraulic_precheck_near_limit({dh_est:.1f}m/{dd_lim:.1f}m)")
        if l0.hydraulic.peak_flow_assumed:
            assumptions.append(f"peak_flow_estimated_from_{DEFAULT_EFLH_HOURS:.0f}h_eflh")
        if l0.hydraulic.kh_kv_assumed:
            assumptions.append("kh_kv_default_3.0_for_thiem_estimate")

    if envelope_vetoes:
        viability = "out_of_envelope"
    elif risk_gates:
        viability = "high_risk"
    elif advisory:
        viability = "caution"
    elif unverified:
        viability = "data_needed"
    else:
        viability = "screened_ok"

    return L2Gates(
        envelope_vetoes=tuple(envelope_vetoes),
        screening_risk_gates=tuple(risk_gates),
        advisory_alerts=tuple(advisory),
        unverified_inputs=tuple(unverified),
        assumptions=tuple(assumptions),
        policy_floor_r=floor_r,
        policy_target_r=target_r,
        policy_floor_m=floor_m,
        policy_target_m=target_m,
        policy_wider_m=wider_m,
        cold_start_neutral_m=neutral_start_m,
        site_viability=viability,
        hydraulic_precheck_at_target=hyd_precheck,
    )


def classify_spacing(l0: L0Core, gates: L2Gates, distance_m: float, profile: str) -> str:
    r_cons = distance_m / l0.conservative_radius_m
    if gates.site_viability == "out_of_envelope":
        return "out_of_envelope"
    if r_cons + EPS < gates.policy_floor_r:
        if (
            profile == "space_constrained"
            and r_cons + EPS >= URBAN_FLOOR
            and (l0.contrast_k is not None and l0.contrast_k <= 12.0)
        ):
            adverse_drift = l0.drift.drift_ratio_full is not None and l0.drift.drift_ratio_full > 0.25
            adverse_bal = l0.balance.imbalance is not None and l0.balance.imbalance > 0.10 + EPS
            if adverse_drift or adverse_bal:
                return "too_close"
            if gates.unverified_inputs:
                return "tight_data_needed"
            return "tight_simulation_only"
        return "too_close"
    if r_cons + EPS < gates.policy_target_r:
        return "check"
    if r_cons <= gates.policy_target_r * 1.35 + EPS:
        return "meets_target"
    return "far"


def project_calibrated_thiem_drawdown(
    measured_dd_m: float,
    from_dist_m: float,
    to_dist_m: float,
    well_radius_m: float,
) -> float:
    """Projects doublet drawdown from a measured run at `from_dist_m` to `to_dist_m` via Thiem ln(L/r_w) scaling."""
    ln_from = math.log(max(from_dist_m / max(well_radius_m, EPS), 2.0))
    ln_to = math.log(max(to_dist_m / max(well_radius_m, EPS), 2.0))
    return measured_dd_m * (ln_to / max(ln_from, EPS))


def solve_calibrated_thiem_target_distance(
    measured_dd_m: float,
    from_dist_m: float,
    limit_dd_m: float,
    well_radius_m: float,
) -> float:
    """Exact scale-invariant Thiem root L* = r_w * (L_from / r_w)^(dd_limit / dd_measured)."""
    rw = max(well_radius_m, EPS)
    base_ratio = max(from_dist_m / rw, 2.0)
    exponent = max(0.0, min(1.0, limit_dd_m / max(measured_dd_m, EPS)))
    return rw * (base_ratio ** exponent)


def compute_physical_levers(
    l0: L0Core,
    profile: str,
    max_avail_distance_m: Optional[float],
    ref_distance_m: Optional[float] = None,
    measured_drawdown_m: Optional[float] = None,
    measured_at_distance_m: Optional[float] = None,
) -> List[str]:
    levers: List[str] = []
    if max_avail_distance_m is not None:
        for n in range(2, MAX_PRACTICAL_DOUBLETS + 1):
            l0_n = derive_l0_counterfactual(
                l0,
                volume_m3=l0.volume_m3 / n,
                effective_peak_flow_m3_s=l0.effective_peak_flow_m3_s / n,
            )
            if l0_n is None:
                levers.append(f"Flow splitting to {n} doublets skipped: split volume outside physical evaluation domain.")
                break
            g_n = evaluate_l2_gates(l0_n, profile)
            if g_n.blocking_alerts:
                levers.append(
                    f"Flow splitting to {n} doublets rejected: smaller R_th ({l0_n.full.radius_m:.1f} m) triggers {', '.join(g_n.blocking_alerts)}."
                )
                break
            if max_avail_distance_m + EPS >= g_n.policy_floor_m:
                levers.append(
                    f"Flow splitting: {n} smaller doublets reduce policy floor to {g_n.policy_floor_m:.1f} m "
                    f"(fits within {max_avail_distance_m:.1f} m; verify inter-doublet spacing)."
                )
                break
        else:
            levers.append(
                f"Flow splitting up to {MAX_PRACTICAL_DOUBLETS} doublets cannot bring floor under {max_avail_distance_m:.1f} m; "
                "consider monowell/stacked aquifers or lower capacity."
            )

    dd_lim = l0.hydraulic.drawdown_limit_m
    if measured_drawdown_m is not None and dd_lim is not None and measured_drawdown_m > dd_lim + EPS:
        req_mult = math.ceil(measured_drawdown_m / dd_lim)
        loc_s = f" at {measured_at_distance_m:g} m" if measured_at_distance_m is not None else ""
        levers.append(
            f"Measured hydraulic lever: recorded solver drawdown ({measured_drawdown_m:.2f} m{loc_s}) exceeds limit ({dd_lim:.2f} m); "
            f"extend screen or split peak flow across ~{min(req_mult, 6)} well pairs."
        )
    elif l0.hydraulic.active and dd_lim is not None:
        eval_d = (
            max_avail_distance_m
            if max_avail_distance_m is not None
            else (ref_distance_m if ref_distance_m is not None else l0.conservative_radius_m * 2.0)
        )
        dh_curr = l0.hydraulic.estimate_drawdown_m(eval_d)
        if dh_curr is not None and dh_curr > dd_lim:
            req_mult = math.ceil(dh_curr / dd_lim)
            levers.append(
                f"Hydraulic lever: Thiem drawdown estimate ({dh_curr:.1f} m) exceeds limit ({dd_lim:.1f} m); "
                f"extend screen or split peak flow across ~{min(req_mult, 6)} well pairs."
            )
    return levers


def compute_missing_input_voi(l0: L0Core, gates: L2Gates, profile: str) -> List[Dict[str, Any]]:
    """
    Pure analytical Value-of-Information (VoI) ranking for unverified / assumed-default site inputs.
    - Operates via `derive_l0_counterfactual(l0, ...)` so known parameters (including `effective_peak_flow_m3_s`
      and any known temperature `injection_c` or `ambient_c`) are held 100% FIXED!
    - Never mutates known inputs, never produces inverted ranges, and never crashes on extreme domains.
    """
    base_med = "porous" if l0.medium == "unknown" else l0.medium

    def _eval_state(overrides: Dict[str, Any]) -> Optional[Tuple[L0Core, L2Gates, float]]:
        ov = dict(overrides)
        ov.setdefault("medium", base_med)
        s_l0 = derive_l0_counterfactual(l0, **ov)
        if s_l0 is None:
            return None
        s_g = evaluate_l2_gates(s_l0, profile)
        t_d = s_g.policy_target_m
        p_full = compute_l1_proxy(s_l0, s_l0.full, t_d / max(s_l0.full.radius_m, EPS), is_screen_only=False)
        eta_f = p_full.eta if p_full is not None else 0.0
        if s_l0.screen_only is not None:
            p_scr = compute_l1_proxy(s_l0, s_l0.screen_only, t_d / max(s_l0.screen_only.radius_m, EPS), is_screen_only=True)
            if p_scr is not None:
                eta_f = min(eta_f, p_scr.eta)
        return s_l0, s_g, eta_f

    voi_items: List[Dict[str, Any]] = []

    def _add_multi_point_item(
        param: str,
        status: str,
        rng_desc: str,
        override_list: List[Dict[str, Any]],
        extra_gate: Optional[str] = None,
        action_hint: str = "",
    ) -> None:
        evals = [res for ov in override_list if (res := _eval_state(ov)) is not None]
        if len(evals) < 2:
            voi_items.append({
                "parameter": param,
                "status": status,
                "sensitivity_computable": False,
                "plausible_range_tested": f"sensitivity_not_computable({rng_desc})",
                "delta_target_spacing_m": None,
                "relative_spacing_swing_pct": None,
                "delta_eta_proxy": None,
                "can_trigger_blocking_gate": bool(extra_gate is not None),
                "can_trigger_hydraulic_exceedance": False,
                "potential_gate": extra_gate,
                "recommended_measurement": action_hint,
            })
            return

        targets = [g.policy_target_m for _, g, _ in evals]
        etas = [eta for _, _, eta in evals]
        dt_m = max(targets) - min(targets)
        rel_pct = 100.0 * dt_m / max(gates.policy_target_m, EPS)
        d_eta = max(etas) - min(etas)

        new_gates: List[str] = []
        hyd_exceed = False
        for _, gg, _ in evals:
            for ga in gg.blocking_alerts:
                if ga not in gates.blocking_alerts and ga not in new_gates:
                    new_gates.append(ga)
            if gg.hydraulic_precheck_at_target and gg.hydraulic_precheck_at_target["status"] == "exceeds_limit_est":
                if not (gates.hydraulic_precheck_at_target and gates.hydraulic_precheck_at_target["status"] == "exceeds_limit_est"):
                    hyd_exceed = True

        pot_gate: Optional[str] = new_gates[0] if new_gates else (extra_gate if extra_gate else ("thiem_hydraulic_precheck_exceeds_limit" if hyd_exceed else None))
        can_block = bool(new_gates or extra_gate is not None)
        voi_items.append({
            "parameter": param,
            "status": status,
            "sensitivity_computable": True,
            "plausible_range_tested": rng_desc,
            "delta_target_spacing_m": round(dt_m, 2),
            "relative_spacing_swing_pct": round(rel_pct, 1),
            "delta_eta_proxy": round(d_eta, 3),
            "can_trigger_blocking_gate": can_block,
            "can_trigger_hydraulic_exceedance": hyd_exceed,
            "potential_gate": pot_gate,
            "recommended_measurement": action_hint,
        })

    if l0.medium == "unknown":
        res_p = _eval_state({"medium": "porous"})
        s_l0_f = derive_l0_counterfactual(l0, medium="fractured")
        if res_p is not None and s_l0_f is not None:
            s_l0_p, s_g_p, _ = res_p
            p_fp = compute_l1_proxy(s_l0_p, s_l0_p.full, s_g_p.policy_target_m / max(s_l0_p.full.radius_m, EPS), False)
            b_por = compute_l2_screening_band(s_l0_p, p_fp, False)[0] if p_fp else (0.0, 0.0)
            b_frac = compute_l2_screening_band(s_l0_f, p_fp, False)[0] if p_fp else (0.0, 0.0)
            d_eta_m: Optional[float] = round(abs(b_por[0] - b_frac[0]), 3)
            comp_ok = True
        else:
            d_eta_m = None
            comp_ok = False
        voi_items.append({
            "parameter": "medium",
            "status": "unverified",
            "sensitivity_computable": comp_ok,
            "plausible_range_tested": "porous vs fractured",
            "delta_target_spacing_m": 0.0 if comp_ok else None,
            "relative_spacing_swing_pct": 0.0 if comp_ok else None,
            "delta_eta_proxy": d_eta_m,
            "can_trigger_blocking_gate": True,
            "can_trigger_hydraulic_exceedance": False,
            "potential_gate": "fractured_outside_porous_cylinder_envelope",
            "recommended_measurement": "Confirm porous vs fractured lithology from borehole logs before trusting 1D cylinder screening.",
        })

    # --- Strictly Hold Known Temperature Fixed & Perturb ONLY the Unknown Temperature(s)! ---
    if l0.injection_c is None and l0.ambient_c is None:
        ta_ref = 13.0
        t_grid = [19.0, 35.0, 60.0, 85.0]
        _add_multi_point_item(
            "temperatures_c", "unverified",
            f"T_inj in [{t_grid[0]:g}, {t_grid[-1]:g}] C at reference T_amb={ta_ref:g} C (plus <4 C / zero-dT check)",
            [{"injection_c": tv, "ambient_c": ta_ref} for tv in t_grid],
            extra_gate="temperature_below_4c_or_zero_contrast",
            action_hint="Specify both injection_c and ambient_c to verify >=4 C envelope, thermal contrast, and buoyancy tilt.",
        )
    elif l0.injection_c is not None and l0.ambient_c is None:
        ti_fixed = l0.injection_c
        if ti_fixed < 4.0:
            _add_multi_point_item(
                "ambient_c", "unverified",
                f"known T_inj={ti_fixed:g} C already < 4 C envelope",
                [],
                extra_gate="temperature_below_4c_freezing_or_density_inversion",
                action_hint="Specify ambient_c and raise injection_c >= 4 C.",
            )
        else:
            raw_ta_cands = sorted({6.0, 10.0, 15.0, 25.0, 40.0, max(4.5, min(115.0, ti_fixed - 10.0)), max(4.5, min(115.0, ti_fixed + 10.0))})
            valid_ta = [ta_v for ta_v in raw_ta_cands if 4.0 <= ta_v <= 120.0 and abs(ta_v - ti_fixed) >= 2.0]
            rng_s = f"T_amb in [{valid_ta[0]:g}, {valid_ta[-1]:g}] C at fixed T_inj={ti_fixed:g} C" if len(valid_ta) >= 2 else f"no_valid_T_amb_contrast_at_T_inj={ti_fixed:g}C"
            _add_multi_point_item(
                "ambient_c", "unverified", rng_s,
                [{"ambient_c": ta_v} for ta_v in valid_ta],
                extra_gate="temperature_below_4c_or_zero_contrast",
                action_hint=f"Specify ambient_c (holding known injection_c={ti_fixed:g} C fixed) to verify contrast and buoyancy.",
            )
    elif l0.injection_c is None and l0.ambient_c is not None:
        ta_fixed = l0.ambient_c
        if ta_fixed < 4.0:
            _add_multi_point_item(
                "injection_c", "unverified",
                f"known T_amb={ta_fixed:g} C already < 4 C envelope",
                [],
                extra_gate="temperature_below_4c_freezing_or_density_inversion",
                action_hint="Specify injection_c and verify site ambient_c >= 4 C.",
            )
        else:
            raw_ti_cands = sorted({
                5.0, 15.0, 30.0, 60.0, 90.0, 115.0,
                max(4.5, ta_fixed - 15.0),
                max(4.5, ta_fixed - 6.0),
                min(118.0, ta_fixed + 6.0),
                min(118.0, ta_fixed + 25.0),
                min(118.0, ta_fixed + 55.0),
            })
            valid_ti = [ti_v for ti_v in raw_ti_cands if 4.0 <= ti_v <= 120.0 and abs(ti_v - ta_fixed) >= 2.0]
            rng_s = f"T_inj in [{valid_ti[0]:g}, {valid_ti[-1]:g}] C at fixed T_amb={ta_fixed:g} C" if len(valid_ti) >= 2 else f"no_valid_T_inj_contrast_at_T_amb={ta_fixed:g}C"
            _add_multi_point_item(
                "injection_c", "unverified", rng_s,
                [{"injection_c": ti_v} for ti_v in valid_ti],
                extra_gate="temperature_below_4c_or_zero_contrast",
                action_hint=f"Specify injection_c (holding known ambient_c={ta_fixed:g} C fixed) to verify >=4 C envelope, contrast, and buoyancy.",
            )

    if not l0.drift.active:
        _add_multi_point_item(
            "darcy_m_year", "unverified", "q in [0, 40] m/year",
            [{"darcy_m_year": 0.0}, {"darcy_m_year": 40.0}],
            action_hint="Estimate regional hydraulic gradient i and Kh (q = Kh * i) to quantify advective plume washout.",
        )
    elif l0.drift.flow_angle_deg is None and (l0.drift.drift_ratio_full or 0.0) >= 0.30:
        _add_multi_point_item(
            "flow_angle_deg", "unverified", "angle in [0 (parallel), 90 (perpendicular)] deg",
            [{"flow_angle_deg": 0.0}, {"flow_angle_deg": 90.0}],
            action_hint="Determine regional groundwater flow direction relative to doublet axis to reduce axial washout.",
        )

    if l0.screen_m is None:
        scr_low = max(0.05, round(0.40 * l0.thickness_m, 4))
        if scr_low < l0.thickness_m - EPS:
            low_lbl = "min_0.05m" if math.isclose(scr_low, 0.05, abs_tol=1e-6) and 0.40 * l0.thickness_m < 0.05 - EPS else "0.40*H"
            scr_rng_desc = f"screen_m in [{scr_low:g} ({low_lbl}), {l0.thickness_m:g} (1.00*H)] m"
            scr_cands = [{"screen_m": scr_low}, {"screen_m": l0.thickness_m}]
        else:
            scr_rng_desc = f"thickness_m={l0.thickness_m:g} m is at minimum public screen_m bound (0.05 m)"
            scr_cands = []
        _add_multi_point_item(
            "screen_m", "unverified", scr_rng_desc,
            scr_cands,
            action_hint="Specify planned well screen length screen_m (>= 0.05 m); partial penetration widens R_th and increases drawdown.",
        )

    if not l0.balance.active:
        _add_multi_point_item(
            "balance_ratio", "unverified", "balance_ratio in [1.0 (balanced), 2.5 (imbalanced)]",
            [{"balance_ratio": 1.0}, {"balance_ratio": 2.5}],
            action_hint="Check annual heating vs cooling load ratio to avoid multi-year thermal drift.",
        )

    if not l0.hydraulic.active:
        dd_ref = l0.hydraulic.drawdown_limit_m if l0.hydraulic.drawdown_limit_m is not None else 8.0
        if l0.hydraulic.kh_m_day is not None and l0.hydraulic.drawdown_limit_m is None:
            _add_multi_point_item(
                "drawdown_limit_m", "unverified", f"drawdown_limit_m in [4, 12] m at fixed Kh={l0.hydraulic.kh_m_day:g} m/day (Q_peak={l0.effective_peak_flow_m3_s:.4g} m^3/s)",
                [{"drawdown_limit_m": 12.0}, {"drawdown_limit_m": 4.0}],
                action_hint="Specify max allowable drawdown_limit_m (m) to activate Thiem hydraulic pre-check.",
            )
        else:
            _add_multi_point_item(
                "kh_m_day_and_drawdown_limit_m", "unverified",
                f"Kh in [5, 40] m/day against {dd_ref:g} m drawdown cap (Q_peak={l0.effective_peak_flow_m3_s:.4g} m^3/s)",
                [{"kh_m_day": 40.0, "drawdown_limit_m": dd_ref}, {"kh_m_day": 5.0, "drawdown_limit_m": dd_ref}],
                action_hint="Provide Kh (m/day) and drawdown_limit_m (m) to enable analytical Thiem hydraulic pre-check.",
            )

    if l0.caq_assumed:
        _add_multi_point_item(
            "caq_j_m3_k", "assumed_default", "C_aq in [1.80, 3.00] MJ/(m^3*K)",
            [{"caq_j_m3_k": 3.00e6}, {"caq_j_m3_k": 1.80e6}],
            action_hint="Refine aquifer volumetric heat capacity from porosity and mineral composition.",
        )

    if l0.lambda_assumed:
        _add_multi_point_item(
            "conductivity_w_m_k", "assumed_default", "lambda in [1.50, 3.50] W/(m*K)",
            [{"conductivity_w_m_k": 1.50}, {"conductivity_w_m_k": 3.50}],
            action_hint="Refine bulk thermal conductivity if plume is small or aquifer is thin.",
        )

    voi_items.sort(
        key=lambda it: (
            1 if it["can_trigger_blocking_gate"] else 0,
            1 if it["can_trigger_hydraulic_exceedance"] else 0,
            1 if it["sensitivity_computable"] else 0,
            round(it["relative_spacing_swing_pct"] or 0.0, 3),
            round(it["delta_eta_proxy"] or 0.0, 4),
            it["parameter"],
        ),
        reverse=True,
    )
    for rank_idx, it in enumerate(voi_items, start=1):
        it["priority_rank"] = rank_idx
    return voi_items


# =============================================================================
# 5. STAGE 2A: EVIDENCE LEDGER, FINGERPRINTING & CORRIDOR IDENTITY RESOLUTION
# =============================================================================
@dataclass(frozen=True)
class MetricSpec:
    name: str
    unit: str
    limit: float
    pass_if: str
    ref_scale: float

    def evaluate(self, value: float) -> Tuple[str, float]:
        v_c = canon_num(value)
        lim_c = canon_num(self.limit)
        if self.pass_if == "lte":
            passed = v_c <= lim_c
            margin = (lim_c - v_c) / self.ref_scale
        else:
            passed = v_c >= lim_c
            margin = (v_c - lim_c) / self.ref_scale
        return ("pass" if passed else "fail"), margin


def parse_metric_spec(d: Dict[str, Any], l0: L0Core) -> Optional[MetricSpec]:
    lim = d.get("metric_limit")
    pass_if = opt_text(d, "pass_if")
    if lim is None and pass_if is None:
        return None
    if lim is None or pass_if is None:
        raise ValueError("Quantitative thermal evaluation requires BOTH `metric_limit` and `pass_if` ('lte' or 'gte').")
    lim_f = num(lim, "metric_limit", -1e6, 1e6)
    if pass_if not in PASS_IF_MODES:
        raise ValueError(f"pass_if must be one of {PASS_IF_MODES}")
    name = opt_text(d, "metric_name") or "thermal_metric"
    unit = opt_text(d, "metric_unit") or ""
    scale_in = opt_num(d, "metric_scale", 1e-6, 1e6)
    if scale_in is not None:
        ref_scale = scale_in
    elif abs(lim_f) > 1e-6:
        ref_scale = abs(lim_f)
    elif l0.contrast_k is not None and l0.contrast_k > 1e-6:
        ref_scale = l0.contrast_k
    else:
        ref_scale = 1.0
    return MetricSpec(name=name, unit=unit, limit=lim_f, pass_if=pass_if, ref_scale=ref_scale)


@dataclass(frozen=True)
class LayoutOption:
    layout_id: str
    corridor_id: str
    distance_m: float
    explicit_id: bool
    from_run_only: bool = False


def parse_layouts(d: Dict[str, Any]) -> Tuple[List[LayoutOption], bool]:
    raw_structured = opt_list(d, "layouts")
    raw_simple = opt_list(d, "layout_options_m")
    if raw_structured and raw_simple:
        raise ValueError("Supply either `layouts` or `layout_options_m`, not both.")

    if raw_structured:
        seen_ids: Dict[str, float] = {}
        out: List[LayoutOption] = []
        for item in raw_structured:
            if not isinstance(item, dict):
                raise ValueError("Each entry in `layouts` must be an object with layout_id and distance_m")
            lid = req_text(item.get("layout_id"), "layout_id")
            dist = num(item.get("distance_m"), f"layouts[{lid}].distance_m")
            cid = opt_text(item, "corridor_id")
            if cid is None:
                cid = lid.split("-")[0] if "-" in lid else (lid.split("_")[0] if "_" in lid else "default")
            if lid in seen_ids:
                raise ValueError(f"Duplicate layout_id '{lid}' in `layouts`")
            seen_ids[lid] = dist
            out.append(LayoutOption(layout_id=lid, corridor_id=cid, distance_m=dist, explicit_id=True))
        out.sort(key=lambda lo: (lo.distance_m, lo.corridor_id, lo.layout_id))
        return out, True

    raw_dists = sorted(num(x, "layout option") for x in raw_simple)
    unique_dists: List[float] = []
    for x in raw_dists:
        if not unique_dists or abs(x - unique_dists[-1]) > DIST_MATCH_TOL_M:
            unique_dists.append(x)
    return [
        LayoutOption(layout_id=f"dist:{format_dist_token(x)}", corridor_id="default", distance_m=x, explicit_id=False)
        for x in unique_dists
    ], False


def compute_fingerprints(
    l0: L0Core,
    criteria: Optional[str],
    metric_spec: Optional[MetricSpec],
    model_version: Optional[str],
    horizon_years: Optional[float],
) -> Tuple[str, str, str, str, str]:
    """
    Computes orthogonal BCOS provenance hashes directly from canonicalized (`canon_num`) quantities:
      1. `physics_fp`   : Physical aquifer/well system, pumping schedule + effective peak flow,
                          solver metadata, horizon, and observable identity/unit.
      2. `criteria_fp`  : Unstructured narrative `criteria` text + active constraint dimensions
                          (`has_metric_limit`, `has_drawdown_limit`) - NEVER auto-rethresholdable!
      3. `threshold_fp` : Exact canonical structured thresholds (`metric_limit`, `pass_if`,
                          `drawdown_limit_m`) - 1-to-1 isomorphic with `MetricSpec.evaluate()`!
      4. `policy_fp`    : Combined policy fingerprint (`criteria_fp` + `threshold_fp`).
      5. `context_fp`   : Combined full comparability fingerprint (`physics_fp` + `policy_fp`).
    """
    def _c(v: Optional[float]) -> Optional[float]:
        return None if v is None else canon_num(v)

    physics_payload = {
        "volume_m3": canon_num(l0.volume_m3),
        "flow_m3_s_input": _c(l0.flow_m3_s_input),
        "injection_days_input": _c(l0.injection_days_input),
        "load_factor_input": _c(l0.load_factor_input),
        "effective_peak_flow_m3_s": canon_num(l0.effective_peak_flow_m3_s),
        "peak_flow_m3_s_input": _c(l0.peak_flow_m3_s_input),
        "eflh_hours_input": _c(l0.hydraulic.eflh_hours_input),
        "thickness_m": canon_num(l0.thickness_m),
        "screen_m": _c(l0.screen_m),
        "well_radius_m": canon_num(l0.well_radius_m),
        "exposure_days": canon_num(l0.exposure_days),
        "caq_used": canon_num(l0.caq_used),
        "lambda_used": canon_num(l0.lambda_used),
        "injection_c": _c(l0.injection_c),
        "ambient_c": _c(l0.ambient_c),
        "darcy_m_year": _c(l0.drift.darcy_m_year),
        "flow_angle_deg": _c(l0.drift.flow_angle_deg),
        "balance_ratio": _c(l0.balance.balance_ratio),
        "medium": l0.medium,
        "kh_m_day": _c(l0.hydraulic.kh_m_day),
        "kh_kv": None if l0.hydraulic.kh_kv_assumed else canon_num(l0.hydraulic.kh_kv),
        "model_version": model_version or "",
        "horizon_years": _c(horizon_years),
        "metric_name": None if metric_spec is None else metric_spec.name,
        "metric_unit": None if metric_spec is None else metric_spec.unit,
    }
    criteria_payload = {
        "criteria": (criteria or "").strip(),
        "has_metric_limit": metric_spec is not None,
        "has_drawdown_limit": l0.hydraulic.drawdown_limit_m is not None,
    }
    threshold_payload = {
        "metric_limit": None if metric_spec is None else canon_num(metric_spec.limit),
        "pass_if": None if metric_spec is None else metric_spec.pass_if,
        "drawdown_limit_m": _c(l0.hydraulic.drawdown_limit_m),
    }
    phys_fp = hashlib.sha256(json.dumps(physics_payload, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()[:12]
    crit_fp = hashlib.sha256(json.dumps(criteria_payload, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()[:12]
    thresh_fp = hashlib.sha256(json.dumps(threshold_payload, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()[:12]
    pol_fp = hashlib.sha256(f"{crit_fp}:{thresh_fp}".encode("utf-8")).hexdigest()[:12]
    ctx_fp = hashlib.sha256(f"{phys_fp}:{pol_fp}".encode("utf-8")).hexdigest()[:12]
    return phys_fp, crit_fp, thresh_fp, pol_fp, ctx_fp


def compute_context_fingerprint(
    l0: L0Core,
    criteria: Optional[str],
    metric_spec: Optional[MetricSpec],
    model_version: Optional[str],
    horizon_years: Optional[float],
) -> str:
    return compute_fingerprints(l0, criteria, metric_spec, model_version, horizon_years)[4]


@dataclass(frozen=True)
class RunRecord:
    quality: str
    thermal: str
    hydraulic: str
    fail_cause: str
    metric_value: Optional[float]
    signed_margin: Optional[float]
    drawdown_m: Optional[float]
    hydraulic_margin: Optional[float]
    distance_m: float
    corridor_id: str
    stamp_verified: bool


@dataclass(frozen=True)
class EvidenceLedger:
    """
    Order-invariant BCOS Evidence Ledger:
    - Enforces Compare-Before-Evaluate (stale stamped runs never crash against tightened thresholds).
    - Rethresholds ONLY structured threshold edits where `physics_fp` AND `criteria_fp` are proven unchanged
      and raw quantitative data covers all active thresholds.
    - Separates stamp-verified evidence from conditional unstamped (`series_id`-only) evidence.
    """
    records: Dict[str, List[RunRecord]]
    all_tested_options: Tuple[LayoutOption, ...]
    checked_options: Tuple[LayoutOption, ...]
    stamp_verified_checked_options: Tuple[LayoutOption, ...]
    unstamped_checked_options: Tuple[LayoutOption, ...]
    invalid_only_options: Tuple[LayoutOption, ...]
    below_min_well_sep_options: Tuple[LayoutOption, ...]
    non_comparable_runs: Tuple[Dict[str, Any], ...]
    unstamped_comparability_count: int
    rethresholded_runs_count: int
    rethresholdable_quarantined_count: int
    metrics: Dict[str, Tuple[bool, bool, bool, bool]]  # layout_id -> (full_pass, t_pass, t_fail, h_fail)
    metric_value_by_layout: Dict[str, Optional[float]]
    signed_margin_by_layout: Dict[str, Optional[float]]
    drawdown_by_layout: Dict[str, Optional[float]]
    hydraulic_margin_by_layout: Dict[str, Optional[float]]
    fail_cause_by_layout: Dict[str, str]
    conflict_ids: Tuple[str, ...]
    same_distance_layout_divergence: Tuple[float, ...]
    in_scope_passes: Tuple[LayoutOption, ...]
    stamp_verified_passes: Tuple[LayoutOption, ...]
    conditional_unstamped_passes: Tuple[LayoutOption, ...]
    best: Optional[LayoutOption]
    best_stamp_verified: Optional[LayoutOption]
    best_conditional_unstamped: Optional[LayoutOption]
    best_is_stamp_verified: bool
    in_scope_thermal_passes: Tuple[LayoutOption, ...]
    in_scope_fails: Tuple[LayoutOption, ...]
    in_scope_hfails: Tuple[LayoutOption, ...]
    pending_listed: Tuple[LayoutOption, ...]
    candidates_listed: Tuple[LayoutOption, ...]
    unresolved_in_scope: Tuple[LayoutOption, ...]

    def has_checked_at(self, corridor_id: str, dist_m: float, eps_d: float = 1e-5) -> bool:
        return any(lo.corridor_id == corridor_id and math.isclose(lo.distance_m, dist_m, abs_tol=eps_d) for lo in self.checked_options)

    def has_unresolved_at(self, corridor_id: str, dist_m: float, eps_d: float = 1e-5) -> bool:
        return any(lo.corridor_id == corridor_id and math.isclose(lo.distance_m, dist_m, abs_tol=eps_d) for lo in self.unresolved_in_scope)

    def unresolved_in_open_or_closed_span(
        self, corridor_id: str, lo_b: float, hi_b: float, lo_open: bool, hi_open: bool
    ) -> List[LayoutOption]:
        res: List[LayoutOption] = []
        for lo in self.unresolved_in_scope:
            if lo.corridor_id != corridor_id:
                continue
            ok_lo = (lo.distance_m > lo_b + EPS) if lo_open else (lo.distance_m >= lo_b - EPS)
            ok_hi = (lo.distance_m < hi_b - EPS) if hi_open else (lo.distance_m <= hi_b + EPS)
            if ok_lo and ok_hi:
                res.append(lo)
        return res

    def viable_in_corridor(self, corridor_id: str, monotone: bool, pool: Tuple[LayoutOption, ...]) -> List[LayoutOption]:
        """Filters `pool` to options in `corridor_id` NOT pruned by checked failures in that SAME corridor."""
        max_hf = max((x.distance_m for x in self.in_scope_hfails if x.corridor_id == corridor_id), default=-math.inf)
        if monotone:
            max_sf = max(
                (
                    x.distance_m for x in self.in_scope_fails
                    if x.corridor_id == corridor_id and self.fail_cause_by_layout.get(x.layout_id, "unknown") != "external_boundary"
                ),
                default=-math.inf,
            )
            min_ef = min(
                (
                    x.distance_m for x in self.in_scope_fails
                    if x.corridor_id == corridor_id and self.fail_cause_by_layout.get(x.layout_id, "unknown") == "external_boundary"
                ),
                default=math.inf,
            )
        else:
            max_sf, min_ef = -math.inf, math.inf
        return [
            lo for lo in pool
            if lo.corridor_id == corridor_id and lo.distance_m > max(max_sf, max_hf) + EPS and lo.distance_m < min_ef - EPS
        ]

    def viable_in_other_corridors(self, exclude_cid: str, monotone: bool) -> List[LayoutOption]:
        other_cids = sorted({lo.corridor_id for lo in self.candidates_listed if lo.corridor_id != exclude_cid})
        out_list: List[LayoutOption] = []
        for cid in other_cids:
            out_list.extend(self.viable_in_corridor(cid, monotone, self.candidates_listed))
        return out_list

    def viable_unresolved_in_other_corridors(self, exclude_cid: str, monotone: bool) -> List[LayoutOption]:
        other_cids = sorted({lo.corridor_id for lo in self.unresolved_in_scope if lo.corridor_id != exclude_cid})
        out_list: List[LayoutOption] = []
        for cid in other_cids:
            out_list.extend(self.viable_in_corridor(cid, monotone, self.unresolved_in_scope))
        return out_list


def build_evidence_ledger(
    hist: List[Any],
    l0: L0Core,
    metric_spec: Optional[MetricSpec],
    series: Optional[str],
    criteria: Optional[str],
    model_version: Optional[str],
    horizon_years: Optional[float],
    physics_fingerprint: str,
    criteria_fingerprint: str,
    context_fingerprint: str,
    baseline_physics_fingerprint: Optional[str],
    baseline_criteria_fingerprint: Optional[str],
    baseline_context_fingerprint: Optional[str],
    eligible_listed: List[LayoutOption],
    all_listed: List[LayoutOption],
    has_explicit_ids: bool,
    min_phys_well_sep: float,
    land_cap: Optional[float],
    decision_cap: Optional[float],
    tol: float,
    strict_comparability: bool,
    reevaluate_raw_on_policy_change: bool = False,
) -> EvidenceLedger:
    records: Dict[str, List[RunRecord]] = {}
    non_comparable: List[Dict[str, Any]] = []
    unstamped_count = 0
    rethresholded_count = 0
    rethresholdable_quarantined_count = 0

    if hist:
        req_text(series, "series_id")
        req_text(criteria, "criteria")

    layout_by_id = {lo.layout_id: lo for lo in all_listed}
    extra_options: Dict[str, LayoutOption] = {}

    for idx, row in enumerate(hist):
        # --- STAGE A: Context-Independent Schema & Type Validation ---
        if not isinstance(row, dict):
            raise ValueError(f"runs[{idx}] must be a JSON object")
        if "thermal_margin" in row and row["thermal_margin"] not in (None, "unknown"):
            raise ValueError(
                f"runs[{idx}]: subjective `thermal_margin` (near/far) is disabled; "
                "supply quantitative `metric_value` (with project `metric_limit` and `pass_if`) instead."
            )

        x = num(row.get("distance_m"), f"runs[{idx}].distance_m")
        q = row.get("quality", "unknown")
        t_in = row.get("thermal", "unknown")
        h_in = row.get("hydraulic", "unknown")
        fc_in = row.get("thermal_fail_cause", "unknown")
        m_val_raw = row.get("metric_value")
        dd_val_raw = row.get("drawdown_m")

        if (
            not all(isinstance(v, str) for v in (q, t_in, h_in, fc_in))
            or q not in QUALITY
            or t_in not in RESULTS
            or h_in not in RESULTS
            or fc_in not in FAIL_CAUSES
        ):
            raise ValueError("Unknown run status or thermal_fail_cause")

        m_val = num(m_val_raw, f"runs[{idx}].metric_value", -1e6, 1e6) if m_val_raw is not None else None
        dd_val = num(dd_val_raw, f"runs[{idx}].drawdown_m", 0.0, 1e4) if dd_val_raw is not None else None

        row_pif_in = opt_text(row, "pass_if")
        if row_pif_in is not None and row_pif_in not in PASS_IF_MODES:
            raise ValueError(f"runs[{idx}].pass_if must be one of {PASS_IF_MODES}")

        if q != "checked" and (
            t_in != "unknown" or h_in != "unknown" or fc_in != "unknown" or m_val is not None or dd_val is not None
        ):
            raise ValueError("Unchecked or invalid runs cannot carry pass/fail, thermal_fail_cause, or quantitative evidence")

        # --- STAGE B: Strict Layout & Corridor Identity Uniqueness (Order-Invariant!) ---
        raw_lid = opt_text(row, "layout_id")
        raw_cid = opt_text(row, "corridor_id")

        if raw_lid is not None:
            lid = raw_lid
            if lid in layout_by_id:
                if not math.isclose(layout_by_id[lid].distance_m, x, abs_tol=1e-6):
                    raise ValueError(
                        f"runs[{idx}]: layout_id '{lid}' has distance_m={x}, expected {layout_by_id[lid].distance_m}"
                    )
                cid = layout_by_id[lid].corridor_id
                if raw_cid is not None and raw_cid != cid:
                    raise ValueError(f"runs[{idx}]: corridor_id '{raw_cid}' contradicts layout '{lid}' corridor '{cid}'")
            elif lid in extra_options:
                prev_lo = extra_options[lid]
                if not math.isclose(prev_lo.distance_m, x, abs_tol=1e-6):
                    raise ValueError(
                        f"runs[{idx}]: layout_id '{lid}' has conflicting distance_m={x} vs {prev_lo.distance_m} on another run"
                    )
                if raw_cid is not None and raw_cid != prev_lo.corridor_id:
                    raise ValueError(
                        f"runs[{idx}]: layout_id '{lid}' has conflicting corridor_id='{raw_cid}' vs '{prev_lo.corridor_id}'"
                    )
                cid = prev_lo.corridor_id
            else:
                if raw_cid is not None:
                    cid = raw_cid
                elif "-" in raw_lid or "_" in raw_lid:
                    cid = raw_lid.split("-")[0] if "-" in raw_lid else raw_lid.split("_")[0]
                else:
                    cid = "default"
                extra_options[lid] = LayoutOption(
                    layout_id=lid, corridor_id=cid, distance_m=x, explicit_id=True, from_run_only=True
                )
        else:
            if raw_cid is not None:
                cid_matches = [lo for lo in all_listed if lo.corridor_id == raw_cid and math.isclose(lo.distance_m, x, abs_tol=1e-6)]
                if len(cid_matches) == 1:
                    lid, cid = cid_matches[0].layout_id, cid_matches[0].corridor_id
                elif len(cid_matches) > 1:
                    raise ValueError(
                        f"runs[{idx}]: distance_m={x} in corridor '{raw_cid}' matches multiple layouts "
                        f"({[m.layout_id for m in cid_matches]}); specify explicit `layout_id`."
                    )
                else:
                    cid = raw_cid
                    existing_extra = next(
                        (ek for ek, elo in extra_options.items() if elo.corridor_id == cid and not elo.explicit_id and math.isclose(elo.distance_m, x, abs_tol=DIST_MATCH_TOL_M)),
                        None,
                    )
                    if existing_extra is not None:
                        lid = existing_extra
                    else:
                        lid = f"{cid}:dist:{format_dist_token(x)}"
                        if lid in layout_by_id or lid in extra_options:
                            lid = f"{cid}:dist:{x:.15g}"
                        extra_options[lid] = LayoutOption(layout_id=lid, corridor_id=cid, distance_m=x, explicit_id=False, from_run_only=True)
            else:
                dist_matches = [lo for lo in all_listed if math.isclose(lo.distance_m, x, abs_tol=DIST_MATCH_TOL_M)]
                if len(dist_matches) == 1:
                    lid, cid = dist_matches[0].layout_id, dist_matches[0].corridor_id
                elif len(dist_matches) > 1:
                    raise ValueError(
                        f"runs[{idx}]: distance_m={x} matches multiple layouts ({[m.layout_id for m in dist_matches]}); "
                        "supply explicit `layout_id` or `corridor_id` on this run."
                    )
                else:
                    cid = "default"
                    existing_extra = next(
                        (ek for ek, elo in extra_options.items() if elo.corridor_id == cid and not elo.explicit_id and math.isclose(elo.distance_m, x, abs_tol=DIST_MATCH_TOL_M)),
                        None,
                    )
                    if existing_extra is not None:
                        lid = existing_extra
                    else:
                        lid = f"dist:{format_dist_token(x)}"
                        if lid in layout_by_id or lid in extra_options:
                            lid = f"dist:{x:.15g}"
                        extra_options[lid] = LayoutOption(layout_id=lid, corridor_id=cid, distance_m=x, explicit_id=False, from_run_only=True)

        # --- STAGE C: Compare-Before-Evaluate Tri-Fingerprint Provenance Check ---
        phys_nc: List[str] = []
        crit_nc: List[str] = []
        thresh_nc: List[str] = []

        if row.get("series_id") != series:
            phys_nc.append(f"series_id_mismatch({row.get('series_id')}!={series})")
        if opt_text(row, "model_version") is not None and opt_text(row, "model_version") != (model_version or ""):
            phys_nc.append("model_version_mismatch")
        if row.get("horizon_years") is not None:
            rh = num(row.get("horizon_years"), f"runs[{idx}].horizon_years", 0.0, 1e11)
            if horizon_years is None or rh != canon_num(horizon_years):
                phys_nc.append("horizon_years_mismatch")
        if opt_text(row, "medium") is not None and opt_text(row, "medium") != l0.medium:
            phys_nc.append("medium_mismatch")
        if opt_text(row, "metric_name") is not None and (metric_spec is None or opt_text(row, "metric_name") != metric_spec.name):
            phys_nc.append("metric_name_mismatch")
        if row.get("metric_unit") is not None and (metric_spec is None or (opt_text(row, "metric_unit") or "") != metric_spec.unit):
            phys_nc.append("metric_unit_mismatch")

        for field_name, curr_val in (
            ("volume_m3", l0.volume_m3),
            ("flow_m3_s", l0.flow_m3_s_input),
            ("injection_days", l0.injection_days_input),
            ("load_factor", l0.load_factor_input),
            ("peak_flow_m3_s", l0.effective_peak_flow_m3_s),
            ("eflh_hours", l0.hydraulic.eflh_hours_input),
            ("thickness_m", l0.thickness_m),
            ("screen_m", l0.screen_m),
            ("well_radius_m", l0.well_radius_m),
            ("injection_c", l0.injection_c),
            ("ambient_c", l0.ambient_c),
            ("darcy_m_year", l0.drift.darcy_m_year),
            ("flow_angle_deg", l0.drift.flow_angle_deg),
            ("balance_ratio", l0.balance.balance_ratio),
            ("kh_m_day", l0.hydraulic.kh_m_day),
        ):
            if row.get(field_name) is not None:
                rv = num(row.get(field_name), f"runs[{idx}].{field_name}", 0.0, 1e11)
                if curr_val is None or rv != canon_num(curr_val):
                    phys_nc.append(f"{field_name}_mismatch")

        row_crit_text = opt_text(row, "criteria")
        if row_crit_text is not None and row_crit_text != criteria:
            crit_nc.append("criteria_mismatch")

        if row.get("drawdown_limit_m") is not None:
            rv_dd = num(row.get("drawdown_limit_m"), f"runs[{idx}].drawdown_limit_m", 0.0, 1e6)
            if l0.hydraulic.drawdown_limit_m is None or rv_dd != canon_num(l0.hydraulic.drawdown_limit_m):
                thresh_nc.append("drawdown_limit_m_mismatch")
        if row.get("metric_limit") is not None:
            rv_ml = num(row.get("metric_limit"), f"runs[{idx}].metric_limit", -1e6, 1e6)
            if metric_spec is None or rv_ml != canon_num(metric_spec.limit):
                thresh_nc.append("metric_limit_mismatch")
        if row_pif_in is not None:
            if metric_spec is None or row_pif_in != metric_spec.pass_if:
                thresh_nc.append("pass_if_mismatch")

        row_fp = opt_text(row, "context_fingerprint")
        row_phys_fp = opt_text(row, "physics_fingerprint")
        row_crit_fp = opt_text(row, "criteria_fingerprint")
        has_fp = row_fp is not None
        has_per_run_stamp = bool(has_fp or (row_phys_fp is not None and row_crit_fp is not None))

        if row_phys_fp is not None and row_phys_fp != physics_fingerprint:
            phys_nc.append("physics_fingerprint_mismatch")
        if row_crit_fp is not None and row_crit_fp != criteria_fingerprint:
            crit_nc.append("criteria_fingerprint_mismatch")

        phys_proven_same = (not phys_nc) and (
            (row_phys_fp is not None and row_phys_fp == physics_fingerprint)
            or (not has_fp and baseline_physics_fingerprint is not None and baseline_physics_fingerprint == physics_fingerprint)
        )

        row_proves_active_dims = (
            row_crit_text is not None
            and row_crit_text == criteria
            and (metric_spec is not None or m_val is None)
            and (l0.hydraulic.drawdown_limit_m is not None or row.get("drawdown_limit_m") is None)
        )
        criteria_proven_same = (not crit_nc) and (
            (row_crit_fp is not None and row_crit_fp == criteria_fingerprint)
            or (row_crit_fp is None and row_proves_active_dims and (not has_fp or baseline_criteria_fingerprint in (None, criteria_fingerprint)))
            or (not has_fp and baseline_criteria_fingerprint is not None and baseline_criteria_fingerprint == criteria_fingerprint)
        )

        if has_fp and row_fp != context_fingerprint:
            if phys_proven_same and criteria_proven_same:
                thresh_nc.append("structured_threshold_changed_since_stamp")
            elif phys_proven_same and not criteria_proven_same:
                if not crit_nc:
                    crit_nc.append("unstructured_criteria_unverified_or_changed_since_stamp")
            else:
                phys_nc.append("context_fingerprint_mismatch")
        elif (not has_fp) and baseline_context_fingerprint is not None and baseline_context_fingerprint != context_fingerprint:
            if phys_proven_same and criteria_proven_same:
                thresh_nc.append("baseline_structured_threshold_changed")
            elif phys_proven_same and not criteria_proven_same:
                if not crit_nc:
                    crit_nc.append("baseline_unstructured_criteria_changed")
            else:
                phys_nc.append("baseline_context_fingerprint_mismatch_after_project_edit")

        # Zero-Imputation Provenance: missing `pass_if` or missing `metric_limit` is NEVER proof of invariance!
        therm_lim_unchanged_proven = (
            row.get("metric_limit") is not None
            and row_pif_in is not None
            and metric_spec is not None
            and "metric_limit_mismatch" not in thresh_nc
            and "pass_if_mismatch" not in thresh_nc
            and t_in in ("pass", "fail")
        )
        therm_raw_recomputable = (
            (metric_spec is not None and (m_val is not None or therm_lim_unchanged_proven))
            or (metric_spec is None and m_val is None and "metric_limit_mismatch" not in thresh_nc and "pass_if_mismatch" not in thresh_nc and t_in in ("pass", "fail"))
        )

        dd_lim_unchanged_proven = (
            row.get("drawdown_limit_m") is not None
            and l0.hydraulic.drawdown_limit_m is not None
            and "drawdown_limit_m_mismatch" not in thresh_nc
            and h_in in ("pass", "fail")
        )
        hyd_raw_recomputable = (
            (l0.hydraulic.drawdown_limit_m is not None and (dd_val is not None or dd_lim_unchanged_proven))
            or (l0.hydraulic.drawdown_limit_m is None and "drawdown_limit_m_mismatch" not in thresh_nc)
        )

        has_any_raw_recomputed = (
            (metric_spec is not None and m_val is not None)
            or (l0.hydraulic.drawdown_limit_m is not None and dd_val is not None)
        )
        can_reeval_raw = bool(
            phys_proven_same
            and criteria_proven_same
            and (not phys_nc)
            and (not crit_nc)
            and bool(thresh_nc)
            and q == "checked"
            and therm_raw_recomputable
            and hyd_raw_recomputable
            and has_any_raw_recomputed
            and (not strict_comparability or has_per_run_stamp)
        )

        reeval_used = False
        all_nc = phys_nc + crit_nc + thresh_nc
        if all_nc:
            if reevaluate_raw_on_policy_change and can_reeval_raw:
                reeval_used = True
                rethresholded_count += 1
            else:
                if can_reeval_raw:
                    rethresholdable_quarantined_count += 1
                non_comparable.append({
                    "run_index": idx,
                    "layout_id": lid,
                    "distance_m": x,
                    "reasons": all_nc,
                    "can_reevaluate_from_raw": can_reeval_raw,
                })
                continue

        is_stamp_verified = has_per_run_stamp
        if strict_comparability and not is_stamp_verified:
            non_comparable.append({
                "run_index": idx,
                "layout_id": lid,
                "distance_m": x,
                "reasons": ["missing_full_comparability_stamp"],
                "can_reevaluate_from_raw": False,
            })
            continue
        if not is_stamp_verified:
            unstamped_count += 1

        # --- STAGE D: Threshold Evaluation (Exact Canonical Isomorphism with Stage-C Fingerprints!) ---
        t = t_in
        s_margin: Optional[float] = None
        if m_val is not None:
            if metric_spec is None:
                raise ValueError(
                    "runs[].metric_value requires project-level `metric_limit` (e.g. 1.5) and `pass_if` ('lte' or 'gte') in the JSON file"
                )
            derived_t, s_margin = metric_spec.evaluate(m_val)
            if reeval_used or t_in == "unknown":
                t = derived_t
            elif t_in != derived_t:
                raise ValueError(
                    f"runs[{idx}]: thermal='{t_in}' contradicts metric_value={m_val} vs {metric_spec.pass_if} {metric_spec.limit}"
                )

        h = h_in
        h_margin: Optional[float] = None
        if dd_val is not None and l0.hydraulic.drawdown_limit_m is not None:
            dd_lim = canon_num(l0.hydraulic.drawdown_limit_m)
            dd_c = canon_num(dd_val)
            derived_h = "pass" if dd_c <= dd_lim else "fail"
            h_margin = (dd_lim - dd_c) / max(dd_lim, EPS)
            if reeval_used or h_in == "unknown":
                h = derived_h
            elif h_in != derived_h:
                raise ValueError(
                    f"runs[{idx}]: hydraulic='{h_in}' contradicts drawdown_m={dd_val} vs drawdown_limit_m={dd_lim}"
                )

        fc = "unknown" if (reeval_used and t != "fail") else fc_in
        if fc != "unknown" and t != "fail":
            raise ValueError("thermal_fail_cause is only valid when thermal == 'fail'")

        records.setdefault(lid, []).append(RunRecord(q, t, h, fc, m_val, s_margin, dd_val, h_margin, x, cid, is_stamp_verified))

    # --- STAGE E: Order-Invariant Aggregation & Stamp-Verified vs Conditional Separation ---
    all_tested_map: Dict[str, LayoutOption] = {}
    for lo in all_listed:
        if lo.layout_id in records:
            all_tested_map[lo.layout_id] = lo
    for lid, lo in extra_options.items():
        if lid in records:
            all_tested_map[lid] = lo
    all_tested = sorted(all_tested_map.values(), key=lambda lo: (lo.distance_m, lo.corridor_id, lo.layout_id))

    metrics: Dict[str, Tuple[bool, bool, bool, bool]] = {}
    mval_by_lid: Dict[str, Optional[float]] = {}
    smargin_by_lid: Dict[str, Optional[float]] = {}
    dd_by_lid: Dict[str, Optional[float]] = {}
    hmargin_by_lid: Dict[str, Optional[float]] = {}
    fcause_by_lid: Dict[str, str] = {}
    conflict_ids: List[str] = []
    checked_lids: set[str] = set()
    stamp_verified_checked_lids: set[str] = set()
    stamp_verified_pass_lids: set[str] = set()
    invalid_only_lids: set[str] = set()
    by_dist_outcomes: Dict[float, List[Tuple[str, bool, bool]]] = {}

    for lid in sorted(records.keys()):
        rows = records[lid]
        good = [r for r in rows if r.quality == "checked"]
        t_set = {r.thermal for r in good if r.thermal != "unknown"}
        h_set = {r.hydraulic for r in good if r.hydraulic != "unknown"}
        is_conflict = len(t_set) > 1 or len(h_set) > 1
        if is_conflict:
            conflict_ids.append(lid)

        full_pass = (not is_conflict) and any(r.thermal == "pass" and r.hydraulic == "pass" for r in good)
        verified_full_pass = (not is_conflict) and any(
            r.stamp_verified and r.thermal == "pass" and r.hydraulic == "pass" for r in good
        )
        t_pass = (not is_conflict) and ("pass" in t_set)
        t_fail = "fail" in t_set
        h_fail = "fail" in h_set
        metrics[lid] = (full_pass, t_pass, t_fail, h_fail)

        if verified_full_pass:
            stamp_verified_pass_lids.add(lid)

        informative_good = [r for r in good if (r.thermal != "unknown" or r.hydraulic != "unknown")]
        if informative_good:
            checked_lids.add(lid)
            if all(r.stamp_verified for r in informative_good):
                stamp_verified_checked_lids.add(lid)
        elif all(r.quality == "invalid" for r in rows):
            invalid_only_lids.add(lid)

        if is_conflict:
            mval_by_lid[lid] = None
            smargin_by_lid[lid] = None
            dd_by_lid[lid] = None
            hmargin_by_lid[lid] = None
            fcause_by_lid[lid] = "unknown"
        else:
            q_runs = [r for r in good if r.signed_margin is not None]
            if q_runs:
                worst_t = min(q_runs, key=lambda r: (round(r.signed_margin or 0.0, 12), r.metric_value or 0.0))
                mval_by_lid[lid] = worst_t.metric_value
                smargin_by_lid[lid] = worst_t.signed_margin
            else:
                mval_by_lid[lid] = None
                smargin_by_lid[lid] = None

            hd_runs = [r for r in good if r.drawdown_m is not None]
            if hd_runs:
                worst_h = max(hd_runs, key=lambda r: round(r.drawdown_m or 0.0, 12))
                dd_by_lid[lid] = worst_h.drawdown_m
                hmargin_by_lid[lid] = worst_h.hydraulic_margin
            else:
                dd_by_lid[lid] = None
                hmargin_by_lid[lid] = None

            causes = {r.fail_cause for r in good if r.fail_cause != "unknown"}
            fcause_by_lid[lid] = next(iter(causes)) if len(causes) == 1 else ("external_boundary" if "external_boundary" in causes else "unknown")

        if not is_conflict and (t_pass or t_fail):
            by_dist_outcomes.setdefault(all_tested_map[lid].distance_m, []).append((lid, t_pass, t_fail))

    below_well_sep = [lo for lo in all_tested if lo.distance_m < min_phys_well_sep - EPS]

    def _in_hard_scope(lo: LayoutOption) -> bool:
        if lo.distance_m < min_phys_well_sep - EPS:
            return False
        if land_cap is not None and lo.distance_m > land_cap + EPS:
            return False
        if decision_cap is not None and lo.distance_m > decision_cap + EPS:
            return False
        return True

    in_scope_tested = [lo for lo in all_tested if _in_hard_scope(lo)]
    in_scope_lid_set = {lo.layout_id for lo in in_scope_tested}

    same_dist_div = sorted(
        d_val for d_val, entries in by_dist_outcomes.items()
        if len([e for e in entries if e[0] in in_scope_lid_set]) > 1
        and any(tp for l_id, tp, _ in entries if l_id in in_scope_lid_set)
        and any(tf for l_id, _, tf in entries if l_id in in_scope_lid_set)
    )
    checked_opts = [lo for lo in in_scope_tested if lo.layout_id in checked_lids]
    sv_checked_opts = [lo for lo in checked_opts if lo.layout_id in stamp_verified_checked_lids]
    un_checked_opts = [lo for lo in checked_opts if lo.layout_id not in stamp_verified_checked_lids]
    invalid_only_opts = [lo for lo in in_scope_tested if lo.layout_id in invalid_only_lids]

    in_scope_passes = [lo for lo in in_scope_tested if metrics.get(lo.layout_id, (False, False, False, False))[0]]
    sv_passes = [lo for lo in in_scope_passes if lo.layout_id in stamp_verified_pass_lids]
    cu_passes = [lo for lo in in_scope_passes if lo.layout_id not in stamp_verified_pass_lids]

    best = min(in_scope_passes, key=lambda lo: (lo.distance_m, lo.layout_id), default=None)
    best_sv = min(sv_passes, key=lambda lo: (lo.distance_m, lo.layout_id), default=None)
    best_cu = min(cu_passes, key=lambda lo: (lo.distance_m, lo.layout_id), default=None)
    best_is_sv = bool(best is not None and best.layout_id in stamp_verified_pass_lids)

    in_scope_t_passes = [lo for lo in in_scope_tested if metrics.get(lo.layout_id, (False, False, False, False))[1]]
    in_scope_fails = [lo for lo in in_scope_tested if metrics.get(lo.layout_id, (False, False, False, False))[2]]
    in_scope_hfails = [lo for lo in in_scope_tested if metrics.get(lo.layout_id, (False, False, False, False))[3]]

    pending_listed = [lo for lo in eligible_listed if lo.layout_id not in records]
    candidates_listed = [lo for lo in pending_listed if best is None or best.distance_m - lo.distance_m >= tol - EPS]

    unresolved_in_scope = [
        lo for lo in in_scope_tested
        if lo.layout_id not in conflict_ids
        and not metrics[lo.layout_id][0]
        and not metrics[lo.layout_id][2]
        and not metrics[lo.layout_id][3]
        and (best is None or best.distance_m - lo.distance_m >= tol - EPS)
    ]

    return EvidenceLedger(
        records=records,
        all_tested_options=tuple(all_tested),
        checked_options=tuple(checked_opts),
        stamp_verified_checked_options=tuple(sv_checked_opts),
        unstamped_checked_options=tuple(un_checked_opts),
        invalid_only_options=tuple(invalid_only_opts),
        below_min_well_sep_options=tuple(below_well_sep),
        non_comparable_runs=tuple(non_comparable),
        unstamped_comparability_count=unstamped_count,
        rethresholded_runs_count=rethresholded_count,
        rethresholdable_quarantined_count=rethresholdable_quarantined_count,
        metrics=metrics,
        metric_value_by_layout=mval_by_lid,
        signed_margin_by_layout=smargin_by_lid,
        drawdown_by_layout=dd_by_lid,
        hydraulic_margin_by_layout=hmargin_by_lid,
        fail_cause_by_layout=fcause_by_lid,
        conflict_ids=tuple(sorted(conflict_ids)),
        same_distance_layout_divergence=tuple(same_dist_div),
        in_scope_passes=tuple(in_scope_passes),
        stamp_verified_passes=tuple(sv_passes),
        conditional_unstamped_passes=tuple(cu_passes),
        best=best,
        best_stamp_verified=best_sv,
        best_conditional_unstamped=best_cu,
        best_is_stamp_verified=best_is_sv,
        in_scope_thermal_passes=tuple(in_scope_t_passes),
        in_scope_fails=tuple(in_scope_fails),
        in_scope_hfails=tuple(in_scope_hfails),
        pending_listed=tuple(pending_listed),
        candidates_listed=tuple(candidates_listed),
        unresolved_in_scope=tuple(unresolved_in_scope),
    )


# =============================================================================
# 6. STAGE 2B: SEARCH GEOMETRY, INTERVAL MATH & UNIVERSAL STEP EMITTER
# =============================================================================
def _clamp_window(
    center: float,
    half_width: float,
    low_bound: float,
    high_bound: float,
    q_grid: float,
) -> List[float]:
    lo = max(low_bound, center - half_width)
    hi = min(high_bound, center + half_width)
    if lo > hi:
        lo = hi = max(low_bound, min(high_bound, center))
    return [
        quantize_in_bounds(lo, q_grid, low_bound, high_bound),
        quantize_in_bounds(hi, q_grid, low_bound, high_bound),
    ]


def _continuous_secant_in_bracket(
    lower_m: float,
    upper_m: float,
    m_lo: Optional[float],
    m_hi: Optional[float],
    q_grid: float,
) -> Tuple[float, List[float], str]:
    """Safeguarded secant inside [lower_m, upper_m], clamped strictly to [25%, 75%] of physical meter gap."""
    gap = upper_m - lower_m
    lo_clamp = lower_m + 0.25 * gap
    hi_clamp = lower_m + 0.75 * gap

    if m_lo is not None and m_hi is not None and m_lo < 0.0 and m_hi >= 0.0 and (m_hi - m_lo) > EPS:
        raw_l = lower_m + ((-m_lo) / (m_hi - m_lo)) * gap
        l_star = max(lo_clamp, min(hi_clamp, raw_l))
        why = (
            f"Safeguarded secant root estimate L*={raw_l:.2f} m (clamped to {l_star:.2f} m) "
            f"inside [{lower_m:g}, {upper_m:g}] m (margins {m_lo:+.2f} -> {m_hi:+.2f})."
        )
    else:
        l_star = lower_m + 0.50 * gap
        why = f"Continuous bisection midpoint ({l_star:.2f} m) inside [{lower_m:g}, {upper_m:g}] m."

    win = _clamp_window(l_star, 0.15 * gap, lower_m + 0.10 * gap, upper_m - 0.10 * gap, q_grid)
    return l_star, win, why


def _secant_extrapolate_target(
    tested_same_corridor: List[Tuple[float, float]],
    r_full_m: float = 50.0,
) -> Tuple[Optional[float], Optional[str], bool]:
    """Extrapolates root L* where signed_margin == 0; resilient to sub-grid numerical jitter over short steps."""
    if len(tested_same_corridor) < 2:
        return None, None, False
    pts = sorted(tested_same_corridor, key=lambda p: p[0])
    d1, m1 = pts[-2]
    d2, m2 = pts[-1]
    span = d2 - d1
    if abs(span) <= EPS:
        return None, None, False
    slope = (m2 - m1) / span
    if slope > 1e-5:
        l_star = d2 + (-m2) / slope
        return (
            l_star,
            f"Safeguarded secant extrapolation from ({d1:g} m: {m1:+.2f}, {d2:g} m: {m2:+.2f}) -> L*={l_star:.2f} m.",
            False,
        )

    dm = m2 - m1
    short_step = span < 0.30 * max(r_full_m, EPS)
    minor_jitter = dm >= -0.025
    if short_step and minor_jitter:
        if len(pts) >= 3:
            d0, m0 = pts[0]
            macro_span = d2 - d0
            if macro_span >= 0.25 * max(r_full_m, EPS) and (m2 - m0) > 0.03:
                macro_slope = (m2 - m0) / macro_span
                l_star = d2 + (-m2) / macro_slope
                return (
                    l_star,
                    f"Macro-chord secant extrapolation ({d0:g} m: {m0:+.2f} -> {d2:g} m: {m2:+.2f}, smoothing short-step grid jitter at {d1:g} m) -> L*={l_star:.2f} m.",
                    False,
                )
        return None, f"minor_grid_jitter_smoothed({d1:g}m->{d2:g}m,dm={dm:+.3f})", False

    return (
        None,
        f"Quantitative margin did not improve with wider spacing (slope={slope:+.4f}/m between {d1:g} m and {d2:g} m).",
        True,
    )


def _select_cold_start_anchor(gates: L2Gates, start_bias: str) -> float:
    if start_bias == "wider":
        return gates.policy_wider_m
    if start_bias == "shorter":
        return gates.policy_floor_m
    return gates.cold_start_neutral_m


def make_driver(
    origin: str,
    limiting_factor: str,
    what_changes: str,
    validity_status: str = "screened",
    distance_to_limit: Optional[str] = None,
) -> Dict[str, Any]:
    return {
        "origin": origin,
        "limiting_factor": limiting_factor,
        "distance_to_limit": distance_to_limit,
        "validity_status": validity_status,
        "what_changes_decision": what_changes,
    }


@dataclass
class SearchContext:
    """Clean immutable-logic state bundle passed into modular Stage-2 planners."""
    l0: L0Core
    gates: L2Gates
    ev: EvidenceLedger
    goal: str
    profile: str
    start_bias: str
    monotone: bool
    continuous_mode: bool
    has_explicit_ids: bool
    risk_override_active: bool
    anchor: float
    tol: float
    q_grid: float
    grid_step: Optional[float]
    min_phys_well_sep: float
    min_probe: float
    land_cap: Optional[float]
    decision_cap: Optional[float]
    hard_cap: Optional[float]
    preferred: Optional[float]
    preferred_id: Optional[str]
    eligible: List[LayoutOption]
    outside_goal: List[LayoutOption]
    open_advisories: List[str]
    emit_raw: Callable[..., Dict[str, Any]]

    def emit_probe(
        self,
        target_l: float,
        window: List[float],
        discrete_pool: Optional[List[LayoutOption]],
        action_name: str,
        why: str,
        corridor_id: str = "default",
        lo_bound: Optional[float] = None,
        hi_bound: Optional[float] = None,
        lo_open: bool = False,
        hi_open: bool = False,
        bracket: Optional[List[float]] = None,
        deferred: Any = (),
        anchor_overridden: bool = True,
        driver_origin: str = "search",
        d2l: Optional[str] = None,
        exact_endpoint_target: bool = False,
    ) -> Dict[str, Any]:
        """Resolves discrete/continuous target, enforces anti-repeat, and marks below-floor probes diagnostically everywhere."""
        floor, target, wider = self.gates.policy_floor_m, self.gates.policy_target_m, self.gates.policy_wider_m

        if not self.continuous_mode:
            assert discrete_pool is not None and len(discrete_pool) > 0
            chosen = min(discrete_pool, key=lambda lo: (abs(lo.distance_m - target_l), lo.distance_m))
            dist_out = chosen.distance_m
            lid_out: Optional[str] = chosen.layout_id
            cid_out = chosen.corridor_id
            win_out = window
        else:
            tested_c = sorted({lo.distance_m for lo in self.ev.all_tested_options if lo.corridor_id == corridor_id})
            lo_b = self.min_phys_well_sep if lo_bound is None else max(self.min_phys_well_sep, lo_bound)
            hi_b = (self.hard_cap if self.hard_cap is not None else max(target_l * 2.0, wider * 2.0)) if hi_bound is None else (
                min(hi_bound, self.hard_cap) if self.hard_cap is not None else hi_bound
            )
            if hi_b < lo_b - EPS:
                return self.emit_raw(
                    "stop_tolerance_reached" if self.ev.best is not None else "review_layout_or_operation",
                    "Search interval collapsed within active physical/parcel bounds.",
                    bracket=bracket,
                )

            if self.grid_step is not None:
                gs = self.grid_step
                k_min = (math.floor(lo_b / gs + 1e-9) + 1) if lo_open else math.ceil(lo_b / gs - 1e-9)
                k_min = max(k_min, math.ceil((self.min_phys_well_sep - EPS) / gs))
                k_max = (math.ceil(hi_b / gs - 1e-9) - 1) if hi_open else math.floor(hi_b / gs + 1e-9)
                grid_nodes = [
                    round(k * gs, 6)
                    for k in range(k_min, k_max + 1)
                    if all(abs(k * gs - td) > max(1e-5, 0.05 * gs) for td in tested_c)
                ]
                if not grid_nodes:
                    unres_in_span = self.ev.unresolved_in_open_or_closed_span(corridor_id, lo_b, hi_b, lo_open, hi_open)
                    if unres_in_span:
                        return self.emit_raw(
                            "review_existing_runs",
                            f"No untested uniform-step node (grid_step_m={gs:g} m) remains inside [{lo_b:g}, {hi_b:g}] m, "
                            f"and run(s) at {[lo.distance_m for lo in unres_in_span]} m are invalid/non-convergent or incomplete; "
                            "resolve open run(s) before closing refinement.",
                            review=[lo.distance_m for lo in unres_in_span],
                            bracket=bracket,
                            driver=make_driver("data_gap", "unresolved_run_in_interval", "Resolve invalid/incomplete run at review_m.", "incomplete"),
                        )
                    if self.ev.best is not None:
                        return self.emit_raw(
                            "stop_tolerance_reached",
                            f"Uniform spacing search increment ({gs:g} m) reached: no untested step node remains inside [{lo_b:g}, {hi_b:g}] m.",
                            bracket=bracket,
                            driver=make_driver("goal_satisfied", "search_step_resolution_reached", "Refinement complete at spacing search increment.", "verified_in_series", f"grid_step_m={gs:g} m"),
                        )
                    return self.emit_raw(
                        "review_layout_or_operation",
                        f"No untested spacing search node (grid_step_m={gs:g} m) remains within [{lo_b:g}, {hi_b:g}] m.",
                        review=[lo.distance_m for lo in self.ev.in_scope_fails],
                        levers=compute_physical_levers(self.l0, self.profile, hi_b, ref_distance_m=target),
                        driver=make_driver("thermal", "search_nodes_exhausted", "Relax cap, refine step, or split doublets.", "blocked"),
                    )
                if bracket is not None and len(grid_nodes) >= 4:
                    sub_nodes = grid_nodes[len(grid_nodes) // 4 : (3 * (len(grid_nodes) - 1)) // 4 + 1]
                else:
                    sub_nodes = grid_nodes
                dist_out = min(sub_nodes, key=lambda gx: (abs(gx - target_l), gx))
                hw_g = max(gs, 0.5 * (window[1] - window[0]))
                w_nodes = [gx for gx in grid_nodes if dist_out - hw_g - EPS <= gx <= dist_out + hw_g + EPS] or [dist_out]
                win_out = [w_nodes[0], w_nodes[-1]]
                lid_out = None
                cid_out = corridor_id
            else:
                gap_b = hi_b - lo_b
                pad_lo = min(0.20 * self.tol, 0.25 * gap_b) if lo_open else 0.0
                pad_hi = min(0.20 * self.tol, 0.25 * gap_b) if hi_open else 0.0
                eff_lo = lo_b + pad_lo
                eff_hi = hi_b - pad_hi
                if eff_hi < eff_lo - EPS:
                    return self.emit_raw(
                        "stop_tolerance_reached" if self.ev.best is not None else "review_layout_or_operation",
                        "Open search interval is narrower than step resolution.",
                        bracket=bracket,
                    )

                dist_out = round(target_l, 6) if exact_endpoint_target else quantize_in_bounds(target_l, self.q_grid, eff_lo, eff_hi)
                dup_tol = 1e-5 if exact_endpoint_target else max(1e-6, 0.05 * self.tol)
                if any(abs(dist_out - td) <= dup_tol for td in tested_c):
                    in_int = [td for td in tested_c if lo_b - dup_tol <= td <= hi_b + dup_tol]
                    anchors_pts = sorted({lo_b, hi_b} | {max(lo_b, min(hi_b, td)) for td in in_int})
                    candidate_alts: List[Tuple[float, float]] = []

                    if not lo_open and all(abs(lo_b - td) > 0.25 * self.tol for td in tested_c):
                        nearest_gap = min((abs(td - lo_b) for td in tested_c), default=self.tol)
                        if nearest_gap >= 0.5 * self.tol - EPS:
                            candidate_alts.append((nearest_gap, quantize_in_bounds(lo_b, self.q_grid, lo_b, hi_b)))
                    if not hi_open and all(abs(hi_b - td) > 0.25 * self.tol for td in tested_c):
                        nearest_gap = min((abs(td - hi_b) for td in tested_c), default=self.tol)
                        if nearest_gap >= 0.5 * self.tol - EPS:
                            candidate_alts.append((nearest_gap, quantize_in_bounds(hi_b, self.q_grid, lo_b, hi_b)))

                    for i_seg in range(len(anchors_pts) - 1):
                        seg_a, seg_b = anchors_pts[i_seg], anchors_pts[i_seg + 1]
                        seg_w = seg_b - seg_a
                        if seg_w > self.tol + EPS:
                            mid = quantize_in_bounds(0.5 * (seg_a + seg_b), self.q_grid, seg_a + 0.2 * seg_w, seg_b - 0.2 * seg_w)
                            if all(abs(mid - td) > dup_tol for td in tested_c):
                                candidate_alts.append((seg_w, mid))

                    if not candidate_alts:
                        unres_in_span = self.ev.unresolved_in_open_or_closed_span(corridor_id, lo_b, hi_b, lo_open, hi_open)
                        if unres_in_span:
                            return self.emit_raw(
                                "review_existing_runs",
                                f"No untested interval wider than meaningful_step_m ({self.tol:g} m) remains inside [{lo_b:g}, {hi_b:g}] m, "
                                f"and run(s) at {[lo.distance_m for lo in unres_in_span]} m are invalid/non-convergent or incomplete; "
                                "resolve open run(s) before closing refinement.",
                                review=[lo.distance_m for lo in unres_in_span],
                                bracket=bracket,
                                driver=make_driver("data_gap", "unresolved_run_in_interval", "Resolve invalid/incomplete run at review_m.", "incomplete"),
                            )
                        if self.ev.best is not None:
                            return self.emit_raw(
                                "stop_tolerance_reached",
                                f"All remaining intervals around shortest pass ({self.ev.best.distance_m:g} m) are resolved within meaningful_step_m ({self.tol:g} m).",
                                bracket=bracket,
                                driver=make_driver("goal_satisfied", "tolerance_reached", "Refinement complete within step resolution.", "verified_in_series"),
                            )
                        return self.emit_raw(
                            "review_layout_or_operation",
                            f"No untested spacing interval wider than meaningful_step_m ({self.tol:g} m) remains within [{lo_b:g}, {hi_b:g}] m.",
                            review=[lo.distance_m for lo in self.ev.in_scope_fails],
                            levers=compute_physical_levers(self.l0, self.profile, hi_b, ref_distance_m=target),
                            driver=make_driver("thermal", "search_space_exhausted", "Relax cap, change orientation, or split doublets.", "blocked"),
                        )

                    _, dist_out = min(candidate_alts, key=lambda item: (abs(item[1] - target_l), -item[0]))

                lid_out = None
                cid_out = corridor_id
                win_out = _clamp_window(dist_out, max(0.5 * self.tol, 0.5 * (window[1] - window[0])), eff_lo, eff_hi, self.q_grid)

        # --- Consistent Epistemic Below-Policy-Floor Labeling Across ALL Branches! ---
        extra_adv: List[str] = []
        levs: List[str] = []
        sp_class = classify_spacing(self.l0, self.gates, dist_out, self.profile)
        final_action = action_name
        final_why = why
        final_origin = driver_origin
        final_validity = self.gates.site_viability
        final_d2l = d2l

        if sp_class == "too_close":
            extra_adv.append(f"below_1d_policy_floor_probe({dist_out:g}m<{floor:.2f}m)")
            levs = compute_physical_levers(self.l0, self.profile, dist_out, ref_distance_m=target)
            if final_action != "provisional_below_floor_test":
                final_why = (
                    f"Diagnostic probe below 1D policy floor ({dist_out:g} m < {floor:.2f} m; "
                    f"search_step={action_name}): {why}"
                )
                final_action = "provisional_below_floor_test"
            final_origin = "policy_floor_diagnostic"
            final_validity = "diagnostic_below_policy_floor"
            gap_str = f"{dist_out - floor:+.2f} m vs floor {floor:.2f} m"
            final_d2l = f"{d2l}; {gap_str}" if d2l else gap_str
        elif sp_class in ("tight_simulation_only", "tight_data_needed"):
            extra_adv.append(f"urban_tight_tier_probe({sp_class},{dist_out:g}m)")

        return self.emit_raw(
            final_action, final_why,
            distance=dist_out, window=win_out, layout_id=lid_out, corridor_id=cid_out,
            bracket=bracket, deferred=deferred, levers=levs, extra_advisories=extra_adv,
            anchor_overridden=anchor_overridden,
            driver=make_driver(
                final_origin,
                "diagnostic_below_policy_floor" if sp_class == "too_close" else "untested_candidate",
                "Run numerical solver at next_distance_m (or within recommended_window_m) and review physical levers."
                if sp_class == "too_close" else "Run numerical solver at next_distance_m (or within recommended_window_m).",
                final_validity, final_d2l,
            ),
        )


# =============================================================================
# 7. STAGE 2C: MODULAR DECISION PLANNERS (SMALL, SINGLE-RESPONSIBILITY)
# =============================================================================
def _plan_cold_start(ctx: SearchContext) -> Dict[str, Any]:
    l0, gates = ctx.l0, ctx.gates
    floor, target, wider = gates.policy_floor_m, gates.policy_target_m, gates.policy_wider_m
    hyd_levers = (
        compute_physical_levers(l0, ctx.profile, None, ref_distance_m=target)
        if (gates.hydraulic_precheck_at_target and gates.hydraulic_precheck_at_target["drawdown_ratio"] > 1.05)
        else []
    )
    default_hw = max(ctx.tol, 0.15 * l0.full.radius_m)

    if ctx.continuous_mode:
        if ctx.hard_cap is not None and ctx.hard_cap < ctx.min_phys_well_sep - EPS:
            return ctx.emit_raw("review_layout_or_goal", f"Hard spacing cap ({ctx.hard_cap:g} m) is smaller than physical borehole separation ({ctx.min_phys_well_sep:g} m).")
        raw_start = min(ctx.anchor, ctx.hard_cap) if ctx.hard_cap is not None else ctx.anchor
        hi_win = ctx.hard_cap if ctx.hard_cap is not None else max(wider, raw_start)
        lo_win = min(max(ctx.min_phys_well_sep, 0.5 * floor), hi_win)
        if ctx.grid_step is not None:
            gs = ctx.grid_step
            k_lo = max(1, math.ceil((ctx.min_phys_well_sep - EPS) / gs))
            k_hi = math.floor((hi_win + EPS) / gs) if ctx.hard_cap is not None else max(k_lo, math.ceil((hi_win - EPS) / gs))
            if ctx.hard_cap is not None and k_hi < k_lo:
                return ctx.emit_raw("review_layout_or_goal", f"Hard spacing cap ({ctx.hard_cap:g} m) is smaller than spacing search step grid_step_m ({gs:g} m).")
            k_pick = max(k_lo, min(k_hi, round(raw_start / gs)))
            start_x = round(k_pick * gs, 6)
            k_w_lo = max(k_lo, math.floor((max(lo_win, start_x - default_hw) + EPS) / gs))
            k_w_hi = min(k_hi, math.ceil((min(hi_win, start_x + default_hw) - EPS) / gs))
            if k_w_lo > k_w_hi:
                k_w_lo = k_w_hi = k_pick
            win = [round(k_w_lo * gs, 6), round(k_w_hi * gs, 6)]
        else:
            start_x = quantize_in_bounds(raw_start, ctx.q_grid, lo_win, hi_win)
            win = _clamp_window(start_x, default_hw, lo_win, hi_win, ctx.q_grid)

        if classify_spacing(l0, gates, start_x, ctx.profile) == "too_close":
            levs = compute_physical_levers(l0, ctx.profile, start_x, ref_distance_m=target)
            gap_str = f"{start_x - floor:+.2f} m vs floor {floor:.2f} m"
            return ctx.emit_raw(
                "provisional_below_floor_test",
                f"Hard spacing cap ({start_x:g} m) is below 1D policy floor ({floor:.2f} m); "
                "run this cap probe in numerical solver and review multi-doublet physical levers.",
                distance=start_x, window=win, levers=levs,
                extra_advisories=[f"below_policy_floor_probe({start_x:g}m<{floor:.2f}m)"],
                driver=make_driver("constraint", "cap_below_policy_floor", "Verify tight cap in solver or apply flow-splitting lever.", "diagnostic_below_policy_floor", gap_str),
            )
        return ctx.emit_raw(
            "cold_start_shortlist",
            f"Physics-based cold-start target (anchor={ctx.start_bias}; exact cap respected). Record your first run in `runs` to refine.",
            distance=start_x, window=win, levers=hyd_levers,
            driver=make_driver("cold_start_physics", "no_model_runs_yet", "Run first simulation at next_distance_m (or any custom point inside window).", gates.site_viability),
        )

    above_floor = [lo for lo in ctx.eligible if classify_spacing(l0, gates, lo.distance_m, ctx.profile) != "too_close"]
    pref_match: Optional[LayoutOption] = None
    if ctx.preferred_id is not None:
        pref_match = next((lo for lo in ctx.eligible if lo.layout_id == ctx.preferred_id), None)
    elif ctx.preferred is not None:
        pref_match = next((lo for lo in ctx.eligible if math.isclose(lo.distance_m, ctx.preferred, abs_tol=1e-6)), None)

    if pref_match is not None:
        chosen = pref_match
    elif above_floor:
        chosen = min(above_floor, key=lambda lo: (abs(lo.distance_m - ctx.anchor), -lo.distance_m, lo.corridor_id))
    else:
        chosen = max(ctx.eligible, key=lambda lo: lo.distance_m)

    sp_status = classify_spacing(l0, gates, chosen.distance_m, ctx.profile)
    win = _clamp_window(chosen.distance_m, default_hw, min(lo.distance_m for lo in ctx.eligible), max(lo.distance_m for lo in ctx.eligible), ctx.q_grid)

    if sp_status == "too_close":
        levs = compute_physical_levers(l0, ctx.profile, chosen.distance_m, ref_distance_m=target)
        gap_str = f"{chosen.distance_m - floor:+.2f} m vs floor {floor:.2f} m"
        return ctx.emit_raw(
            "provisional_below_floor_test",
            f"Selected layout ({chosen.distance_m} m) is below 1D policy floor ({floor:.2f} m); "
            "proceeding with diagnostic solver probe (evidence overrides 1D floor) + physical levers.",
            distance=chosen.distance_m, window=win, layout_id=chosen.layout_id, corridor_id=chosen.corridor_id,
            levers=levs, extra_advisories=[f"below_policy_floor_probe({chosen.distance_m}m<{floor:.2f}m)"],
            driver=make_driver("policy_floor_diagnostic", "below_policy_floor_provisional", "Test in 3D solver to verify whether 1D floor is overly conservative, or apply levers.", "diagnostic_below_policy_floor", gap_str),
        )
    if sp_status in ("tight_simulation_only", "tight_data_needed"):
        return ctx.emit_raw(
            "provisional_urban_tight_test",
            f"Urban tight tier ({sp_status}) at {chosen.distance_m} m; confirm thermal balance and drift in numerical solver.",
            distance=chosen.distance_m, window=win, layout_id=chosen.layout_id, corridor_id=chosen.corridor_id, levers=hyd_levers,
            driver=make_driver("urban_tight_tier", sp_status, "Verify tight spacing in solver and complete missing site data.", gates.site_viability),
        )
    if ctx.open_advisories:
        return ctx.emit_raw(
            "first_test_with_advisories",
            f"Starting option near {ctx.start_bias} physics anchor (open advisories: {', '.join(ctx.open_advisories)}).",
            distance=chosen.distance_m, window=win, layout_id=chosen.layout_id, corridor_id=chosen.corridor_id, levers=hyd_levers,
            driver=make_driver(
                "hydraulic_precheck" if hyd_levers else "cold_start_physics",
                "open_advisories",
                "Review advisories / Thiem lever before or alongside first simulation.",
                gates.site_viability,
                f"dh_ratio={gates.hydraulic_precheck_at_target['drawdown_ratio']}" if hyd_levers else None,
            ),
        )
    return ctx.emit_raw(
        "first_test",
        f"Use engineer preference if listed; otherwise closest policy-compliant option to {ctx.start_bias} physics anchor.",
        distance=chosen.distance_m, window=win, layout_id=chosen.layout_id, corridor_id=chosen.corridor_id,
        driver=make_driver("cold_start_physics", "no_model_runs_yet", "Record first checked model run.", gates.site_viability),
    )


def _plan_hydraulic_relief(ctx: SearchContext) -> Dict[str, Any]:
    l0, ev = ctx.l0, ctx.ev
    tpass_hfails = [lo for lo in ev.in_scope_hfails if ev.metrics[lo.layout_id][1]]
    worst_hfail_lo = max(
        ev.in_scope_hfails,
        key=lambda lo: (ev.drawdown_by_layout.get(lo.layout_id) or -1.0, lo.distance_m),
        default=None,
    )
    worst_meas_dd = ev.drawdown_by_layout.get(worst_hfail_lo.layout_id) if worst_hfail_lo is not None else None
    worst_meas_dist = worst_hfail_lo.distance_m if worst_hfail_lo is not None else None

    if len(ev.in_scope_hfails) == 1 and len(tpass_hfails) == 1:
        hf_lo = tpass_hfails[0]
        hf_cid = hf_lo.corridor_id
        meas_dd = ev.drawdown_by_layout.get(hf_lo.layout_id)
        dd_lim = l0.hydraulic.drawdown_limit_m

        # Strict 1-probe cap (100% row-order invariant): allow at most ONE shorter probe below hf_lo regardless of outcome!
        checked_below_hf = [lo for lo in ev.checked_options if lo.corridor_id == hf_cid and lo.distance_m < hf_lo.distance_m - EPS]
        unres_below_hf = [lo for lo in ev.unresolved_in_scope if lo.corridor_id == hf_cid and lo.distance_m < hf_lo.distance_m - EPS]
        if unres_below_hf and not checked_below_hf:
            return ctx.emit_raw(
                "review_existing_runs",
                f"Shorter hydraulic-relief probe at {[lo.distance_m for lo in unres_below_hf]} m is invalid or incomplete; resolve it before concluding.",
                review=[lo.distance_m for lo in unres_below_hf],
                driver=make_driver("data_gap", "unresolved_hydraulic_relief_probe", "Resolve invalid/incomplete run at review_m.", "incomplete"),
            )
        if checked_below_hf:
            return ctx.emit_raw(
                "review_site_or_hydraulics",
                "At most one shorter hydraulic-relief spacing is allowed and a shorter spacing was already evaluated without achieving a joint pass; "
                "do not infer that further spacing tweaks resolve hydraulics.",
                review=[lo.distance_m for lo in ev.in_scope_hfails],
                levers=compute_physical_levers(
                    l0, ctx.profile, None, ref_distance_m=ctx.gates.policy_target_m,
                    measured_drawdown_m=meas_dd, measured_at_distance_m=hf_lo.distance_m,
                ),
                driver=make_driver("hydraulic", "drawdown_or_hydraulic_failure", "Extend screen, reduce pumping rate, or split flow across well pairs.", "blocked"),
            )
        lower_tfails = [lo.distance_m for lo in ev.in_scope_fails if lo.corridor_id == hf_cid and lo.distance_m < hf_lo.distance_m - EPS]
        lo_floor_h = max(lower_tfails) if lower_tfails else 0.0
        lo_has_fail = len(lower_tfails) > 0
        m_th = ev.signed_margin_by_layout.get(hf_lo.layout_id)

        if not ctx.continuous_mode:
            sh_pool = [lo for lo in ev.candidates_listed if lo.corridor_id == hf_cid and lo_floor_h + EPS < lo.distance_m < hf_lo.distance_m - EPS]
            if sh_pool:
                if meas_dd is not None and dd_lim is not None:
                    # Calibrated Thiem projection from actual measured ModelMuse drawdown!
                    if m_th is not None and m_th < 0.12:
                        pick_h = max(sh_pool, key=lambda lo: lo.distance_m)
                    else:
                        strict_clearing = [
                            lo for lo in sh_pool
                            if project_calibrated_thiem_drawdown(meas_dd, hf_lo.distance_m, lo.distance_m, l0.well_radius_m) <= 0.995 * dd_lim
                        ]
                        near_clearing = [
                            lo for lo in sh_pool
                            if project_calibrated_thiem_drawdown(meas_dd, hf_lo.distance_m, lo.distance_m, l0.well_radius_m) <= 1.02 * dd_lim
                        ]
                        pick_h = (
                            max(strict_clearing, key=lambda lo: lo.distance_m)
                            if strict_clearing
                            else (max(near_clearing, key=lambda lo: lo.distance_m) if near_clearing else sh_pool[0])
                        )
                    dh_cal = project_calibrated_thiem_drawdown(meas_dd, hf_lo.distance_m, pick_h.distance_m, l0.well_radius_m)
                    hopeless = dh_cal > 1.12 * dd_lim
                    if not hopeless:
                        d2l_h = f"measured_dd={meas_dd:g}m -> thiem_proj={dh_cal:.2f}m vs limit {dd_lim:g}m"
                        return ctx.emit_probe(
                            pick_h.distance_m, [sh_pool[0].distance_m, sh_pool[-1].distance_m], sh_pool,
                            "probe_shorter_for_hydraulic_relief",
                            f"Layout {hf_lo.layout_id} ({hf_lo.distance_m:g} m) passed thermally but failed hydraulically "
                            f"(drawdown_m={meas_dd:g} m > {dd_lim:g} m); calibrated Thiem projection at {pick_h.distance_m:g} m is {dh_cal:.2f} m.",
                            corridor_id=hf_cid, driver_origin="hydraulic_relief", d2l=d2l_h,
                        )
                    return ctx.emit_raw(
                        "review_site_or_hydraulics",
                        f"Measured drawdown at {hf_lo.distance_m:g} m ({meas_dd:.2f} m > {dd_lim:.2f} m) projects via calibrated Thiem scaling "
                        f"to {dh_cal:.2f} m even at shorter listed spacing ({pick_h.distance_m:g} m); spacing reduction alone cannot resolve hydraulics.",
                        review=[lo.distance_m for lo in ev.in_scope_hfails],
                        levers=compute_physical_levers(
                            l0, ctx.profile, None, ref_distance_m=ctx.gates.policy_target_m,
                            measured_drawdown_m=meas_dd, measured_at_distance_m=hf_lo.distance_m,
                        ),
                        driver=make_driver(
                            "hydraulic", "calibrated_thiem_relief_insufficient",
                            "Extend screen, reduce pumping rate, or split flow across well pairs.", "blocked",
                            f"thiem_proj={dh_cal:.2f}m > 1.12*limit({dd_lim:g}m)",
                        ),
                    )

                pick_h = max(sh_pool, key=lambda lo: lo.distance_m) if (m_th is not None and m_th < 0.12) else sh_pool[len(sh_pool) // 2]
                dh_est_sh = l0.hydraulic.estimate_drawdown_m(pick_h.distance_m) if l0.hydraulic.active else None
                hopeless = (
                    dh_est_sh is not None
                    and dd_lim is not None
                    and dh_est_sh > 1.50 * dd_lim
                )
                if not hopeless:
                    return ctx.emit_probe(
                        pick_h.distance_m, [sh_pool[0].distance_m, sh_pool[-1].distance_m], sh_pool,
                        "probe_shorter_for_hydraulic_relief",
                        f"Layout {hf_lo.layout_id} ({hf_lo.distance_m:g} m) passed thermally but failed hydraulically; "
                        f"testing one shorter spacing ({pick_h.distance_m:g} m) where doublet pressure support (ln(L/r_w)) or local thickness may reduce drawdown.",
                        corridor_id=hf_cid, driver_origin="hydraulic_relief",
                    )
        else:
            lo_cont_h = max(lo_floor_h, ctx.min_probe)
            if hf_lo.distance_m - lo_cont_h > ctx.tol + EPS:
                if meas_dd is not None and dd_lim is not None:
                    l_thiem_star = solve_calibrated_thiem_target_distance(meas_dd, hf_lo.distance_m, 0.995 * dd_lim, l0.well_radius_m)
                    min_safe_t = max(lo_cont_h, hf_lo.distance_m - max(ctx.tol, 0.18 * l0.full.radius_m)) if (m_th is not None and m_th < 0.12) else lo_cont_h
                    target_h = max(min_safe_t, min(hf_lo.distance_m - ctx.tol, l_thiem_star))
                    dh_cal = project_calibrated_thiem_drawdown(meas_dd, hf_lo.distance_m, target_h, l0.well_radius_m)
                    hopeless = dh_cal > 1.12 * dd_lim
                    if not hopeless and hf_lo.distance_m - target_h >= ctx.tol - EPS:
                        win_h = _clamp_window(target_h, 0.15 * (hf_lo.distance_m - lo_cont_h), lo_cont_h, hf_lo.distance_m, ctx.q_grid)
                        d2l_h = f"measured_dd={meas_dd:g}m -> thiem_proj={dh_cal:.2f}m vs limit {dd_lim:g}m"
                        return ctx.emit_probe(
                            target_h, win_h, None,
                            "probe_shorter_for_hydraulic_relief",
                            f"Spacing {hf_lo.distance_m:g} m passed thermally but failed hydraulically (drawdown_m={meas_dd:g} m > {dd_lim:g} m); "
                            f"probing calibrated Thiem target ({target_h:.2f} m, projected drawdown {dh_cal:.2f} m).",
                            corridor_id=hf_cid, lo_bound=lo_cont_h, hi_bound=hf_lo.distance_m,
                            lo_open=lo_has_fail, hi_open=True, driver_origin="hydraulic_relief", d2l=d2l_h,
                        )
                    return ctx.emit_raw(
                        "review_site_or_hydraulics",
                        f"Measured drawdown at {hf_lo.distance_m:g} m ({meas_dd:.2f} m > {dd_lim:.2f} m) projects via calibrated Thiem scaling "
                        f"to {dh_cal:.2f} m even at minimum viable spacing ({target_h:.2f} m); spacing reduction alone cannot resolve hydraulics.",
                        review=[lo.distance_m for lo in ev.in_scope_hfails],
                        levers=compute_physical_levers(
                            l0, ctx.profile, None, ref_distance_m=ctx.gates.policy_target_m,
                            measured_drawdown_m=meas_dd, measured_at_distance_m=hf_lo.distance_m,
                        ),
                        driver=make_driver(
                            "hydraulic", "calibrated_thiem_relief_insufficient",
                            "Extend screen, reduce pumping rate, or split flow across well pairs.", "blocked",
                            f"thiem_proj={dh_cal:.2f}m > 1.12*limit({dd_lim:g}m)",
                        ),
                    )

                target_h = 0.5 * (lo_cont_h + hf_lo.distance_m) if lo_has_fail else max(lo_cont_h, 0.75 * hf_lo.distance_m)
                if m_th is not None and m_th < 0.12:
                    target_h = max(lo_cont_h, hf_lo.distance_m - max(ctx.tol, 0.18 * l0.full.radius_m))
                dh_est_sh = l0.hydraulic.estimate_drawdown_m(target_h) if l0.hydraulic.active else None
                hopeless = (
                    dh_est_sh is not None
                    and dd_lim is not None
                    and dh_est_sh > 1.50 * dd_lim
                )
                if not hopeless and hf_lo.distance_m - target_h >= ctx.tol - EPS:
                    win_h = _clamp_window(target_h, 0.15 * (hf_lo.distance_m - lo_cont_h), lo_cont_h, hf_lo.distance_m, ctx.q_grid)
                    return ctx.emit_probe(
                        target_h, win_h, None,
                        "probe_shorter_for_hydraulic_relief",
                        f"Spacing {hf_lo.distance_m:g} m passed thermally but failed hydraulically; "
                        "probing one shorter spacing where doublet pressure support (ln(L/r_w)) or local thickness may reduce drawdown.",
                        corridor_id=hf_cid, lo_bound=lo_cont_h, hi_bound=hf_lo.distance_m,
                        lo_open=lo_has_fail, hi_open=True, driver_origin="hydraulic_relief",
                    )

    return ctx.emit_raw(
        "review_site_or_hydraulics",
        "Do not infer that changing spacing further resolves the recorded hydraulic failure.",
        review=[lo.distance_m for lo in ev.in_scope_hfails],
        levers=compute_physical_levers(
            l0, ctx.profile, None, ref_distance_m=ctx.gates.policy_target_m,
            measured_drawdown_m=worst_meas_dd, measured_at_distance_m=worst_meas_dist,
        ),
        driver=make_driver("hydraulic", "drawdown_or_hydraulic_failure", "Extend screen, reduce pumping rate, or split flow across well pairs.", "blocked"),
    )


def _plan_meet_spacing_goal(ctx: SearchContext) -> Dict[str, Any]:
    assert ctx.decision_cap is not None
    ev = ctx.ev
    eff_cap = ctx.hard_cap if ctx.hard_cap is not None else ctx.decision_cap
    target = ctx.gates.policy_target_m

    if ev.in_scope_fails:
        max_f = max(ev.in_scope_fails, key=lambda lo: lo.distance_m)
        fail_cid = max_f.corridor_id
        if not ctx.continuous_mode:
            alt_same_dist = [
                lo for lo in ev.candidates_listed
                if math.isclose(lo.distance_m, max_f.distance_m, abs_tol=EPS) and lo.corridor_id != fail_cid
            ]
            if alt_same_dist:
                return ctx.emit_probe(
                    alt_same_dist[0].distance_m, [alt_same_dist[0].distance_m, alt_same_dist[0].distance_m],
                    alt_same_dist, "test_alternative_corridor",
                    f"Layout {max_f.layout_id} failed thermally; test alternative orientation ({alt_same_dist[0].layout_id}) at same distance.",
                    deferred=[lo.distance_m for lo in ctx.outside_goal], driver_origin="layout_geometry",
                )
        if not ctx.monotone:
            return ctx.emit_raw(
                "confirm_next_variable",
                "Thermal failure recorded within decision_max_m without assume_local_thermal_order=True; confirm next variable.",
                review=[lo.distance_m for lo in ev.in_scope_fails],
                deferred=[lo.distance_m for lo in ctx.outside_goal],
            )
        if ctx.continuous_mode:
            cap_eps = 1e-4
            cap_checked = ev.has_checked_at(fail_cid, eff_cap, cap_eps)
            cap_unresolved = ev.has_unresolved_at(fail_cid, eff_cap, cap_eps)
            unres_above = [lo for lo in ev.unresolved_in_scope if lo.corridor_id == fail_cid and lo.distance_m > max_f.distance_m + EPS]

            if cap_unresolved or unres_above:
                rev_d = sorted({lo.distance_m for lo in unres_above} | ({eff_cap} if cap_unresolved else set()))
                return ctx.emit_raw(
                    "review_existing_runs",
                    f"Spacing cap or wider point ({rev_d} m) has an invalid (non-convergent) or incomplete run; "
                    "resolve solver convergence before concluding the spacing goal failed thermally.",
                    review=rev_d,
                    driver=make_driver("data_gap", "unresolved_cap_run", "Fix solver convergence or complete check at review_m.", "incomplete"),
                )
            if (not cap_checked) and (eff_cap - max_f.distance_m > cap_eps):
                cap_on_grid = (ctx.grid_step is None) or math.isclose(eff_cap / ctx.grid_step, round(eff_cap / ctx.grid_step), abs_tol=1e-5)
                if cap_on_grid or (ctx.grid_step is not None and math.floor((eff_cap + EPS) / ctx.grid_step) * ctx.grid_step > max_f.distance_m + cap_eps):
                    win = _clamp_window(eff_cap, max(0.25 * (eff_cap - max_f.distance_m), 1e-3), max_f.distance_m, eff_cap, ctx.q_grid)
                    return ctx.emit_probe(
                        eff_cap, win, None, "test_decision_option",
                        f"Test the effective spacing cap ({eff_cap:g} m) directly above recorded failure ({max_f.distance_m:g} m) to obtain direct cap evidence.",
                        corridor_id=fail_cid, lo_bound=max_f.distance_m, hi_bound=eff_cap,
                        lo_open=True, hi_open=False, exact_endpoint_target=True,
                    )
                return ctx.emit_raw(
                    "review_layout_or_operation",
                    f"Checked failure at {max_f.distance_m:g} m leaves no on-grid node (grid_step_m={ctx.grid_step:g} m) up to untested cap ({eff_cap:g} m); "
                    f"cap {eff_cap:g} m itself has NOT been tested - refine grid_step_m to test {eff_cap:g} m directly, or relax cap / split doublets.",
                    review=[lo.distance_m for lo in ev.in_scope_fails],
                    levers=compute_physical_levers(ctx.l0, ctx.profile, eff_cap, ref_distance_m=target),
                    driver=make_driver("layout_resolution", "no_grid_node_below_untested_cap", f"Lower grid_step_m to test {eff_cap:g} m directly or relax cap.", "unverified_cap"),
                )
            return ctx.emit_raw(
                "review_layout_or_operation",
                f"Checked run at effective spacing cap ({eff_cap:g} m) failed thermally; relax cap, change orientation, or split doublets.",
                review=[lo.distance_m for lo in ev.in_scope_fails],
                levers=compute_physical_levers(ctx.l0, ctx.profile, eff_cap, ref_distance_m=target),
                driver=make_driver("thermal", "cap_failed_thermally", "Relax spacing cap, change orientation, or split doublets.", "blocked"),
            )

        # Discrete mode: check wider in SAME corridor first, then viable options in ANY OTHER corridor!
        wider_same_c = [lo for lo in ev.candidates_listed if lo.corridor_id == fail_cid and lo.distance_m > max_f.distance_m + EPS]
        if wider_same_c:
            top_opt = max(wider_same_c, key=lambda lo: lo.distance_m)
            return ctx.emit_probe(
                top_opt.distance_m, [round(max_f.distance_m, 2), round(top_opt.distance_m, 2)],
                wider_same_c, "test_decision_option",
                f"Test widest remaining layout in corridor '{fail_cid}' above recorded failure within decision_max_m.",
                deferred=[lo.distance_m for lo in ctx.outside_goal],
            )
        other_corr_viable = ev.viable_in_other_corridors(fail_cid, ctx.monotone)
        if other_corr_viable:
            top_alt = max(other_corr_viable, key=lambda lo: (lo.distance_m, lo.corridor_id))
            c_pool = [lo for lo in other_corr_viable if lo.corridor_id == top_alt.corridor_id]
            return ctx.emit_probe(
                top_alt.distance_m, [round(c_pool[0].distance_m, 2), round(c_pool[-1].distance_m, 2)],
                c_pool, "test_alternative_corridor",
                f"Corridor '{fail_cid}' failed at {max_f.distance_m:g} m within decision_max_m; "
                f"testing untested layout '{top_alt.layout_id}' ({top_alt.distance_m:g} m) in alternative corridor '{top_alt.corridor_id}'.",
                corridor_id=top_alt.corridor_id, deferred=[lo.distance_m for lo in ctx.outside_goal],
                driver_origin="layout_geometry",
            )
        unresolved_wider_cap = [
            lo for lo in ev.unresolved_in_scope if lo.corridor_id == fail_cid and lo.distance_m > max_f.distance_m + EPS
        ] + ev.viable_unresolved_in_other_corridors(fail_cid, ctx.monotone)
        if unresolved_wider_cap:
            rev_d = sorted({lo.distance_m for lo in unresolved_wider_cap})
            return ctx.emit_raw(
                "review_existing_runs",
                f"Viable layout(s) {[lo.layout_id for lo in unresolved_wider_cap]} ({rev_d} m) within decision_max_m are invalid/non-convergent or incomplete; "
                "resolve solver convergence before ruling out the spacing goal.",
                review=rev_d,
                deferred=[lo.distance_m for lo in ctx.outside_goal],
                driver=make_driver("data_gap", "unresolved_viable_layout", "Fix solver convergence or complete check at review_m.", "incomplete"),
            )
        return ctx.emit_raw(
            "review_layout_or_operation",
            "No viable corridor option remains within decision_max_m after recorded thermal failure; relax decision_max_m, adjust orientation, or split doublets.",
            deferred=[lo.distance_m for lo in ctx.outside_goal],
            review=[lo.distance_m for lo in ev.in_scope_fails],
            levers=compute_physical_levers(ctx.l0, ctx.profile, eff_cap, ref_distance_m=target),
            driver=make_driver("thermal", "cap_failed_thermally", "Relax decision_max_m, change orientation, or split doublets.", "blocked"),
        )

    if ctx.continuous_mode:
        if ev.has_unresolved_at("default", eff_cap, 1e-4):
            return ctx.emit_raw("review_existing_runs", f"Effective spacing cap ({eff_cap:g} m) has an invalid or incomplete run; resolve it first.", review=[eff_cap])
        lo_w = max(ctx.min_phys_well_sep, min(eff_cap, 0.8 * eff_cap))
        return ctx.emit_probe(
            eff_cap, _clamp_window(eff_cap, max(ctx.tol, 0.1 * eff_cap), lo_w, eff_cap, ctx.q_grid), None,
            "test_decision_option", f"Test the effective spacing cap ({eff_cap:g} m) directly.",
            lo_bound=lo_w, hi_bound=eff_cap, lo_open=False, hi_open=False,
        )
    top_opt = max(ev.candidates_listed, key=lambda lo: lo.distance_m)
    return ctx.emit_probe(
        top_opt.distance_m, [round(min(lo.distance_m for lo in ev.candidates_listed), 2), round(top_opt.distance_m, 2)],
        list(ev.candidates_listed), "test_decision_option",
        "Test widest remaining listed layout within decision_max_m to directly test the stated goal.",
        deferred=[lo.distance_m for lo in ctx.outside_goal],
    )


def _plan_bracket_refinement(ctx: SearchContext, lower: LayoutOption, best: LayoutOption) -> Dict[str, Any]:
    ev = ctx.ev
    active_cid = best.corridor_id
    gap_m = best.distance_m - lower.distance_m
    unresolved_inner = [
        lo for lo in ev.unresolved_in_scope
        if lo.corridor_id == active_cid and lower.distance_m + EPS < lo.distance_m < best.distance_m - EPS
    ]
    if unresolved_inner:
        return ctx.emit_raw(
            "review_existing_runs",
            "Complete the unresolved run inside the local transition before claiming local refinement is done.",
            bracket=[lower.distance_m, best.distance_m],
            review=[lo.distance_m for lo in unresolved_inner],
            anchor_overridden=True,
        )
    if gap_m <= ctx.tol + EPS:
        alt_shorter = ev.viable_in_other_corridors(active_cid, ctx.monotone) if (not ctx.continuous_mode and ctx.goal == "shortest_listed") else []
        if alt_shorter:
            pick_alt = max(alt_shorter, key=lambda lo: (lo.distance_m, lo.corridor_id))
            c_pool = [lo for lo in alt_shorter if lo.corridor_id == pick_alt.corridor_id]
            return ctx.emit_probe(
                pick_alt.distance_m, [round(c_pool[0].distance_m, 2), round(c_pool[-1].distance_m, 2)],
                c_pool, "test_shorter_alternative_corridor",
                f"Corridor '{active_cid}' bracket [{lower.distance_m:g}, {best.distance_m:g}] m reached tolerance, "
                f"but corridor '{pick_alt.corridor_id}' still has untested shorter option(s) below {best.distance_m:g} m.",
                corridor_id=pick_alt.corridor_id, bracket=[lower.distance_m, best.distance_m],
                driver_origin="layout_geometry",
            )
        alt_unres = ev.viable_unresolved_in_other_corridors(active_cid, ctx.monotone) if (not ctx.continuous_mode and ctx.goal == "shortest_listed") else []
        if alt_unres:
            return ctx.emit_raw(
                "review_existing_runs",
                f"Corridor '{active_cid}' reached tolerance, but alternative corridor run(s) at {[lo.distance_m for lo in alt_unres]} m are invalid or incomplete.",
                review=[lo.distance_m for lo in alt_unres],
                bracket=[lower.distance_m, best.distance_m],
                driver=make_driver("data_gap", "unresolved_alternative_corridor_run", "Resolve invalid/incomplete run at review_m.", "incomplete"),
            )
        return ctx.emit_raw(
            "stop_tolerance_reached",
            f"Corridor '{active_cid}' transition bracket [{lower.distance_m:g}, {best.distance_m:g}] m (gap {gap_m:g} m) reached meaningful_step_m ({ctx.tol:g} m).",
            bracket=[lower.distance_m, best.distance_m],
            deferred=[lo.distance_m for lo in ev.candidates_listed],
            anchor_overridden=True,
            driver=make_driver("goal_satisfied", "tolerance_reached", "Refinement complete within step resolution.", "verified_in_series", f"gap={gap_m:g} m <= {ctx.tol:g} m"),
        )

    if not ctx.monotone:
        l_star = max(lower.distance_m + 0.50 * gap_m, best.distance_m - max(ctx.tol, 0.25 * ctx.l0.full.radius_m))
        l_star = min(best.distance_m - 0.25 * gap_m, l_star)
        win = _clamp_window(l_star, 0.15 * gap_m, lower.distance_m + 0.10 * gap_m, best.distance_m - 0.10 * gap_m, ctx.q_grid)
        return ctx.emit_probe(
            l_star, win, None, "test_shorter_without_extrapolation",
            f"Step inward conservatively inside [{lower.distance_m:g}, {best.distance_m:g}] m (assume_local_thermal_order=False).",
            corridor_id=active_cid, lo_bound=lower.distance_m, hi_bound=best.distance_m,
            lo_open=True, hi_open=True, bracket=[lower.distance_m, best.distance_m],
        )

    m_lo = ev.signed_margin_by_layout.get(lower.layout_id)
    m_hi = ev.signed_margin_by_layout.get(best.layout_id)
    l_star, win, sec_why = _continuous_secant_in_bracket(lower.distance_m, best.distance_m, m_lo, m_hi, ctx.q_grid)
    d2l = f"bracket_margins=[{m_lo:+.2f}, {m_hi:+.2f}]" if (m_lo is not None and m_hi is not None) else f"bracket=[{lower.distance_m:g}, {best.distance_m:g}] m"

    if ctx.continuous_mode:
        return ctx.emit_probe(
            l_star, win, None, "split_local_candidates", sec_why,
            corridor_id=active_cid, lo_bound=lower.distance_m, hi_bound=best.distance_m,
            lo_open=True, hi_open=True, bracket=[lower.distance_m, best.distance_m], d2l=d2l,
        )

    inner = [
        lo for lo in ev.candidates_listed
        if lo.corridor_id == active_cid and lower.distance_m + EPS < lo.distance_m < best.distance_m - EPS
    ]
    if not inner:
        alt_shorter = ev.viable_in_other_corridors(active_cid, ctx.monotone) if ctx.goal == "shortest_listed" else []
        if alt_shorter:
            pick_alt = max(alt_shorter, key=lambda lo: (lo.distance_m, lo.corridor_id))
            c_pool = [lo for lo in alt_shorter if lo.corridor_id == pick_alt.corridor_id]
            return ctx.emit_probe(
                pick_alt.distance_m, [round(c_pool[0].distance_m, 2), round(c_pool[-1].distance_m, 2)],
                c_pool, "test_shorter_alternative_corridor",
                f"No listed layout exists inside corridor '{active_cid}' bracket [{lower.distance_m:g}, {best.distance_m:g}] m, "
                f"but corridor '{pick_alt.corridor_id}' still has untested shorter option(s) below {best.distance_m:g} m.",
                corridor_id=pick_alt.corridor_id, bracket=[lower.distance_m, best.distance_m],
                driver_origin="layout_geometry",
            )
        alt_unres = ev.viable_unresolved_in_other_corridors(active_cid, ctx.monotone) if ctx.goal == "shortest_listed" else []
        if alt_unres:
            return ctx.emit_raw(
                "review_existing_runs",
                f"Corridor '{active_cid}' bracket has no listed option, and alternative corridor run(s) at {[lo.distance_m for lo in alt_unres]} m are invalid or incomplete.",
                review=[lo.distance_m for lo in alt_unres],
                bracket=[lower.distance_m, best.distance_m],
                driver=make_driver("data_gap", "unresolved_alternative_corridor_run", "Resolve invalid/incomplete run at review_m.", "incomplete"),
            )
        return ctx.emit_raw(
            "stop_bracket_exhausted",
            f"No listed layout exists inside corridor '{active_cid}' bracket [{lower.distance_m:g}, {best.distance_m:g}] m "
            f"(gap {gap_m:g} m > meaningful_step_m {ctx.tol:g} m). Recommended continuous probe if refining: {l_star:.2f} m (window {win}).",
            window=win, bracket=[lower.distance_m, best.distance_m],
            deferred=[lo.distance_m for lo in ev.candidates_listed], anchor_overridden=True,
            driver=make_driver("layout_resolution", "no_listed_option_in_bracket", f"Supply intermediate layout near {l_star:.2f} m or accept {best.distance_m:g} m.", "exhausted", f"gap={gap_m:g} m > {ctx.tol:g} m"),
        )

    sub_pool = inner[len(inner) // 4 : (3 * (len(inner) - 1)) // 4 + 1] if len(inner) >= 4 else inner
    return ctx.emit_probe(
        l_star, win, sub_pool, "split_local_candidates", sec_why,
        corridor_id=active_cid, bracket=[lower.distance_m, best.distance_m],
        deferred=[lo.distance_m for lo in ev.candidates_listed if lo.corridor_id == active_cid and lo.distance_m < lower.distance_m],
        d2l=d2l,
    )


def _plan_inward_probe(ctx: SearchContext) -> Dict[str, Any]:
    ev, l0 = ctx.ev, ctx.l0
    assert ev.best is not None
    active_cid = ev.best.corridor_id
    best_d = ev.best.distance_m

    same_c_shorter = [lo for lo in ev.candidates_listed if lo.corridor_id == active_cid]
    if same_c_shorter or ctx.continuous_mode:
        shorter_pool = same_c_shorter
    else:
        alt_viable = ev.viable_in_other_corridors(active_cid, ctx.monotone)
        if not alt_viable:
            open_unres = ev.viable_in_corridor(active_cid, ctx.monotone, ev.unresolved_in_scope) + ev.viable_unresolved_in_other_corridors(active_cid, ctx.monotone)
            if open_unres:
                return ctx.emit_raw(
                    "review_existing_runs",
                    f"No untested shorter option remains, and shorter run(s) at {[lo.distance_m for lo in open_unres]} m are invalid or incomplete.",
                    review=[lo.distance_m for lo in open_unres],
                    driver=make_driver("data_gap", "unresolved_shorter_run", "Resolve invalid/incomplete run at review_m.", "incomplete"),
                )
            return ctx.emit_raw(
                "stop_listed_search",
                "No viable untested shorter option remains in any corridor.",
                deferred=[lo.distance_m for lo in ev.candidates_listed],
                driver=make_driver("search_exhausted", "no_viable_shorter_options", "Add finer layout options if further refinement is needed.", "exhausted"),
            )
        shorter_pool = alt_viable

    lower_hfails = [lo.distance_m for lo in ev.in_scope_hfails if lo.corridor_id == active_cid and lo.distance_m < best_d - EPS]
    lo_h_bound = max(lower_hfails) if lower_hfails else 0.0
    eff_min_probe = max(ctx.min_probe, lo_h_bound)
    lo_is_open = (lo_h_bound >= ctx.min_probe - EPS and len(lower_hfails) > 0)
    unres_below_best = [
        lo for lo in ev.unresolved_in_scope
        if lo.corridor_id == active_cid and lo.distance_m > lo_h_bound + EPS and lo.distance_m < best_d - EPS
    ]

    if not ctx.continuous_mode and lower_hfails:
        shorter_pool = [lo for lo in shorter_pool if lo.distance_m > lo_h_bound + EPS]
        if not shorter_pool:
            if unres_below_best:
                return ctx.emit_raw(
                    "review_existing_runs",
                    f"Run(s) {[lo.distance_m for lo in unres_below_best]} m between hydraulic failure ({lo_h_bound:g} m) and shortest pass ({best_d:g} m) are invalid or incomplete.",
                    review=[lo.distance_m for lo in unres_below_best],
                    bracket=[lo_h_bound, best_d],
                    driver=make_driver("data_gap", "unresolved_shorter_run", "Resolve invalid/incomplete run at review_m.", "incomplete"),
                )
            return ctx.emit_raw(
                "stop_listed_search",
                f"No untested listed option remains between hydraulic failure ({lo_h_bound:g} m) and shortest pass ({best_d:g} m).",
                bracket=[lo_h_bound, best_d],
            )

    if not ctx.monotone:
        if ctx.continuous_mode:
            if best_d - eff_min_probe <= ctx.tol + EPS:
                if unres_below_best:
                    return ctx.emit_raw(
                        "review_existing_runs",
                        f"Shorter run(s) {[lo.distance_m for lo in unres_below_best]} m below shortest pass ({best_d:g} m) are invalid or incomplete; resolve before stopping.",
                        review=[lo.distance_m for lo in unres_below_best],
                        driver=make_driver("data_gap", "unresolved_shorter_run", "Resolve invalid/incomplete run at review_m.", "incomplete"),
                    )
                return ctx.emit_raw("stop_listed_search", f"Shortest pass ({best_d:g} m) is within step resolution of minimum probe ({eff_min_probe:.2f} m).")
            step_c = max(ctx.tol, 0.25 * l0.full.radius_m)
            next_l = max(eff_min_probe, best_d - step_c)
            win = _clamp_window(next_l, 0.15 * l0.full.radius_m, eff_min_probe, best_d, ctx.q_grid)
            return ctx.emit_probe(
                next_l, win, None, "test_shorter_without_extrapolation",
                "Step inward conservatively (assume_local_thermal_order=False).",
                corridor_id=active_cid, lo_bound=eff_min_probe, hi_bound=best_d, lo_open=lo_is_open, hi_open=True,
            )
        top_sh = max(shorter_pool, key=lambda lo: lo.distance_m)
        return ctx.emit_probe(
            top_sh.distance_m, [round(top_sh.distance_m, 2), round(best_d, 2)],
            shorter_pool, "test_shorter_without_extrapolation",
            "Test one meaningfully shorter listed option (assume_local_thermal_order=False).",
        )

    q_passes = [
        (lo.distance_m, ev.signed_margin_by_layout[lo.layout_id])
        for lo in ev.in_scope_passes
        if lo.corridor_id == active_cid and ev.signed_margin_by_layout.get(lo.layout_id) is not None
    ]
    if len(q_passes) >= 2:
        l_star, why_sec, flat_flag = _secant_extrapolate_target(q_passes, l0.full.radius_m)
        if l_star is not None and why_sec is not None and not flat_flag:
            clamped_l = max(eff_min_probe, max(0.55 * best_d, l_star))
            if best_d - clamped_l >= ctx.tol - EPS:
                win = _clamp_window(clamped_l, max(0.5 * ctx.tol, 0.15 * (best_d - clamped_l)), eff_min_probe, best_d, ctx.q_grid)
                return ctx.emit_probe(
                    clamped_l, win, shorter_pool if not ctx.continuous_mode else None,
                    "probe_shorter_secant", why_sec,
                    corridor_id=active_cid, lo_bound=eff_min_probe, hi_bound=best_d, lo_open=lo_is_open, hi_open=True,
                )

    m_best = ev.signed_margin_by_layout.get(ev.best.layout_id)
    if ctx.continuous_mode:
        if best_d - eff_min_probe <= ctx.tol + EPS:
            if unres_below_best:
                return ctx.emit_raw(
                    "review_existing_runs",
                    f"Shorter run(s) {[lo.distance_m for lo in unres_below_best]} m below shortest pass ({best_d:g} m) are invalid or incomplete; resolve before stopping.",
                    review=[lo.distance_m for lo in unres_below_best],
                    driver=make_driver("data_gap", "unresolved_shorter_run", "Resolve invalid/incomplete run at review_m.", "incomplete"),
                )
            return ctx.emit_raw("stop_listed_search", f"Shortest pass ({best_d:g} m) is within step resolution of minimum probe ({eff_min_probe:.2f} m).")
        if m_best is not None and m_best < 0.12:
            step_in = max(ctx.tol, 0.18 * l0.full.radius_m)
            act_n, why_n = "test_shorter_near_limit", f"Shortest pass ({best_d:g} m) has small margin ({m_best:+.2f}); step inward gently."
        elif m_best is not None and m_best >= 0.25:
            step_in = max(ctx.tol * 2.0, min(0.40 * best_d, (0.35 + 0.35 * min(m_best, 1.0)) * l0.full.radius_m))
            act_n, why_n = "probe_shorter_large_margin", f"Shortest pass ({best_d:g} m) has large margin ({m_best:+.2f}); step inward aggressively to bracket transition."
        else:
            step_in = max(ctx.tol * 1.5, 0.35 * l0.full.radius_m)
            act_n, why_n = "probe_shorter_continuous", f"No lower thermal fail recorded yet below {best_d:g} m; probe inward to establish a bracket."
        next_l = max(eff_min_probe, best_d - step_in)
        win = _clamp_window(next_l, max(0.5 * ctx.tol, 0.15 * step_in), eff_min_probe, best_d, ctx.q_grid)
        d2l = f"signed_margin={m_best:+.3f}" if m_best is not None else None
        return ctx.emit_probe(
            next_l, win, None, act_n, why_n,
            corridor_id=active_cid, lo_bound=eff_min_probe, hi_bound=best_d, lo_open=lo_is_open, hi_open=True, d2l=d2l,
        )

    if m_best is not None and m_best < 0.12:
        pick = max(shorter_pool, key=lambda lo: lo.distance_m)
        return ctx.emit_probe(
            pick.distance_m, [round(pick.distance_m, 2), round(best_d, 2)], shorter_pool,
            "test_shorter_near_limit",
            f"Shortest pass ({best_d:g} m) has small quantitative margin ({m_best:+.2f}); step down by one option.",
            d2l=f"signed_margin={m_best:+.3f}",
        )
    if (m_best is not None and m_best >= 0.25 and len(shorter_pool) >= 2) or (len(ev.in_scope_passes) >= 2 and len(shorter_pool) >= 3) or len(shorter_pool) >= 6:
        pick = shorter_pool[len(shorter_pool) // 2]
        return ctx.emit_probe(
            pick.distance_m, [round(shorter_pool[0].distance_m, 2), round(best_d, 2)], shorter_pool, "probe_shorter_midpoint",
            f"Probe midpoint of remaining shorter options below {best_d:g} m to establish a lower thermal bound.",
            d2l=f"signed_margin={m_best:+.3f}" if m_best is not None else None,
        )
    pick = max(shorter_pool, key=lambda lo: lo.distance_m)
    return ctx.emit_probe(
        pick.distance_m, [round(pick.distance_m, 2), round(best_d, 2)], shorter_pool,
        "test_shorter_without_extrapolation",
        "Test one meaningfully shorter listed option (no lower thermal bound recorded yet).",
    )


def _plan_outward_probe(ctx: SearchContext) -> Dict[str, Any]:
    ev, l0 = ctx.ev, ctx.l0
    target = ctx.gates.policy_target_m
    ext_fails = [lo for lo in ev.in_scope_fails if ev.fail_cause_by_layout.get(lo.layout_id) == "external_boundary"]
    self_fails = [lo for lo in ev.in_scope_fails if ev.fail_cause_by_layout.get(lo.layout_id) != "external_boundary"]

    # 1. External boundary fail ONLY -> step INWARD
    if ext_fails and not self_fails:
        min_ext = min(ext_fails, key=lambda lo: lo.distance_m)
        if not ctx.monotone:
            return ctx.emit_raw(
                "review_external_interference",
                f"Thermal failure at {[lo.distance_m for lo in ext_fails]} m is due to external boundary/neighbor interference; "
                "confirm shorter spacing or alternative orientation.",
                review=[lo.distance_m for lo in ext_fails],
                driver=make_driver("external_boundary", "neighbor_or_boundary_interference", "Test shorter spacing or switch orientation.", "review"),
            )
        if ctx.continuous_mode:
            if min_ext.distance_m - ctx.min_probe <= ctx.tol + EPS:
                return ctx.emit_raw(
                    "review_external_interference",
                    f"No shorter physical spacing room remains below external_boundary failure ({min_ext.distance_m:g} m; min_probe={ctx.min_probe:.2f} m).",
                    review=[lo.distance_m for lo in ext_fails],
                    levers=compute_physical_levers(l0, ctx.profile, min_ext.distance_m, ref_distance_m=target),
                    driver=make_driver("external_boundary", "no_shorter_room_below_external_boundary", "Split doublets or relocate corridor away from neighbor.", "blocked"),
                )
            step_in = max(ctx.tol, min(0.45 * (min_ext.distance_m - ctx.min_probe), 0.35 * l0.full.radius_m))
            next_l = max(ctx.min_probe, min_ext.distance_m - step_in)
            win = _clamp_window(next_l, max(0.5 * ctx.tol, 0.15 * l0.full.radius_m), ctx.min_probe, min_ext.distance_m, ctx.q_grid)
            return ctx.emit_probe(
                next_l, win, None, "test_shorter_avoid_external_boundary",
                f"Failure at {min_ext.distance_m:g} m was caused by `external_boundary`; step INWARD instead of widening.",
                corridor_id=min_ext.corridor_id, lo_bound=ctx.min_probe, hi_bound=min_ext.distance_m,
                lo_open=False, hi_open=True, driver_origin="external_boundary",
            )
        shorter_from_ext = [lo for lo in ev.candidates_listed if lo.corridor_id == min_ext.corridor_id and lo.distance_m < min_ext.distance_m - EPS]
        if shorter_from_ext:
            pick = max(shorter_from_ext, key=lambda lo: lo.distance_m)
            return ctx.emit_probe(
                pick.distance_m, [round(shorter_from_ext[0].distance_m, 2), round(min_ext.distance_m, 2)],
                shorter_from_ext, "test_shorter_avoid_external_boundary",
                f"Thermal failure at {min_ext.distance_m:g} m was caused by `external_boundary`; step INWARD toward shorter options.",
                driver_origin="external_boundary",
            )
        unres_ext_sh = [lo for lo in ev.unresolved_in_scope if lo.corridor_id == min_ext.corridor_id and lo.distance_m < min_ext.distance_m - EPS]
        if unres_ext_sh:
            return ctx.emit_raw(
                "review_existing_runs",
                f"Shorter layout(s) {[lo.distance_m for lo in unres_ext_sh]} m below external_boundary failure ({min_ext.distance_m:g} m) are invalid or incomplete.",
                review=[lo.distance_m for lo in unres_ext_sh],
                driver=make_driver("data_gap", "unresolved_shorter_run", "Resolve invalid/incomplete run at review_m.", "incomplete"),
            )
        other_corr_ext = ev.viable_in_other_corridors(min_ext.corridor_id, ctx.monotone)
        if other_corr_ext:
            pick_oe = min(other_corr_ext, key=lambda lo: (abs(lo.distance_m - ctx.anchor), lo.distance_m))
            c_pool = [lo for lo in other_corr_ext if lo.corridor_id == pick_oe.corridor_id]
            return ctx.emit_probe(
                pick_oe.distance_m, [round(c_pool[0].distance_m, 2), round(c_pool[-1].distance_m, 2)],
                c_pool, "test_alternative_corridor",
                f"Corridor '{min_ext.corridor_id}' hit external_boundary at {min_ext.distance_m:g} m; switching to untested corridor '{pick_oe.corridor_id}'.",
                corridor_id=pick_oe.corridor_id, driver_origin="layout_geometry",
            )
        other_unres_ext = ev.viable_unresolved_in_other_corridors(min_ext.corridor_id, ctx.monotone)
        if other_unres_ext:
            return ctx.emit_raw(
                "review_existing_runs",
                f"Alternative corridor layout(s) {[lo.layout_id for lo in other_unres_ext]} are invalid or incomplete; resolve them before concluding.",
                review=sorted({lo.distance_m for lo in other_unres_ext}),
                driver=make_driver("data_gap", "unresolved_alternative_corridor_run", "Resolve invalid/incomplete run at review_m.", "incomplete"),
            )
        return ctx.emit_raw(
            "review_external_interference",
            f"No shorter listed option remains below external_boundary failure ({min_ext.distance_m:g} m).",
            review=[lo.distance_m for lo in ext_fails],
        )

    # 2. Alternative corridor at same distance (discrete mode)
    latest_fail = max(self_fails, key=lambda lo: lo.distance_m)
    if not ctx.continuous_mode:
        alt_same = [
            lo for lo in ev.candidates_listed
            if math.isclose(lo.distance_m, latest_fail.distance_m, abs_tol=EPS) and lo.corridor_id != latest_fail.corridor_id
        ]
        if alt_same:
            return ctx.emit_probe(
                alt_same[0].distance_m, [alt_same[0].distance_m, alt_same[0].distance_m],
                alt_same, "test_alternative_corridor",
                f"Corridor '{latest_fail.corridor_id}' failed thermally at {latest_fail.distance_m:g} m; "
                f"test alternative orientation '{alt_same[0].corridor_id}' at the same distance before widening.",
                driver_origin="layout_geometry",
            )

    if not ctx.monotone:
        return ctx.emit_raw(
            "confirm_next_variable",
            "Thermal failure recorded without assume_local_thermal_order=True; confirm widening spacing vs changing orientation/load.",
            review=[lo.distance_m for lo in ev.in_scope_fails],
        )

    active_cid = latest_fail.corridor_id
    ext_in_cid = [lo for lo in ext_fails if lo.corridor_id == active_cid]
    min_ext_lo = min(ext_in_cid, key=lambda lo: lo.distance_m, default=None)
    ext_ceiling = min_ext_lo.distance_m if min_ext_lo is not None else math.inf

    # 3. U-Shaped Pinched Interval: BOTH self_interference AND external_boundary exist
    if min_ext_lo is not None:
        if latest_fail.distance_m >= ext_ceiling - EPS:
            return ctx.emit_raw(
                "review_layout_or_operation",
                f"Self-interference failure ({latest_fail.distance_m:g} m) overlaps external neighbor boundary failure ({ext_ceiling:g} m); no feasible 1D window exists.",
                review=[latest_fail.distance_m, ext_ceiling],
                levers=compute_physical_levers(l0, ctx.profile, ext_ceiling, ref_distance_m=target),
                driver=make_driver("thermal", "u_shape_window_collapsed", "Split flow across smaller doublets or change corridor orientation.", "blocked"),
            )
        gap_u = ext_ceiling - latest_fail.distance_m
        m_self = ev.signed_margin_by_layout.get(latest_fail.layout_id)
        m_ext = ev.signed_margin_by_layout.get(min_ext_lo.layout_id)
        frac_u = max(0.25, min(0.75, abs(m_self) / (abs(m_self) + abs(m_ext)))) if (m_self is not None and m_ext is not None and (abs(m_self) + abs(m_ext)) > EPS) else 0.50
        l_valley = latest_fail.distance_m + frac_u * gap_u
        why_u = (
            f"Pinched U-shaped window between self-interference ({latest_fail.distance_m:g} m) and "
            f"external boundary ({ext_ceiling:g} m); probing interior valley target ({l_valley:.2f} m)."
        )
        if ctx.continuous_mode:
            if gap_u <= ctx.tol + EPS:
                return ctx.emit_raw(
                    "review_layout_or_operation",
                    f"U-shaped gap [{latest_fail.distance_m:g}, {ext_ceiling:g}] m ({gap_u:g} m) is narrower than step resolution ({ctx.tol:g} m) without a pass.",
                    review=[latest_fail.distance_m, ext_ceiling],
                    levers=compute_physical_levers(l0, ctx.profile, ext_ceiling, ref_distance_m=target),
                    driver=make_driver("thermal", "u_shape_window_exhausted", "Split doublets or change orientation.", "blocked"),
                )
            win_u = _clamp_window(l_valley, 0.15 * gap_u, latest_fail.distance_m + 0.10 * gap_u, ext_ceiling - 0.10 * gap_u, ctx.q_grid)
            return ctx.emit_probe(
                l_valley, win_u, None, "probe_ushape_valley", why_u,
                corridor_id=active_cid, lo_bound=latest_fail.distance_m, hi_bound=ext_ceiling,
                lo_open=True, hi_open=True, bracket=[latest_fail.distance_m, ext_ceiling], driver_origin="external_boundary",
            )
        u_pool = [lo for lo in ev.candidates_listed if lo.corridor_id == active_cid and latest_fail.distance_m + EPS < lo.distance_m < ext_ceiling - EPS]
        if not u_pool:
            unres_u = [lo for lo in ev.unresolved_in_scope if lo.corridor_id == active_cid and latest_fail.distance_m + EPS < lo.distance_m < ext_ceiling - EPS]
            if unres_u:
                return ctx.emit_raw(
                    "review_existing_runs",
                    f"Layout(s) {[lo.distance_m for lo in unres_u]} m inside U-shaped window ({latest_fail.distance_m:g} m, {ext_ceiling:g} m) are invalid or incomplete.",
                    review=[lo.distance_m for lo in unres_u],
                    driver=make_driver("data_gap", "unresolved_ushape_run", "Resolve invalid/incomplete run at review_m.", "incomplete"),
                )
            other_u = ev.viable_in_other_corridors(active_cid, ctx.monotone)
            if other_u:
                pick_ou = min(other_u, key=lambda lo: (abs(lo.distance_m - ctx.anchor), lo.distance_m))
                c_pool = [lo for lo in other_u if lo.corridor_id == pick_ou.corridor_id]
                return ctx.emit_probe(
                    pick_ou.distance_m, [round(c_pool[0].distance_m, 2), round(c_pool[-1].distance_m, 2)],
                    c_pool, "test_alternative_corridor",
                    f"U-shaped window in corridor '{active_cid}' exhausted; switching to untested corridor '{pick_ou.corridor_id}'.",
                    corridor_id=pick_ou.corridor_id, driver_origin="layout_geometry",
                )
            other_unres_u = ev.viable_unresolved_in_other_corridors(active_cid, ctx.monotone)
            if other_unres_u:
                return ctx.emit_raw(
                    "review_existing_runs",
                    f"Alternative corridor layout(s) {[lo.layout_id for lo in other_unres_u]} are invalid or incomplete; resolve them before ruling out layouts.",
                    review=sorted({lo.distance_m for lo in other_unres_u}),
                    driver=make_driver("data_gap", "unresolved_alternative_corridor_run", "Resolve invalid/incomplete run at review_m.", "incomplete"),
                )
            return ctx.emit_raw(
                "review_layout_or_operation",
                f"No untested listed layout exists inside U-shaped window ({latest_fail.distance_m:g} m, {ext_ceiling:g} m).",
                review=[latest_fail.distance_m, ext_ceiling],
                levers=compute_physical_levers(l0, ctx.profile, ext_ceiling, ref_distance_m=target),
                driver=make_driver("thermal", "u_shape_window_exhausted", "Add intermediate layout near valley or split doublets.", "blocked"),
            )
        return ctx.emit_probe(l_valley, [round(u_pool[0].distance_m, 2), round(u_pool[-1].distance_m, 2)], u_pool, "probe_ushape_valley", why_u, corridor_id=active_cid, driver_origin="external_boundary")

    # 4. Pure outward widening above `latest_fail`
    q_fails = [
        (lo.distance_m, ev.signed_margin_by_layout[lo.layout_id])
        for lo in self_fails
        if lo.corridor_id == active_cid and ev.signed_margin_by_layout.get(lo.layout_id) is not None
    ]

    if ctx.continuous_mode:
        if ctx.hard_cap is not None:
            cap_eps = 1e-4
            cap_checked = ev.has_checked_at(active_cid, ctx.hard_cap, cap_eps)
            cap_unresolved = ev.has_unresolved_at(active_cid, ctx.hard_cap, cap_eps)
            unres_above = [lo for lo in ev.unresolved_in_scope if lo.corridor_id == active_cid and lo.distance_m > latest_fail.distance_m + EPS]

            if latest_fail.distance_m >= ctx.hard_cap - cap_eps or (cap_checked and ctx.hard_cap - latest_fail.distance_m <= ctx.tol + EPS):
                if unres_above:
                    return ctx.emit_raw(
                        "review_existing_runs",
                        f"Wider spacing ({[lo.distance_m for lo in unres_above]} m) above failure ({latest_fail.distance_m:g} m) is invalid or incomplete; resolve it before concluding.",
                        review=[lo.distance_m for lo in unres_above],
                        driver=make_driver("data_gap", "unresolved_cap_run", "Fix solver convergence or complete check at review_m.", "incomplete"),
                    )
                return ctx.emit_raw(
                    "review_layout_or_operation",
                    f"Checked run at hard cap ({ctx.hard_cap:g} m) failed thermally (no wider room remains above {latest_fail.distance_m:g} m).",
                    review=[lo.distance_m for lo in ev.in_scope_fails],
                    levers=compute_physical_levers(l0, ctx.profile, ctx.hard_cap, ref_distance_m=target),
                    driver=make_driver("thermal", "no_wider_room_left", "Relax land cap, change orientation, or split doublets.", "blocked"),
                )
            if (cap_unresolved or unres_above) and (ctx.hard_cap - latest_fail.distance_m <= ctx.tol + EPS):
                rev_d = sorted({lo.distance_m for lo in unres_above} | ({ctx.hard_cap} if cap_unresolved else set()))
                return ctx.emit_raw(
                    "review_existing_runs",
                    f"Wider spacing / cap ({rev_d} m) above failure ({latest_fail.distance_m:g} m) has an invalid (non-convergent) or incomplete run; "
                    "resolve convergence before ruling out the parcel cap.",
                    review=rev_d,
                    driver=make_driver("data_gap", "unresolved_cap_run", "Fix solver convergence or complete check at review_m.", "incomplete"),
                )
            if (not cap_checked) and (not cap_unresolved) and (ctx.hard_cap - latest_fail.distance_m <= ctx.tol + EPS):
                win_c = _clamp_window(ctx.hard_cap, max(0.25 * (ctx.hard_cap - latest_fail.distance_m), 1e-3), latest_fail.distance_m, ctx.hard_cap, ctx.q_grid)
                return ctx.emit_probe(
                    ctx.hard_cap, win_c, None, "test_wider_at_cap",
                    f"Testing exact parcel cap ({ctx.hard_cap:g} m) above recorded failure ({latest_fail.distance_m:g} m) to obtain direct cap evidence.",
                    corridor_id=active_cid, lo_bound=latest_fail.distance_m, hi_bound=ctx.hard_cap,
                    lo_open=True, hi_open=False, exact_endpoint_target=True,
                )

        upper_closed = ctx.hard_cap if ctx.hard_cap is not None else math.inf
        if len(q_fails) >= 2:
            l_star, why_sec, flat_flag = _secant_extrapolate_target(q_fails, l0.full.radius_m)
            if flat_flag and why_sec is not None:
                return ctx.emit_raw(
                    "review_insensitive_spacing",
                    f"{why_sec} Widening spacing is not improving the thermal metric; check ambient drift, buoyancy, or heterogeneity.",
                    review=[d_f for d_f, _ in q_fails],
                    driver=make_driver("model_or_site", "zero_or_negative_spacing_sensitivity", "Check drift/orientation/buoyancy rather than widening further.", "anomaly"),
                )
            if l_star is not None and why_sec is not None:
                max_jump = latest_fail.distance_m + 2.0 * l0.full.radius_m
                next_l = max(latest_fail.distance_m + ctx.tol, min(l_star, max_jump, upper_closed))
                hi_w = min(upper_closed, next_l + 0.5 * l0.full.radius_m)
                win = _clamp_window(next_l, max(0.5 * ctx.tol, 0.15 * l0.full.radius_m), latest_fail.distance_m, hi_w, ctx.q_grid)
                return ctx.emit_probe(
                    next_l, win, None, "jump_wider_secant", why_sec,
                    corridor_id=active_cid, lo_bound=latest_fail.distance_m, hi_bound=hi_w, lo_open=True, hi_open=False,
                )
            if why_sec is not None and why_sec.startswith("minor_grid_jitter_smoothed"):
                ctx.open_advisories.append(why_sec)

        m_fail = ev.signed_margin_by_layout.get(latest_fail.layout_id)
        if m_fail is not None:
            if m_fail > -0.12:
                step_out = max(ctx.tol, 0.25 * l0.full.radius_m)
                act_n, why_n = "test_wider_near_limit", f"Failure at {latest_fail.distance_m:g} m has mild deficit ({m_fail:+.2f}); step outward gently."
            else:
                step_out = max(ctx.tol * 2.0, min(1.5 * l0.full.radius_m, (0.35 + 0.65 * abs(m_fail)) * l0.full.radius_m))
                act_n, why_n = "jump_wider_large_deficit", f"Failure at {latest_fail.distance_m:g} m has deficit ({m_fail:+.2f}); jump outward proportionally."
        else:
            c_fail_cnt = sum(1 for lo in self_fails if lo.corridor_id == active_cid)
            mult = 0.85 if c_fail_cnt >= 2 else 0.40
            step_out = max(ctx.tol, mult * l0.full.radius_m)
            act_n = "jump_wider_escalated" if c_fail_cnt >= 2 else "test_wider"
            why_n = f"Step outward above failure ({latest_fail.distance_m:g} m) in continuous mode."

        next_l = min(upper_closed, latest_fail.distance_m + step_out)
        if latest_fail.distance_m < ctx.anchor <= upper_closed and m_fail is None and sum(1 for lo in self_fails if lo.corridor_id == active_cid) == 1:
            next_l = ctx.anchor
        hi_w = min(upper_closed, next_l + 0.5 * step_out)
        win = _clamp_window(next_l, max(0.5 * ctx.tol, 0.15 * step_out), latest_fail.distance_m, hi_w, ctx.q_grid)
        d2l = f"signed_margin={m_fail:+.3f}" if m_fail is not None else None
        return ctx.emit_probe(
            next_l, win, None, act_n, why_n,
            corridor_id=active_cid, lo_bound=latest_fail.distance_m, hi_bound=hi_w, lo_open=True, hi_open=False, d2l=d2l,
        )

    # Discrete wider options in active corridor -> unresolved wider -> viable alternative corridors
    wider_opts = [lo for lo in ev.candidates_listed if lo.corridor_id == active_cid and lo.distance_m > latest_fail.distance_m + EPS]
    if not wider_opts:
        unresolved_wider = [lo for lo in ev.unresolved_in_scope if lo.corridor_id == active_cid and lo.distance_m > latest_fail.distance_m + EPS]
        if unresolved_wider:
            return ctx.emit_raw(
                "review_existing_runs",
                f"Wider layout(s) {[lo.distance_m for lo in unresolved_wider]} m above thermal failure ({latest_fail.distance_m:g} m) "
                "are invalid (non-convergent) or incomplete; resolve solver convergence/check before ruling out this corridor.",
                review=[lo.distance_m for lo in unresolved_wider],
                driver=make_driver("data_gap", "unresolved_wider_run", "Fix solver convergence or complete check at review_m.", "incomplete"),
            )
        other_corr = ev.viable_in_other_corridors(active_cid, ctx.monotone)
        if other_corr:
            pick = min(other_corr, key=lambda lo: (abs(lo.distance_m - ctx.anchor), lo.distance_m))
            c_pool = [lo for lo in other_corr if lo.corridor_id == pick.corridor_id]
            return ctx.emit_probe(
                pick.distance_m, [round(c_pool[0].distance_m, 2), round(c_pool[-1].distance_m, 2)],
                c_pool, "test_alternative_corridor",
                f"No wider option left in corridor '{active_cid}'; switching to untested corridor '{pick.corridor_id}'.",
                corridor_id=pick.corridor_id, driver_origin="layout_geometry",
            )
        other_corr_unres = ev.viable_unresolved_in_other_corridors(active_cid, ctx.monotone)
        if other_corr_unres:
            rev_d = sorted({lo.distance_m for lo in other_corr_unres})
            return ctx.emit_raw(
                "review_existing_runs",
                f"No wider option left in corridor '{active_cid}', and viable alternative corridor layout(s) "
                f"{[lo.layout_id for lo in other_corr_unres]} ({rev_d} m) are invalid (non-convergent) or incomplete; "
                "resolve open run(s) before changing layout or operation.",
                review=rev_d,
                driver=make_driver("data_gap", "unresolved_alternative_corridor_run", "Fix solver convergence or complete check at review_m.", "incomplete"),
            )
        return ctx.emit_raw(
            "review_layout_or_operation",
            "No wider listed trial remains above recorded thermal failure; review layout, orientation, or capacity.",
            review=[lo.distance_m for lo in ev.in_scope_fails],
            levers=compute_physical_levers(l0, ctx.profile, latest_fail.distance_m, ref_distance_m=target),
            driver=make_driver("thermal", "no_wider_option_left", "Add wider options, change orientation, or split doublets.", "blocked"),
        )

    if len(q_fails) >= 2:
        l_star, why_sec, flat_flag = _secant_extrapolate_target(q_fails, l0.full.radius_m)
        if flat_flag and why_sec is not None:
            return ctx.emit_raw(
                "review_insensitive_spacing",
                f"{why_sec} Widening spacing is not improving the thermal metric; check ambient drift, buoyancy, or heterogeneity.",
                review=[d_f for d_f, _ in q_fails],
                driver=make_driver("model_or_site", "zero_or_negative_spacing_sensitivity", "Check drift/orientation/buoyancy rather than widening further.", "anomaly"),
            )
        if l_star is not None and why_sec is not None:
            if ctx.goal == "first_acceptable":
                above = [lo for lo in wider_opts if lo.distance_m >= l_star - EPS]
                pick = above[0] if above else wider_opts[-1]
            else:
                pick = min(wider_opts, key=lambda lo: abs(lo.distance_m - l_star))
            win = _clamp_window(l_star, max(ctx.tol, 0.15 * l0.full.radius_m), wider_opts[0].distance_m, wider_opts[-1].distance_m, ctx.q_grid)
            return ctx.emit_probe(pick.distance_m, win, wider_opts, "jump_wider_secant", why_sec)
        if why_sec is not None and why_sec.startswith("minor_grid_jitter_smoothed"):
            ctx.open_advisories.append(why_sec)

    m_fail = ev.signed_margin_by_layout.get(latest_fail.layout_id)
    if m_fail is not None:
        if m_fail > -0.12:
            pick = wider_opts[0]
            return ctx.emit_probe(
                pick.distance_m, [round(pick.distance_m, 2), round(wider_opts[min(1, len(wider_opts)-1)].distance_m, 2)],
                wider_opts, "test_wider_near_limit",
                f"Failure at {latest_fail.distance_m:g} m has mild deficit ({m_fail:+.2f}); step outward by one option.",
                d2l=f"signed_margin={m_fail:+.3f}",
            )
        if m_fail <= -0.25:
            idx = min((3 * len(wider_opts)) // 4, len(wider_opts) - 1) if ctx.goal == "first_acceptable" else len(wider_opts) // 2
            pick = wider_opts[idx]
            return ctx.emit_probe(
                pick.distance_m, [round(wider_opts[0].distance_m, 2), round(wider_opts[-1].distance_m, 2)],
                wider_opts, "jump_wider_large_deficit",
                f"Failure at {latest_fail.distance_m:g} m has large deficit ({m_fail:+.2f}); abandon optimistic anchor and jump across wider options.",
                d2l=f"signed_margin={m_fail:+.3f}",
            )

    c_fail_cnt = sum(1 for lo in self_fails if lo.corridor_id == active_cid)
    if c_fail_cnt >= 2:
        idx = min((2 * len(wider_opts)) // 3, len(wider_opts) - 1) if ctx.goal == "first_acceptable" else len(wider_opts) // 2
        pick = wider_opts[idx]
        return ctx.emit_probe(
            pick.distance_m, [round(wider_opts[0].distance_m, 2), round(wider_opts[-1].distance_m, 2)],
            wider_opts, "jump_wider_escalated",
            f"{c_fail_cnt} thermal failures recorded in corridor '{active_cid}'; escalate to bracketing jump.",
        )

    pick = min(wider_opts, key=lambda lo: (abs(lo.distance_m - ctx.anchor), -lo.distance_m)) if latest_fail.distance_m < ctx.anchor else wider_opts[0]
    return ctx.emit_probe(
        pick.distance_m, [round(wider_opts[0].distance_m, 2), round(wider_opts[-1].distance_m, 2)],
        wider_opts, "test_wider",
        "Try next wider listed layout above the recorded failure.",
    )


# =============================================================================
# 8. STAGE 3 COMPARISON TABLE & COMPACT BCOS ORCHESTRATOR advise()
# =============================================================================
def _classify_secondary_batch_role(
    d2: float,
    p_dist: float,
    c2: str,
    p_cid: str,
    is_cold_start: bool,
    has_bracket: bool,
    has_best: bool,
    has_ext_fail: bool,
) -> str:
    """Assigns a strictly truthful geometric role label based on actual `(d2, c2)` relative to `(p_dist, p_cid)`."""
    if c2 != p_cid:
        return "parallel_alternative_corridor"
    if has_bracket:
        return "bracket_trisection_complement"
    if is_cold_start:
        return "cold_start_wider_hedge" if d2 > p_dist else "cold_start_shorter_probe"
    if has_best:
        return "inward_deeper_probe" if d2 < p_dist else "intermediate_interval_probe"
    if has_ext_fail:
        return "ushape_interior_complement"
    return "outward_wider_hedge" if d2 > p_dist else "intermediate_interval_probe"


def _build_batch_plan(
    ctx: SearchContext,
    primary_res: Dict[str, Any],
    batch_size: int,
) -> Dict[str, Any]:
    """
    Post-processes the primary Stage-2 recommendation to attach an orthogonal `batch_plan` (up to `batch_size` slots).
    - `next_distance_m` (Slot 1) is NEVER altered, preserving 100% single-step parity.
    - Slot 2 is emitted ONLY when `batch_size == 2`, `next_distance_m` is active, NOT in 1-probe hydraulic relief,
      AND Slot 2 carries genuine expected decision value for `ctx.goal` (e.g. under `monotone=True` and
      `goal in ('first_acceptable', 'meet_spacing_goal')`, a shorter same-corridor probe below a cap probe
      has zero decision value whether the cap passes or fails, so no wasteful second run is queued!).
    """
    p_dist = primary_res.get("next_distance_m")
    if p_dist is None:
        return dict(
            primary_res,
            batch_size=batch_size,
            batch_plan=[],
            secondary_distance_m=None,
            secondary_layout_id=None,
            secondary_corridor_id=None,
        )

    p_lid = primary_res.get("next_layout_id")
    p_cid = primary_res.get("next_corridor_id") or "default"
    p_sp = classify_spacing(ctx.l0, ctx.gates, p_dist, ctx.profile)
    slot1 = {
        "slot": 1,
        "role": "primary_probe",
        "distance_m": p_dist,
        "layout_id": p_lid,
        "corridor_id": p_cid,
        "spacing_status": p_sp,
        "is_diagnostic_below_policy_floor": (p_sp == "too_close"),
    }

    drv_origin = (primary_res.get("decision_driver") or {}).get("origin") or ""
    is_hyd_relief = (
        primary_res.get("action") == "probe_shorter_for_hydraulic_relief"
        or drv_origin == "hydraulic_relief"
        or "search_step=probe_shorter_for_hydraulic_relief" in (primary_res.get("reason") or "")
    )
    if batch_size < 2 or is_hyd_relief:
        return dict(
            primary_res,
            batch_size=batch_size,
            batch_plan=[slot1],
            secondary_distance_m=None,
            secondary_layout_id=None,
            secondary_corridor_id=None,
        )

    ev, l0, gates = ctx.ev, ctx.l0, ctx.gates
    bracket = primary_res.get("tested_thermal_transition_m")
    has_bracket = bool(bracket is not None and len(bracket) == 2)
    is_cold_start = (not ev.records)
    shorter_same_corridor_valuable = (ctx.goal == "shortest_listed") or (not ctx.monotone)
    slot2: Optional[Dict[str, Any]] = None

    if not ctx.continuous_mode:
        if is_cold_start:
            other_c = [lo for lo in ctx.eligible if lo.corridor_id != p_cid]
            same_c = [lo for lo in ctx.eligible if lo.corridor_id == p_cid and lo.layout_id != p_lid and abs(lo.distance_m - p_dist) >= ctx.tol - EPS]
        else:
            other_c = [lo for lo in ev.viable_in_other_corridors(p_cid, ctx.monotone) if lo.layout_id != p_lid]
            same_c = [
                lo for lo in ev.viable_in_corridor(p_cid, ctx.monotone, ev.candidates_listed)
                if lo.layout_id != p_lid and abs(lo.distance_m - p_dist) >= ctx.tol - EPS
            ]

        has_ext_c = any(lo.corridor_id == p_cid and ev.fail_cause_by_layout.get(lo.layout_id) == "external_boundary" for lo in ev.in_scope_fails)
        chosen2: Optional[LayoutOption] = None

        if other_c:
            ref_d = p_dist if (ev.in_scope_fails or ctx.goal == "meet_spacing_goal") else ctx.anchor
            above_f = [lo for lo in other_c if classify_spacing(l0, gates, lo.distance_m, ctx.profile) != "too_close"]
            pool_o = above_f if above_f else other_c
            chosen2 = min(pool_o, key=lambda lo: (abs(lo.distance_m - ref_d), -lo.distance_m, lo.corridor_id, lo.layout_id))
        elif same_c:
            if has_bracket:
                assert bracket is not None
                b_lo, b_hi = bracket[0], bracket[1]
                in_br = [lo for lo in same_c if b_lo + EPS < lo.distance_m < b_hi - EPS]
                if in_br:
                    t2 = (0.5 * (b_lo + p_dist)) if (p_dist - b_lo >= b_hi - p_dist) else (0.5 * (p_dist + b_hi))
                    chosen2 = min(in_br, key=lambda lo: (abs(lo.distance_m - t2), lo.distance_m))
            elif is_cold_start:
                above_f = [lo for lo in same_c if classify_spacing(l0, gates, lo.distance_m, ctx.profile) != "too_close"]
                pool_s = above_f if above_f else same_c
                if not shorter_same_corridor_valuable:
                    pool_s = [lo for lo in pool_s if lo.distance_m > p_dist + EPS]
                if pool_s:
                    t2 = gates.policy_wider_m if p_dist < gates.policy_wider_m - 0.5 * ctx.tol else gates.policy_floor_m
                    chosen2 = min(pool_s, key=lambda lo: (abs(lo.distance_m - t2), -lo.distance_m))
            elif ev.best is not None:
                best_d = ev.best.distance_m
                in_sh = [lo for lo in same_c if lo.distance_m < best_d - EPS]
                if in_sh:
                    t2 = 0.5 * (p_dist + best_d) if (best_d - p_dist >= 2.0 * ctx.tol) else (p_dist - max(ctx.tol, 0.25 * l0.full.radius_m))
                    chosen2 = min(in_sh, key=lambda lo: (abs(lo.distance_m - t2), lo.distance_m))
            else:
                pool_out = same_c if (shorter_same_corridor_valuable or has_ext_c) else [lo for lo in same_c if lo.distance_m > p_dist + EPS]
                if pool_out:
                    wider_only = [lo for lo in pool_out if lo.distance_m > p_dist + EPS]
                    if wider_only:
                        t2 = p_dist + max(ctx.tol, 0.50 * l0.full.radius_m)
                        chosen2 = min(wider_only, key=lambda lo: (abs(lo.distance_m - t2), -lo.distance_m))
                    else:
                        t2 = 0.5 * (pool_out[0].distance_m + p_dist)
                        chosen2 = min(pool_out, key=lambda lo: (abs(lo.distance_m - t2), -lo.distance_m))

        if chosen2 is not None:
            role2 = _classify_secondary_batch_role(
                chosen2.distance_m, p_dist, chosen2.corridor_id, p_cid,
                is_cold_start, has_bracket, (ev.best is not None), has_ext_c,
            )
            sp2 = classify_spacing(l0, gates, chosen2.distance_m, ctx.profile)
            slot2 = {
                "slot": 2,
                "role": role2,
                "distance_m": chosen2.distance_m,
                "layout_id": chosen2.layout_id,
                "corridor_id": chosen2.corridor_id,
                "spacing_status": sp2,
                "is_diagnostic_below_policy_floor": (sp2 == "too_close"),
            }
    else:
        tested_c = sorted({lo.distance_m for lo in ev.all_tested_options if lo.corridor_id == p_cid})
        avoid_c = sorted(set(tested_c) | {p_dist})
        lo_b = ctx.min_phys_well_sep
        hi_b = ctx.hard_cap if ctx.hard_cap is not None else max(p_dist * 1.60, gates.policy_wider_m * 1.50)
        lo_open, hi_open = False, False
        target2: Optional[float] = None
        has_ext_c = any(lo.corridor_id == p_cid and ev.fail_cause_by_layout.get(lo.layout_id) == "external_boundary" for lo in ev.in_scope_fails)

        if is_cold_start:
            lo_b = min(max(ctx.min_phys_well_sep, 0.5 * gates.policy_floor_m), hi_b)
            hi_b = ctx.hard_cap if ctx.hard_cap is not None else max(gates.policy_wider_m, p_dist * 1.30)
            if hi_b - p_dist >= ctx.tol - EPS:
                target2 = min(hi_b, max(gates.policy_wider_m, p_dist + max(ctx.tol, 0.35 * l0.full.radius_m)))
            elif shorter_same_corridor_valuable and (p_dist - lo_b >= ctx.tol - EPS):
                target2 = max(lo_b, min(gates.policy_floor_m, p_dist - max(ctx.tol, 0.30 * l0.full.radius_m)))
        elif has_bracket:
            assert bracket is not None
            lo_b = max(ctx.min_phys_well_sep, bracket[0])
            hi_b = min(bracket[1], ctx.hard_cap) if ctx.hard_cap is not None else bracket[1]
            lo_open, hi_open = True, True
            g_l, g_r = p_dist - lo_b, hi_b - p_dist
            if max(g_l, g_r) >= 2.0 * ctx.tol - EPS:
                target2 = (0.5 * (lo_b + p_dist)) if g_l >= g_r else (0.5 * (p_dist + hi_b))
        elif ev.best is not None:
            best_d = ev.best.distance_m
            lower_hf = [lo.distance_m for lo in ev.in_scope_hfails if lo.corridor_id == p_cid and lo.distance_m < best_d - EPS]
            lo_b = max(ctx.min_probe, max(lower_hf, default=0.0))
            hi_b = best_d
            lo_open = len(lower_hf) > 0 and max(lower_hf) >= ctx.min_probe - EPS
            hi_open = True
            if best_d - p_dist >= 2.0 * ctx.tol - EPS:
                target2 = 0.5 * (p_dist + best_d)
            elif p_dist - lo_b >= 1.5 * ctx.tol - EPS:
                target2 = max(lo_b, p_dist - max(ctx.tol, 0.25 * l0.full.radius_m))
        else:
            self_f = [lo.distance_m for lo in ev.in_scope_fails if lo.corridor_id == p_cid and ev.fail_cause_by_layout.get(lo.layout_id) != "external_boundary"]
            ext_f = [lo.distance_m for lo in ev.in_scope_fails if lo.corridor_id == p_cid and ev.fail_cause_by_layout.get(lo.layout_id) == "external_boundary"]
            lo_b = max(ctx.min_probe, max(self_f, default=ctx.min_phys_well_sep))
            hi_cap = ctx.hard_cap if ctx.hard_cap is not None else max(p_dist * 1.60, gates.policy_wider_m * 1.50)
            hi_b = min(hi_cap, min(ext_f)) if ext_f else hi_cap
            lo_open = len(self_f) > 0
            hi_open = len(ext_f) > 0 and (ctx.hard_cap is None or min(ext_f) <= ctx.hard_cap + EPS)
            if hi_b - p_dist >= ctx.tol - EPS:
                target2 = (0.5 * (p_dist + hi_b)) if ext_f else min(hi_b, p_dist + max(ctx.tol, 0.45 * l0.full.radius_m))
            elif (shorter_same_corridor_valuable or has_ext_c) and (p_dist - lo_b >= 2.0 * ctx.tol - EPS):
                target2 = 0.5 * (lo_b + p_dist)
            if not (shorter_same_corridor_valuable or has_ext_c):
                # Enforce strictly wider than primary probe (`d2 > p_dist`) when shorter probe has zero value!
                lo_b = max(lo_b, p_dist)
                lo_open = True

        if target2 is not None and hi_b > lo_b + EPS:
            d2_cand: Optional[float] = None
            if ctx.grid_step is not None:
                gs = ctx.grid_step
                k_min = (math.floor(lo_b / gs + 1e-9) + 1) if lo_open else math.ceil(lo_b / gs - 1e-9)
                k_min = max(k_min, math.ceil((ctx.min_phys_well_sep - EPS) / gs))
                k_max = (math.ceil(hi_b / gs - 1e-9) - 1) if hi_open else math.floor(hi_b / gs + 1e-9)
                g_nodes = [
                    round(k * gs, 6)
                    for k in range(k_min, k_max + 1)
                    if abs(k * gs - p_dist) >= ctx.tol - EPS
                    and all(abs(k * gs - td) > max(1e-5, 0.05 * gs) for td in avoid_c)
                ]
                if g_nodes:
                    d2_cand = min(g_nodes, key=lambda gx: (abs(gx - target2), gx))
            else:
                gap_b = hi_b - lo_b
                eff_lo = lo_b + (min(0.20 * ctx.tol, 0.25 * gap_b) if lo_open else 0.0)
                eff_hi = hi_b - (min(0.20 * ctx.tol, 0.25 * gap_b) if hi_open else 0.0)
                if eff_hi >= eff_lo + EPS:
                    q2 = quantize_in_bounds(target2, ctx.q_grid, eff_lo, eff_hi)
                    dup_tol = max(1e-5, 0.05 * ctx.tol)
                    if abs(q2 - p_dist) >= ctx.tol - EPS and all(abs(q2 - td) > dup_tol for td in tested_c):
                        d2_cand = q2

            if d2_cand is not None:
                role2 = _classify_secondary_batch_role(
                    d2_cand, p_dist, p_cid, p_cid,
                    is_cold_start, has_bracket, (ev.best is not None), has_ext_c,
                )
                sp2 = classify_spacing(l0, gates, d2_cand, ctx.profile)
                slot2 = {
                    "slot": 2,
                    "role": role2,
                    "distance_m": d2_cand,
                    "layout_id": None,
                    "corridor_id": p_cid,
                    "spacing_status": sp2,
                    "is_diagnostic_below_policy_floor": (sp2 == "too_close"),
                }

    if slot2 is None:
        return dict(
            primary_res,
            batch_size=batch_size,
            batch_plan=[slot1],
            secondary_distance_m=None,
            secondary_layout_id=None,
            secondary_corridor_id=None,
        )

    extra_adv = list(primary_res.get("open_advisories") or [])
    if slot2["is_diagnostic_below_policy_floor"]:
        adv_s2 = f"secondary_batch_probe_below_1d_policy_floor({slot2['distance_m']:g}m<{gates.policy_floor_m:.2f}m)"
        if adv_s2 not in extra_adv:
            extra_adv.append(adv_s2)

    return dict(
        primary_res,
        batch_size=batch_size,
        batch_plan=[slot1, slot2],
        secondary_distance_m=slot2["distance_m"],
        secondary_layout_id=slot2["layout_id"],
        secondary_corridor_id=slot2["corridor_id"],
        open_advisories=extra_adv,
    )


def _build_stage3_table(
    l0: L0Core,
    gates: L2Gates,
    profile: str,
    candidate_entries: List[Tuple[LayoutOption, List[str]]],
    ev: EvidenceLedger,
    land_max_m: Optional[float],
) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    ref_m = gates.policy_floor_m
    for lo, labels in sorted(candidate_entries, key=lambda item: (item[0].distance_m, item[0].corridor_id, item[0].layout_id)):
        d = lo.distance_m
        ratio_full = d / l0.full.radius_m
        ratio_scr = d / l0.screen_only.radius_m if l0.screen_only else None
        p_full = compute_l1_proxy(l0, l0.full, ratio_full, is_screen_only=False)
        p_scr = compute_l1_proxy(l0, l0.screen_only, ratio_scr, is_screen_only=True) if (l0.screen_only and ratio_scr is not None) else None
        band_full = compute_l2_screening_band(l0, p_full, is_screen_only=False)[0] if p_full else None
        band_scr = compute_l2_screening_band(l0, p_scr, is_screen_only=True)[0] if p_scr else None

        dh_est = l0.hydraulic.estimate_drawdown_m(d) if l0.hydraulic.active else None
        dh_ratio = (dh_est / l0.hydraulic.drawdown_limit_m) if (dh_est is not None and l0.hydraulic.drawdown_limit_m) else None

        run_summary = "untested"
        if lo.layout_id in ev.records:
            full_pass, t_pass, t_fail, h_fail = ev.metrics[lo.layout_id]
            if lo.layout_id in ev.conflict_ids:
                run_summary = "conflict"
            elif full_pass:
                run_summary = "pass"
            elif t_fail and h_fail:
                run_summary = "fail(thermal+hydraulic)"
            elif t_fail:
                fc = ev.fail_cause_by_layout.get(lo.layout_id, "unknown")
                run_summary = f"fail(thermal:{fc})" if fc != "unknown" else "fail(thermal)"
            elif t_pass and h_fail:
                run_summary = "fail(hydraulic_only,thermal_pass)"
            elif h_fail:
                run_summary = "fail(hydraulic)"
            elif t_pass:
                run_summary = "partial(thermal_pass,hyd_unknown)"
            elif any(r.quality == "invalid" for r in ev.records[lo.layout_id]):
                run_summary = "invalid(non_convergent)"
            else:
                run_summary = "unresolved"

        sm = ev.signed_margin_by_layout.get(lo.layout_id)
        rows.append({
            "layout_id": lo.layout_id,
            "corridor_id": lo.corridor_id,
            "distance_m": d,
            "labels": labels,
            "ratio_full": round(ratio_full, 2),
            "ratio_screen_only": round(ratio_scr, 2) if ratio_scr is not None else None,
            "spacing_status": classify_spacing(l0, gates, d, profile),
            "eta_proxy_full": round(p_full.eta, 2) if p_full else None,
            "heuristic_band_full": band_full,
            "eta_proxy_screen_only": round(p_scr.eta, 2) if p_scr else None,
            "heuristic_band_screen_only": band_scr,
            "thiem_drawdown_est_m": round(dh_est, 2) if dh_est is not None else None,
            "thiem_drawdown_ratio": round(dh_ratio, 2) if dh_ratio is not None else None,
            "within_land_max": None if land_max_m is None else (d <= land_max_m + EPS),
            "pipe_delta_vs_floor_m": round(d - ref_m, 2),
            "run_evidence": run_summary,
            "metric_value": ev.metric_value_by_layout.get(lo.layout_id),
            "signed_margin": round(sm, 3) if sm is not None else None,
            "drawdown_m": ev.drawdown_by_layout.get(lo.layout_id),
            "hydraulic_margin": round(ev.hydraulic_margin_by_layout[lo.layout_id], 3) if ev.hydraulic_margin_by_layout.get(lo.layout_id) is not None else None,
        })
    return rows


def advise(d: Dict[str, Any]) -> Dict[str, Any]:
    if not isinstance(d, dict):
        raise ValueError("Expected a JSON object")

    goal = d.get("goal") or "first_acceptable"
    profile = d.get("profile") or "balanced"
    start_bias = d.get("start_bias") or "neutral"
    if not isinstance(goal, str) or not isinstance(profile, str) or goal not in GOALS or profile not in POLICY:
        raise ValueError("Unknown goal or profile")
    if not isinstance(start_bias, str) or start_bias not in START_BIASES:
        raise ValueError(f"Unknown start_bias '{start_bias}'; expected one of {START_BIASES}")

    desired = opt_num(d, "decision_max_m")
    if (desired is not None) != (goal == "meet_spacing_goal"):
        raise ValueError("decision_max_m is required only for meet_spacing_goal")

    land = opt_num(d, "land_max_m")
    preferred = opt_num(d, "preferred_m")
    preferred_id = opt_text(d, "preferred_layout_id")

    monotone = d.get("assume_local_thermal_order", False)
    strict_comp = d.get("strict_comparability", False)
    override_1d_risk = d.get("override_1d_risk_gates_with_3d_solver", False)
    reeval_raw = d.get("reevaluate_raw_on_policy_change", False)
    for b_name, b_val in (
        ("assume_local_thermal_order", monotone),
        ("strict_comparability", strict_comp),
        ("override_1d_risk_gates_with_3d_solver", override_1d_risk),
        ("reevaluate_raw_on_policy_change", reeval_raw),
    ):
        if type(b_val) is not bool:
            raise ValueError(f"{b_name} must be boolean")

    batch_size_raw = d.get("batch_size", 1)
    if batch_size_raw is None:
        batch_size = 1
    elif type(batch_size_raw) is int and 1 <= batch_size_raw <= 2:
        batch_size = batch_size_raw
    else:
        raise ValueError("batch_size must be an integer in [1, 2]")

    grid_step = opt_num(d, "grid_step_m", 0.01, 1e5)
    baseline_phys_fp = opt_text(d, "baseline_physics_fingerprint")
    baseline_crit_fp = opt_text(d, "baseline_criteria_fingerprint")
    baseline_fp = opt_text(d, "baseline_context_fingerprint")
    series = opt_text(d, "series_id")
    criteria = opt_text(d, "criteria")
    model_version = opt_text(d, "model_version")
    horizon_years = opt_num(d, "horizon_years", 0.1, 200.0)

    # --- L0 -> L1 -> L2 (100% pure, independent of Stage-2 mode, override flags & run history) ---
    l0 = compute_l0(d)
    metric_spec = parse_metric_spec(d, l0)
    gates = evaluate_l2_gates(l0, profile)
    missing_voi = compute_missing_input_voi(l0, gates, profile)
    floor, target, wider = gates.policy_floor_m, gates.policy_target_m, gates.policy_wider_m
    anchor = _select_cold_start_anchor(gates, start_bias)
    phys_fp, crit_fp, thresh_fp, pol_fp, ctx_fp = compute_fingerprints(l0, criteria, metric_spec, model_version, horizon_years)

    all_layouts, has_explicit_ids = parse_layouts(d)
    continuous_mode = (len(all_layouts) == 0)

    min_phys_well_sep = 4.0 * l0.well_radius_m
    min_probe = max(min_phys_well_sep, 0.35 * l0.full.radius_m)

    tol_in = opt_num(d, "meaningful_step_m", 1e-4, 1e7)
    stage2_assumptions: List[str] = []
    if tol_in is not None:
        tol = tol_in
        if continuous_mode and grid_step is not None and tol < grid_step - EPS:
            tol = grid_step
            stage2_assumptions.append(f"meaningful_step_clamped_to_grid_step_m({grid_step:g}_m)")
    elif continuous_mode:
        raw_tol = max(2.0 * l0.well_radius_m, 0.10 * l0.full.radius_m)
        if grid_step is not None:
            tol = max(grid_step, math.ceil((raw_tol - EPS) / grid_step) * grid_step)
            stage2_assumptions.append(f"continuous_step_aligned_to_grid_step_m({tol:g}_m,step={grid_step:g}_m)")
        else:
            q_t = adaptive_quant_grid(raw_tol)
            tol = quantize_in_bounds(raw_tol, q_t, 2.0 * l0.well_radius_m, 1e9)
            stage2_assumptions.append(f"continuous_step_default_0.10_R_full({tol:g}_m)")
    else:
        tol = 1.0

    q_grid = grid_step if (continuous_mode and grid_step is not None) else adaptive_quant_grid(tol)

    too_narrow_well_sep = [lo for lo in all_layouts if lo.distance_m < min_phys_well_sep - EPS]
    blocked = [lo for lo in all_layouts if land is not None and lo.distance_m > land + EPS]
    feasible = [lo for lo in all_layouts if (lo not in blocked) and (lo not in too_narrow_well_sep)]
    eligible = [lo for lo in feasible if desired is None or lo.distance_m <= desired + EPS]
    outside_goal = [lo for lo in feasible if lo not in eligible]

    hist = opt_list(d, "runs")
    ev = build_evidence_ledger(
        hist, l0, metric_spec, series, criteria, model_version, horizon_years,
        phys_fp, crit_fp, ctx_fp, baseline_phys_fp, baseline_crit_fp, baseline_fp,
        eligible, all_layouts, has_explicit_ids, min_phys_well_sep, land, desired, tol, strict_comp, reeval_raw,
    )

    hard_cap = min((x for x in (land, desired) if x is not None), default=None)
    cold_shortlist: List[Tuple[str, float]] = []
    for lbl, dist_val in (("policy_floor", floor), ("policy_target", target), ("wider_test", wider)):
        if 0.001 <= dist_val <= 1e7 and (hard_cap is None or dist_val <= hard_cap + EPS):
            cold_shortlist.append((lbl, dist_val))
    if hard_cap is not None and hard_cap <= wider + EPS:
        if not any(math.isclose(v, hard_cap, abs_tol=1e-6) for _, v in cold_shortlist):
            cold_shortlist.append(("constraint_cap", hard_cap))
    cold_shortlist.sort(key=lambda item: item[1])

    cand_entries: Dict[str, Tuple[LayoutOption, List[str]]] = {}
    if all_layouts:
        for lo in all_layouts:
            cand_entries[lo.layout_id] = (lo, ["layout_option"])
        for lo in ev.all_tested_options:
            if lo.layout_id not in cand_entries:
                cand_entries[lo.layout_id] = (lo, ["engineer_initiated_run"])
    else:
        for lbl, x in cold_shortlist:
            lid = f"shortlist:{lbl}"
            cand_entries[lid] = (LayoutOption(lid, "default", x, False), [lbl])
        if preferred is not None:
            cand_entries[f"preferred:{preferred:g}"] = (LayoutOption(f"preferred:{preferred:g}", "default", preferred, False), ["preferred"])
        for lo in ev.all_tested_options:
            if lo.layout_id not in cand_entries:
                cand_entries[lo.layout_id] = (lo, ["tested_run"])

    stage3 = _build_stage3_table(l0, gates, profile, list(cand_entries.values()), ev, land)

    target_d = gates.policy_target_m
    t_ratio_full = target_d / l0.full.radius_m
    t_l1_full = compute_l1_proxy(l0, l0.full, t_ratio_full, is_screen_only=False)
    t_l1_scr = (
        compute_l1_proxy(l0, l0.screen_only, target_d / l0.screen_only.radius_m, is_screen_only=True)
        if l0.screen_only else None
    )
    if t_l1_full is not None:
        t_band_full, t_cond = compute_l2_screening_band(l0, t_l1_full, is_screen_only=False)
        t_band_scr = compute_l2_screening_band(l0, t_l1_scr, is_screen_only=True)[0] if t_l1_scr else None
        l1_summary: Optional[Dict[str, Any]] = {
            "evaluated_at_distance_m": target_d,
            "ratio_full": round(t_ratio_full, 2),
            "ratio_screen_only": round(target_d / l0.screen_only.radius_m, 2) if l0.screen_only else None,
            "eta_proxy_full": round(t_l1_full.eta, 2),
            "heuristic_band_full": t_band_full,
            "eta_proxy_screen_only": round(t_l1_scr.eta, 2) if t_l1_scr else None,
            "heuristic_band_screen_only": t_band_scr,
            "conditional_assumptions": list(t_cond),
        }
    else:
        l1_summary = None

    open_advisories = list(gates.advisory_alerts)
    if ev.unstamped_comparability_count > 0:
        open_advisories.append(
            f"comparability_not_fully_stamped_on_{ev.unstamped_comparability_count}_runs_verified_by_series_id_only"
        )
    if ev.non_comparable_runs:
        open_advisories.append(f"{len(ev.non_comparable_runs)}_historical_runs_excluded_as_non_comparable")
    if ev.rethresholdable_quarantined_count > 0:
        open_advisories.append(
            f"{ev.rethresholdable_quarantined_count}_quarantined_runs_share_physics_fingerprint_can_reevaluate_from_raw"
        )
    if ev.rethresholded_runs_count > 0:
        open_advisories.append(
            f"{ev.rethresholded_runs_count}_runs_rethresholded_from_raw_metrics_under_matching_physics_fingerprint"
        )
    if ev.below_min_well_sep_options:
        open_advisories.append(
            f"{len(ev.below_min_well_sep_options)}_runs_excluded_below_physical_well_separation({min_phys_well_sep:g}m)"
        )

    # Root Two-Tier L2 Gate Governance (NO Stage-2 hardcoded gate name lists!)
    has_envelope_veto = len(gates.envelope_vetoes) > 0
    has_risk_gate = len(gates.screening_risk_gates) > 0
    risk_override_active = bool((not has_envelope_veto) and has_risk_gate and override_1d_risk)
    if risk_override_active:
        stage2_assumptions.append("user_asserted_3d_override_for_1d_screening_risk_gates")
        open_advisories.append(
            f"user_asserted_3d_override_active_not_solver_verified({','.join(gates.screening_risk_gates)})"
        )

    is_hard_blocked = has_envelope_veto or (has_risk_gate and not override_1d_risk)
    valid_best_m = None if (is_hard_blocked or ev.best is None) else ev.best.distance_m
    valid_best_lid = None if (is_hard_blocked or ev.best is None) else ev.best.layout_id
    valid_best_sv_m = None if (is_hard_blocked or ev.best_stamp_verified is None) else ev.best_stamp_verified.distance_m
    valid_best_cu_m = None if (is_hard_blocked or ev.best_conditional_unstamped is None) else ev.best_conditional_unstamped.distance_m
    ooe_reported_pass_m = ev.best.distance_m if (is_hard_blocked and ev.best is not None) else None

    open_review_dists = sorted({lo.distance_m for lo in ev.unresolved_in_scope})
    open_review_ids = [lo.layout_id for lo in ev.unresolved_in_scope]

    user_assertions_list: List[str] = []
    if monotone:
        user_assertions_list.append("assume_local_thermal_order")
    if override_1d_risk:
        user_assertions_list.append("override_1d_risk_gates_with_3d_solver")
    if ev.unstamped_comparability_count > 0:
        user_assertions_list.append(f"series_id_comparability_assumed_on_{ev.unstamped_comparability_count}_unstamped_runs")

    base = {
        "version": "5.4-bcos",
        "search_mode": "continuous" if continuous_mode else "discrete_listed",
        "meaningful_step_m": tol,
        "grid_step_m": grid_step,
        "batch_size": batch_size,
        "min_physical_well_separation_m": round(min_phys_well_sep, 4),
        "override_1d_risk_gates_with_3d_solver": override_1d_risk,
        "reevaluate_raw_on_policy_change": reeval_raw,
        "stage2_assumptions": stage2_assumptions,
        "goal": goal,
        "profile": profile,
        "start_bias": start_bias,
        "comparability": {
            "series_id": series,
            "physics_fingerprint": phys_fp,
            "criteria_fingerprint": crit_fp,
            "threshold_fingerprint": thresh_fp,
            "policy_fingerprint": pol_fp,
            "context_fingerprint": ctx_fp,
            "baseline_physics_fingerprint": baseline_phys_fp,
            "baseline_criteria_fingerprint": baseline_crit_fp,
            "baseline_context_fingerprint": baseline_fp,
            "model_version": model_version,
            "horizon_years": horizon_years,
            "metric_spec": None if metric_spec is None else {
                "name": metric_spec.name, "unit": metric_spec.unit,
                "limit": metric_spec.limit, "pass_if": metric_spec.pass_if, "ref_scale": metric_spec.ref_scale,
            },
            "non_comparable_runs": list(ev.non_comparable_runs),
            "unstamped_runs_count": ev.unstamped_comparability_count,
            "rethresholded_runs_count": ev.rethresholded_runs_count,
            "rethresholdable_quarantined_count": ev.rethresholdable_quarantined_count,
        },
        "epistemic_ledger": {
            "model_claims": {
                "eta_proxy_full_at_target": l1_summary["eta_proxy_full"] if l1_summary else None,
                "policy_floor_m": round(floor, 3),
                "policy_target_m": round(target, 3),
                "thiem_drawdown_est_at_target_m": gates.hydraulic_precheck_at_target["estimated_drawdown_m"] if gates.hydraulic_precheck_at_target else None,
                "top_missing_input_voi": missing_voi[0]["parameter"] if missing_voi else None,
            },
            "verified_evidence": {
                "stamp_verified_checked_layouts": len(ev.stamp_verified_checked_options),
                "stamp_verified_in_scope_passes": len(ev.stamp_verified_passes),
                "shortest_verified_pass_m": valid_best_sv_m,
                "invalid_non_convergent_layouts": len(ev.invalid_only_options),
                "unresolved_layouts": len(ev.unresolved_in_scope),
            },
            "conditional_unstamped_evidence": {
                "unstamped_checked_layouts": len(ev.unstamped_checked_options),
                "unstamped_in_scope_passes": len(ev.conditional_unstamped_passes),
                "shortest_conditional_unstamped_pass_m": valid_best_cu_m,
            },
            "user_assertions": user_assertions_list,
        },
        "L0": {
            "volume_m3": round(l0.volume_m3, 3),
            "effective_peak_flow_m3_s": round(l0.effective_peak_flow_m3_s, 6),
            "effective_peak_flow_assumed": l0.effective_peak_flow_assumed,
            "thickness_m": l0.thickness_m,
            "screen_m": l0.screen_m,
            "well_radius_m": l0.well_radius_m,
            "exposure_days": l0.exposure_days,
            "l_diff_m": round(l0.l_diff_m, 4),
            "radius_full_m": round(l0.full.radius_m, 4),
            "radius_screen_only_m": round(l0.screen_only.radius_m, 4) if l0.screen_only else None,
            "n_conduction_full": round(l0.full.n_conduction, 4),
            "contrast_k": l0.contrast_k,
            "b_buoy": round(l0.b_buoy, 2) if l0.b_buoy is not None else None,
            "medium": l0.medium,
            "satellites": {
                "ambient_drift": {
                    "active": l0.drift.active,
                    "drift_ratio_full": round(l0.drift.drift_ratio_full, 4) if l0.drift.drift_ratio_full is not None else None,
                    "axial_drift_ratio_full": round(l0.drift.axial_drift_ratio_full, 4) if l0.drift.axial_drift_ratio_full is not None else None,
                },
                "energy_balance": {
                    "active": l0.balance.active,
                    "imbalance": round(l0.balance.imbalance, 4) if l0.balance.imbalance is not None else None,
                },
                "hydraulic_thiem": gates.hydraulic_precheck_at_target,
            },
        },
        "L1_at_target": l1_summary,
        "L2": {
            "site_viability": gates.site_viability,
            "envelope_vetoes": list(gates.envelope_vetoes),
            "screening_risk_gates": list(gates.screening_risk_gates),
            "blocking_alerts": list(gates.blocking_alerts),
            "advisory_alerts": list(gates.advisory_alerts),
            "unverified_inputs": list(gates.unverified_inputs),
            "assumptions": list(gates.assumptions),
            "policy_floor_m": floor,
            "policy_target_m": target,
            "policy_wider_m": wider,
            "cold_start_neutral_m": gates.cold_start_neutral_m,
            "policy_ratios": (round(gates.policy_floor_r, 3), round(gates.policy_target_r, 3)),
        },
        "missing_input_voi": missing_voi,
        "open_advisories": open_advisories,
        "cold_start_shortlist_m": [x for _, x in cold_shortlist],
        "excluded_by_land_m": [lo.distance_m for lo in blocked],
        "excluded_by_min_well_separation_m": [lo.distance_m for lo in too_narrow_well_sep],
        "outside_decision_goal_m": [lo.distance_m for lo in outside_goal],
        "shortest_reported_pass_m": valid_best_m,
        "shortest_reported_pass_layout_id": valid_best_lid,
        "out_of_envelope_reported_pass_m": ooe_reported_pass_m,
        "preferred_m": preferred,
        "reported_pass_outside_goal_m": [
            lo.distance_m for lo in outside_goal if (not is_hard_blocked) and ev.metrics.get(lo.layout_id, (False, False, False, False))[0]
        ],
        "evidence_summary": {
            "runs_total_supplied": len(hist),
            "runs_comparable": sum(len(v) for v in ev.records.values()),
            "runs_non_comparable": len(ev.non_comparable_runs),
            "runs_invalid_only_layouts": len(ev.invalid_only_options),
            "in_scope_passes": len(ev.in_scope_passes),
            "in_scope_stamp_verified_passes": len(ev.stamp_verified_passes),
            "in_scope_conditional_unstamped_passes": len(ev.conditional_unstamped_passes),
            "in_scope_thermal_passes": len(ev.in_scope_thermal_passes),
            "in_scope_thermal_fails": len(ev.in_scope_fails),
            "in_scope_hydraulic_fails": len(ev.in_scope_hfails),
            "physics_anchor_overridden": False,
        },
        "hydraulic_feasibility": gates.hydraulic_precheck_at_target["status"] if gates.hydraulic_precheck_at_target else "not_computed",
        "stage3": stage3,
        "limitations": (
            "Screening & quantitative run-selection advisor only (not site approval or numerical solver). "
            "L1 eta and heuristic_band are uncalibrated homogeneous porous-medium proxies; "
            "optional hydraulic pre-check uses analytical Thiem screening estimate; "
            "grid_step_m sets a uniform spacing search increment (not a guarantee of variable ModelMuse grid placement). "
            "Confirm final layout in MODFLOW/MT3D/SEAWAT."
        ),
    }

    def emit_raw(
        action: str,
        why: str,
        distance: Optional[float] = None,
        window: Optional[List[float]] = None,
        layout_id: Optional[str] = None,
        corridor_id: Optional[str] = None,
        bracket: Optional[List[float]] = None,
        deferred: Any = (),
        review: Any = (),
        levers: Any = (),
        extra_advisories: Any = (),
        anchor_overridden: bool = False,
        driver: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        merged_review = list(review)
        for rd in open_review_dists:
            if rd not in merged_review:
                merged_review.append(rd)
        merged_adv = list(open_advisories)
        for adv in extra_advisories:
            if adv not in merged_adv:
                merged_adv.append(adv)
        base_drv = driver or make_driver("policy", action, why)
        if risk_override_active and action.startswith("stop_"):
            base_drv = dict(base_drv, validity_status="user_asserted_3d_risk_override")
        elif action.startswith("stop_") and ev.best is not None and not ev.best_is_stamp_verified:
            if base_drv.get("validity_status") == "verified_in_series":
                base_drv = dict(base_drv, validity_status="conditional_unstamped_series_only")
        res = dict(
            base,
            action=action,
            reason=why,
            next_distance_m=distance,
            recommended_window_m=window,
            next_layout_id=layout_id,
            next_corridor_id=corridor_id,
            tested_thermal_transition_m=bracket,
            deferred_m=list(deferred),
            review_m=merged_review,
            open_incomplete_layout_ids=open_review_ids,
            open_advisories=merged_adv,
            physical_levers=list(levers),
            decision_driver=base_drv,
        )
        res["evidence_summary"] = dict(base["evidence_summary"], physics_anchor_overridden=anchor_overridden)
        return res

    ctx = SearchContext(
        l0=l0, gates=gates, ev=ev, goal=goal, profile=profile, start_bias=start_bias,
        monotone=monotone, continuous_mode=continuous_mode, has_explicit_ids=has_explicit_ids,
        risk_override_active=risk_override_active, anchor=anchor, tol=tol, q_grid=q_grid,
        grid_step=grid_step, min_phys_well_sep=min_phys_well_sep, min_probe=min_probe,
        land_cap=land, decision_cap=desired, hard_cap=hard_cap, preferred=preferred,
        preferred_id=preferred_id, eligible=eligible, outside_goal=outside_goal,
        open_advisories=open_advisories, emit_raw=emit_raw,
    )

    def _dispatch_primary() -> Dict[str, Any]:
        # --- P0: Hard Constraints & Two-Tier L2 Gates ---
        if all_layouts and not eligible:
            return emit_raw(
                "review_layout_or_goal",
                "No supplied layout meets the stated hard spacing constraints (land_max_m / decision_max_m).",
                levers=compute_physical_levers(l0, profile, hard_cap, ref_distance_m=target),
                driver=make_driver("constraint", "hard_spacing_cap", "Relax cap, revise layout, or split flow.", "blocked", f"cap={hard_cap} m < min_layout"),
            )

        if is_hard_blocked:
            gate_origin = "envelope" if has_envelope_veto else "screening_risk_gate"
            gate_list = gates.envelope_vetoes if has_envelope_veto else gates.screening_risk_gates
            return emit_raw(
                "site_review_first",
                f"Hard {gate_origin} ({', '.join(gate_list)}); "
                "historical passes are NOT valid certifications and are segregated to `out_of_envelope_reported_pass_m`.",
                driver=make_driver(
                    gate_origin,
                    ", ".join(gate_list),
                    "Switch to a site-specific 3D solver workflow outside the 1D porous cylinder envelope."
                    if has_envelope_veto else "Resolve 1D screening risk (orientation/schedule) or explicitly assert 3D solver containment.",
                    validity_status=gates.site_viability,
                ),
            )

        # --- P1: Cold Start ---
        if not ev.records:
            return _plan_cold_start(ctx)

        # --- P2: Evidence Integrity (Conflicts, Layout Identity, Non-Monotonicity) ---
        in_scope_ids = {
            lo.layout_id for lo in ev.all_tested_options
            if lo.distance_m >= min_phys_well_sep - EPS and (hard_cap is None or lo.distance_m <= hard_cap + EPS)
        }
        relevant_conflict_ids = [lid for lid in ev.conflict_ids if lid in in_scope_ids]
        if relevant_conflict_ids:
            c_dists = sorted({lo.distance_m for lo in ev.all_tested_options if lo.layout_id in relevant_conflict_ids})
            return emit_raw(
                "reconcile_evidence",
                f"Conflicting checked outcomes on the same layout ({', '.join(relevant_conflict_ids)}).",
                review=c_dists,
                driver=make_driver("evidence_conflict", "conflicting_runs_same_layout", "Reconcile conflicting checked runs.", "conflict"),
            )

        if ev.same_distance_layout_divergence and not has_explicit_ids:
            return emit_raw(
                "review_layout_identity",
                f"Distinct layout_ids at identical distance {list(ev.same_distance_layout_divergence)} m produced opposite thermal outcomes; "
                "supply structured `layouts` with `corridor_id` or separate by orientation/series.",
                review=list(ev.same_distance_layout_divergence),
                driver=make_driver("layout_geometry", "orientation_or_layout_effect", "Supply structured `layouts` with `corridor_id`.", "review"),
            )

        corridors_seen = sorted({lo.corridor_id for lo in ev.all_tested_options} | {lo.corridor_id for lo in eligible})
        for cid in corridors_seen:
            c_t_passes = [lo for lo in ev.in_scope_thermal_passes if lo.corridor_id == cid]
            c_self_fails = [
                lo for lo in ev.in_scope_fails
                if lo.corridor_id == cid and ev.fail_cause_by_layout.get(lo.layout_id, "unknown") != "external_boundary"
            ]
            if c_t_passes and c_self_fails:
                min_tp = min(c_t_passes, key=lambda lo: lo.distance_m)
                wider_fails = [lo for lo in c_self_fails if lo.distance_m > min_tp.distance_m + EPS]
                if wider_fails:
                    return emit_raw(
                        "review_nonmonotone",
                        f"Within corridor '{cid}', thermal failure at {[lo.distance_m for lo in wider_fails]} m occurred above a thermal pass at {min_tp.distance_m} m; "
                        "do not infer distance monotonicity (if hitting a neighboring well, tag thermal_fail_cause='external_boundary').",
                        review=[lo.distance_m for lo in wider_fails],
                        driver=make_driver("model_or_heterogeneity", "non_monotonic_thermal_response", "Investigate heterogeneity/paleochannel or tag external_boundary.", "anomaly"),
                    )

        # --- P3: Goal Satisfaction (first_acceptable / meet_spacing_goal) ---
        if ev.best is not None and goal != "shortest_listed":
            bm = ev.signed_margin_by_layout.get(ev.best.layout_id)
            d2l = f"signed_margin={bm:+.3f}" if bm is not None else None
            extra_adv = [f"passed_below_1d_policy_floor({ev.best.distance_m:g}m<{floor:.1f}m)"] if classify_spacing(l0, gates, ev.best.distance_m, profile) == "too_close" else []
            if open_advisories or extra_adv:
                return emit_raw(
                    "stop_goal_met_with_advisories",
                    f"Comparable checked pass at {ev.best.distance_m} m ({ev.best.layout_id}) satisfies the stated spacing goal. "
                    "Stop further spacing runs, and review open advisories; this is not site approval.",
                    deferred=[lo.distance_m for lo in ev.pending_listed],
                    extra_advisories=extra_adv,
                    driver=make_driver("goal_satisfied", "open_advisories", "Address open advisories in specialist review.", gates.site_viability, d2l),
                )
            return emit_raw(
                "stop_goal_met",
                f"Comparable checked pass at {ev.best.distance_m} m ({ev.best.layout_id}) meets both declared criteria and the stated spacing objective.",
                deferred=[lo.distance_m for lo in ev.pending_listed],
                driver=make_driver("goal_satisfied", "none", "Goal complete; proceed to detailed design confirmation.", "verified_in_series", d2l),
            )

        # --- P4: Hydraulic Failure Handling (at most 1 shorter relief probe when thermal==pass) ---
        if ev.in_scope_hfails and ev.best is None:
            return _plan_hydraulic_relief(ctx)

        # --- P5: Partial Thermal Pass & Discrete Exhaustion Checks ---
        partial_t_passes = [lo for lo in ev.unresolved_in_scope if ev.metrics[lo.layout_id][1]]
        if partial_t_passes and goal == "shortest_listed":
            target_p = min(partial_t_passes, key=lambda lo: lo.distance_m)
            return emit_raw(
                "review_existing_runs",
                f"Layout {target_p.layout_id} ({target_p.distance_m} m) already passed thermally but lacks a checked hydraulic outcome; "
                "complete hydraulic verification before testing other distances.",
                review=[lo.distance_m for lo in partial_t_passes],
                driver=make_driver("data_gap", "missing_hydraulic_evidence", "Record hydraulic outcome for partial thermal pass.", "incomplete"),
            )

        if not continuous_mode and not ev.candidates_listed and ev.unresolved_in_scope:
            return emit_raw(
                "review_existing_runs",
                "No untested candidates remain, and earlier relevant runs are invalid, incomplete, or unchecked.",
                review=[lo.distance_m for lo in ev.unresolved_in_scope],
                driver=make_driver("data_gap", "unresolved_runs", "Complete or re-check unresolved runs.", "incomplete"),
            )

        if not continuous_mode and not ev.candidates_listed:
            return emit_raw(
                "stop_listed_search",
                "No meaningfully different untested option remains in scope. Report shortest_reported_pass_m (not a global optimum).",
                driver=make_driver("search_exhausted", "no_untested_options_in_scope", "Add finer layout options if further refinement is needed.", "exhausted"),
            )

        # --- P6: Goal-Specific Modular Next-Step Planners ---
        if goal == "meet_spacing_goal":
            return _plan_meet_spacing_goal(ctx)

        if ev.best is not None and not ev.in_scope_hfails:
            active_cid = ev.best.corridor_id
            lower_same_c = max(
                (
                    lo for lo in ev.in_scope_fails
                    if lo.corridor_id == active_cid
                    and lo.distance_m < ev.best.distance_m - EPS
                    and ev.fail_cause_by_layout.get(lo.layout_id, "unknown") != "external_boundary"
                ),
                key=lambda lo: lo.distance_m,
                default=None,
            )
            if lower_same_c is not None and (monotone or continuous_mode):
                return _plan_bracket_refinement(ctx, lower_same_c, ev.best)

        if ev.best is not None:
            return _plan_inward_probe(ctx)

        if ev.in_scope_fails:
            return _plan_outward_probe(ctx)

        if ev.unresolved_in_scope:
            return emit_raw(
                "review_existing_runs",
                "Resolve invalid (non-convergent), unchecked, or partial runs before using them to guide a new distance.",
                review=[lo.distance_m for lo in ev.unresolved_in_scope],
                driver=make_driver("data_gap", "unresolved_runs", "Resolve invalid or incomplete runs at review_m.", "incomplete"),
            )

        if continuous_mode:
            start_x = min(anchor, hard_cap) if hard_cap is not None else anchor
            hi_w = hard_cap if hard_cap is not None else max(wider, start_x)
            win = _clamp_window(start_x, max(tol, 0.15 * l0.full.radius_m), min_phys_well_sep, hi_w, q_grid)
            return ctx.emit_probe(
                start_x, win, None, "test_first_in_scope", "Start near physics anchor in continuous mode.",
                lo_bound=min_phys_well_sep, hi_bound=hi_w, lo_open=False, hi_open=False, anchor_overridden=False,
            )

        pick = min(ev.candidates_listed, key=lambda lo: (abs(lo.distance_m - anchor), -lo.distance_m))
        return ctx.emit_probe(
            pick.distance_m, [round(ev.candidates_listed[0].distance_m, 2), round(ev.candidates_listed[-1].distance_m, 2)],
            list(ev.candidates_listed), "test_first_in_scope",
            "Prior results do not cover an eligible layout. Start with the untested option nearest the physics anchor.",
            anchor_overridden=False,
        )

    return _build_batch_plan(ctx, _dispatch_primary(), batch_size)

# =============================================================================
# 9. EMPTY TEMPLATE, PROVENANCE-PRESERVING --stamp, HONEST INTERACTIVE & AUDIT
# =============================================================================
EMPTY_TEMPLATE: Dict[str, Any] = {
    "volume_m3": None,
    "thickness_m": None,
    "screen_m": None,
    "injection_c": None,
    "ambient_c": None,
    "exposure_days": None,
    "medium": "porous",
    "caq_j_m3_k": None,
    "conductivity_w_m_k": None,
    "darcy_m_year": None,
    "flow_angle_deg": None,
    "balance_ratio": None,
    "kh_m_day": None,
    "drawdown_limit_m": None,
    "profile": "balanced",
    "goal": "shortest_listed",
    "decision_max_m": None,
    "land_max_m": None,
    "assume_local_thermal_order": True,
    "override_1d_risk_gates_with_3d_solver": False,
    "reevaluate_raw_on_policy_change": False,
    "meaningful_step_m": None,
    "grid_step_m": None,
    "batch_size": 1,
    "layout_options_m": [],
    "series_id": "site-01",
    "baseline_physics_fingerprint": "",
    "baseline_criteria_fingerprint": "",
    "baseline_context_fingerprint": "",
    "model_version": "mm-v1",
    "horizon_years": None,
    "criteria": "",
    "metric_name": "",
    "metric_unit": "",
    "metric_limit": None,
    "pass_if": None,
    "runs": [],
}

SAMPLE: Dict[str, Any] = {
    "volume_m3": 311040,
    "thickness_m": 30,
    "injection_c": 25,
    "ambient_c": 15,
    "exposure_days": 180,
    "medium": "porous",
    "screen_m": 30,
    "caq_j_m3_k": 2.5e6,
    "darcy_m_year": 0,
    "balance_ratio": 1.0,
    "layout_options_m": [130, 135, 140, 145, 150, 155, 160],
    "goal": "first_acceptable",
    "start_bias": "neutral",
    "series_id": "demo-a",
    "model_version": "mm-v1",
    "horizon_years": 10,
    "criteria": "10yr thermal breakthrough <= 1.5 K; drawdown <= 8 m",
    "metric_name": "breakthrough_dT",
    "metric_unit": "K",
    "metric_limit": 1.5,
    "pass_if": "lte",
    "runs": [],
}


def make_run(
    x: float,
    t: str = "unknown",
    h: str = "pass",
    q: str = "checked",
    metric_value: Optional[float] = None,
    drawdown_m: Optional[float] = None,
    fail_cause: str = "unknown",
    series_id: str = "demo-a",
    layout_id: Optional[str] = None,
    corridor_id: Optional[str] = None,
    physics_fingerprint: Optional[str] = None,
    criteria_fingerprint: Optional[str] = None,
    context_fingerprint: Optional[str] = None,
    criteria: Optional[str] = None,
) -> Dict[str, Any]:
    row: Dict[str, Any] = {
        "distance_m": x,
        "quality": q,
        "thermal": t,
        "hydraulic": h,
        "thermal_fail_cause": fail_cause,
        "series_id": series_id,
    }
    if metric_value is not None:
        row["metric_value"] = metric_value
    if drawdown_m is not None:
        row["drawdown_m"] = drawdown_m
    if layout_id is not None:
        row["layout_id"] = layout_id
    if corridor_id is not None:
        row["corridor_id"] = corridor_id
    if physics_fingerprint is not None:
        row["physics_fingerprint"] = physics_fingerprint
    if criteria_fingerprint is not None:
        row["criteria_fingerprint"] = criteria_fingerprint
    if context_fingerprint is not None:
        row["context_fingerprint"] = context_fingerprint
    if criteria is not None:
        row["criteria"] = criteria
    return row


def stamp_project_dict(data: Dict[str, Any], out: Dict[str, Any]) -> Dict[str, Any]:
    """
    Tri-fingerprint provenance-preserving stamper:
    - Stamps `physics_fingerprint`, `criteria_fingerprint`, and `context_fingerprint` onto comparable unstamped runs.
    - Preserves historical `old_baseline_*` fingerprints on runs quarantined due to baseline edits so advancing
      the baseline NEVER revives quarantined runs.
    """
    phys_fp = out["comparability"]["physics_fingerprint"]
    crit_fp = out["comparability"]["criteria_fingerprint"]
    ctx_fp = out["comparability"]["context_fingerprint"]
    old_baseline_fp = opt_text(data, "baseline_context_fingerprint")
    old_baseline_phys_fp = opt_text(data, "baseline_physics_fingerprint")
    old_baseline_crit_fp = opt_text(data, "baseline_criteria_fingerprint")
    nc_by_idx = {item["run_index"]: item["reasons"] for item in out["comparability"]["non_comparable_runs"]}

    updated = dict(data)
    runs_in = updated.get("runs")
    if isinstance(runs_in, list):
        new_runs = []
        for idx, r in enumerate(runs_in):
            if not isinstance(r, dict):
                new_runs.append(r)
                continue
            has_cfp = opt_text(r, "context_fingerprint") is not None
            has_pfp = opt_text(r, "physics_fingerprint") is not None
            has_crfp = opt_text(r, "criteria_fingerprint") is not None
            if idx in nc_by_idx and nc_by_idx[idx] != ["missing_full_comparability_stamp"]:
                r_copy = dict(r)
                reasons = nc_by_idx[idx]
                if (
                    not has_cfp
                    and old_baseline_fp is not None
                    and old_baseline_fp != ctx_fp
                    and any(
                        rs in reasons
                        for rs in (
                            "baseline_context_fingerprint_mismatch_after_project_edit",
                            "baseline_structured_threshold_changed",
                            "baseline_unstructured_criteria_changed",
                        )
                    )
                ):
                    r_copy["context_fingerprint"] = old_baseline_fp
                    if not has_pfp and old_baseline_phys_fp is not None:
                        r_copy["physics_fingerprint"] = old_baseline_phys_fp
                    if not has_crfp and old_baseline_crit_fp is not None:
                        r_copy["criteria_fingerprint"] = old_baseline_crit_fp
                new_runs.append(r_copy)
            else:
                r_copy = dict(r)
                if not has_pfp:
                    r_copy["physics_fingerprint"] = phys_fp
                if not has_crfp:
                    r_copy["criteria_fingerprint"] = crit_fp
                if not has_cfp:
                    r_copy["context_fingerprint"] = ctx_fp
                new_runs.append(r_copy)
        updated["runs"] = new_runs

    updated["baseline_physics_fingerprint"] = phys_fp
    updated["baseline_criteria_fingerprint"] = crit_fp
    updated["baseline_context_fingerprint"] = ctx_fp
    return updated


def rethreshold_and_stamp_project_dict(data: Dict[str, Any]) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    """
    Re-evaluates ONLY runs whose `physics_fingerprint` AND `criteria_fingerprint` match current physics &
    unstructured criteria and whose raw quantitative metrics cover all active structured thresholds.
    - NEVER overwrites `criteria` text on any run!
    - NEVER touches stamps on runs quarantined due to unstructured `criteria` changes, physics changes, or missing raw metrics.
    """
    eval_in = dict(data, reevaluate_raw_on_policy_change=True)
    out_re = advise(eval_in)
    phys_fp = out_re["comparability"]["physics_fingerprint"]
    crit_fp = out_re["comparability"]["criteria_fingerprint"]
    ctx_fp = out_re["comparability"]["context_fingerprint"]
    nc_indices = {item["run_index"] for item in out_re["comparability"]["non_comparable_runs"]}

    l0 = compute_l0(eval_in)
    mspec = parse_metric_spec(eval_in, l0)
    dd_lim = l0.hydraulic.drawdown_limit_m

    stamped = stamp_project_dict(data, out_re)
    runs_in = stamped.get("runs")
    if isinstance(runs_in, list):
        fixed_runs = []
        for idx, r in enumerate(runs_in):
            if not isinstance(r, dict) or idx in nc_indices:
                fixed_runs.append(r)
                continue
            rc = dict(r)
            if rc.get("quality", "unknown") == "checked":
                if rc.get("metric_value") is not None and mspec is not None:
                    dt_new, _ = mspec.evaluate(float(rc["metric_value"]))
                    if rc.get("thermal") not in (None, "unknown"):
                        rc["thermal"] = dt_new
                    if dt_new != "fail" and rc.get("thermal_fail_cause") not in (None, "unknown"):
                        rc["thermal_fail_cause"] = "unknown"
                if rc.get("drawdown_m") is not None and dd_lim is not None:
                    dh_new = "pass" if float(rc["drawdown_m"]) <= dd_lim + EPS else "fail"
                    if rc.get("hydraulic") not in (None, "unknown"):
                        rc["hydraulic"] = dh_new
                if rc.get("metric_limit") is not None and mspec is not None:
                    rc["metric_limit"] = mspec.limit
                if opt_text(rc, "pass_if") is not None and mspec is not None:
                    rc["pass_if"] = mspec.pass_if
                if rc.get("drawdown_limit_m") is not None and dd_lim is not None:
                    rc["drawdown_limit_m"] = dd_lim
                rc["physics_fingerprint"] = phys_fp
                rc["criteria_fingerprint"] = crit_fp
                rc["context_fingerprint"] = ctx_fp
            fixed_runs.append(rc)
        stamped["runs"] = fixed_runs

    final_out = advise(stamped)
    return stamped, final_out


def demo() -> Dict[str, Any]:
    return {
        "provenance": "Synthetic workflow illustrations (not ModelMuse output)",
        "continuous_mode_from_prior_point": advise(dict(
            SAMPLE,
            layout_options_m=[],
            goal="shortest_listed",
            assume_local_thermal_order=True,
            runs=[make_run(140, h="pass", metric_value=2.4), make_run(210, h="pass", metric_value=1.1)],
        )),
        "hydraulic_relief_shorter_probe": advise(dict(
            SAMPLE,
            layout_options_m=[120, 140, 160, 180],
            runs=[make_run(180, h="fail", metric_value=1.1)],
        )),
        "unit_mistake_advisory": advise({
            "flow_m3_s": 40.0, "injection_days": 180, "thickness_m": 30,
            "injection_c": 25, "ambient_c": 15, "medium": "porous",
        }),
    }


class Audit(unittest.TestCase):
    def test_01_exact_continuous_scale_invariance(self):
        base = {
            "flow_m3_s": 0.08, "injection_days": 3.5, "thickness_m": 20.0, "screen_m": 16.0,
            "well_radius_m": 0.20, "injection_c": 35.0, "ambient_c": 15.0,
            "darcy_m_year": 15.0, "balance_ratio": 1.1, "medium": "porous",
            "layout_options_m": [], "goal": "shortest_listed", "assume_local_thermal_order": True,
            "series_id": "s1", "criteria": "c",
        }
        r1 = advise(base)
        for s in (0.1, 10.0):
            scaled = dict(
                base, flow_m3_s=base["flow_m3_s"] * s, injection_days=base["injection_days"] * (s ** 2),
                thickness_m=base["thickness_m"] * s, screen_m=base["screen_m"] * s,
                well_radius_m=base["well_radius_m"] * s, darcy_m_year=base["darcy_m_year"] / s,
            )
            rs = advise(scaled)
            self.assertAlmostEqual(rs["meaningful_step_m"] / r1["meaningful_step_m"], s, places=6)
            self.assertAlmostEqual(rs["next_distance_m"] / r1["next_distance_m"], s, places=6)
            r1_s2 = advise(dict(base, runs=[make_run(r1["next_distance_m"], t="pass", h="pass", series_id="s1")]))
            rs_s2 = advise(dict(scaled, runs=[make_run(rs["next_distance_m"], t="pass", h="pass", series_id="s1")]))
            self.assertAlmostEqual(rs_s2["next_distance_m"] / r1_s2["next_distance_m"], s, places=6)

    def test_02_strict_l2_purity_and_two_tier_root_gates(self):
        r_cont = advise(dict(SAMPLE, layout_options_m=[]))
        r_disc = advise(dict(SAMPLE, layout_options_m=[130, 150, 170]))
        r_runs = advise(dict(SAMPLE, layout_options_m=[130, 150, 170], assume_local_thermal_order=True,
                             runs=[make_run(130, h="pass", metric_value=2.4)]))
        self.assertEqual(r_cont["L2"], r_disc["L2"])
        self.assertEqual(r_disc["L2"], r_runs["L2"])

        # Two-tier root gate check in L2 itself
        r_env = advise(dict(SAMPLE, medium="fractured"))
        self.assertIn("fractured_outside_porous_cylinder_envelope", r_env["L2"]["envelope_vetoes"])
        self.assertEqual(r_env["L2"]["screening_risk_gates"], [])

        r_rsk = advise(dict(SAMPLE, darcy_m_year=110.0))
        self.assertEqual(r_rsk["L2"]["envelope_vetoes"], [])
        self.assertIn("extreme_ambient_drift_review_site_and_orientation", r_rsk["L2"]["screening_risk_gates"])

    def test_03_partial_screen_strict_cold_start_ordering(self):
        for scr in (6.0, 10.0, 18.0, 30.0, 40.0):
            base_ps = {"volume_m3": 200000, "thickness_m": 40.0, "screen_m": scr, "injection_c": 25, "ambient_c": 15, "medium": "porous", "layout_options_m": []}
            d_sh, d_nt, d_wd = advise(dict(base_ps, start_bias="shorter")), advise(dict(base_ps, start_bias="neutral")), advise(dict(base_ps, start_bias="wider"))
            self.assertLessEqual(d_sh["next_distance_m"], d_nt["next_distance_m"])
            self.assertLess(d_nt["next_distance_m"], d_wd["next_distance_m"])
            self.assertNotEqual(d_nt["action"], "provisional_below_floor_test")

    def test_04_continuous_anti_repeat_across_ushape_monofalse_and_caps(self):
        d_u = {
            "volume_m3": 200000, "thickness_m": 30, "injection_c": 25, "ambient_c": 15, "medium": "porous",
            "layout_options_m": [], "goal": "first_acceptable", "assume_local_thermal_order": True,
            "series_id": "u", "criteria": "c", "metric_limit": 1.5, "pass_if": "lte",
            "runs": [
                {"distance_m": 180, "quality": "checked", "metric_value": 1.8, "hydraulic": "pass", "thermal_fail_cause": "external_boundary", "series_id": "u"},
                {"distance_m": 120, "quality": "checked", "metric_value": 3.5, "hydraulic": "pass", "thermal_fail_cause": "self_interference", "series_id": "u"},
            ],
        }
        ru = advise(d_u)
        self.assertEqual(ru["action"], "probe_ushape_valley")
        self.assertTrue(120.0 < ru["next_distance_m"] < 180.0)

        d_mf = {
            "volume_m3": 100000, "thickness_m": 25, "injection_c": 25, "ambient_c": 15, "medium": "porous",
            "layout_options_m": [], "goal": "shortest_listed", "assume_local_thermal_order": False,
            "meaningful_step_m": 5.0, "series_id": "mf", "criteria": "c",
            "runs": [
                {"distance_m": 52.0, "quality": "checked", "thermal": "pass", "hydraulic": "pass", "series_id": "mf"},
                {"distance_m": 40.5, "quality": "checked", "thermal": "fail", "hydraulic": "pass", "series_id": "mf"},
            ],
        }
        rmf = advise(d_mf)
        self.assertNotIn(rmf["next_distance_m"], (40.5, 52.0))

    def test_05_flow_unit_mistake_advisory(self):
        r_bad = advise({"flow_m3_s": 40.0, "injection_days": 180, "thickness_m": 30, "injection_c": 25, "ambient_c": 15, "medium": "porous"})
        self.assertTrue(any("suspect_flow_unit" in a for a in r_bad["open_advisories"]))
        r_ok = advise({"flow_m3_s": 0.03, "injection_days": 180, "thickness_m": 30, "injection_c": 25, "ambient_c": 15, "medium": "porous"})
        self.assertFalse(any("suspect_flow_unit" in a for a in r_ok["open_advisories"]))

    def test_06_hydraulic_relief_one_shorter_probe_and_aquitard_stop(self):
        d_hr = dict(SAMPLE, layout_options_m=[120, 140, 160, 180], runs=[make_run(180, h="fail", metric_value=1.0)])
        r1 = advise(d_hr)
        self.assertEqual(r1["action"], "probe_shorter_for_hydraulic_relief")
        self.assertIn(r1["next_distance_m"], (140.0, 160.0))
        d_hr2 = dict(d_hr, runs=d_hr["runs"] + [make_run(r1["next_distance_m"], h="fail", metric_value=1.2)])
        self.assertEqual(advise(d_hr2)["action"], "review_site_or_hydraulics")
        self.assertEqual(advise(dict(d_hr, kh_m_day=1.5, drawdown_limit_m=8.0))["action"], "review_site_or_hydraulics")

    def test_07_multi_corridor_completion_in_shortest_listed(self):
        d = dict(
            SAMPLE, layout_options_m=[],
            layouts=[
                {"layout_id": "NS-120", "corridor_id": "NS", "distance_m": 120},
                {"layout_id": "NS-140", "corridor_id": "NS", "distance_m": 140},
                {"layout_id": "NS-160", "corridor_id": "NS", "distance_m": 160},
                {"layout_id": "EW-120", "corridor_id": "EW", "distance_m": 120},
                {"layout_id": "EW-140", "corridor_id": "EW", "distance_m": 140},
                {"layout_id": "EW-160", "corridor_id": "EW", "distance_m": 160},
            ],
            goal="shortest_listed", assume_local_thermal_order=True,
            runs=[make_run(160, h="pass", metric_value=1.3, layout_id="NS-160"), make_run(140, h="pass", metric_value=1.9, layout_id="NS-140")],
        )
        r = advise(d)
        self.assertEqual(r["action"], "test_shorter_alternative_corridor")
        self.assertEqual(r["next_layout_id"], "EW-140")
        r2 = advise(dict(d, runs=d["runs"] + [make_run(140, h="pass", metric_value=1.8, layout_id="EW-140")]))
        self.assertEqual(r2["action"], "stop_bracket_exhausted")

    def test_08_fd_grid_jitter_resilience_vs_genuine_flat_slope(self):
        d_jit = dict(SAMPLE, layout_options_m=[120, 130, 150, 170, 190], goal="first_acceptable", assume_local_thermal_order=True,
                     runs=[make_run(120, h="pass", metric_value=1.80), make_run(130, h="pass", metric_value=1.81)])
        rj = advise(d_jit)
        self.assertNotEqual(rj["action"], "review_insensitive_spacing")
        self.assertIsNotNone(rj["next_distance_m"])

        d_flat = dict(SAMPLE, layout_options_m=[120, 140, 160, 180], goal="first_acceptable", assume_local_thermal_order=True,
                      runs=[make_run(120, h="pass", metric_value=2.50), make_run(140, h="pass", metric_value=2.60)])
        self.assertEqual(advise(d_flat)["action"], "review_insensitive_spacing")

    def test_09_spacing_search_step_grid_alignment(self):
        d_g = dict(SAMPLE, layout_options_m=[], grid_step_m=10.0, goal="shortest_listed", assume_local_thermal_order=True)
        self.assertEqual(advise(d_g)["next_distance_m"] % 10.0, 0.0)
        rg1 = advise(dict(d_g, runs=[make_run(160, h="pass", metric_value=1.75), make_run(170, h="pass", metric_value=1.35)]))
        self.assertEqual(rg1["action"], "stop_tolerance_reached")

    def test_10_audited_3d_override_never_bypasses_envelope_vetoes(self):
        d_dr = dict(SAMPLE, darcy_m_year=110.0, runs=[make_run(160, h="pass", metric_value=1.1)])
        r_def = advise(d_dr)
        r_ovr = advise(dict(d_dr, override_1d_risk_gates_with_3d_solver=True))
        self.assertEqual(r_def["action"], "site_review_first")
        self.assertEqual(r_ovr["L2"], r_def["L2"])
        self.assertEqual(r_ovr["action"], "stop_goal_met_with_advisories")
        self.assertEqual(r_ovr["decision_driver"]["validity_status"], "user_asserted_3d_risk_override")

        for env_bad in (dict(SAMPLE, medium="fractured"), dict(SAMPLE, injection_c=2.5)):
            r_eb = advise(dict(env_bad, override_1d_risk_gates_with_3d_solver=True, runs=[make_run(160, t="pass", h="pass")]))
            self.assertEqual(r_eb["action"], "site_review_first")
            self.assertIsNone(r_eb["shortest_reported_pass_m"])

    # --- P0 & P1 COUNTEREXAMPLE REGRESSION TESTS (EXPLICITLY VERIFIED AGAINST EXTERNAL AUDIT) ---
    def test_11_p0_drawdown_limit_change_invalidates_context_fingerprint_and_old_pass(self):
        d1 = dict(SAMPLE, kh_m_day=20.0, drawdown_limit_m=8.0)
        fp1 = advise(d1)["comparability"]["context_fingerprint"]
        d2 = dict(d1, drawdown_limit_m=4.0, runs=[make_run(150, h="pass", metric_value=1.2, context_fingerprint=fp1)])
        r2 = advise(d2)
        self.assertNotEqual(fp1, r2["comparability"]["context_fingerprint"])
        self.assertIsNone(r2["shortest_reported_pass_m"])
        self.assertEqual(len(r2["comparability"]["non_comparable_runs"]), 1)

    def test_12_p0_stamp_never_revives_quarantined_runs_after_project_edit(self):
        d_v1 = dict(SAMPLE, volume_m3=150000)
        fp_v1 = advise(d_v1)["comparability"]["context_fingerprint"]
        d_v2 = dict(
            d_v1, volume_m3=350000, baseline_context_fingerprint=fp_v1,
            runs=[{"distance_m": 140, "quality": "checked", "metric_value": 1.2, "hydraulic": "pass", "series_id": "demo-a"}],
        )
        r_before = advise(d_v2)
        self.assertIsNone(r_before["shortest_reported_pass_m"])
        self.assertEqual(len(r_before["comparability"]["non_comparable_runs"]), 1)

        stamped = stamp_project_dict(d_v2, r_before)
        # Quarantined run must preserve old fp_v1 provenance and stay quarantined after --stamp!
        self.assertEqual(stamped["runs"][0]["context_fingerprint"], fp_v1)
        r_after = advise(stamped)
        self.assertIsNone(r_after["shortest_reported_pass_m"])
        self.assertEqual(len(r_after["comparability"]["non_comparable_runs"]), 1)

    def test_13_p0_strict_comparability_rejects_criteria_text_only_stamp(self):
        d_strict = dict(
            SAMPLE, volume_m3=350000, strict_comparability=True,
            runs=[{"distance_m": 140, "quality": "checked", "metric_value": 1.2, "hydraulic": "pass", "series_id": "demo-a", "criteria": SAMPLE["criteria"]}],
        )
        rs = advise(d_strict)
        self.assertIsNone(rs["shortest_reported_pass_m"])
        self.assertEqual(len(rs["comparability"]["non_comparable_runs"]), 1)
        self.assertIn("missing_full_comparability_stamp", rs["comparability"]["non_comparable_runs"][0]["reasons"])

    def test_14_p1_continuous_invalid_run_at_cap_returns_review_existing_runs_not_thermal_fail(self):
        d_goal = dict(
            SAMPLE, layout_options_m=[], goal="meet_spacing_goal", decision_max_m=160.0, assume_local_thermal_order=True,
            runs=[
                {"distance_m": 140, "quality": "checked", "metric_value": 2.2, "hydraulic": "pass", "series_id": "demo-a"},
                {"distance_m": 160, "quality": "invalid", "series_id": "demo-a"},
            ],
        )
        rg = advise(d_goal)
        self.assertEqual(rg["action"], "review_existing_runs")
        self.assertIn(160.0, rg["review_m"])

        d_land_tight = dict(
            SAMPLE, layout_options_m=[], land_max_m=160.0, meaningful_step_m=25.0, goal="first_acceptable", assume_local_thermal_order=True,
            runs=d_goal["runs"],
        )
        rl = advise(d_land_tight)
        self.assertEqual(rl["action"], "review_existing_runs")
        self.assertIn(160.0, rl["review_m"])

    def test_15_p1_meet_spacing_goal_explores_open_alternative_corridor_before_stopping(self):
        d_mc = dict(
            SAMPLE, layout_options_m=[],
            layouts=[
                {"layout_id": "A-160", "corridor_id": "A", "distance_m": 160},
                {"layout_id": "B-150", "corridor_id": "B", "distance_m": 150},
            ],
            goal="meet_spacing_goal", decision_max_m=160.0, assume_local_thermal_order=True,
            runs=[make_run(160, h="pass", metric_value=2.2, layout_id="A-160")],
        )
        rm = advise(d_mc)
        self.assertEqual(rm["action"], "test_alternative_corridor")
        self.assertEqual(rm["next_layout_id"], "B-150")
        self.assertEqual(rm["next_distance_m"], 150.0)

    def test_16_p1_corridor_id_without_layout_id_never_collides_across_corridors(self):
        d_ab = dict(
            SAMPLE, layout_options_m=[],
            layouts=[
                {"layout_id": "A-150", "corridor_id": "A", "distance_m": 150},
                {"layout_id": "B-150", "corridor_id": "B", "distance_m": 150},
            ],
            goal="first_acceptable",
            runs=[
                make_run(150, h="pass", metric_value=2.2, corridor_id="A"),
                make_run(150, h="pass", metric_value=1.1, corridor_id="B"),
            ],
        )
        rab = advise(d_ab)
        self.assertNotEqual(rab["action"], "reconcile_evidence")
        self.assertEqual(rab["shortest_reported_pass_m"], 150.0)
        self.assertEqual(rab["shortest_reported_pass_layout_id"], "B-150")

        # Ambiguous run with NEITHER layout_id NOR corridor_id at a shared multi-corridor distance raises clear ValueError
        d_ambig = dict(d_ab, runs=[make_run(150, h="pass", metric_value=1.1)])
        with self.assertRaises(ValueError):
            advise(d_ambig)

    def test_17_p1_below_policy_floor_proposals_are_always_labeled_diagnostic(self):
        d_bf = dict(SAMPLE, layout_options_m=[1, 2, 160], goal="shortest_listed", assume_local_thermal_order=True,
                    runs=[make_run(160, h="pass", metric_value=1.2)])
        rbf = advise(d_bf)
        self.assertEqual(rbf["action"], "provisional_below_floor_test")
        self.assertEqual(rbf["next_distance_m"], 2.0)
        self.assertEqual(rbf["decision_driver"]["validity_status"], "diagnostic_below_policy_floor")
        self.assertTrue(len(rbf["physical_levers"]) >= 1)

    def test_18_p1_invalid_widest_run_surfaces_review_existing_runs(self):
        d_inv = dict(
            SAMPLE, layout_options_m=[120, 140, 160], goal="first_acceptable", assume_local_thermal_order=True,
            runs=[make_run(140, h="pass", metric_value=2.2), {"distance_m": 160, "quality": "invalid", "series_id": "demo-a"}],
        )
        ri = advise(d_inv)
        self.assertEqual(ri["action"], "review_existing_runs")
        self.assertIn(160.0, ri["review_m"])

    def test_19_p1_honest_interactive_export_has_zero_fabricated_defaults(self):
        exp = build_interactive_export({"volume_m3": 200000.0, "thickness_m": 30.0, "medium": "porous", "profile": "balanced", "goal": "shortest_listed", "assume_local_thermal_order": True})
        self.assertEqual(exp["criteria"], "")
        self.assertIsNone(exp["metric_limit"])
        self.assertIsNone(exp["pass_if"])
        self.assertIsNone(exp["horizon_years"])
        self.assertIsNone(exp["drawdown_limit_m"])
        self.assertTrue(len(exp["baseline_context_fingerprint"]) == 12)

    def test_20_exact_cap_and_partial_thermal_pass_priority(self):
        cap = 140.056
        rc = advise(dict(SAMPLE, layout_options_m=[], land_max_m=cap))
        self.assertLessEqual(rc["next_distance_m"], cap)

        # Complete pass at 170m + partial thermal pass (hyd unknown) at 120m -> demands hydraulic check at 120m!
        rp = advise(dict(
            SAMPLE, layout_options_m=[120, 140, 170], goal="shortest_listed", assume_local_thermal_order=True,
            runs=[
                make_run(170, h="pass", metric_value=1.1),
                make_run(120, h="unknown", metric_value=1.3),
            ],
        ))
        self.assertEqual(rp["action"], "review_existing_runs")
        self.assertIn(120.0, rp["review_m"])

    def test_21_p0_metric_unit_and_name_change_invalidate_fingerprints(self):
        d1 = dict(SAMPLE, metric_name="breakthrough_dT", metric_unit="K", metric_limit=1.5, pass_if="lte")
        o1 = advise(d1)
        fp1, pfp1 = o1["comparability"]["context_fingerprint"], o1["comparability"]["physics_fingerprint"]
        d2 = dict(d1, metric_unit="ratio", runs=[make_run(150, h="pass", metric_value=1.2, physics_fingerprint=pfp1, context_fingerprint=fp1)])
        o2 = advise(d2)
        self.assertNotEqual(fp1, o2["comparability"]["context_fingerprint"])
        self.assertNotEqual(pfp1, o2["comparability"]["physics_fingerprint"])
        self.assertIsNone(o2["shortest_reported_pass_m"])
        self.assertEqual(len(o2["comparability"]["non_comparable_runs"]), 1)

    def test_22_p0_compare_before_evaluate_quarantines_stale_stamped_run_without_crash(self):
        d1 = dict(SAMPLE, metric_limit=1.5, pass_if="lte")
        fp1 = advise(d1)["comparability"]["context_fingerprint"]
        d2 = dict(
            d1, metric_limit=1.0,
            runs=[{"distance_m": 150, "quality": "checked", "thermal": "pass", "metric_value": 1.2, "hydraulic": "pass",
                   "series_id": "demo-a", "context_fingerprint": fp1}],
        )
        o2 = advise(d2)
        self.assertIsNone(o2["shortest_reported_pass_m"])
        self.assertEqual(len(o2["comparability"]["non_comparable_runs"]), 1)

    def test_23_p0_strict_comparability_requires_cryptographic_fingerprint(self):
        d_st = dict(
            SAMPLE, injection_c=60.0, strict_comparability=True,
            runs=[{"distance_m": 150, "quality": "checked", "metric_value": 1.2, "hydraulic": "pass", "series_id": "demo-a",
                   "criteria": SAMPLE["criteria"], "volume_m3": SAMPLE["volume_m3"], "thickness_m": SAMPLE["thickness_m"]}],
        )
        o_st = advise(d_st)
        self.assertIsNone(o_st["shortest_reported_pass_m"])
        self.assertEqual(len(o_st["comparability"]["non_comparable_runs"]), 1)
        self.assertIn("missing_full_comparability_stamp", o_st["comparability"]["non_comparable_runs"][0]["reasons"])

    def test_24_p0_duplicate_layout_id_across_different_distances_rejected_and_row_order_invariance(self):
        for r_list in (
            [make_run(120, metric_value=1.1, layout_id="X"), make_run(200, metric_value=1.1, layout_id="X")],
            [make_run(200, metric_value=1.1, layout_id="X"), make_run(120, metric_value=1.1, layout_id="X")],
        ):
            with self.assertRaises(ValueError):
                advise(dict(SAMPLE, layout_options_m=[], land_max_m=150.0, runs=r_list))

        # Permutation invariance when two quantitative passing runs exist on the SAME layout_id/distance
        runs_a = [make_run(155, metric_value=1.10, drawdown_m=4.2), make_run(155, metric_value=1.45, drawdown_m=5.6)]
        runs_b = list(reversed(runs_a))
        oa = advise(dict(SAMPLE, kh_m_day=25.0, drawdown_limit_m=8.0, goal="shortest_listed", assume_local_thermal_order=True, runs=runs_a))
        ob = advise(dict(SAMPLE, kh_m_day=25.0, drawdown_limit_m=8.0, goal="shortest_listed", assume_local_thermal_order=True, runs=runs_b))
        self.assertEqual(oa["action"], ob["action"])
        self.assertEqual(oa["next_distance_m"], ob["next_distance_m"])
        self.assertEqual(oa["stage3"], ob["stage3"])

    def test_25_p1_untested_cap_above_159m_failure_is_tested_never_falsely_declared_failed(self):
        r_159 = advise(dict(
            SAMPLE, layout_options_m=[], goal="meet_spacing_goal", decision_max_m=160.0, assume_local_thermal_order=True,
            runs=[make_run(159, h="pass", metric_value=2.2)],
        ))
        self.assertEqual(r_159["action"], "test_decision_option")
        self.assertEqual(r_159["next_distance_m"], 160.0)

        # Once 160m IS tested and fails, then and only then does it stop with cap_failed_thermally!
        r_160_done = advise(dict(
            SAMPLE, layout_options_m=[], goal="meet_spacing_goal", decision_max_m=160.0, assume_local_thermal_order=True,
            runs=[make_run(159, h="pass", metric_value=2.2), make_run(160, h="pass", metric_value=1.9)],
        ))
        self.assertEqual(r_160_done["action"], "review_layout_or_operation")
        self.assertIsNone(r_160_done["next_distance_m"])

    def test_26_p1_open_invalid_run_below_pass_blocks_stop_tolerance_reached(self):
        r_open = advise(dict(
            SAMPLE, layout_options_m=[], grid_step_m=10.0, meaningful_step_m=10.0,
            goal="shortest_listed", assume_local_thermal_order=True,
            runs=[make_run(40, h="pass", metric_value=1.1), {"distance_m": 30, "quality": "invalid", "series_id": "demo-a"}],
        ))
        self.assertEqual(r_open["action"], "review_existing_runs")
        self.assertIn(30.0, r_open["review_m"])

    def test_27_p1_unified_min_physical_well_separation_across_discrete_and_continuous(self):
        r_rw = advise(dict(
            SAMPLE, well_radius_m=0.5, layout_options_m=[1.0, 150.0], goal="first_acceptable",
            runs=[make_run(1.0, h="pass", metric_value=1.1)],
        ))
        self.assertEqual(r_rw["excluded_by_min_well_separation_m"], [1.0])
        self.assertIsNone(r_rw["shortest_reported_pass_m"])
        self.assertEqual(r_rw["next_distance_m"], 150.0)

    def test_28_p1_strict_one_probe_hydraulic_relief_cap_even_when_probe_fails_thermally(self):
        r_s1 = advise(dict(
            SAMPLE, layout_options_m=[120, 140, 160, 180], goal="first_acceptable",
            runs=[make_run(180, h="fail", metric_value=1.0)],
        ))
        self.assertEqual(r_s1["action"], "probe_shorter_for_hydraulic_relief")
        for perm in (
            [make_run(180, h="fail", metric_value=1.0), make_run(140, h="pass", metric_value=2.2)],
            [make_run(140, h="pass", metric_value=2.2), make_run(180, h="fail", metric_value=1.0)],
        ):
            r_s2 = advise(dict(SAMPLE, layout_options_m=[120, 140, 160, 180], goal="first_acceptable", runs=perm))
            self.assertEqual(r_s2["action"], "review_site_or_hydraulics")
            self.assertIsNone(r_s2["next_distance_m"])

    def test_29_golden_tri_fingerprint_safe_raw_rethresholding_and_quantitative_drawdown(self):
        d_init = dict(SAMPLE, kh_m_day=25.0, drawdown_limit_m=8.0, metric_limit=1.5, pass_if="lte",
                      criteria="10yr thermal breakthrough & drawdown within structured project thresholds")
        o_init = advise(d_init)
        pfp = o_init["comparability"]["physics_fingerprint"]
        crfp = o_init["comparability"]["criteria_fingerprint"]
        cfp = o_init["comparability"]["context_fingerprint"]
        raw_run = make_run(150, h="pass", t="pass", metric_value=1.25, drawdown_m=5.8,
                           physics_fingerprint=pfp, criteria_fingerprint=crfp, context_fingerprint=cfp)

        # Regulator tightens structured drawdown_limit_m to 5.0 m and metric_limit to 1.20 K (narrative `criteria` unchanged!):
        d_tight_def = dict(d_init, drawdown_limit_m=5.0, metric_limit=1.20, runs=[raw_run])
        o_def = advise(d_tight_def)
        self.assertIsNone(o_def["shortest_reported_pass_m"])
        self.assertEqual(o_def["comparability"]["rethresholdable_quarantined_count"], 1)

        o_re = advise(dict(d_tight_def, reevaluate_raw_on_policy_change=True))
        self.assertEqual(o_re["comparability"]["rethresholded_runs_count"], 1)
        self.assertEqual(o_re["evidence_summary"]["in_scope_thermal_fails"], 1)
        self.assertEqual(o_re["evidence_summary"]["in_scope_hydraulic_fails"], 1)

        o_phys_chg = advise(dict(d_tight_def, volume_m3=450000, reevaluate_raw_on_policy_change=True))
        self.assertEqual(o_phys_chg["comparability"]["rethresholded_runs_count"], 0)
        self.assertEqual(len(o_phys_chg["comparability"]["non_comparable_runs"]), 1)

    def test_30_epistemic_ledger_separates_stamp_verified_vs_conditional_unstamped_evidence(self):
        # 1) Unstamped run: goes to `conditional_unstamped_evidence`, NOT `verified_evidence.shortest_verified_pass_m`!
        o_un = advise(dict(
            SAMPLE, darcy_m_year=110.0, override_1d_risk_gates_with_3d_solver=True, assume_local_thermal_order=True,
            runs=[make_run(155, h="pass", metric_value=1.2)],
        ))
        ep_un = o_un["epistemic_ledger"]
        self.assertIsNone(ep_un["verified_evidence"]["shortest_verified_pass_m"])
        self.assertEqual(ep_un["conditional_unstamped_evidence"]["shortest_conditional_unstamped_pass_m"], 155.0)
        self.assertEqual(o_un["shortest_reported_pass_m"], 155.0)
        self.assertIn("override_1d_risk_gates_with_3d_solver", ep_un["user_assertions"])

        # 2) Stamp-verified run: goes to `verified_evidence.shortest_verified_pass_m`, NOT `conditional_unstamped_evidence`!
        cfp = advise(SAMPLE)["comparability"]["context_fingerprint"]
        o_sv = advise(dict(
            SAMPLE, assume_local_thermal_order=True,
            runs=[make_run(155, h="pass", metric_value=1.2, context_fingerprint=cfp)],
        ))
        ep_sv = o_sv["epistemic_ledger"]
        self.assertEqual(ep_sv["verified_evidence"]["shortest_verified_pass_m"], 155.0)
        self.assertIsNone(ep_sv["conditional_unstamped_evidence"]["shortest_conditional_unstamped_pass_m"])

    def test_31_analytical_missing_input_voi_ranking_and_stage2_invariance(self):
        d_sparse = {"volume_m3": 40000.0, "thickness_m": 25.0, "medium": "unknown"}
        o1 = advise(d_sparse)
        voi1 = o1["missing_input_voi"]
        self.assertTrue(len(voi1) >= 5)
        self.assertTrue(voi1[0]["can_trigger_blocking_gate"])
        o2 = advise(dict(d_sparse, layout_options_m=[60, 90, 120], batch_size=2, series_id="s", criteria="c"))
        self.assertEqual(o1["missing_input_voi"], o2["missing_input_voi"])
        self.assertEqual(o1["L2"], o2["L2"])

        d_full = {
            "volume_m3": 200000.0, "thickness_m": 30.0, "screen_m": 25.0,
            "injection_c": 25.0, "ambient_c": 14.0, "exposure_days": 180.0,
            "caq_j_m3_k": 2.4e6, "conductivity_w_m_k": 2.3,
            "darcy_m_year": 12.0, "flow_angle_deg": 60.0, "balance_ratio": 1.05,
            "kh_m_day": 25.0, "drawdown_limit_m": 8.0, "medium": "porous",
        }
        self.assertEqual(advise(d_full)["missing_input_voi"], [])

    def test_32_batch_size_2_complementary_probes_and_scale_invariance(self):
        for scen in (
            dict(SAMPLE, layout_options_m=[]),
            dict(SAMPLE, layout_options_m=[], goal="shortest_listed", assume_local_thermal_order=True,
                 runs=[make_run(120, metric_value=2.1), make_run(180, metric_value=1.1)]),
            dict(SAMPLE, layout_options_m=[],
                 layouts=[
                     {"layout_id": "NS-140", "corridor_id": "NS", "distance_m": 140},
                     {"layout_id": "NS-170", "corridor_id": "NS", "distance_m": 170},
                     {"layout_id": "EW-140", "corridor_id": "EW", "distance_m": 140},
                     {"layout_id": "EW-170", "corridor_id": "EW", "distance_m": 170},
                 ]),
        ):
            r_b1 = advise(dict(scen, batch_size=1))
            r_b2 = advise(dict(scen, batch_size=2))
            self.assertEqual(r_b1["next_distance_m"], r_b2["next_distance_m"])
            self.assertEqual(r_b1["next_layout_id"], r_b2["next_layout_id"])
            self.assertEqual(len(r_b2["batch_plan"]), 2)
            self.assertIsNotNone(r_b2["secondary_distance_m"])
            s1, s2 = r_b2["batch_plan"]
            self.assertFalse(s1["corridor_id"] == s2["corridor_id"] and math.isclose(s1["distance_m"], s2["distance_m"], abs_tol=1e-6))

        r_hr_b2 = advise(dict(SAMPLE, batch_size=2, layout_options_m=[120, 140, 160, 180], runs=[make_run(180, h="fail", metric_value=1.0)]))
        self.assertEqual(r_hr_b2["action"], "probe_shorter_for_hydraulic_relief")
        self.assertEqual(len(r_hr_b2["batch_plan"]), 1)
        self.assertIsNone(r_hr_b2["secondary_distance_m"])

        b_base = {
            "flow_m3_s": 0.08, "injection_days": 3.5, "thickness_m": 20.0, "screen_m": 16.0,
            "well_radius_m": 0.20, "injection_c": 35.0, "ambient_c": 15.0,
            "darcy_m_year": 15.0, "balance_ratio": 1.1, "medium": "porous",
            "layout_options_m": [], "batch_size": 2, "goal": "shortest_listed",
            "assume_local_thermal_order": True, "series_id": "sb", "criteria": "c",
        }
        rb1 = advise(b_base)
        s = 10.0
        b_sc = dict(b_base, flow_m3_s=b_base["flow_m3_s"]*s, injection_days=b_base["injection_days"]*(s**2),
                    thickness_m=b_base["thickness_m"]*s, screen_m=b_base["screen_m"]*s,
                    well_radius_m=b_base["well_radius_m"]*s, darcy_m_year=b_base["darcy_m_year"]/s)
        rbs = advise(b_sc)
        self.assertAlmostEqual(rbs["next_distance_m"] / rb1["next_distance_m"], s, places=6)
        self.assertAlmostEqual(rbs["secondary_distance_m"] / rb1["secondary_distance_m"], s, places=6)

    def test_33_calibrated_thiem_relief_from_measured_drawdown_m(self):
        d_border = dict(
            SAMPLE, kh_m_day=2.0, drawdown_limit_m=8.0, layout_options_m=[120, 140, 160, 180],
            runs=[make_run(180, h="fail", metric_value=1.0, drawdown_m=8.25)],
        )
        r_b = advise(d_border)
        self.assertEqual(r_b["action"], "probe_shorter_for_hydraulic_relief")
        self.assertIn(r_b["next_distance_m"], (120.0, 140.0, 160.0))

        d_severe = dict(
            SAMPLE, kh_m_day=40.0, drawdown_limit_m=8.0, layout_options_m=[120, 140, 160, 180],
            runs=[make_run(180, h="fail", metric_value=1.0, drawdown_m=14.5)],
        )
        r_s = advise(d_severe)
        self.assertEqual(r_s["action"], "review_site_or_hydraulics")
        self.assertIsNone(r_s["next_distance_m"])
        self.assertTrue(any("Measured hydraulic lever" in lv for lv in r_s["physical_levers"]))

    def test_34_rethreshold_and_stamp_migrates_only_matching_physics_and_criteria_raw_runs(self):
        d1 = dict(SAMPLE, kh_m_day=25.0, drawdown_limit_m=8.0, metric_limit=1.5, pass_if="lte",
                  criteria="10yr structured thermal and hydraulic thresholds")
        o1 = advise(d1)
        pfp1 = o1["comparability"]["physics_fingerprint"]
        crfp1 = o1["comparability"]["criteria_fingerprint"]
        cfp1 = o1["comparability"]["context_fingerprint"]

        d_edited = dict(
            d1, metric_limit=1.20, drawdown_limit_m=6.0,
            baseline_physics_fingerprint=pfp1, baseline_criteria_fingerprint=crfp1, baseline_context_fingerprint=cfp1,
            runs=[
                make_run(155, t="pass", h="pass", metric_value=1.30, drawdown_m=5.5, physics_fingerprint=pfp1, criteria_fingerprint=crfp1, context_fingerprint=cfp1),
                make_run(150, t="pass", h="pass", physics_fingerprint=pfp1, criteria_fingerprint=crfp1, context_fingerprint=cfp1),
                make_run(160, t="pass", h="pass", metric_value=1.05, drawdown_m=4.5, physics_fingerprint="0000deadbeef", criteria_fingerprint=crfp1, context_fingerprint="1111deadbeef"),
            ],
        )
        migrated, out_mig = rethreshold_and_stamp_project_dict(d_edited)
        new_cfp = out_mig["comparability"]["context_fingerprint"]
        self.assertEqual(migrated["runs"][0]["thermal"], "fail")
        self.assertEqual(migrated["runs"][0]["context_fingerprint"], new_cfp)
        self.assertEqual(migrated["runs"][1]["context_fingerprint"], cfp1)
        self.assertEqual(migrated["runs"][2]["physics_fingerprint"], "0000deadbeef")
        self.assertEqual(out_mig["evidence_summary"]["runs_comparable"], 1)
        self.assertEqual(out_mig["evidence_summary"]["runs_non_comparable"], 2)
        self.assertEqual(out_mig["evidence_summary"]["in_scope_thermal_fails"], 1)

    # --- STEP 2 AUDIT ROUND-2 REGRESSION TESTS (ALL 8 EXTERNAL FINDINGS) ---
    def test_35_blocker_effective_peak_flow_change_at_constant_volume_invalidates_old_pass(self):
        d1 = dict(
            thickness_m=30, injection_c=25, ambient_c=15, medium="porous",
            flow_m3_s=0.036, injection_days=100, load_factor=1.0,
            kh_m_day=20.0, drawdown_limit_m=8.0,
            layout_options_m=[130, 150, 170], goal="first_acceptable",
            series_id="s1", criteria="c", metric_limit=1.5, pass_if="lte", strict_comparability=True,
        )
        o1 = advise(d1)
        pfp1, crfp1, cfp1 = (
            o1["comparability"]["physics_fingerprint"],
            o1["comparability"]["criteria_fingerprint"],
            o1["comparability"]["context_fingerprint"],
        )
        d2 = dict(
            d1, flow_m3_s=0.072, injection_days=100, load_factor=0.5,
            runs=[make_run(150, h="pass", metric_value=1.2, series_id="s1",
                           physics_fingerprint=pfp1, criteria_fingerprint=crfp1, context_fingerprint=cfp1)],
        )
        o2 = advise(d2)
        self.assertEqual(o1["L0"]["volume_m3"], o2["L0"]["volume_m3"])
        self.assertNotEqual(pfp1, o2["comparability"]["physics_fingerprint"])
        self.assertIsNone(o2["shortest_reported_pass_m"])
        self.assertNotIn(o2["action"], ("stop_goal_met", "stop_goal_met_with_advisories"))

    def test_36_blocker_rethreshold_never_accepts_or_restamps_independent_criteria_text_edits(self):
        d1 = dict(SAMPLE, kh_m_day=25.0, drawdown_limit_m=8.0, criteria="10yr dT <= 1.5 K; drawdown <= 8 m")
        o1 = advise(d1)
        pfp1, crfp1, cfp1 = (
            o1["comparability"]["physics_fingerprint"],
            o1["comparability"]["criteria_fingerprint"],
            o1["comparability"]["context_fingerprint"],
        )
        d2 = dict(
            d1,
            criteria="10yr dT <= 1.5 K; drawdown <= 8 m; AND zero plume entry into protection zone",
            runs=[make_run(150, t="pass", h="pass", metric_value=1.2, drawdown_m=5.0,
                           physics_fingerprint=pfp1, criteria_fingerprint=crfp1, context_fingerprint=cfp1, criteria=d1["criteria"])],
        )
        stamped2, out2 = rethreshold_and_stamp_project_dict(d2)
        self.assertIsNone(out2["shortest_reported_pass_m"])
        self.assertNotIn(out2["action"], ("stop_goal_met", "stop_goal_met_with_advisories"))
        # Original run's criteria text and context_fingerprint MUST NOT be mutated!
        self.assertEqual(stamped2["runs"][0]["criteria"], d1["criteria"])
        self.assertEqual(stamped2["runs"][0]["context_fingerprint"], cfp1)

    def test_37_invalid_run_in_alternative_corridor_forces_review_existing_runs_as_primary_action(self):
        for g_mode in ("first_acceptable", "meet_spacing_goal"):
            d_ab = dict(
                SAMPLE, layout_options_m=[],
                layouts=[
                    {"layout_id": "A-120", "corridor_id": "A", "distance_m": 120},
                    {"layout_id": "A-140", "corridor_id": "A", "distance_m": 140},
                    {"layout_id": "B-160", "corridor_id": "B", "distance_m": 160},
                ],
                goal=g_mode, assume_local_thermal_order=True,
                runs=[
                    make_run(140, h="pass", metric_value=2.2, layout_id="A-140"),
                    {"distance_m": 160, "layout_id": "B-160", "quality": "invalid", "series_id": "demo-a"},
                ],
            )
            if g_mode == "meet_spacing_goal":
                d_ab["decision_max_m"] = 160.0
            o_ab = advise(d_ab)
            self.assertEqual(o_ab["action"], "review_existing_runs")
            self.assertIn(160.0, o_ab["review_m"])

    def test_38_voi_temperature_holds_known_input_fixed_and_never_inverts_range(self):
        # 1) Known T_inj=15 vs T_inj=115 with ambient_c=None -> perturbs ONLY ambient_c and gives distinct sensitivities!
        o15 = advise(dict(volume_m3=200000, thickness_m=30, injection_c=15.0, ambient_c=None, medium="porous"))
        o115 = advise(dict(volume_m3=200000, thickness_m=30, injection_c=115.0, ambient_c=None, medium="porous"))
        v15 = next(x for x in o15["missing_input_voi"] if x["parameter"] == "ambient_c")
        v115 = next(x for x in o115["missing_input_voi"] if x["parameter"] == "ambient_c")
        self.assertIn("fixed T_inj=15 C", v15["plausible_range_tested"])
        self.assertIn("fixed T_inj=115 C", v115["plausible_range_tested"])
        self.assertNotEqual(v15["delta_target_spacing_m"], v115["delta_target_spacing_m"])

        # 2) Known T_amb=100 with injection_c=None -> strictly ascending valid interval, never [106, 85]!
        o_a100 = advise(dict(volume_m3=200000, thickness_m=30, injection_c=None, ambient_c=100.0, medium="porous"))
        va100 = next(x for x in o_a100["missing_input_voi"] if x["parameter"] == "injection_c")
        self.assertTrue(va100["sensitivity_computable"])
        self.assertIn("fixed T_amb=100 C", va100["plausible_range_tested"])
        # Extract bracket numbers and verify lo < hi
        br_part = va100["plausible_range_tested"].split("[")[1].split("]")[0]
        lo_s, hi_s = [float(z.strip()) for z in br_part.split(",")]
        self.assertLess(lo_s, hi_s)

    def test_39_voi_hydraulic_preserves_base_effective_peak_flow(self):
        d_vh = dict(thickness_m=30, injection_c=25, ambient_c=15, medium="porous",
                    flow_m3_s=0.072, injection_days=100, load_factor=0.5)
        o_vh = advise(d_vh)
        self.assertAlmostEqual(o_vh["L0"]["effective_peak_flow_m3_s"], 0.072, places=6)
        vh_item = next(x for x in o_vh["missing_input_voi"] if "kh_m_day" in x["parameter"])
        self.assertIn("Q_peak=0.072 m^3/s", vh_item["plausible_range_tested"])
        self.assertTrue(vh_item["can_trigger_hydraulic_exceedance"])

    def test_40_auxiliary_levers_and_voi_never_crash_at_extreme_volume_boundaries(self):
        # 7a: Large volume from flow_m3_s * injection_days (4.32e9 > 1e9)
        o_mega = advise(dict(flow_m3_s=500.0, injection_days=100.0, thickness_m=30.0, medium="porous"))
        self.assertEqual(o_mega["L0"]["volume_m3"], 4.32e9)
        self.assertTrue(len(o_mega["missing_input_voi"]) >= 1)

        # 7b: Minimum volume_m3=0.001 divided across n=2..4 doublets in compute_physical_levers
        o_tiny = advise(dict(volume_m3=0.001, thickness_m=0.05, well_radius_m=0.001,
                             injection_c=25, ambient_c=15, medium="porous", layout_options_m=[0.01]))
        self.assertEqual(o_tiny["action"], "provisional_below_floor_test")
        self.assertTrue(len(o_tiny["physical_levers"]) >= 1)

    def test_41_batch2_accurate_geometric_role_and_no_wasteful_shorter_run_for_first_acceptable(self):
        # 1) Fail at 150m, cap=200m, goal='first_acceptable', monotone=True:
        #    Primary is 200m (at cap); a shorter 175m probe has zero decision value for first_acceptable -> 1-slot batch!
        o_fa = advise(dict(
            SAMPLE, layout_options_m=[], land_max_m=200.0, goal="first_acceptable",
            assume_local_thermal_order=True, batch_size=2,
            runs=[make_run(150, h="pass", metric_value=2.4)],
        ))
        self.assertEqual(o_fa["next_distance_m"], 200.0)
        self.assertEqual(len(o_fa["batch_plan"]), 1)
        self.assertIsNone(o_fa["secondary_distance_m"])

        # 2) Same state under goal='shortest_listed': 175m IS useful for refinement, and MUST be labeled 'intermediate_interval_probe'!
        o_sl = advise(dict(
            SAMPLE, layout_options_m=[], land_max_m=200.0, goal="shortest_listed",
            assume_local_thermal_order=True, batch_size=2,
            runs=[make_run(150, h="pass", metric_value=2.4)],
        ))
        self.assertEqual(o_sl["next_distance_m"], 200.0)
        self.assertEqual(len(o_sl["batch_plan"]), 2)
        self.assertLess(o_sl["secondary_distance_m"], 200.0)
        self.assertEqual(o_sl["batch_plan"][1]["role"], "intermediate_interval_probe")

    # --- ROUND-3 EXTERNAL AUDIT + PROACTIVE SELF-AUDIT REGRESSION TESTS (TESTS 42..47) ---
    def test_42_r3_pass_if_direction_flip_without_raw_thermal_metric_never_rethresholds(self):
        d1 = dict(
            SAMPLE, kh_m_day=25.0, drawdown_limit_m=8.0, strict_comparability=True,
            criteria="10yr thermal & hydraulic limits", metric_limit=1.5, pass_if="lte",
        )
        o1 = advise(d1)
        pfp, crfp, cfp = (
            o1["comparability"]["physics_fingerprint"],
            o1["comparability"]["criteria_fingerprint"],
            o1["comparability"]["context_fingerprint"],
        )
        row_no_mv_no_pif = {
            "distance_m": 150, "quality": "checked", "thermal": "pass", "hydraulic": "pass",
            "drawdown_m": 5.0, "metric_limit": 1.5, "series_id": "demo-a",
            "physics_fingerprint": pfp, "criteria_fingerprint": crfp, "context_fingerprint": cfp,
        }
        d2 = dict(d1, pass_if="gte", runs=[row_no_mv_no_pif])
        st2, out2 = rethreshold_and_stamp_project_dict(d2)
        self.assertIsNone(out2["shortest_reported_pass_m"])
        self.assertNotIn(out2["action"], ("stop_goal_met", "stop_goal_met_with_advisories"))
        self.assertEqual(st2["runs"][0]["context_fingerprint"], cfp)

    def test_43_r3_fingerprint_and_threshold_evaluation_precision_isomorphism(self):
        d1 = dict(SAMPLE, metric_limit=1.5, pass_if="lte")
        fp1 = advise(d1)["comparability"]["context_fingerprint"]

        # 1.5 -> 1.4999999 MUST change fingerprint, quarantine binary pass, and quarantine (never crash!) raw 1.5 pass!
        d2_bin = dict(
            d1, metric_limit=1.4999999,
            runs=[{"distance_m": 150, "quality": "checked", "thermal": "pass", "hydraulic": "pass",
                   "series_id": "demo-a", "context_fingerprint": fp1}],
        )
        o2_bin = advise(d2_bin)
        self.assertNotEqual(fp1, o2_bin["comparability"]["context_fingerprint"])
        self.assertIsNone(o2_bin["shortest_reported_pass_m"])

        d2_raw = dict(
            d1, metric_limit=1.4999999,
            runs=[{"distance_m": 150, "quality": "checked", "thermal": "pass", "metric_value": 1.5, "hydraulic": "pass",
                   "series_id": "demo-a", "context_fingerprint": fp1}],
        )
        o2_raw = advise(d2_raw)
        self.assertIsNone(o2_raw["shortest_reported_pass_m"])
        self.assertEqual(len(o2_raw["comparability"]["non_comparable_runs"]), 1)

    def test_44_r3_no_layout_id_collision_on_close_7_digit_distances(self):
        o_col = advise(dict(
            SAMPLE, layout_options_m=[],
            runs=[make_run(150.0, h="pass", metric_value=2.0), make_run(150.0004, h="pass", metric_value=1.2)],
        ))
        self.assertNotEqual(o_col["action"], "reconcile_evidence")
        self.assertEqual(o_col["shortest_reported_pass_m"], 150.0004)
        self.assertEqual(o_col["shortest_reported_pass_layout_id"], "dist:150.0004")

        o_lo = advise(dict(SAMPLE, layout_options_m=[150.0, 150.0004]))
        self.assertEqual([r["layout_id"] for r in o_lo["stage3"]], ["dist:150", "dist:150.0004"])

    def test_45_r3_screen_voi_respects_public_0_05m_minimum_bound(self):
        # At thickness_m=0.05 m, public screen_m domain [0.05, 0.05] is a singleton -> sensitivity_computable is False (never tests 0.02 m!)
        o_min = advise(dict(volume_m3=1000.0, thickness_m=0.05, medium="porous"))
        v_min = next(x for x in o_min["missing_input_voi"] if x["parameter"] == "screen_m")
        self.assertFalse(v_min["sensitivity_computable"])
        self.assertNotIn("0.02", v_min["plausible_range_tested"])

        # At thickness_m=0.10 m, tests [0.05, 0.10] m (clamped to public 0.05 m floor!)
        o_10 = advise(dict(volume_m3=1000.0, thickness_m=0.10, medium="porous"))
        v_10 = next(x for x in o_10["missing_input_voi"] if x["parameter"] == "screen_m")
        self.assertTrue(v_10["sensitivity_computable"])
        self.assertIn("[0.05", v_10["plausible_range_tested"])

    def test_46_proactive_unstamped_run_never_promoted_by_rethreshold_in_strict_mode(self):
        d0 = dict(SAMPLE, strict_comparability=True, metric_limit=1.5, pass_if="lte", criteria="10yr structured limits")
        o0 = advise(d0)
        d_re = dict(
            d0, metric_limit=1.4, reevaluate_raw_on_policy_change=True,
            baseline_physics_fingerprint=o0["comparability"]["physics_fingerprint"],
            baseline_criteria_fingerprint=o0["comparability"]["criteria_fingerprint"],
            baseline_context_fingerprint=o0["comparability"]["context_fingerprint"],
            runs=[{"distance_m": 150.0, "quality": "checked", "metric_value": 1.1, "hydraulic": "pass", "series_id": "demo-a"}],
        )
        o_re = advise(d_re)
        self.assertIsNone(o_re["shortest_reported_pass_m"])
        self.assertIsNone(o_re["epistemic_ledger"]["verified_evidence"]["shortest_verified_pass_m"])

    def test_47_proactive_out_of_scope_conflicts_and_divergences_never_block_in_scope_decisions(self):
        # 1) Conflict at 1.0 m (< min_phys_well_sep=2.0 m) does NOT block testing 150.0 m
        r_below = advise(dict(
            SAMPLE, well_radius_m=0.50, layout_options_m=[1.0, 150.0],
            runs=[make_run(1.0, metric_value=1.1), make_run(1.0, metric_value=2.5)],
        ))
        self.assertNotEqual(r_below["action"], "reconcile_evidence")
        self.assertEqual(r_below["next_distance_m"], 150.0)

        # 2) Same-distance divergence at 200.0 m (> land_max_m=150.0 m) does NOT block valid pass at 140.0 m
        r_above = advise(dict(
            SAMPLE, layout_options_m=[], land_max_m=150.0,
            runs=[
                make_run(200.0, metric_value=1.1, layout_id="OUT-A"),
                make_run(200.0, metric_value=2.5, layout_id="OUT-B"),
                make_run(140.0, metric_value=1.1, layout_id="IN-A"),
            ],
        ))
        self.assertNotEqual(r_above["action"], "review_layout_identity")
        self.assertEqual(r_above["shortest_reported_pass_m"], 140.0)

def build_interactive_export(d: Dict[str, Any]) -> Dict[str, Any]:
    """Builds an honest JSON project file from interactive entries with ZERO fabricated unconfirmed limits."""
    export_d = dict(EMPTY_TEMPLATE)
    if "flow_m3_s" in d:
        export_d.pop("volume_m3", None)
    export_d.update(d)
    export_d["series_id"] = export_d.get("series_id") or "site-01"
    export_d["runs"] = []

    if not export_d.get("criteria"):
        parts: List[str] = []
        if export_d.get("horizon_years") is not None:
            parts.append(f"{export_d['horizon_years']:g}yr")
        if export_d.get("metric_limit") is not None and export_d.get("pass_if") is not None:
            op_s = "<=" if export_d["pass_if"] == "lte" else ">="
            mname = export_d.get("metric_name") or "thermal_metric"
            munit = f" {export_d['metric_unit']}" if export_d.get("metric_unit") else ""
            parts.append(f"{mname} {op_s} {export_d['metric_limit']:g}{munit}")
        if export_d.get("drawdown_limit_m") is not None:
            parts.append(f"drawdown <= {export_d['drawdown_limit_m']:g} m")
        export_d["criteria"] = "; ".join(parts) if parts else ""

    saved_out = advise(export_d)
    export_d["baseline_physics_fingerprint"] = saved_out["comparability"]["physics_fingerprint"]
    export_d["baseline_criteria_fingerprint"] = saved_out["comparability"]["criteria_fingerprint"]
    export_d["baseline_context_fingerprint"] = saved_out["comparability"]["context_fingerprint"]
    return export_d


def print_report(o: Dict[str, Any]) -> None:
    l0, l2, ev_s, drv = o["L0"], o["L2"], o["evidence_summary"], o["decision_driver"]
    print(f"=== ATES BCOS {o['version']} ({o['search_mode']}) | {o['action']} ===")
    print(f"Reason:   {o['reason']}")
    d2l = f" | dist_to_limit={drv['distance_to_limit']}" if drv.get("distance_to_limit") else ""
    print(f"Driver:   [{drv['origin']} | {drv['validity_status']}] {drv['limiting_factor']}{d2l} -> {drv['what_changes_decision']}")
    sats = l0["satellites"]
    print(
        f"L0 Core:  R_full={l0['radius_full_m']:.2f} m | R_scr={l0['radius_screen_only_m']} | N_cond={l0['n_conduction_full']} | "
        f"dT={l0['contrast_k']} K | B_buoy={l0['b_buoy']}"
    )
    print(
        f"Satell.:  drift(active={sats['ambient_drift']['active']}, D_f={sats['ambient_drift']['drift_ratio_full']}, axial={sats['ambient_drift']['axial_drift_ratio_full']}) | "
        f"balance(active={sats['energy_balance']['active']}, imb={sats['energy_balance']['imbalance']})"
    )
    if sats["hydraulic_thiem"]:
        ht = sats["hydraulic_thiem"]
        print(f"Hyd Sat:  Thiem est={ht['estimated_drawdown_m']} m / {ht['drawdown_limit_m']} m (ratio={ht['drawdown_ratio']}, {ht['status']})")
    if o["L1_at_target"]:
        l1 = o["L1_at_target"]
        print(f"L1 (@{l1['evaluated_at_distance_m']:.1f} m): full={l1['eta_proxy_full']} (heuristic band {l1['heuristic_band_full'][0]}-{l1['heuristic_band_full'][1]})")
    print(
        f"L2:       viability={l2['site_viability']} | floor={l2['policy_floor_m']:.2f} m | "
        f"target={l2['policy_target_m']:.2f} m | cold_start={l2['cold_start_neutral_m']:.2f} m | step={o['meaningful_step_m']:g} m"
    )
    print(
        f"Evidence: comparable={ev_s['runs_comparable']}/{ev_s['runs_total_supplied']} (non_comp={ev_s['runs_non_comparable']}, "
        f"pass={ev_s['in_scope_passes']}, t_fail={ev_s['in_scope_thermal_fails']}, h_fail={ev_s['in_scope_hydraulic_fails']}) | fp={o['comparability']['context_fingerprint']}"
    )
    for k in (
        "next_distance_m", "recommended_window_m", "next_layout_id", "next_corridor_id",
        "secondary_distance_m", "secondary_layout_id", "secondary_corridor_id",
        "shortest_reported_pass_m", "out_of_envelope_reported_pass_m",
        "tested_thermal_transition_m", "review_m", "deferred_m",
    ):
        if o.get(k) not in (None, []):
            print(f"  {k}: {o[k]}")
    if len(o.get("batch_plan") or []) > 1:
        print("  batch_plan (parallel ModelMuse queue):")
        for bp in o["batch_plan"]:
            print(f"    - slot {bp['slot']} [{bp['role']}]: L={bp['distance_m']} m (layout={bp['layout_id']}, corridor={bp['corridor_id']}, status={bp['spacing_status']})")
    if o.get("missing_input_voi"):
        top_v = o["missing_input_voi"][:3]
        voi_s = "; ".join(
            f"#{v['priority_rank']} {v['parameter']} (dL={v['delta_target_spacing_m']}m/{v['relative_spacing_swing_pct']}%, d_eta={v['delta_eta_proxy']}, gate_risk={v['can_trigger_blocking_gate']})"
            for v in top_v
        )
        print(f"  missing_input_voi (top): {voi_s}")
    if o["physical_levers"]:
        print("  physical_levers:")
        for lv in o["physical_levers"]:
            print(f"    - {lv}")
    if o["open_advisories"]:
        print(f"  open_advisories: {', '.join(o['open_advisories'])}")
    if l2["envelope_vetoes"]:
        print(f"  envelope_vetoes: {', '.join(l2['envelope_vetoes'])}")
    if l2["screening_risk_gates"]:
        print(f"  screening_risk_gates: {', '.join(l2['screening_risk_gates'])}")
    if o["stage3"]:
        print("\nStage 3 Comparison:")
        print(f"  {'Layout':<12} {'Corr':<6} {'L (m)':>8} {'L/R_f':>6} {'eta_f (band)':>16} {'Spacing':<18} {'Evidence':<30} {'Metric (m)'}")
        for r in o["stage3"]:
            eta_s = "N/A" if r["eta_proxy_full"] is None else f"{r['eta_proxy_full']:.2f} ({r['heuristic_band_full'][0]:.2f}-{r['heuristic_band_full'][1]:.2f})"
            m_s = "" if r["metric_value"] is None else f"{r['metric_value']:g} ({r['signed_margin']:+.2f})"
            print(f"  {r['layout_id']:<12} {r['corridor_id']:<6} {r['distance_m']:>8.2f} {r['ratio_full']:>6.2f} {eta_s:>16} {r['spacing_status']:<18} {r['run_evidence']:<30} {m_s}")
    print(f"\n{o['limitations']}")


def _prompt_float(label: str, default: Optional[float] = None, required: bool = False) -> Optional[float]:
    suffix = f" [default {default}]" if default is not None else (" [required]" if required else " [Enter to skip]")
    while True:
        raw = input(f"  {label}{suffix}: ").strip()
        if not raw:
            if default is not None:
                return default
            if not required:
                return None
            print("    Required value.")
            continue
        try:
            v = float(raw)
            if not math.isfinite(v):
                raise ValueError
            return v
        except ValueError:
            print("    Invalid number, try again.")


def _prompt_choice(label: str, choices: Tuple[str, ...], default: str) -> str:
    opts = "/".join(choices)
    while True:
        raw = input(f"  {label} ({opts}) [default {default}]: ").strip().lower()
        if not raw:
            return default
        if raw in choices:
            return raw
        print(f"    Invalid choice, expected one of: {opts}")


def run_interactive() -> int:
    print("=== ATES BCOS v5.4 Interactive Mode (Terminal / PowerShell) ===")
    print("Press Enter on any optional field to skip it (skipped fields remain null - no hidden defaults).\n")
    try:
        print("[1/3] Required Core Inputs")
        mode = _prompt_choice("Supply seasonal volume or flow+days?", ("volume", "flow"), "volume")
        d: Dict[str, Any] = {}
        if mode == "volume":
            d["volume_m3"] = _prompt_float("Seasonal injected volume (m^3)", required=True)
        else:
            d["flow_m3_s"] = _prompt_float("Flow rate Q (m^3/s - NOT m^3/h!)", required=True)
            d["injection_days"] = _prompt_float("Injection duration (days)", default=180.0, required=True)
            lf = _prompt_float("Load factor (0.05-1.0)", default=1.0)
            if lf is not None:
                d["load_factor"] = lf

        d["thickness_m"] = _prompt_float("Aquifer thickness H (m)", required=True)

        print("\n[2/3] Optional Core & Physical Satellites (Enter to skip)")
        for key, label in (
            ("screen_m", "Screen length (m)"),
            ("injection_c", "Injection temperature (C)"),
            ("ambient_c", "Ambient temperature (C)"),
            ("darcy_m_year", "Ambient Darcy flux q (m/year)"),
            ("flow_angle_deg", "Flow angle to doublet axis (0=parallel, 90=perp)"),
            ("balance_ratio", "Seasonal energy balance ratio (1.0=balanced)"),
            ("kh_m_day", "Hydraulic conductivity Kh (m/day) [for Thiem check]"),
            ("drawdown_limit_m", "Max allowed drawdown (m) [for Thiem check]"),
        ):
            val = _prompt_float(label)
            if val is not None:
                d[key] = val

        d["medium"] = _prompt_choice("Medium type", MEDIA, "porous")
        d["profile"] = _prompt_choice("Screening profile", tuple(POLICY.keys()), "balanced")

        print("\n[3/3] Optional Parcel, Search Step & Acceptance Criteria (Enter to skip)")
        raw_layouts = input("  Candidate distances in meters, comma-separated (e.g. 150,240,350,500) [Enter for continuous]: ").strip()
        if raw_layouts:
            d["layout_options_m"] = [float(x.strip()) for x in raw_layouts.split(",") if x.strip()]
        else:
            gs = _prompt_float("Uniform spacing search increment grid_step_m (m)")
            if gs is not None:
                d["grid_step_m"] = gs
        land = _prompt_float("Max parcel distance land_max_m (m)")
        if land is not None:
            d["land_max_m"] = land
        d["goal"] = _prompt_choice("Search goal", GOALS, "shortest_listed")
        if d["goal"] == "meet_spacing_goal":
            d["decision_max_m"] = _prompt_float("Target spacing cap decision_max_m (m)", required=True)
        hy = _prompt_float("Simulation horizon horizon_years (years)")
        if hy is not None:
            d["horizon_years"] = hy
        mlim = _prompt_float("Quantitative thermal limit metric_limit (e.g. 1.5 for dT_max)")
        if mlim is not None:
            d["metric_limit"] = mlim
            d["pass_if"] = _prompt_choice("Pass condition pass_if", PASS_IF_MODES, "lte")
            d["metric_name"] = "breakthrough_dT" if d["pass_if"] == "lte" else "recovery_eta"
            d["metric_unit"] = "K" if d["pass_if"] == "lte" else "ratio"
        d["assume_local_thermal_order"] = True

        out = advise(d)
        print()
        print_report(out)

        save_path = input("\nSave these inputs to a JSON file for later ModelMuse runs? (filename or Enter to skip): ").strip()
        if save_path:
            if not save_path.lower().endswith(".json"):
                save_path += ".json"
            export_d = build_interactive_export(d)
            Path(save_path).write_text(json.dumps(export_d, indent=2, allow_nan=False), encoding="utf-8")
            print(f"Saved honest project template to {save_path} (fp={export_d['baseline_context_fingerprint']}).")
            if not export_d["criteria"]:
                print("Note: skipped criteria/limits were left empty (no hidden defaults). Fill `criteria` (and optional `metric_limit` + `pass_if`) before adding `runs`.")
            print(f"Next time run: python ates_bcos_v5_4.py --input {save_path}")
        return 0
    except (ValueError, EOFError, KeyboardInterrupt) as exc:
        print(f"\nStopped: {exc}")
        return 1


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(errors="replace")
        except Exception:
            pass

    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    m = p.add_mutually_exclusive_group(required=False)
    for flag in ("audit", "demo", "template", "interactive"):
        m.add_argument("--" + flag, action="store_true")
    m.add_argument("--input", type=Path)
    p.add_argument("--json", action="store_true")
    p.add_argument("--stamp", action="store_true", help="Stamp physics/context fingerprints onto comparable runs (preserves quarantine on edited projects)")
    p.add_argument("--rethreshold", action="store_true", help="Re-evaluate raw quantitative runs whose physics_fingerprint matches current physics under updated policy limits")
    args = p.parse_args()

    if (args.stamp or args.rethreshold) and not args.input:
        p.error("--stamp and --rethreshold require --input <project.json>")
    if args.interactive or not any((args.audit, args.demo, args.template, args.input)):
        return run_interactive()
    if args.audit:
        res = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Audit))
        return 0 if res.wasSuccessful() else 1
    if args.template:
        print(json.dumps(EMPTY_TEMPLATE, indent=2, allow_nan=False))
        return 0
    if args.demo:
        print(json.dumps(demo(), indent=2, allow_nan=False))
        return 0
    try:
        data = json.loads(args.input.read_text(encoding="utf-8-sig"))
        if args.rethreshold and args.stamp:
            stamped_data, out = rethreshold_and_stamp_project_dict(data)
            args.input.write_text(json.dumps(stamped_data, indent=2, allow_nan=False), encoding="utf-8")
        elif args.rethreshold:
            out = advise(dict(data, reevaluate_raw_on_policy_change=True))
        elif args.stamp:
            out_init = advise(data)
            stamped_data = stamp_project_dict(data, out_init)
            args.input.write_text(json.dumps(stamped_data, indent=2, allow_nan=False), encoding="utf-8")
            out = advise(stamped_data)
        else:
            out = advise(data)
    except (ValueError, TypeError, OSError) as exc:
        p.error(str(exc))
    if args.json:
        print(json.dumps(out, indent=2, allow_nan=False))
    else:
        print_report(out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
