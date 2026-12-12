#!/usr/bin/env python3
"""ATES Screening & Adaptive Run-Guidance Advisor — BCOS v4.7.1 (Hardened Decision & Evidence Contracts).

Python 3.10+, standard library only.

Key hardenings in v4.7.1 (all audited in --audit):
- P0 · Layout & Run Comparability Contract:
    * Supports distinct `layout_id` values at the same distance (no false conflicts).
    * Computes a deterministic `context_fingerprint` from physical conditions + criteria +
      optional model_version/horizon. Non-comparable runs (changed volume, criteria, series_id,
      or fingerprint) are preserved in `non_comparable_runs` and excluded from active decisions.
- P0 · Hard Gate Precedence Over Stop:
    * Out-of-envelope / blocking site gates ALWAYS override `stop_goal_met`, even if a historical
      pass exists in `runs`. Non-blocking advisories (e.g., HT > 40 °C) may stop spacing sweeps
      for the stated goal, but remain explicitly open in `open_advisories`.
- P1 · Explicit Termination Taxonomy:
    * Separates `stop_goal_met`, `stop_tolerance_reached` (bracket <= meaningful_step_m),
      `stop_bracket_exhausted` (no listed option inside bracket, gap > tol), and `stop_listed_search`.
- P1 · Thermal-Only Ordering & Incomplete Run Visibility:
    * Non-monotonic thermal check uses ALL comparable thermal passes (even when hydraulic is unknown),
      while full pass still requires thermal=pass AND hydraulic=pass in a SINGLE run.
    * Relevant incomplete/unresolved runs are always surfaced in `review_m` (never silently skipped).
- P1 · Exact Cap Arithmetic & `too_close` Policy Consistency:
    * All decisions and caps use exact unrounded floats (rounding only in CLI display); suggested
      distances NEVER exceed `land_max_m` or `decision_max_m`.
    * Layouts classified as `too_close` are excluded from normal recommendation unless the engineer
      explicitly enables `allow_below_policy_floor=True` for a diagnostic test.
- P1 · Dual-Geometry Alignment, Missing-Data Viability & Heuristic Band Naming:
    * `L1_at_target` evaluates BOTH `full` and `screen_only` at the exact same physical distance
      (`L2.policy_target_m`). Missing temperatures are flagged in `unverified_inputs` and prevent
      reporting `screened_ok`. Uncertainty intervals are labeled `heuristic_screening_band`.

Usage:
  python ates_bcos_v4_7_1.py --audit
  python ates_bcos_v4_7_1.py --demo
  python ates_bcos_v4_7_1.py --template
  python ates_bcos_v4_7_1.py --input project.json [--json]
"""
from __future__ import annotations

import argparse
from dataclasses import dataclass
import hashlib
import json
import math
from pathlib import Path
import unittest
from typing import Any, Dict, List, Optional, Tuple

# =============================================================================
# CONSTANTS, TEXTBOOK WATER TABLES & SCREENING POLICIES
# =============================================================================
CW = 4.18e6             # Water volumetric heat capacity [J/(m^3·K)]
RHO_REF = 1000.0        # Reference water density [kg/m^3]
DEFAULT_CAQ = 2.50e6    # Generic alluvial sand volumetric heat capacity [J/(m^3·K)]
DEFAULT_LAMBDA = 2.40   # Generic alluvial sand bulk thermal conductivity [W/(m·K)]
DEFAULT_EXPOSURE_DAYS = 180.0
EPS = 1e-12

# Saturated liquid water density [kg/m^3] from IAPWS-95 / NIST (0-120 °C; <0.1 kg/m^3 interp error)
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
RESULTS = ("pass", "fail", "unknown")
QUALITY = ("checked", "invalid", "unknown")
MARGINS = ("near", "far", "unknown")
START_BIASES = ("neutral", "wider", "shorter")
GOALS = ("first_acceptable", "meet_spacing_goal", "shortest_listed")
MEDIA = ("unknown", "porous", "fractured")


def water_density_kg_m3(temp_c: float) -> float:
    """Piecewise-linear IAPWS-95 saturated liquid water density [kg/m^3], valid 0-120 °C."""
    if not math.isfinite(temp_c) or not 0.0 <= temp_c <= 120.0:
        raise ValueError(f"temperature_c must be in [0, 120] (got {temp_c})")
    for i in range(len(_WATER_RHO_TABLE) - 1):
        t0, r0 = _WATER_RHO_TABLE[i]
        t1, r1 = _WATER_RHO_TABLE[i + 1]
        if t0 <= temp_c <= t1:
            frac = (temp_c - t0) / (t1 - t0)
            return r0 + frac * (r1 - r0)
    return _WATER_RHO_TABLE[-1][1]


def water_viscosity_pa_s(temp_c: float) -> float:
    """Liquid water dynamic viscosity [Pa·s] (Vogel equation, <1% error 0-120 °C)."""
    return 2.414e-5 * (10.0 ** (247.8 / ((temp_c + 273.15) - 140.0)))


MU_20C = water_viscosity_pa_s(20.0)


def num(val: Any, key: str, lo: float = 0.001, hi: float = 1e7) -> float:
    if type(val) not in (int, float) or not math.isfinite(val) or not lo <= val <= hi:
        raise ValueError(f"{key}: expected finite number in [{lo}, {hi}]")
    return float(val)


def opt_num(d: Dict[str, Any], key: str, lo: float = 0.001, hi: float = 1e7) -> Optional[float]:
    return None if d.get(key) is None else num(d[key], key, lo, hi)


def req_text(val: Any, key: str) -> str:
    if not isinstance(val, str) or not val.strip():
        raise ValueError(f"{key}: expected nonempty text")
    return val.strip()


def opt_text(d: Dict[str, Any], key: str) -> Optional[str]:
    v = d.get(key)
    if v is None:
        return None
    return req_text(v, key)


def opt_list(d: Dict[str, Any], key: str) -> List[Any]:
    arr = d.get(key, [])
    if not isinstance(arr, list):
        raise ValueError(f"{key} must be a list")
    return arr


# =============================================================================
# L0: PURE PHYSICAL SCALES & DIMENSIONLESS GROUPS (NO DECISIONS/WARNINGS/RUNS)
# =============================================================================
@dataclass(frozen=True)
class GeometryScenario:
    thickness_m: float
    radius_m: float
    n_conduction: float
    drift_ratio: Optional[float]


@dataclass(frozen=True)
class L0State:
    volume_m3: float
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
    darcy_m_year: Optional[float]
    balance_ratio: Optional[float]
    imbalance: Optional[float]
    medium: str
    l_diff_m: float
    full: GeometryScenario
    screen_only: Optional[GeometryScenario]

    @property
    def conservative_radius_m(self) -> float:
        return max(self.full.radius_m, self.screen_only.radius_m if self.screen_only else 0.0)


def compute_l0(d: Dict[str, Any]) -> L0State:
    volume = opt_num(d, "volume_m3", 0.001, 1e9)
    flow = opt_num(d, "flow_m3_s", 1e-10, 100.0)
    inj_days = opt_num(d, "injection_days", 0.001, 365.0)
    load_factor = opt_num(d, "load_factor", 0.05, 1.0)

    if volume is not None:
        if flow is not None or inj_days is not None or load_factor is not None:
            raise ValueError("Supply volume_m3 OR flow_m3_s + injection_days (with optional load_factor), not both.")
    elif flow is not None and inj_days is not None:
        lf = 1.0 if load_factor is None else load_factor
        volume = num(flow * inj_days * 86400.0 * lf, "computed volume_m3", 0.001, 1e9)
    else:
        raise ValueError("Supply volume_m3 OR both flow_m3_s and injection_days.")

    thickness = num(d.get("thickness_m"), "thickness_m", 0.05, 1e4)
    screen = opt_num(d, "screen_m", 0.05, thickness)

    exp_in = opt_num(d, "exposure_days", 0.01, 365.0)
    if exp_in is not None:
        exposure_days = exp_in
        exposure_assumed = False
    elif inj_days is not None:
        exposure_days = inj_days
        exposure_assumed = False
    else:
        exposure_days = DEFAULT_EXPOSURE_DAYS
        exposure_assumed = True

    caq_in = opt_num(d, "caq_j_m3_k", 1e5, 1e7)
    caq_used = DEFAULT_CAQ if caq_in is None else caq_in
    caq_assumed = caq_in is None

    lam_in = opt_num(d, "conductivity_w_m_k", 0.01, 20.0)
    lam_used = DEFAULT_LAMBDA if lam_in is None else lam_in
    lam_assumed = lam_in is None

    ti = opt_num(d, "injection_c", 0.0, 120.0)
    ta = opt_num(d, "ambient_c", 0.0, 120.0)
    darcy = opt_num(d, "darcy_m_year", 0.0, 1e5)
    balance = opt_num(d, "balance_ratio", 0.01, 100.0)

    medium = d.get("medium", "unknown")
    if medium not in MEDIA:
        raise ValueError(f"medium must be one of {MEDIA}")

    t_sec = exposure_days * 86400.0
    l_diff = math.sqrt((lam_used / caq_used) * t_sec)
    drift_travel = None if darcy is None else darcy * (CW / caq_used) * (exposure_days / 365.0)

    def make_scenario(h_val: float) -> GeometryScenario:
        r = math.sqrt(volume * CW / (math.pi * h_val * caq_used))
        n_cond = ((2.0 / max(r, EPS)) + (2.0 / max(h_val, EPS))) * l_diff
        d_f = None if drift_travel is None else drift_travel / max(r, EPS)
        return GeometryScenario(thickness_m=h_val, radius_m=r, n_conduction=n_cond, drift_ratio=d_f)

    full = make_scenario(thickness)
    screen_only = None if (screen is None or math.isclose(screen, thickness, abs_tol=EPS)) else make_scenario(screen)

    contrast_k: Optional[float] = None
    b_buoy: Optional[float] = None
    if ti is not None and ta is not None:
        contrast_k = abs(ti - ta)
        drho = abs(water_density_kg_m3(ti) - water_density_kg_m3(ta))
        t_mean = 0.5 * (ti + ta)
        b_buoy = (drho / RHO_REF) * (MU_20C / water_viscosity_pa_s(t_mean)) * 100.0

    imbalance = None if balance is None else max(balance, 1.0 / balance) - 1.0

    return L0State(
        volume_m3=volume, thickness_m=thickness, screen_m=screen,
        exposure_days=exposure_days, exposure_assumed=exposure_assumed,
        caq_used=caq_used, caq_assumed=caq_assumed,
        lambda_used=lam_used, lambda_assumed=lam_assumed,
        injection_c=ti, ambient_c=ta, contrast_k=contrast_k, b_buoy=b_buoy,
        darcy_m_year=darcy, balance_ratio=balance, imbalance=imbalance,
        medium=medium, l_diff_m=l_diff, full=full, screen_only=screen_only,
    )


# =============================================================================
# L1: PURE FROZEN POROUS-MEDIUM RECOVERY PROXY (NUMBERS ONLY — ZERO BANDS/NOTES)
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


def compute_l1_proxy(l0: L0State, scen: GeometryScenario, ratio: float) -> Optional[L1Proxy]:
    """
    Pure dimensionless recovery mapping for an idealized homogeneous porous medium.
    - Returns None ONLY when thermal contrast is explicitly zero.
    - Never checks medium_type, never builds uncertainty bands or advice text,
      and is never mutated by numerical simulation runs.
    """
    if l0.contrast_k is not None and l0.contrast_k <= EPS:
        return None

    eta_base = 0.90 * math.exp(-0.40 * scen.n_conduction)

    drift_assumed = scen.drift_ratio is None
    m_drift = 1.0 if drift_assumed else math.exp(-0.5 * (scen.drift_ratio ** 2))

    buoy_assumed = l0.b_buoy is None
    m_buoy = 1.0 if buoy_assumed else 1.0 / (1.0 + 0.04 * l0.b_buoy)

    bal_assumed = l0.imbalance is None
    m_bal = 1.0 if bal_assumed else 1.0 / (1.0 + 0.30 * max(0.0, l0.imbalance - 0.10))

    r = max(0.0, ratio)
    f_sp = -math.expm1(-math.log(2.0) * (r * r))  # exact 1 - 2^(-r^2)
    eta_single = eta_base * m_drift * m_buoy * m_bal
    eta = max(0.0, min(0.90, eta_single * f_sp))

    return L1Proxy(
        eta_single_base=eta_base,
        m_drift=m_drift,
        m_buoy=m_buoy,
        m_bal=m_bal,
        eta_single=eta_single,
        f_spacing=f_sp,
        eta=eta,
        drift_assumed_zero=drift_assumed,
        buoyancy_assumed_low=buoy_assumed,
        balance_assumed_neutral=bal_assumed,
    )


# =============================================================================
# L2: ENGINEERING GATES, POLICY ANCHORS, ENVELOPE & HEURISTIC SCREENING BANDS
# =============================================================================
@dataclass(frozen=True)
class L2Gates:
    blocking_alerts: Tuple[str, ...]
    advisory_alerts: Tuple[str, ...]
    unverified_inputs: Tuple[str, ...]
    assumptions: Tuple[str, ...]
    policy_floor_r: float
    policy_target_r: float
    policy_floor_m: float
    policy_target_m: float
    policy_wider_m: float
    site_viability: str  # 'screened_ok' | 'data_needed' | 'caution' | 'high_risk' | 'out_of_envelope'


def compute_l2_screening_band(
    l0: L0State,
    scen: GeometryScenario,
    l1: L1Proxy,
) -> Tuple[Tuple[float, float], Tuple[str, ...]]:
    """
    L2 heuristic screening band around the L1 porous-medium proxy (NOT a statistical CI).
    Owns fractured-media asymmetry, unmodeled-K widening, and missing-satellite flags.
    """
    cond: List[str] = []
    if l1.drift_assumed_zero:
        cond.append("zero_ambient_drift_assumed")
    if l1.buoyancy_assumed_low:
        cond.append("low_buoyancy_assumed")
    if l1.balance_assumed_neutral:
        cond.append("balanced_energy_assumed")

    unc = 0.10
    if l0.b_buoy is not None and l0.b_buoy > 2.0:
        unc += 0.06  # unmodeled permeability K in HT buoyancy
    if scen.drift_ratio is not None and scen.drift_ratio > 0.60:
        unc += 0.05  # unmodeled flow angle relative to doublet axis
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


def evaluate_l2_gates(l0: L0State, profile: str) -> L2Gates:
    if profile not in POLICY:
        raise ValueError(f"Unknown profile '{profile}'; expected one of {tuple(POLICY)}")

    blocking: List[str] = []
    advisory: List[str] = []
    unverified: List[str] = []
    assumptions: List[str] = []

    # 1. Hard envelope / physical blockers
    if l0.medium == "fractured":
        blocking.append("fractured_outside_porous_cylinder_envelope")
    elif l0.medium == "unknown":
        unverified.append("medium_unverified_porous_assumed")

    if l0.injection_c is None or l0.ambient_c is None:
        unverified.append("temperatures_missing_contrast_and_buoyancy_unverified")
    elif l0.contrast_k is not None and l0.contrast_k <= EPS:
        blocking.append("zero_temperature_contrast")

    if any(v is not None and v < 4.0 for v in (l0.injection_c, l0.ambient_c)):
        blocking.append("temperature_below_4c_freezing_or_density_inversion")

    # 2. MT / HT-ATES regime -> NON-BLOCKING advisory + smooth spacing expansion
    if any(v is not None and v > 40.0 for v in (l0.injection_c, l0.ambient_c)):
        advisory.append("mt_ht_regime_above_40c_buoyancy_k_sensitive")
    if any(v is not None and v > 95.0 for v in (l0.injection_c, l0.ambient_c)):
        advisory.append("pressurized_ht_above_95c_specialist_review")

    # 3. Ambient drift & energy balance (severe -> blocker; missing -> unverified, NOT blocking)
    if l0.full.drift_ratio is None:
        unverified.append("ambient_darcy_flux_missing")
    elif l0.full.drift_ratio >= 1.0:
        blocking.append("extreme_ambient_drift_review_site_and_orientation")
    elif l0.full.drift_ratio >= 0.50:
        advisory.append("elevated_ambient_drift_orient_perpendicular_to_flow")

    if l0.imbalance is None:
        unverified.append("seasonal_balance_ratio_missing")
    elif l0.imbalance >= 1.50:
        blocking.append("severe_seasonal_imbalance_review_schedule")
    elif l0.imbalance >= 0.50:
        advisory.append("moderate_seasonal_imbalance")

    # 4. Conductive loss scale check
    if l0.full.radius_m < 3.0 or l0.full.n_conduction > 1.8:
        advisory.append("high_conductive_loss_small_or_thin_plume")

    # 5. Transparent assumptions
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

    # 6. Smooth spacing threshold scaling
    b_scale = 1.0 + 0.15 * min(1.0, max(0.0, ((l0.b_buoy or 0.0) - 1.0) / 3.5))
    d_scale = (
        1.0 + 0.12 * min(1.0, max(0.0, (l0.full.drift_ratio - 0.30) / 0.70))
        if l0.full.drift_ratio is not None else 1.0
    )
    e_scale = (
        1.0 + 0.20 * min(1.0, max(0.0, (l0.imbalance - 0.25) / 1.25))
        if l0.imbalance is not None else 1.0
    )
    scale = b_scale * d_scale * e_scale

    base_floor, base_target = POLICY[profile]
    floor_r = base_floor * scale
    target_r = base_target * scale
    r_cons = l0.conservative_radius_m

    if (
        l0.medium == "fractured"
        or "zero_temperature_contrast" in blocking
        or "temperature_below_4c_freezing_or_density_inversion" in blocking
    ):
        viability = "out_of_envelope"
    elif blocking:
        viability = "high_risk"
    elif advisory:
        viability = "caution"
    elif unverified:
        viability = "data_needed"
    else:
        viability = "screened_ok"

    return L2Gates(
        blocking_alerts=tuple(blocking),
        advisory_alerts=tuple(advisory),
        unverified_inputs=tuple(unverified),
        assumptions=tuple(assumptions),
        policy_floor_r=floor_r,
        policy_target_r=target_r,
        policy_floor_m=floor_r * r_cons,
        policy_target_m=target_r * r_cons,
        policy_wider_m=(target_r + 0.40) * r_cons,
        site_viability=viability,
    )


def classify_spacing(l0: L0State, gates: L2Gates, distance_m: float, profile: str) -> str:
    r_cons = distance_m / l0.conservative_radius_m
    if gates.site_viability == "out_of_envelope":
        return "out_of_envelope"
    if r_cons + EPS < gates.policy_floor_r:
        if (
            profile == "space_constrained"
            and r_cons + EPS >= URBAN_FLOOR
            and (l0.contrast_k is not None and l0.contrast_k <= 12.0)
        ):
            adverse_drift = l0.full.drift_ratio is not None and l0.full.drift_ratio > 0.25
            adverse_bal = l0.imbalance is not None and l0.imbalance > 0.10 + EPS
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


# =============================================================================
# STAGE 2: COMPARABILITY CONTRACT, LAYOUT IDENTITY & FULL-HISTORY GOVERNANCE
# =============================================================================
@dataclass(frozen=True)
class LayoutOption:
    layout_id: str
    distance_m: float
    explicit_id: bool


def compute_context_fingerprint(
    l0: L0State,
    criteria: Optional[str],
    model_version: Optional[str],
    horizon_years: Optional[float],
) -> str:
    """Deterministic fingerprint of physical inputs + evaluation criteria + model/horizon."""
    payload = {
        "volume_m3": round(l0.volume_m3, 6),
        "thickness_m": round(l0.thickness_m, 6),
        "screen_m": None if l0.screen_m is None else round(l0.screen_m, 6),
        "exposure_days": round(l0.exposure_days, 6),
        "injection_c": None if l0.injection_c is None else round(l0.injection_c, 6),
        "ambient_c": None if l0.ambient_c is None else round(l0.ambient_c, 6),
        "darcy_m_year": None if l0.darcy_m_year is None else round(l0.darcy_m_year, 6),
        "balance_ratio": None if l0.balance_ratio is None else round(l0.balance_ratio, 6),
        "medium": l0.medium,
        "criteria": criteria or "",
        "model_version": model_version or "",
        "horizon_years": None if horizon_years is None else round(horizon_years, 6),
    }
    blob = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(blob).hexdigest()[:12]


def parse_layouts(d: Dict[str, Any]) -> Tuple[List[LayoutOption], bool]:
    """
    Supports either:
      - `layouts`: [{"layout_id": "NS-150", "distance_m": 150}, ...]
      - `layout_options_m`: [130, 140, 150, ...]
    Returns (sorted_layouts, has_explicit_layout_ids).
    """
    raw_structured = opt_list(d, "layouts")
    raw_simple = opt_list(d, "layout_options_m")
    if raw_structured and raw_simple:
        raise ValueError("Supply either `layouts` or `layout_options_m`, not both.")

    if raw_structured:
        seen_ids: Dict[str, float] = {}
        out: List[LayoutOption] = []
        for item in raw_structured:
            if not isinstance(item, dict):
                raise ValueError("Each entry in `layouts` must be a JSON object with layout_id and distance_m")
            lid = req_text(item.get("layout_id"), "layout_id")
            dist = num(item.get("distance_m"), f"layouts[{lid}].distance_m")
            if lid in seen_ids:
                raise ValueError(f"Duplicate layout_id '{lid}' in `layouts`")
            seen_ids[lid] = dist
            out.append(LayoutOption(layout_id=lid, distance_m=dist, explicit_id=True))
        out.sort(key=lambda lo: (lo.distance_m, lo.layout_id))
        return out, True

    unique_dists = sorted({num(x, "layout option") for x in raw_simple})
    return [LayoutOption(layout_id=f"dist:{x:g}", distance_m=x, explicit_id=False) for x in unique_dists], False


@dataclass(frozen=True)
class RunEvidenceSummary:
    records: Dict[str, List[Tuple[str, str, str, str, float]]]  # layout_id -> [(q, t, h, m, dist)]
    non_comparable_runs: Tuple[Dict[str, Any], ...]
    unstamped_comparability_count: int
    metrics: Dict[str, Tuple[bool, bool, bool, bool]]           # layout_id -> (full_pass, t_pass, t_fail, h_fail)
    margin_by_layout: Dict[str, str]
    conflict_ids: Tuple[str, ...]
    conflict_distances: Tuple[float, ...]
    same_distance_layout_divergence: Tuple[float, ...]          # distinct layout_ids at same distance with different outcomes
    eligible_passes: Tuple[LayoutOption, ...]
    best: Optional[LayoutOption]
    eligible_thermal_passes: Tuple[LayoutOption, ...]
    eligible_fails: Tuple[LayoutOption, ...]
    eligible_hfails: Tuple[LayoutOption, ...]
    lower_bracket_fail: Optional[LayoutOption]
    max_fail: Optional[LayoutOption]
    pending: Tuple[LayoutOption, ...]
    candidates: Tuple[LayoutOption, ...]
    unresolved: Tuple[LayoutOption, ...]


def summarize_run_evidence(
    hist: List[Any],
    l0: L0State,
    series: Optional[str],
    criteria: Optional[str],
    model_version: Optional[str],
    horizon_years: Optional[float],
    context_fingerprint: str,
    eligible: List[LayoutOption],
    all_layouts: List[LayoutOption],
    tol: float,
    strict_comparability: bool,
) -> RunEvidenceSummary:
    """
    Aggregates and validates ALL runs while separating non-comparable historical runs
    instead of silently accepting stale passes or deleting prior history.
    """
    records: Dict[str, List[Tuple[str, str, str, str, float]]] = {}
    non_comparable: List[Dict[str, Any]] = []
    unstamped_count = 0

    if hist:
        req_text(series, "series_id")
        req_text(criteria, "criteria")

    layout_by_id = {lo.layout_id: lo for lo in all_layouts}
    dist_to_default_id = {lo.distance_m: lo.layout_id for lo in all_layouts if not lo.explicit_id}

    for idx, row in enumerate(hist):
        if not isinstance(row, dict):
            raise ValueError(f"runs[{idx}] must be a JSON object")
        x = num(row.get("distance_m"), f"runs[{idx}].distance_m")
        q = row.get("quality", "unknown")
        t = row.get("thermal", "unknown")
        h = row.get("hydraulic", "unknown")
        m = row.get("thermal_margin", "unknown")
        if (
            not all(isinstance(v, str) for v in (q, t, h, m))
            or q not in QUALITY
            or t not in RESULTS
            or h not in RESULTS
            or m not in MARGINS
        ):
            raise ValueError("Unknown run status or thermal_margin (expected near/far/unknown)")
        if q != "checked" and (t != "unknown" or h != "unknown" or m != "unknown"):
            raise ValueError("Unchecked or invalid runs cannot carry pass/fail or thermal_margin evidence")
        if t == "unknown" and m != "unknown":
            raise ValueError("thermal_margin requires a known thermal result (pass or fail)")

        raw_lid = opt_text(row, "layout_id")
        lid = raw_lid if raw_lid is not None else dist_to_default_id.get(x, f"dist:{x:g}")

        # Validate layout_id consistency if layout exists in declared layouts
        if raw_lid is not None and raw_lid in layout_by_id:
            if not math.isclose(layout_by_id[raw_lid].distance_m, x, abs_tol=1e-6):
                raise ValueError(
                    f"runs[{idx}]: layout_id '{raw_lid}' has distance_m={x}, expected {layout_by_id[raw_lid].distance_m}"
                )

        # Comparability verification (never delete old runs; segregate non-comparable evidence!)
        nc_reasons: List[str] = []
        if row.get("series_id") != series:
            nc_reasons.append(f"series_id_mismatch({row.get('series_id')}!={series})")

        stamped = False
        if row.get("context_fingerprint") is not None:
            stamped = True
            if row.get("context_fingerprint") != context_fingerprint:
                nc_reasons.append("context_fingerprint_mismatch")
        if row.get("criteria") is not None:
            stamped = True
            if str(row.get("criteria")).strip() != criteria:
                nc_reasons.append("criteria_mismatch")
        if row.get("model_version") is not None:
            stamped = True
            if str(row.get("model_version")).strip() != (model_version or ""):
                nc_reasons.append("model_version_mismatch")
        if row.get("horizon_years") is not None:
            stamped = True
            rh = num(row.get("horizon_years"), f"runs[{idx}].horizon_years")
            if horizon_years is None or not math.isclose(rh, horizon_years, rel_tol=1e-6, abs_tol=1e-6):
                nc_reasons.append("horizon_years_mismatch")

        # Direct physical field checks if stamped on the run
        for field_name, curr_val in (
            ("volume_m3", l0.volume_m3),
            ("thickness_m", l0.thickness_m),
            ("injection_c", l0.injection_c),
            ("ambient_c", l0.ambient_c),
        ):
            if row.get(field_name) is not None:
                stamped = True
                rv = num(row.get(field_name), f"runs[{idx}].{field_name}", 0.0, 1e9)
                if curr_val is None or not math.isclose(rv, curr_val, rel_tol=1e-6, abs_tol=1e-6):
                    nc_reasons.append(f"{field_name}_mismatch")
        if row.get("medium") is not None:
            stamped = True
            if row.get("medium") != l0.medium:
                nc_reasons.append("medium_mismatch")

        if not stamped:
            if strict_comparability:
                nc_reasons.append("missing_comparability_stamp")
            else:
                unstamped_count += 1

        if nc_reasons:
            non_comparable.append({
                "run_index": idx,
                "layout_id": lid,
                "distance_m": x,
                "reasons": nc_reasons,
            })
            continue

        records.setdefault(lid, []).append((q, t, h, m, x))

    metrics: Dict[str, Tuple[bool, bool, bool, bool]] = {}
    margin_by_layout: Dict[str, str] = {}
    conflict_ids: List[str] = []
    conflict_dists: List[float] = []

    # Track distinct explicit layout_ids sharing the same distance_m
    by_dist_outcomes: Dict[float, List[Tuple[str, bool, bool]]] = {}

    for lid, rows in records.items():
        good = [(t, h, m) for q, t, h, m, _ in rows if q == "checked"]
        t_set = {t for t, _, _ in good if t != "unknown"}
        h_set = {h for _, h, _ in good if h != "unknown"}
        dist_val = rows[0][4]
        is_conflict = len(t_set) > 1 or len(h_set) > 1
        if is_conflict:
            conflict_ids.append(lid)
            conflict_dists.append(dist_val)

        # Full pass requires thermal=pass AND hydraulic=pass in ONE single run.
        full_pass = (not is_conflict) and any(t == "pass" and h == "pass" for t, h, _ in good)
        t_pass = (not is_conflict) and ("pass" in t_set)
        t_fail = "fail" in t_set
        h_fail = "fail" in h_set
        metrics[lid] = (full_pass, t_pass, t_fail, h_fail)

        if is_conflict:
            margin_by_layout[lid] = "unknown"
        else:
            known_margins = {m for t, _, m in good if t != "unknown" and m != "unknown"}
            margin_by_layout[lid] = next(iter(known_margins)) if len(known_margins) == 1 else "unknown"

        if not is_conflict and (t_pass or t_fail):
            by_dist_outcomes.setdefault(dist_val, []).append((lid, t_pass, t_fail))

    same_dist_div: List[float] = []
    for dist_val, entries in sorted(by_dist_outcomes.items()):
        if len(entries) > 1:
            has_pass = any(tp for _, tp, _ in entries)
            has_fail = any(tf for _, _, tf in entries)
            if has_pass and has_fail:
                same_dist_div.append(dist_val)

    eligible_passes = [lo for lo in eligible if metrics.get(lo.layout_id, (False, False, False, False))[0]]
    best = min(eligible_passes, key=lambda lo: (lo.distance_m, lo.layout_id), default=None)
    eligible_t_passes = [lo for lo in eligible if metrics.get(lo.layout_id, (False, False, False, False))[1]]
    eligible_fails = [lo for lo in eligible if metrics.get(lo.layout_id, (False, False, False, False))[2]]
    eligible_hfails = [lo for lo in eligible if metrics.get(lo.layout_id, (False, False, False, False))[3]]

    pending = [lo for lo in eligible if lo.layout_id not in records]
    candidates = [lo for lo in pending if best is None or best.distance_m - lo.distance_m >= tol - EPS]

    # Any eligible layout with a recorded run that is neither a full pass nor a thermal/hydraulic fail
    unresolved = [
        lo for lo in eligible
        if lo.layout_id in records
        and lo.layout_id not in conflict_ids
        and not metrics[lo.layout_id][0]
        and not metrics[lo.layout_id][2]
        and not metrics[lo.layout_id][3]
        and (best is None or best.distance_m - lo.distance_m >= tol - EPS)
    ]

    lower_bracket = max(
        (lo for lo in eligible_fails if best is not None and lo.distance_m < best.distance_m - EPS),
        key=lambda lo: (lo.distance_m, lo.layout_id),
        default=None,
    )
    max_fail = max(eligible_fails, key=lambda lo: (lo.distance_m, lo.layout_id), default=None)

    return RunEvidenceSummary(
        records=records,
        non_comparable_runs=tuple(non_comparable),
        unstamped_comparability_count=unstamped_count,
        metrics=metrics,
        margin_by_layout=margin_by_layout,
        conflict_ids=tuple(sorted(conflict_ids)),
        conflict_distances=tuple(sorted(set(conflict_dists))),
        same_distance_layout_divergence=tuple(same_dist_div),
        eligible_passes=tuple(eligible_passes),
        best=best,
        eligible_thermal_passes=tuple(eligible_t_passes),
        eligible_fails=tuple(eligible_fails),
        eligible_hfails=tuple(eligible_hfails),
        lower_bracket_fail=lower_bracket,
        max_fail=max_fail,
        pending=tuple(pending),
        candidates=tuple(candidates),
        unresolved=tuple(unresolved),
    )


def _select_cold_start_anchor(gates: L2Gates, start_bias: str) -> float:
    if start_bias == "wider":
        return gates.policy_wider_m
    if start_bias == "shorter":
        return gates.policy_floor_m
    return gates.policy_target_m


# =============================================================================
# STAGE 3: UNSCORED ORTHOGONAL CANDIDATE COMPARISON TABLE
# =============================================================================
def _build_stage3_table(
    l0: L0State,
    gates: L2Gates,
    profile: str,
    candidate_entries: List[Tuple[LayoutOption, List[str]]],
    ev: RunEvidenceSummary,
    land_max_m: Optional[float],
) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    ref_m = gates.policy_floor_m
    for lo, labels in sorted(candidate_entries, key=lambda item: (item[0].distance_m, item[0].layout_id)):
        d = lo.distance_m
        ratio_full = d / l0.full.radius_m
        ratio_scr = d / l0.screen_only.radius_m if l0.screen_only else None
        p_full = compute_l1_proxy(l0, l0.full, ratio_full)
        p_scr = compute_l1_proxy(l0, l0.screen_only, ratio_scr) if (l0.screen_only and ratio_scr is not None) else None
        band_full = compute_l2_screening_band(l0, l0.full, p_full)[0] if p_full else None
        band_scr = compute_l2_screening_band(l0, l0.screen_only, p_scr)[0] if (l0.screen_only and p_scr) else None

        run_summary = "untested"
        margin_str = None
        if lo.layout_id in ev.records:
            full_pass, t_pass, t_fail, h_fail = ev.metrics[lo.layout_id]
            if lo.layout_id in ev.conflict_ids:
                run_summary = "conflict"
            elif full_pass:
                run_summary = "pass"
            elif t_fail and h_fail:
                run_summary = "fail(thermal+hydraulic)"
            elif t_fail:
                run_summary = "fail(thermal)"
            elif h_fail:
                run_summary = "fail(hydraulic)"
            elif t_pass:
                run_summary = "partial(thermal_pass,hyd_unknown)"
            else:
                run_summary = "unresolved"
            m_val = ev.margin_by_layout.get(lo.layout_id, "unknown")
            if m_val != "unknown":
                margin_str = m_val

        rows.append({
            "layout_id": lo.layout_id,
            "distance_m": d,
            "labels": labels,
            "ratio_full": round(ratio_full, 2),
            "ratio_screen_only": round(ratio_scr, 2) if ratio_scr is not None else None,
            "spacing_status": classify_spacing(l0, gates, d, profile),
            "eta_proxy_full": round(p_full.eta, 2) if p_full else None,
            "heuristic_band_full": band_full,
            "eta_proxy_screen_only": round(p_scr.eta, 2) if p_scr else None,
            "heuristic_band_screen_only": band_scr,
            "within_land_max": None if land_max_m is None else (d <= land_max_m + EPS),
            "pipe_delta_vs_floor_m": round(d - ref_m, 2),
            "run_evidence": run_summary,
            "thermal_margin": margin_str,
        })
    return rows


# =============================================================================
# MAIN ENTRY POINT: advise()
# =============================================================================
def advise(d: Dict[str, Any]) -> Dict[str, Any]:
    if not isinstance(d, dict):
        raise ValueError("Expected a JSON object")

    goal = d.get("goal", "first_acceptable")
    profile = d.get("profile", "balanced")
    start_bias = d.get("start_bias", "neutral")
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
    tol = opt_num(d, "meaningful_step_m") or 1.0

    monotone = d.get("assume_local_thermal_order", False)
    allow_below_floor = d.get("allow_below_policy_floor", False)
    strict_comp = d.get("strict_comparability", False)
    for b_name, b_val in (
        ("assume_local_thermal_order", monotone),
        ("allow_below_policy_floor", allow_below_floor),
        ("strict_comparability", strict_comp),
    ):
        if type(b_val) is not bool:
            raise ValueError(f"{b_name} must be boolean")

    series = opt_text(d, "series_id")
    criteria = opt_text(d, "criteria")
    model_version = opt_text(d, "model_version")
    horizon_years = opt_num(d, "horizon_years", 0.1, 200.0)

    # L0 -> L2 (strictly independent of run history)
    l0 = compute_l0(d)
    gates = evaluate_l2_gates(l0, profile)
    floor, target, wider = gates.policy_floor_m, gates.policy_target_m, gates.policy_wider_m
    anchor = _select_cold_start_anchor(gates, start_bias)
    ctx_fp = compute_context_fingerprint(l0, criteria, model_version, horizon_years)

    all_layouts, has_explicit_ids = parse_layouts(d)
    blocked = [lo for lo in all_layouts if land is not None and lo.distance_m > land + EPS]
    feasible = [lo for lo in all_layouts if lo not in blocked]
    eligible = [lo for lo in feasible if desired is None or lo.distance_m <= desired + EPS]
    outside_goal = [lo for lo in feasible if lo not in eligible]

    # Full-history run evidence governance (Stage 2)
    hist = opt_list(d, "runs")
    ev = summarize_run_evidence(
        hist, l0, series, criteria, model_version, horizon_years,
        ctx_fp, eligible, all_layouts, tol, strict_comp,
    )

    # Exact cold-start 3-point physics shortlist (NEVER rounded above hard_cap!)
    hard_cap = min((x for x in (land, desired) if x is not None), default=None)
    cold_shortlist: List[Tuple[str, float]] = []
    for lbl, dist_val in (("policy_floor", floor), ("policy_target", target), ("wider_test", wider)):
        if 0.001 <= dist_val <= 1e7 and (hard_cap is None or dist_val <= hard_cap + EPS):
            cold_shortlist.append((lbl, dist_val))
    if hard_cap is not None and hard_cap <= wider + EPS:
        if not any(math.isclose(v, hard_cap, abs_tol=1e-6) for _, v in cold_shortlist):
            cold_shortlist.append(("constraint_cap", hard_cap))
    cold_shortlist.sort(key=lambda item: item[1])

    # Stage 3 comparison table entries
    cand_entries: Dict[str, Tuple[LayoutOption, List[str]]] = {}
    if all_layouts:
        for lo in all_layouts:
            cand_entries[lo.layout_id] = (lo, ["layout_option"])
        for lid, rows in ev.records.items():
            if lid not in cand_entries:
                cand_entries[lid] = (LayoutOption(lid, rows[0][4], True), ["tested_run"])
    else:
        for lbl, x in cold_shortlist:
            lid = f"shortlist:{lbl}"
            cand_entries[lid] = (LayoutOption(lid, x, False), [lbl])
        if preferred is not None:
            cand_entries[f"preferred:{preferred:g}"] = (LayoutOption(f"preferred:{preferred:g}", preferred, False), ["preferred"])

    stage3 = _build_stage3_table(l0, gates, profile, list(cand_entries.values()), ev, land)

    # L1 + L2 summary evaluated at the EXACT SAME physical distance (`gates.policy_target_m`)
    target_d = gates.policy_target_m
    t_ratio_full = target_d / l0.full.radius_m
    t_l1_full = compute_l1_proxy(l0, l0.full, t_ratio_full)
    t_l1_scr = (
        compute_l1_proxy(l0, l0.screen_only, target_d / l0.screen_only.radius_m)
        if l0.screen_only else None
    )
    if t_l1_full is not None:
        t_band_full, t_cond = compute_l2_screening_band(l0, l0.full, t_l1_full)
        t_band_scr = (
            compute_l2_screening_band(l0, l0.screen_only, t_l1_scr)[0]
            if (l0.screen_only and t_l1_scr) else None
        )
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

    # Open advisories (always preserved visibly even when spacing sweeps stop!)
    open_advisories = list(gates.advisory_alerts)
    if ev.unstamped_comparability_count > 0:
        open_advisories.append(
            f"comparability_not_stamped_on_{ev.unstamped_comparability_count}_runs_verified_by_series_id_only"
        )
    if ev.non_comparable_runs:
        open_advisories.append(f"{len(ev.non_comparable_runs)}_historical_runs_excluded_as_non_comparable")

    open_review_dists = sorted({lo.distance_m for lo in ev.unresolved})
    open_review_ids = [lo.layout_id for lo in ev.unresolved]

    base = {
        "version": "4.7.1-hardened",
        "goal": goal,
        "profile": profile,
        "start_bias": start_bias,
        "comparability": {
            "series_id": series,
            "context_fingerprint": ctx_fp,
            "model_version": model_version,
            "horizon_years": horizon_years,
            "non_comparable_runs": list(ev.non_comparable_runs),
            "unstamped_runs_count": ev.unstamped_comparability_count,
        },
        "L0": {
            "volume_m3": round(l0.volume_m3, 3),
            "thickness_m": l0.thickness_m,
            "screen_m": l0.screen_m,
            "exposure_days": l0.exposure_days,
            "l_diff_m": round(l0.l_diff_m, 3),
            "radius_full_m": round(l0.full.radius_m, 3),
            "radius_screen_only_m": round(l0.screen_only.radius_m, 3) if l0.screen_only else None,
            "n_conduction_full": round(l0.full.n_conduction, 3),
            "drift_ratio_full": round(l0.full.drift_ratio, 3) if l0.full.drift_ratio is not None else None,
            "b_buoy": round(l0.b_buoy, 2) if l0.b_buoy is not None else None,
            "imbalance": round(l0.imbalance, 3) if l0.imbalance is not None else None,
            "medium": l0.medium,
        },
        "L1_at_target": l1_summary,
        "L2": {
            "site_viability": gates.site_viability,
            "blocking_alerts": list(gates.blocking_alerts),
            "advisory_alerts": list(gates.advisory_alerts),
            "unverified_inputs": list(gates.unverified_inputs),
            "assumptions": list(gates.assumptions),
            "policy_floor_m": floor,
            "policy_target_m": target,
            "policy_wider_m": wider,
            "policy_ratios": (round(gates.policy_floor_r, 3), round(gates.policy_target_r, 3)),
        },
        "open_advisories": open_advisories,
        "cold_start_shortlist_m": [x for _, x in cold_shortlist],
        "excluded_by_land_m": [lo.distance_m for lo in blocked],
        "outside_decision_goal_m": [lo.distance_m for lo in outside_goal],
        "shortest_reported_pass_m": None if ev.best is None else ev.best.distance_m,
        "shortest_reported_pass_layout_id": None if ev.best is None else ev.best.layout_id,
        "preferred_m": preferred,
        "reported_pass_outside_goal_m": [
            lo.distance_m for lo in outside_goal if ev.metrics.get(lo.layout_id, (False, False, False, False))[0]
        ],
        "evidence_summary": {
            "runs_total_supplied": len(hist),
            "runs_comparable": sum(len(v) for v in ev.records.values()),
            "runs_non_comparable": len(ev.non_comparable_runs),
            "eligible_passes": len(ev.eligible_passes),
            "eligible_thermal_passes": len(ev.eligible_thermal_passes),
            "eligible_thermal_fails": len(ev.eligible_fails),
            "eligible_hydraulic_fails": len(ev.eligible_hfails),
            "physics_anchor_overridden": False,
        },
        "hydraulic_feasibility": "not_computed",
        "stage3": stage3,
        "limitations": (
            "Screening & adaptive run-selection advisor only (not site approval or hydraulic solver). "
            "L1 eta and heuristic_band are uncalibrated homogeneous porous-medium screening proxies, "
            "not statistical confidence intervals. Confirm final layout in MODFLOW/MT3D/SEAWAT."
        ),
    }

    def out(
        action: str,
        why: str,
        distance: Optional[float] = None,
        layout_id: Optional[str] = None,
        bracket: Optional[List[float]] = None,
        deferred: Any = (),
        review: Any = (),
        diagnostic_candidate: Optional[float] = None,
        anchor_overridden: bool = False,
        driver: Optional[Dict[str, str]] = None,
    ) -> Dict[str, Any]:
        # Always keep relevant unresolved runs visible in review_m without duplicating
        merged_review = list(review)
        for rd in open_review_dists:
            if rd not in merged_review:
                merged_review.append(rd)
        res = dict(
            base,
            action=action,
            reason=why,
            next_distance_m=distance,
            next_layout_id=layout_id,
            diagnostic_candidate_m=diagnostic_candidate,
            tested_thermal_transition_m=bracket,
            deferred_m=list(deferred),
            review_m=merged_review,
            open_incomplete_layout_ids=open_review_ids,
            decision_driver=driver or {"origin": "policy", "limiting_factor": action, "what_changes_decision": why},
        )
        res["evidence_summary"] = dict(base["evidence_summary"], physics_anchor_overridden=anchor_overridden)
        return res

    # Helper to gate `too_close` options consistently with Stage 3
    def _filter_spacing_policy(opts: List[LayoutOption]) -> Tuple[List[LayoutOption], List[LayoutOption]]:
        allowed, too_close_opts = [], []
        for lo in opts:
            if classify_spacing(l0, gates, lo.distance_m, profile) == "too_close":
                too_close_opts.append(lo)
            else:
                allowed.append(lo)
        return allowed, too_close_opts

    # --- Pre-filter ---
    if all_layouts and not eligible:
        return out(
            "review_layout_or_goal",
            "No supplied layout meets the stated hard spacing constraints (land_max_m / decision_max_m).",
            driver={"origin": "constraint", "limiting_factor": "hard_spacing_cap", "what_changes_decision": "Relax land/decision cap or revise capacity."},
        )

    # =========================================================================
    # P0 PRECEDENCE: HARD BLOCKING GATES ALWAYS OVERRIDE PASSES & SWEEPS
    # =========================================================================
    if gates.blocking_alerts:
        return out(
            "site_review_first",
            f"Hard site or model-envelope blocker ({', '.join(gates.blocking_alerts)}); "
            "cannot certify goal completion or run normal spacing sweeps even if historical passes exist.",
            driver={
                "origin": "envelope" if gates.site_viability == "out_of_envelope" else "site_viability",
                "limiting_factor": ", ".join(gates.blocking_alerts),
                "what_changes_decision": "Resolve site/envelope blocker or switch to a site-specific 3D solver workflow.",
            },
        )

    # =========================================================================
    # PHASE 1: COLD START (NO COMPARABLE RUNS IN ACTIVE SERIES)
    # =========================================================================
    has_comparable_runs = len(ev.records) > 0
    if not has_comparable_runs:
        if not eligible:
            start_x = min(anchor, hard_cap) if hard_cap is not None else anchor
            if start_x < 0.001:
                return out("review_layout_or_goal", "Hard spacing cap is too small for a physical doublet.")
            if classify_spacing(l0, gates, start_x, profile) == "too_close":
                if allow_below_floor:
                    return out(
                        "diagnostic_below_floor_test",
                        "Hard cap is below policy floor; running diagnostic probe on exact cap as explicitly authorized.",
                        distance=start_x,
                        driver={"origin": "constraint", "limiting_factor": "below_policy_floor", "what_changes_decision": "Evaluate cap probe or split flow across multiple doublets."},
                    )
                return out(
                    "review_below_policy_floor",
                    "Hard spacing cap is below policy floor (`too_close`). Review capacity/multi-doublet splitting, or set allow_below_policy_floor=True for a diagnostic probe.",
                    diagnostic_candidate=start_x,
                    driver={"origin": "constraint", "limiting_factor": "cap_below_policy_floor", "what_changes_decision": "Increase cap, reduce capacity, or authorize diagnostic probe."},
                )
            return out(
                "cold_start_shortlist",
                f"Physics-based cold-start shortlist (anchor={start_bias}; exact cap respected).",
                distance=start_x,
                driver={"origin": "cold_start_physics", "limiting_factor": "no_model_runs_yet", "what_changes_decision": "Run first simulation and supply parcel layouts."},
            )

        # Select starting layout from eligible options
        allowed_el, tc_el = _filter_spacing_policy(eligible)

        pref_match: Optional[LayoutOption] = None
        if preferred_id is not None:
            pref_match = next((lo for lo in eligible if lo.layout_id == preferred_id), None)
        elif preferred is not None:
            pref_match = next((lo for lo in eligible if math.isclose(lo.distance_m, preferred, abs_tol=1e-6)), None)

        if pref_match is not None:
            chosen = pref_match
            if classify_spacing(l0, gates, chosen.distance_m, profile) == "too_close" and not allow_below_floor:
                return out(
                    "review_below_policy_floor",
                    f"Preferred layout ({chosen.distance_m} m) is classified `too_close` under policy; choose a wider option or set allow_below_policy_floor=True for a diagnostic run.",
                    diagnostic_candidate=chosen.distance_m,
                    driver={"origin": "policy", "limiting_factor": "preferred_below_policy_floor", "what_changes_decision": "Pick wider layout or authorize diagnostic run."},
                )
        elif allowed_el:
            chosen = min(allowed_el, key=lambda lo: (abs(lo.distance_m - anchor), -lo.distance_m))
        else:
            widest_tc = max(tc_el, key=lambda lo: lo.distance_m)
            if allow_below_floor:
                return out(
                    "diagnostic_below_floor_test",
                    f"All eligible layouts are below policy floor (`too_close`); testing widest ({widest_tc.distance_m} m) as explicitly authorized diagnostic run.",
                    distance=widest_tc.distance_m,
                    layout_id=widest_tc.layout_id,
                    driver={"origin": "policy", "limiting_factor": "all_options_too_close", "what_changes_decision": "Inspect diagnostic breakthrough or split flow."},
                )
            return out(
                "review_below_policy_floor",
                f"All eligible layouts are classified `too_close` (widest={widest_tc.distance_m} m < floor {floor:.2f} m). "
                "Revise layout/capacity, or set allow_below_policy_floor=True to authorize a diagnostic test.",
                diagnostic_candidate=widest_tc.distance_m,
                driver={"origin": "policy", "limiting_factor": "all_options_too_close", "what_changes_decision": "Widen parcel, reduce capacity, or enable allow_below_policy_floor."},
            )

        sp_status = classify_spacing(l0, gates, chosen.distance_m, profile)
        if sp_status in ("tight_simulation_only", "tight_data_needed"):
            return out(
                "provisional_urban_tight_test",
                f"Urban tight tier ({sp_status}) at {chosen.distance_m} m; confirm thermal balance and drift in numerical solver.",
                distance=chosen.distance_m,
                layout_id=chosen.layout_id,
                driver={"origin": "urban_tight_tier", "limiting_factor": sp_status, "what_changes_decision": "Verify tight spacing in solver and complete missing site data."},
            )
        if open_advisories:
            return out(
                "first_test_with_advisories",
                f"Starting option near {start_bias} physics anchor (open advisories: {', '.join(open_advisories)}).",
                distance=chosen.distance_m,
                layout_id=chosen.layout_id,
                driver={"origin": "cold_start_physics", "limiting_factor": "open_advisories", "what_changes_decision": "Run first model test while verifying open advisories."},
            )
        return out(
            "first_test",
            f"Use engineer preference if listed; otherwise closest policy-compliant option to {start_bias} physics anchor.",
            distance=chosen.distance_m,
            layout_id=chosen.layout_id,
            driver={"origin": "cold_start_physics", "limiting_factor": "no_model_runs_yet", "what_changes_decision": "Record first checked model run."},
        )

    # =========================================================================
    # PHASE 2: FULL-HISTORY EVIDENCE-GOVERNED ADAPTIVE SEARCH
    # =========================================================================
    if not eligible:
        return out(
            "supply_layout_options",
            "Supply parcel `layouts` or `layout_options_m` so Stage 2 selects only physically drillable locations.",
            driver={"origin": "data_gap", "limiting_factor": "missing_layout_options", "what_changes_decision": "Provide drillable layout list."},
        )

    # Conflict check (per layout_id — distinct layout_ids at same distance do NOT falsely conflict!)
    relevant_conflict_ids = [lid for lid in ev.conflict_ids if any(lo.layout_id == lid for lo in eligible)]
    if relevant_conflict_ids:
        c_dists = sorted({lo.distance_m for lo in eligible if lo.layout_id in relevant_conflict_ids})
        return out(
            "reconcile_evidence",
            f"Conflicting checked outcomes on the same layout ({', '.join(relevant_conflict_ids)}).",
            review=c_dists,
            driver={"origin": "evidence_conflict", "limiting_factor": "conflicting_runs_same_layout", "what_changes_decision": "Reconcile conflicting checked runs."},
        )

    # Same-distance divergence across distinct layout_ids when using distance-only ordering
    if ev.same_distance_layout_divergence and not has_explicit_ids:
        return out(
            "review_layout_identity",
            f"Distinct layout_ids at identical distance {list(ev.same_distance_layout_divergence)} m produced opposite thermal outcomes; "
            "distance alone does not determine performance. Supply structured `layouts` or separate by orientation/series.",
            review=list(ev.same_distance_layout_divergence),
            driver={"origin": "layout_geometry", "limiting_factor": "orientation_or_layout_effect", "what_changes_decision": "Separate orientation series or define explicit `layouts`."},
        )

    # P1: Non-monotonic thermal check across ALL comparable thermal passes (even if hydraulic=unknown!)
    if ev.eligible_thermal_passes and ev.eligible_fails:
        min_t_pass = min(ev.eligible_thermal_passes, key=lambda lo: lo.distance_m)
        wider_t_fails = [lo for lo in ev.eligible_fails if lo.distance_m > min_t_pass.distance_m + EPS]
        if wider_t_fails:
            return out(
                "review_nonmonotone",
                f"Thermal failure at {[lo.distance_m for lo in wider_t_fails]} m occurred above a thermal pass at {min_t_pass.distance_m} m; "
                "do not infer distance monotonicity.",
                review=[lo.distance_m for lo in wider_t_fails],
                driver={"origin": "model_or_heterogeneity", "limiting_factor": "non_monotonic_thermal_response", "what_changes_decision": "Investigate heterogeneity/orientation instead of 1D distance search."},
            )

    # Goal satisfied for first_acceptable / meet_spacing_goal (hard gates already checked above!)
    if ev.best is not None and goal != "shortest_listed":
        if open_advisories:
            return out(
                "stop_goal_met_with_advisories",
                f"Comparable checked pass at {ev.best.distance_m} m ({ev.best.layout_id}) satisfies the stated spacing goal. "
                f"Stop further spacing runs, but review open advisories ({', '.join(open_advisories)}); this is not site approval.",
                deferred=[lo.distance_m for lo in ev.pending],
                driver={"origin": "goal_satisfied", "limiting_factor": "open_advisories", "what_changes_decision": "Address open advisories in specialist review if needed."},
            )
        return out(
            "stop_goal_met",
            f"Comparable checked pass at {ev.best.distance_m} m ({ev.best.layout_id}) meets both declared criteria and the stated spacing objective.",
            deferred=[lo.distance_m for lo in ev.pending],
            driver={"origin": "goal_satisfied", "limiting_factor": "none", "what_changes_decision": "Goal complete; proceed to detailed design confirmation."},
        )

    # Hydraulic failure without any complete pass -> stop spacing sweep immediately
    if ev.eligible_hfails and ev.best is None:
        return out(
            "review_site_or_hydraulics",
            "Do not infer that changing spacing resolves the recorded hydraulic failure.",
            review=[lo.distance_m for lo in ev.eligible_hfails],
            driver={"origin": "hydraulic", "limiting_factor": "drawdown_or_hydraulic_failure", "what_changes_decision": "Revise screen length, pumping rate, or well count rather than spacing."},
        )

    # P1: Surface partial thermal-pass runs lacking hydraulic check before bypassing them in shortest_listed
    partial_t_passes = [
        lo for lo in ev.unresolved
        if ev.metrics[lo.layout_id][1]  # thermal=pass, hydraulic=unknown
    ]
    if partial_t_passes and goal == "shortest_listed":
        target_p = min(partial_t_passes, key=lambda lo: lo.distance_m)
        return out(
            "review_existing_runs",
            f"Layout {target_p.layout_id} ({target_p.distance_m} m) already passed thermally but lacks a checked hydraulic outcome; "
            "complete hydraulic verification before testing other distances.",
            review=[lo.distance_m for lo in partial_t_passes],
            driver={"origin": "data_gap", "limiting_factor": "missing_hydraulic_evidence", "what_changes_decision": "Record hydraulic check for partial thermal pass."},
        )

    if not ev.candidates and ev.unresolved:
        return out(
            "review_existing_runs",
            "No untested candidates remain, and earlier relevant runs are invalid, incomplete, or unchecked.",
            review=[lo.distance_m for lo in ev.unresolved],
            driver={"origin": "data_gap", "limiting_factor": "unresolved_runs", "what_changes_decision": "Complete or re-check unresolved runs."},
        )

    if not ev.candidates:
        return out(
            "stop_listed_search",
            "No meaningfully different untested option remains in scope. Report shortest_reported_pass_m (not a global optimum).",
            driver={"origin": "search_exhausted", "limiting_factor": "no_untested_options_in_scope", "what_changes_decision": "Add finer layout options if further refinement is needed."},
        )

    # Helper to select from a subset while respecting `too_close` policy
    def _pick_or_gate(pool: List[LayoutOption], selector_fn, action_name: str, why: str,
                      bracket: Optional[List[float]] = None, deferred: Any = (),
                      anchor_overridden: bool = False, driver_origin: str = "search") -> Dict[str, Any]:
        allowed_pool, tc_pool = _filter_spacing_policy(pool)
        if allowed_pool:
            chosen = selector_fn(allowed_pool)
            return out(
                action_name, why,
                distance=chosen.distance_m, layout_id=chosen.layout_id,
                bracket=bracket, deferred=deferred, anchor_overridden=anchor_overridden,
                driver={"origin": driver_origin, "limiting_factor": "untested_candidate", "what_changes_decision": "Run numerical solver at next_distance_m."},
            )
        chosen_tc = selector_fn(tc_pool)
        if allow_below_floor:
            return out(
                "diagnostic_below_floor_test",
                f"{why} (Diagnostic run below policy floor explicitly authorized via allow_below_policy_floor=True.)",
                distance=chosen_tc.distance_m, layout_id=chosen_tc.layout_id,
                bracket=bracket, deferred=deferred, anchor_overridden=anchor_overridden,
                driver={"origin": "policy", "limiting_factor": "diagnostic_below_policy_floor", "what_changes_decision": "Evaluate diagnostic run in solver."},
            )
        return out(
            "review_below_policy_floor",
            f"Remaining untested option(s) ({[lo.distance_m for lo in tc_pool]} m) are classified `too_close` under policy. "
            "Stop normal search or set allow_below_policy_floor=True for a diagnostic probe.",
            bracket=bracket,
            deferred=[lo.distance_m for lo in tc_pool],
            diagnostic_candidate=chosen_tc.distance_m,
            anchor_overridden=anchor_overridden,
            driver={"origin": "policy", "limiting_factor": "remaining_options_too_close", "what_changes_decision": "Accept shortest_reported_pass_m or authorize diagnostic probe."},
        )

    # --- Goal A: meet_spacing_goal (within decision_max_m) ---
    if goal == "meet_spacing_goal":
        if ev.eligible_fails:
            if not monotone:
                return out(
                    "confirm_next_variable",
                    "Thermal failure recorded within decision_max_m without assume_local_thermal_order=True; confirm next variable before testing other distances.",
                    review=[lo.distance_m for lo in ev.eligible_fails],
                    deferred=[lo.distance_m for lo in outside_goal],
                )
            wider_in_cap = [lo for lo in ev.candidates if lo.distance_m > ev.max_fail.distance_m + EPS]
            if wider_in_cap:
                return _pick_or_gate(
                    wider_in_cap,
                    lambda pool: max(pool, key=lambda lo: lo.distance_m),
                    "test_decision_option",
                    "Test the widest remaining listed layout above recorded failure within decision_max_m.",
                    deferred=[lo.distance_m for lo in outside_goal],
                )
            return out(
                "review_layout_or_operation",
                "Widest eligible layout within decision_max_m already failed thermally; relax decision_max_m, adjust orientation, or reduce capacity.",
                deferred=[lo.distance_m for lo in outside_goal],
                review=[lo.distance_m for lo in ev.eligible_fails],
                driver={"origin": "thermal", "limiting_factor": "cap_failed_thermally", "what_changes_decision": "Relax decision_max_m, change orientation, or reduce capacity."},
            )
        return _pick_or_gate(
            list(ev.candidates),
            lambda pool: max(pool, key=lambda lo: lo.distance_m),
            "test_decision_option",
            "Test the widest remaining listed layout within decision_max_m to directly test the stated goal.",
            deferred=[lo.distance_m for lo in outside_goal],
        )

    # --- Goal B/C Case 1: Full-history thermal bracket [lower, best] established ---
    if ev.lower_bracket_fail is not None and ev.best is not None and monotone and not ev.eligible_hfails:
        lower, best = ev.lower_bracket_fail, ev.best
        gap_m = best.distance_m - lower.distance_m
        inner = [lo for lo in ev.candidates if lower.distance_m + EPS < lo.distance_m < best.distance_m - EPS]
        unresolved_inner = [lo for lo in ev.unresolved if lower.distance_m + EPS < lo.distance_m < best.distance_m - EPS]
        if unresolved_inner:
            return out(
                "review_existing_runs",
                "Complete the unresolved run inside the local transition before claiming local refinement is done.",
                bracket=[lower.distance_m, best.distance_m],
                review=[lo.distance_m for lo in unresolved_inner],
                anchor_overridden=True,
                driver={"origin": "data_gap", "limiting_factor": "unresolved_run_in_bracket", "what_changes_decision": "Complete unresolved run inside bracket."},
            )
        # P1: Strictly separate tolerance-reached vs bracket-exhausted!
        if gap_m <= tol + EPS:
            return out(
                "stop_tolerance_reached",
                f"Local thermal transition bracket [{lower.distance_m}, {best.distance_m}] m (gap {gap_m:g} m) reached meaningful_step_m ({tol:g} m). "
                "Deferred shorter layouts are untested, not proven failures.",
                bracket=[lower.distance_m, best.distance_m],
                deferred=[lo.distance_m for lo in ev.candidates],
                anchor_overridden=True,
                driver={"origin": "goal_satisfied", "limiting_factor": "tolerance_reached", "what_changes_decision": "Refinement complete within stated step resolution."},
            )
        if not inner:
            return out(
                "stop_bracket_exhausted",
                f"No listed layout exists inside transition bracket [{lower.distance_m}, {best.distance_m}] m "
                f"(gap {gap_m:g} m > meaningful_step_m {tol:g} m). Add intermediate layouts to refine further; "
                "deferred shorter layouts are untested, not proven failures.",
                bracket=[lower.distance_m, best.distance_m],
                deferred=[lo.distance_m for lo in ev.candidates],
                anchor_overridden=True,
                driver={"origin": "layout_resolution", "limiting_factor": "no_listed_option_in_bracket", "what_changes_decision": "Supply intermediate layout options between lower fail and shortest pass."},
            )

        # Index-based margin-guided split (shrinks remaining discrete list by >=25% of candidate count)
        m_lo = ev.margin_by_layout.get(lower.layout_id, "unknown")
        m_hi = ev.margin_by_layout.get(best.layout_id, "unknown")

        def _select_inner(pool: List[LayoutOption]) -> LayoutOption:
            if len(pool) >= 3 and m_lo == "near" and m_hi != "near":
                return pool[len(pool) // 4]
            if len(pool) >= 3 and m_hi == "near" and m_lo != "near":
                return pool[(3 * len(pool)) // 4]
            return pool[len(pool) // 2]

        why = f"Split remaining discrete options inside full-history thermal bracket [{lower.distance_m}, {best.distance_m}] m."
        return _pick_or_gate(
            inner,
            _select_inner,
            "split_local_candidates",
            why,
            bracket=[lower.distance_m, best.distance_m],
            deferred=[lo.distance_m for lo in ev.candidates if lo.distance_m < lower.distance_m],
            anchor_overridden=True,
        )

    # --- Goal C Case 2: Have pass(es), NO lower thermal fail yet (shortest_listed) ---
    if ev.best is not None:
        m_best = ev.margin_by_layout.get(ev.best.layout_id, "unknown")
        pass_count = len(ev.eligible_passes)
        shorter_pool = list(ev.candidates)
        if not monotone:
            return _pick_or_gate(
                shorter_pool, lambda p: max(p, key=lambda lo: lo.distance_m),
                "test_shorter_without_extrapolation",
                "Test one meaningfully shorter listed option (assume_local_thermal_order=False).",
            )
        if m_best == "near":
            return _pick_or_gate(
                shorter_pool, lambda p: max(p, key=lambda lo: lo.distance_m),
                "test_shorter_near_boundary",
                f"Shortest reported pass ({ev.best.distance_m} m) was tagged 'near' limit; step down by one option.",
                anchor_overridden=True,
            )
        if m_best == "far" and len(shorter_pool) >= 2:
            return _pick_or_gate(
                shorter_pool, lambda p: p[len(p) // 2],
                "probe_shorter_margin_far",
                f"Shortest reported pass ({ev.best.distance_m} m) was tagged 'far' above limit; probe midpoint of shorter options.",
                anchor_overridden=True,
            )
        if pass_count >= 2 and len(shorter_pool) >= 3:
            return _pick_or_gate(
                shorter_pool, lambda p: p[len(p) // 2],
                "probe_shorter_escalated",
                f"{pass_count} passes recorded without hitting a thermal fail; probe midpoint of shorter options.",
                anchor_overridden=True,
            )
        if len(shorter_pool) >= 6:
            return _pick_or_gate(
                shorter_pool, lambda p: p[len(p) // 2],
                "probe_shorter_midpoint",
                "Probe midpoint of many remaining shorter options to establish a local bracket in fewer runs.",
            )
        return _pick_or_gate(
            shorter_pool, lambda p: max(p, key=lambda lo: lo.distance_m),
            "test_shorter_without_extrapolation",
            "Test one meaningfully shorter listed option (no lower thermal bound recorded yet).",
        )

    # --- Goal B/C Case 3: NO pass yet, HAVE thermal fail(s) ---
    if ev.eligible_fails:
        if not monotone:
            return out(
                "confirm_next_variable",
                "Thermal failure recorded without assume_local_thermal_order=True; confirm widening spacing vs changing direction/load.",
                review=[lo.distance_m for lo in ev.eligible_fails],
            )
        wider_opts = [lo for lo in ev.candidates if lo.distance_m > ev.max_fail.distance_m + EPS]
        if not wider_opts:
            return out(
                "review_layout_or_operation",
                "No wider listed trial remains above recorded thermal failure; review layout, orientation, or capacity.",
                review=[lo.distance_m for lo in ev.eligible_fails],
                driver={"origin": "thermal", "limiting_factor": "no_wider_option_left", "what_changes_decision": "Add wider options, change orientation, or reduce capacity."},
            )

        m_fail = ev.margin_by_layout.get(ev.max_fail.layout_id, "unknown")
        fail_count = len(ev.eligible_fails)

        if m_fail == "near":
            return _pick_or_gate(
                wider_opts, lambda p: p[0],
                "test_wider_near_boundary",
                f"Failure at {ev.max_fail.distance_m} m was tagged 'near' limit; step outward gently by one option.",
                anchor_overridden=True,
            )
        if m_fail == "far":
            sel = (lambda p: p[min((3 * len(p)) // 4, len(p) - 1)]) if goal == "first_acceptable" else (lambda p: p[len(p) // 2])
            return _pick_or_gate(
                wider_opts, sel,
                "jump_wider_margin_far",
                f"Failure at {ev.max_fail.distance_m} m was tagged 'far' from limit; abandon optimistic physics anchor and jump across wider options.",
                anchor_overridden=True,
            )
        if fail_count >= 2:
            sel = (lambda p: p[min((2 * len(p)) // 3, len(p) - 1)]) if goal == "first_acceptable" else (lambda p: p[len(p) // 2])
            return _pick_or_gate(
                wider_opts, sel,
                "jump_wider_escalated",
                f"{fail_count} thermal failures recorded; escalate to bracketing jump across wider options.",
                anchor_overridden=True,
            )

        def _sel_single_fail(p: List[LayoutOption]) -> LayoutOption:
            if ev.max_fail.distance_m < anchor:
                return min(p, key=lambda lo: (abs(lo.distance_m - anchor), -lo.distance_m))
            return p[0]

        return _pick_or_gate(
            wider_opts, _sel_single_fail,
            "test_wider",
            "Try next wider listed layout above the recorded failure.",
        )

    # --- Case 4: No pass and no fail in eligible scope ---
    if ev.unresolved:
        return out(
            "review_existing_runs",
            "Resolve unchecked or partial runs before using them to guide a new distance.",
            review=[lo.distance_m for lo in ev.unresolved],
        )

    return _pick_or_gate(
        list(ev.candidates),
        lambda p: min(p, key=lambda lo: (abs(lo.distance_m - anchor), -lo.distance_m)),
        "test_first_in_scope",
        "Prior results do not cover an eligible layout. Start with the untested option nearest the physics anchor.",
    )


# =============================================================================
# SAMPLE, DEMO & BUILT-IN REGRESSION AUDIT SUITE (P0 + P1 + LAYER PURITY)
# =============================================================================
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
    "criteria": "Illustration: thermal breakthrough < 1.5 K over 10 yr; drawdown within permit",
    "runs": [],
}


def make_run(
    x: float,
    t: str = "pass",
    h: str = "pass",
    q: str = "checked",
    margin: str = "unknown",
    series_id: str = "demo-a",
    layout_id: Optional[str] = None,
    context_fingerprint: Optional[str] = None,
    criteria: Optional[str] = None,
) -> Dict[str, Any]:
    row: Dict[str, Any] = {
        "distance_m": x,
        "quality": q,
        "thermal": t,
        "hydraulic": h,
        "thermal_margin": margin,
        "series_id": series_id,
    }
    if layout_id is not None:
        row["layout_id"] = layout_id
    if context_fingerprint is not None:
        row["context_fingerprint"] = context_fingerprint
    if criteria is not None:
        row["criteria"] = criteria
    return row


def demo() -> Dict[str, Any]:
    base_res = advise(SAMPLE)
    fp = base_res["comparability"]["context_fingerprint"]
    return {
        "provenance": "Synthetic workflow illustrations (not ModelMuse output)",
        "cold_start_listed": base_res,
        "ht_pass_with_open_advisories": advise(dict(
            SAMPLE, injection_c=70,
            runs=[make_run(160, "pass", "pass")],
        )),
        "fractured_gate_overrides_pass": advise(dict(
            SAMPLE, medium="fractured",
            runs=[make_run(150, "pass", "pass", context_fingerprint=fp)],
        )),
        "bracket_exhausted_vs_tolerance": advise(dict(
            SAMPLE, layout_options_m=[120, 140, 220], goal="shortest_listed",
            assume_local_thermal_order=True, meaningful_step_m=1.0,
            runs=[make_run(140, "fail", "pass", context_fingerprint=fp),
                  make_run(220, "pass", "pass", context_fingerprint=fp)],
        )),
    }


class Audit(unittest.TestCase):
    # --- P0-1: Run & Layout Identity + Comparability Contract ---
    def test_p0_changed_volume_or_criteria_segregated_not_reused(self):
        fp_old = advise(SAMPLE)["comparability"]["context_fingerprint"]
        stale_run = make_run(150, "pass", "pass", context_fingerprint=fp_old, criteria=SAMPLE["criteria"])
        # User changes volume_m3 and criteria under the SAME series_id!
        changed = dict(SAMPLE, volume_m3=500000, criteria="NEW 20yr criteria", runs=[stale_run])
        res = advise(changed)
        self.assertNotEqual(res["action"], "stop_goal_met")
        self.assertIsNone(res["shortest_reported_pass_m"])
        self.assertEqual(len(res["comparability"]["non_comparable_runs"]), 1)
        self.assertIn("context_fingerprint_mismatch", res["comparability"]["non_comparable_runs"][0]["reasons"])
        self.assertIn("criteria_mismatch", res["comparability"]["non_comparable_runs"][0]["reasons"])

    def test_p0_distinct_layout_ids_same_distance_not_false_conflict(self):
        d = dict(
            SAMPLE,
            layout_options_m=[],
            layouts=[
                {"layout_id": "NS-150", "distance_m": 150},
                {"layout_id": "EW-150", "distance_m": 150},
                {"layout_id": "NS-160", "distance_m": 160},
            ],
            runs=[
                make_run(150, "pass", "pass", layout_id="NS-150"),
                make_run(150, "fail", "pass", layout_id="EW-150"),
            ],
        )
        res = advise(d)
        self.assertNotEqual(res["action"], "reconcile_evidence")
        self.assertEqual(res["action"], "stop_goal_met_with_advisories")
        self.assertEqual(res["shortest_reported_pass_layout_id"], "NS-150")

    def test_p0_distinct_layout_ids_without_structured_layouts_flags_identity_not_conflict(self):
        d = dict(SAMPLE, runs=[
            make_run(150, "pass", "pass", layout_id="north-south"),
            make_run(150, "fail", "pass", layout_id="east-west"),
        ])
        res = advise(d)
        self.assertEqual(res["action"], "review_layout_identity")
        self.assertNotEqual(res["action"], "reconcile_evidence")

    # --- P0-2: Hard Gate Precedence Over Stop ---
    def test_p0_fractured_overrides_historical_pass(self):
        res = advise(dict(SAMPLE, medium="fractured", runs=[make_run(150, "pass", "pass")]))
        self.assertEqual(res["L2"]["site_viability"], "out_of_envelope")
        self.assertEqual(res["action"], "site_review_first")
        self.assertIsNone(res["next_distance_m"])

    def test_p0_ht_nonblocking_advisory_stays_open_on_stop(self):
        res = advise(dict(SAMPLE, injection_c=70, runs=[make_run(160, "pass", "pass")]))
        self.assertEqual(res["action"], "stop_goal_met_with_advisories")
        self.assertIn("mt_ht_regime_above_40c_buoyancy_k_sensitive", res["open_advisories"])

    # --- P1-1: Termination Reasons Separated ---
    def test_p1_bracket_exhausted_vs_tolerance_reached(self):
        res_ex = advise(dict(
            SAMPLE, layout_options_m=[120, 140, 220], goal="shortest_listed",
            assume_local_thermal_order=True, meaningful_step_m=1.0,
            runs=[make_run(140, "fail", "pass"), make_run(220, "pass", "pass")],
        ))
        self.assertEqual(res_ex["action"], "stop_bracket_exhausted")
        self.assertIn("80 m > meaningful_step_m 1 m", res_ex["reason"])
        self.assertIn(120.0, res_ex["deferred_m"])

        res_tol = advise(dict(
            SAMPLE, layout_options_m=[120, 140, 145], goal="shortest_listed",
            assume_local_thermal_order=True, meaningful_step_m=5.0,
            runs=[make_run(140, "fail", "pass"), make_run(145, "pass", "pass")],
        ))
        self.assertEqual(res_tol["action"], "stop_tolerance_reached")

    # --- P1-2: Thermal-Only Monotonicity & Incomplete Run Visibility ---
    def test_p1_thermal_pass_with_unknown_hydraulic_triggers_nonmonotone(self):
        res = advise(dict(
            SAMPLE, layout_options_m=[120, 140, 160], goal="shortest_listed",
            runs=[make_run(140, "pass", "unknown"), make_run(160, "fail", "pass")],
        ))
        self.assertEqual(res["action"], "review_nonmonotone")

    def test_p1_partial_thermal_pass_not_silently_skipped(self):
        res = advise(dict(
            SAMPLE, layout_options_m=[120, 140, 160], goal="shortest_listed",
            runs=[make_run(160, "pass", "pass"), make_run(140, "pass", "unknown")],
        ))
        self.assertEqual(res["action"], "review_existing_runs")
        self.assertIn(140.0, res["review_m"])
        self.assertIsNone(res["next_distance_m"])

    # --- P1-3: Exact Cap Arithmetic & `too_close` Policy Consistency ---
    def test_p1_exact_cap_never_exceeded_by_rounding(self):
        cap = 140.056
        res = advise(dict(SAMPLE, layout_options_m=[], land_max_m=cap))
        self.assertLessEqual(res["next_distance_m"], cap)
        self.assertTrue(all(x <= cap for x in res["cold_start_shortlist_m"]))

    def test_p1_too_close_blocked_by_default_and_diagnostic_opt_in(self):
        d_tc = dict(SAMPLE, layout_options_m=[80, 90, 100], runs=[])
        res_def = advise(d_tc)
        self.assertEqual(res_def["action"], "review_below_policy_floor")
        self.assertIsNone(res_def["next_distance_m"])
        self.assertEqual(res_def["diagnostic_candidate_m"], 100.0)

        res_diag = advise(dict(d_tc, allow_below_policy_floor=True))
        self.assertEqual(res_diag["action"], "diagnostic_below_floor_test")
        self.assertEqual(res_diag["next_distance_m"], 100.0)

    # --- P1-4: Dual Geometry Same Distance & Missing Temperatures Viability ---
    def test_p1_partial_screen_l1_at_target_matches_stage3_exact_distance(self):
        res = advise(dict(SAMPLE, screen_m=15, layout_options_m=[]))
        target_m = res["L2"]["policy_target_m"]
        self.assertAlmostEqual(res["L1_at_target"]["evaluated_at_distance_m"], target_m, places=6)
        st3_target = next(r for r in res["stage3"] if "policy_target" in r["labels"])
        self.assertEqual(res["L1_at_target"]["eta_proxy_full"], st3_target["eta_proxy_full"])
        self.assertEqual(res["L1_at_target"]["eta_proxy_screen_only"], st3_target["eta_proxy_screen_only"])

    def test_p1_missing_temperatures_cannot_report_screened_ok(self):
        res = advise({"volume_m3": 200000, "thickness_m": 30, "screen_m": 30, "darcy_m_year": 0, "balance_ratio": 1.0, "medium": "porous"})
        self.assertEqual(res["L2"]["site_viability"], "data_needed")
        self.assertIn("temperatures_missing_contrast_and_buoyancy_unverified", res["L2"]["unverified_inputs"])

    # --- Layer Purity, Physics Invariance & Adaptive Search Regression ---
    def test_layer_purity_and_invariance(self):
        l0 = compute_l0(SAMPLE)
        l1 = compute_l1_proxy(l0, l0.full, 2.0)
        l0_f = compute_l0(dict(SAMPLE, medium="fractured"))
        self.assertAlmostEqual(l1.eta, compute_l1_proxy(l0_f, l0_f.full, 2.0).eta, places=12)
        self.assertFalse(hasattr(l0, "warnings"))
        self.assertFalse(hasattr(l1, "band"))

        r_cold = advise(SAMPLE)
        r_runs = advise(dict(SAMPLE, assume_local_thermal_order=True, runs=[make_run(140, "fail", "pass", margin="far")]))
        self.assertEqual(r_cold["L0"], r_runs["L0"])
        self.assertEqual(r_cold["L1_at_target"], r_runs["L1_at_target"])
        self.assertEqual(r_cold["L2"], r_runs["L2"])

    def test_adaptive_search_regression(self):
        opts = [120, 140, 160, 180, 200, 220, 240]
        r_far = advise(dict(SAMPLE, layout_options_m=opts, assume_local_thermal_order=True,
                            runs=[make_run(140, "fail", "pass", margin="far")]))
        self.assertEqual(r_far["action"], "jump_wider_margin_far")
        self.assertGreaterEqual(r_far["next_distance_m"], 200.0)

        r_near = advise(dict(SAMPLE, layout_options_m=opts, goal="shortest_listed", assume_local_thermal_order=True,
                             runs=[make_run(140, "fail", "pass", margin="far"), make_run(200, "fail", "pass", margin="near")]))
        self.assertEqual(r_near["action"], "test_wider_near_boundary")
        self.assertEqual(r_near["next_distance_m"], 220.0)


def print_report(o: Dict[str, Any]) -> None:
    l0, l2, ev_s = o["L0"], o["L2"], o["evidence_summary"]
    drv = o["decision_driver"]
    print(f"=== ATES BCOS {o['version']} | {o['action']} ===")
    print(f"Reason:   {o['reason']}")
    print(f"Driver:   [{drv['origin']}] {drv['limiting_factor']} -> {drv['what_changes_decision']}")
    print(f"L0:       R_full={l0['radius_full_m']:.2f} m | R_scr={l0['radius_screen_only_m']} | N_cond={l0['n_conduction_full']} | D_f={l0['drift_ratio_full']} | B_buoy={l0['b_buoy']}")
    if o["L1_at_target"]:
        l1 = o["L1_at_target"]
        scr_txt = f" | scr={l1['eta_proxy_screen_only']} {l1['heuristic_band_screen_only']}" if l1["eta_proxy_screen_only"] is not None else ""
        print(f"L1 (@{l1['evaluated_at_distance_m']:.1f} m): full={l1['eta_proxy_full']} (heuristic band {l1['heuristic_band_full'][0]}-{l1['heuristic_band_full'][1]}){scr_txt}")
    print(f"L2:       viability={l2['site_viability']} | floor={l2['policy_floor_m']:.2f} m | target={l2['policy_target_m']:.2f} m | wider={l2['policy_wider_m']:.2f} m")
    print(f"Evidence: comparable={ev_s['runs_comparable']}/{ev_s['runs_total_supplied']} (non_comp={ev_s['runs_non_comparable']}, pass={ev_s['eligible_passes']}, t_fail={ev_s['eligible_thermal_fails']}, h_fail={ev_s['eligible_hydraulic_fails']}) | fp={o['comparability']['context_fingerprint']}")
    for k in ("next_distance_m", "next_layout_id", "diagnostic_candidate_m", "shortest_reported_pass_m", "tested_thermal_transition_m", "review_m", "deferred_m"):
        if o.get(k) not in (None, []):
            print(f"  {k}: {o[k]}")
    if o["open_advisories"]:
        print(f"  open_advisories: {', '.join(o['open_advisories'])}")
    if l2["blocking_alerts"]:
        print(f"  blocking_alerts: {', '.join(l2['blocking_alerts'])}")
    if l2["unverified_inputs"]:
        print(f"  unverified_inputs: {', '.join(l2['unverified_inputs'])}")
    if o["stage3"]:
        print("\nStage 3 Comparison (heuristic screening bands, NOT confidence intervals):")
        print(f"  {'Layout':<12} {'L (m)':>8} {'L/R_f':>6} {'eta_f (band)':>16} {'Spacing':<22} {'Evidence (margin)':<28} {'Labels'}")
        for r in o["stage3"]:
            eta_s = "N/A" if r["eta_proxy_full"] is None else f"{r['eta_proxy_full']:.2f} ({r['heuristic_band_full'][0]:.2f}-{r['heuristic_band_full'][1]:.2f})"
            ev_str = f"{r['run_evidence']} ({r['thermal_margin']})" if r["thermal_margin"] else r["run_evidence"]
            print(f"  {r['layout_id']:<12} {r['distance_m']:>8.3f} {r['ratio_full']:>6.2f} {eta_s:>16} {r['spacing_status']:<22} {ev_str:<28} {', '.join(r['labels'])}")
    print(f"\n{o['limitations']}")


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    m = p.add_mutually_exclusive_group(required=True)
    for flag in ("audit", "demo", "template"):
        m.add_argument("--" + flag, action="store_true")
    m.add_argument("--input", type=Path)
    p.add_argument("--json", action="store_true")
    args = p.parse_args()

    if args.audit:
        res = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Audit))
        return 0 if res.wasSuccessful() else 1
    if args.template:
        print(json.dumps(SAMPLE, indent=2, allow_nan=False))
        return 0
    if args.demo:
        print(json.dumps(demo(), indent=2, allow_nan=False))
        return 0
    try:
        data = json.loads(args.input.read_text(encoding="utf-8-sig"))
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
