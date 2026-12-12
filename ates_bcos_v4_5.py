#!/usr/bin/env python3
"""ATES BCOS 4.5 pilot. Standalone successor to 4.4; Python 3.10+, stdlib.
WHY: choose fewer, more decision-relevant runs, not a design spacing.
HOW: geometry for the cold start, explicit constraints and comparable run evidence thereafter.
WHAT: --demo, --template, --audit, or --input project.json [--json].
No ModelMuse integration, calibrated eta, breakthrough prediction, or site approval.
"""
import argparse
import json
import math
import unittest
from pathlib import Path

POLICY = {'conservative': (2.30, 2.75), 'balanced': (1.75, 2.15), 'space_constrained': (1.45, 1.75)}
RESULTS = {'pass', 'fail', 'unknown'}
QUALITY = {'checked', 'invalid', 'unknown'}
GOALS = {'first_acceptable', 'meet_spacing_goal', 'shortest_listed'}


def n(v, key, lo=.001, hi=1e7):
    if type(v) not in (float, int) or not lo <= v <= hi:
        raise ValueError(f'{key}: expected finite number in [{lo}, {hi}]')
    return float(v)


def optional(d, k, lo=.001, hi=1e7):
    return None if d.get(k) is None else n(d[k], k, lo, hi)


def text(v, name):
    if not isinstance(v, str) or not v.strip():
        raise ValueError(f'{name}: expected nonempty text')
    return v.strip()


def items(d,k):
    a=d.get(k,[])
    if not isinstance(a,list): raise ValueError(k+' must be a list')
    return a


def geometry(d):
    volume=optional(d,'volume_m3',.001,1e9)
    flow=optional(d,'flow_m3_s',1e-10,100)
    days=optional(d,'injection_days',.001,365)
    if volume is None and flow is not None and days is not None:
        volume=n(flow*days*86400,'computed volume_m3',.001,1e9)
    elif volume is None or flow is not None or days is not None:
        raise ValueError('Supply volume_m3 OR both flow_m3_s and injection_days.')
    h=n(d.get('thickness_m'),'thickness_m',.05,1e4)
    screen=optional(d,'screen_m',.05,h)
    cap=optional(d,'caq_j_m3_k',1e5,1e7)
    ti=optional(d,'injection_c',0,120); ta=optional(d,'ambient_c',0,120)
    exposure=optional(d,'exposure_days',.01,365)
    darcy=optional(d,'darcy_m_year',0,1e5)
    balance=optional(d,'balance_ratio',.01,100)
    medium=d.get('medium','unknown')
    if medium not in ('unknown','porous','fractured'): raise ValueError('Unknown medium value')
    missing=[k for k,v in dict(screen_m=screen,caq_j_m3_k=cap,injection_c=ti,ambient_c=ta,
                              exposure_days=exposure,darcy_m_year=darcy,balance_ratio=balance).items() if v is None]
    if medium=='unknown': missing.append('medium')
    cap=2.5e6 if cap is None else cap
    radius=lambda h_:math.sqrt(volume*4.18e6/(math.pi*h_*cap))
    full=radius(h); short=radius(screen) if screen is not None and screen<h else None
    drift=None if darcy is None or exposure is None else darcy*4.18e6/cap*exposure/365/full
    alerts=[]
    if medium=='fractured': alerts.append('fractured_outside_geometry_policy')
    if any(v is not None and not 4<=v<=40 for v in (ti,ta)): alerts.append('temperature_outside_normal_4_3_policy')
    if ti is not None and ti==ta: alerts.append('zero_temperature_contrast')
    if drift is not None and drift>=1: alerts.append('high_drift_review_orientation')
    if balance is not None and max(balance,1/balance)-1>=1.5: alerts.append('severe_imbalance_review_schedule')
    return dict(radius_full_m=full,radius_screen_only_m=short,drift_ratio_full=drift,caq_used=cap,
                missing=missing,alerts=alerts,volume_m3=volume)


def advise(d):
    if not isinstance(d,dict): raise ValueError('Expected a JSON object')
    goal=d.get('goal','first_acceptable'); profile=d.get('profile','balanced')
    if not isinstance(goal,str) or not isinstance(profile,str) or goal not in GOALS or profile not in POLICY: raise ValueError('Unknown goal or profile')
    desired=optional(d,'decision_max_m')
    if (desired is not None)!=(goal=='meet_spacing_goal'):
        raise ValueError('decision_max_m is required only for meet_spacing_goal')
    land=optional(d,'land_max_m'); preferred=optional(d,'preferred_m')
    tol=optional(d,'meaningful_step_m') or 1
    monotone=d.get('assume_local_thermal_order',False)
    if type(monotone) is not bool: raise ValueError('assume_local_thermal_order must be boolean')
    g=geometry(d); r=max(g['radius_full_m'],g['radius_screen_only_m'] or 0)
    floor,target=(x*r for x in POLICY[profile])
    raw=items(d,'layout_options_m')
    layouts=sorted({n(x,'layout option') for x in raw})
    blocked=sorted(x for x in layouts if land is not None and x>land)
    feasible=[x for x in layouts if x not in blocked]
    eligible=[x for x in feasible if desired is None or x<=desired]
    outside_goal=[x for x in feasible if x not in eligible]
    hist=items(d,'runs'); records={}
    series=d.get('series_id'); criteria=d.get('criteria')
    if hist:
        text(series,'series_id'); text(criteria,'criteria')
    for row in hist:
        if not isinstance(row,dict) or row.get('series_id')!=series:
            raise ValueError('Each run must belong to this series; separate changes to direction, operating plan or criteria.')
        x=n(row.get('distance_m'),'tested distance')
        q,t,h=(row.get(k,'unknown') for k in ('quality','thermal','hydraulic'))
        if not all(isinstance(v,str) for v in (q,t,h)) or q not in QUALITY or t not in RESULTS or h not in RESULTS: raise ValueError('Unknown run status')
        if q!='checked' and (t!='unknown' or h!='unknown'):
            raise ValueError('Unchecked or invalid runs cannot carry pass/fail evidence')
        records.setdefault(x,[]).append((q,t,h))
    metrics={}
    conflict=[]
    for x,rows in records.items():
        good=[(t,h) for q,t,h in rows if q=='checked']
        t={a for a,b in good if a!='unknown'}; h={b for a,b in good if b!='unknown'}
        if len(t)>1 or len(h)>1: conflict.append(x)
        # Do not compose two partial runs into a complete pass.
        metrics[x]=(any(a==b=='pass' for a,b in good),'fail' in t,'fail' in h)
    passes=[x for x in eligible if metrics.get(x,(False,False,False))[0]]
    best=min(passes,default=None)
    pending=[x for x in eligible if x not in records]
    base=dict(version='4.5-pilot',goal=goal,geometry=g,policy_floor_m=floor,policy_target_m=target,
              excluded_by_land_m=blocked,outside_decision_goal_m=outside_goal,
              shortest_reported_pass_m=None if best in conflict else best,preferred_m=preferred,
              reported_pass_outside_goal_m=[x for x in outside_goal if x not in conflict and metrics.get(x,(False,False,False))[0]],
              hydraulic_feasibility='not_computed',
              limitations='Engineer-reported model evidence, not site validation. Geometry anchors are not hydraulic limits. Thermal ordering is local and conditional.')
    def out(action,why,distance=None,bracket=None,deferred=(),review=()):
        return dict(base,action=action,reason=why,next_distance_m=distance,
                    tested_thermal_transition_m=bracket,deferred_m=list(deferred),review_m=list(review))
    if raw and not eligible:
        return out('review_layout_or_goal','No supplied layout meets the stated hard spacing constraints.')
    if not hist:
        if g['alerts']:
            return out('site_review_first','Site or model-envelope concern: no normal first-test recommendation.')
        ceiling=min(x for x in (land,desired,1e7) if x is not None)
        if not eligible:
            x=min(target,ceiling)
            return out('geometry_reference_only','No confirmed layout supplied. This is a conditional reference, not an executable placement.',x if x>=.001 else None)
        if preferred in eligible:
            x=preferred
        else:
            standard=[x for x in eligible if x>=floor]
            x=min(standard,key=lambda a:(abs(a-target),-a)) if standard else max(eligible)
        if g['missing'] or x<floor:
            return out('provisional_first_test','Listed layout; inputs incomplete or below policy floor. Verify relevant constraints before running.',x)
        return out('first_test','Use engineer preference if listed; otherwise closest listed option to the geometry anchor above the policy floor.',x)
    if not eligible:
        return out('supply_layout_options','Supply the actual layouts that can be tried; model results alone do not establish placement feasibility.')
    # Compare ONLY explicitly listed, goal-relevant choices in this series.
    relevant_conflicts=[x for x in conflict if x in eligible]
    if relevant_conflicts:
        return out('reconcile_evidence','Conflicting checked outcomes at the same candidate distance.',review=relevant_conflicts)
    if best is not None and goal!='shortest_listed':
        return out('stop_goal_met','A checked run meets both declared criteria and the stated spacing objective. Do not run more options for this goal.',deferred=pending)
    candidates=[x for x in pending if best is None or best-x>=tol]
    unresolved=[x for x in eligible if x in records and not any(metrics[x]) and (best is None or best-x>=tol)]
    fail=[x for x in eligible if metrics.get(x,(False,False,False))[1]]
    hfail=[x for x in eligible if metrics.get(x,(False,False,False))[2]]
    if best is not None and any(x>best for x in fail):
        return out('review_nonmonotone','A wider layout failed thermally above a reported pass. Do not infer distance ordering.',review=fail)
    if not candidates and unresolved:
        return out('review_existing_runs','A relevant earlier run is invalid, incomplete or unchecked; it is neither a thermal fail nor a full pass.',review=unresolved)
    if g['alerts'] or (hfail and best is None):
        return out('review_site_or_hydraulics','Do not infer that changing spacing fixes the recorded hydraulic failure or site concern.',review=hfail)
    if not candidates:
        return out('stop_listed_search','No meaningfully different untested option remains in scope. Report tested evidence, not a global optimum.')
    if goal=='meet_spacing_goal':
        # Only candidates inside the decision cap can directly resolve the stated goal.
        # This does not assume that still-untested smaller layouts will fail.
        x=max(candidates)
        return out('test_decision_option','Test the widest remaining listed layout within the decision cap as a starting heuristic, not a pass prediction. Outside-cap layouts cannot directly satisfy this goal.',x,deferred=outside_goal)
    lower=max((x for x in fail if best is not None and x<best),default=None)
    if lower is not None and monotone and not hfail:
        # Limit inference to the interval supported by the comparable outcomes.
        inner=[x for x in candidates if lower<x<best]
        if any(lower<x<best for x in unresolved):
            return out('review_existing_runs','Complete the unresolved run inside the local transition before claiming local refinement is done.',bracket=[lower,best],review=[x for x in unresolved if lower<x<best])
        if best-lower<=tol or not inner:
            return out('stop_local_refinement','No useful listed test inside this local interval at the stated resolution. Deferred layouts outside this interval are untested, not proven failures; no global shortest claim.',bracket=[lower,best],deferred=candidates)
        x=inner[len(inner)//2]
        return out('split_local_candidates','Split the remaining discrete choices roughly in half within the locally supported thermal interval. Not an inferred pass.',x,[lower,best],deferred=[z for z in candidates if z<lower])
    if best is not None:
        x=max(candidates)
        return out('test_shorter_without_extrapolation','Test one meaningfully shorter listed option. There is no supported local interval for a larger inference.',x)
    if fail:
        if not monotone:
            return out('confirm_next_variable','Thermal failure is recorded. Confirm that a wider layout is the right next diagnostic instead of changing direction or load.',review=fail)
        wider=[x for x in candidates if x>max(fail)]
        if wider:
            return out('test_wider','Try a wider listed layout, nearest the geometry anchor among those wider options; smaller cases are not certified failures.',min(wider,key=lambda x:(abs(x-target),-x)))
        return out('review_layout_or_operation','No wider listed trial remains. Review other variables; untested smaller layouts are not proven failures.')
    if unresolved:
        return out('review_existing_runs','Resolve unchecked or partial runs before using them to guide a new distance.',review=unresolved)
    return out('test_first_in_scope','Prior results do not cover an eligible layout. Start with an untested listed option near the geometry anchor.',min(candidates,key=lambda x:(abs(x-target),-x)))


SAMPLE=dict(volume_m3=311040,thickness_m=30,injection_c=25,ambient_c=15,exposure_days=180,
            medium='porous',screen_m=30,caq_j_m3_k=2.5e6,darcy_m_year=0,balance_ratio=1,
            layout_options_m=[130,135,140,145,150,155,160],goal='first_acceptable',
            series_id='demo-a',criteria='Illustration only: common thermal and hydraulic criteria and horizon',runs=[])


def run(x,t='pass',h='pass',q='checked'):
    return dict(distance_m=x,quality=q,thermal=t,hydraulic=h,series_id='demo-a')


def demo():
    return dict(provenance='Synthetic logic example, not ModelMuse output',
        start=advise(SAMPLE),
        goal_trial=advise(dict(SAMPLE,goal='meet_spacing_goal',decision_max_m=140,runs=[run(160)])),
        goal_stop=advise(dict(SAMPLE,goal='meet_spacing_goal',decision_max_m=140,runs=[run(160),run(140)])),
        local=advise(dict(SAMPLE,goal='shortest_listed',assume_local_thermal_order=True,runs=[run(160),run(130,'fail')])))


class Audit(unittest.TestCase):
    def test_start(self): self.assertEqual(advise(SAMPLE)['next_distance_m'],160)
    def test_preference(self): self.assertEqual(advise(dict(SAMPLE,preferred_m=150))['next_distance_m'],150)
    def test_reference(self): self.assertEqual(advise(dict(SAMPLE,layout_options_m=[]))['action'],'geometry_reference_only')
    def test_cap(self): self.assertEqual(advise(dict(SAMPLE,land_max_m=145,preferred_m=150))['next_distance_m'],145)
    def test_first_pass(self): self.assertEqual(advise(dict(SAMPLE,runs=[run(150)]))['action'],'stop_goal_met')
    def test_goal(self):
        a=demo()['goal_trial']; self.assertEqual(a['next_distance_m'],140); self.assertIn(155,a['outside_decision_goal_m'])
    def test_goal_stop(self): self.assertEqual(demo()['goal_stop']['action'],'stop_goal_met')
    def test_split(self): self.assertEqual(demo()['local']['next_distance_m'],145)
    def test_invalid(self):
        a=advise(dict(SAMPLE,runs=[run(150,'unknown','unknown','invalid')])); self.assertIsNone(a['next_distance_m']); self.assertEqual(a['review_m'],[150])
    def test_partial(self): self.assertEqual(advise(dict(SAMPLE,runs=[run(150,h='unknown')]))['action'],'review_existing_runs')
    def test_no_join(self): self.assertEqual(advise(dict(SAMPLE,runs=[run(150,h='unknown'),run(150,t='unknown')]))['action'],'review_existing_runs')
    def test_hydraulic(self): self.assertEqual(advise(dict(SAMPLE,runs=[run(150,h='fail')]))['action'],'review_site_or_hydraulics')
    def test_conflict(self): self.assertEqual(advise(dict(SAMPLE,runs=[run(150),run(150,'fail')]))['action'],'reconcile_evidence')
    def test_no_auto_direction(self): self.assertEqual(advise(dict(SAMPLE,runs=[run(150,'fail')]))['action'],'confirm_next_variable')
    def test_nonmonotonic(self): self.assertEqual(advise(dict(SAMPLE,goal='shortest_listed',runs=[run(140),run(150,'fail')]))['action'],'review_nonmonotone')
    def test_no_retest(self): self.assertEqual(advise(dict(SAMPLE,goal='shortest_listed',runs=[run(150),run(145)]))['next_distance_m'],140)
    def test_incomplete_interval(self):
        a=advise(dict(SAMPLE,goal='shortest_listed',assume_local_thermal_order=True,runs=[run(160),run(130,'fail'),run(145,'unknown','unknown','invalid')]))
        self.assertEqual(a['review_m'],[145]); self.assertIsNone(a['next_distance_m'])
    def test_series(self):
        with self.assertRaises(ValueError): advise(dict(SAMPLE,series_id='different',runs=[run(140)]))
    def test_outside(self): self.assertIsNone(advise(dict(SAMPLE,injection_c=70))['next_distance_m'])
    def test_missing(self): self.assertEqual(advise(dict(SAMPLE,darcy_m_year=None))['action'],'provisional_first_test')
    def test_conflict_not_pass(self):
        self.assertIsNone(advise(dict(SAMPLE,runs=[run(150),run(150,'fail')]))['shortest_reported_pass_m'])
    def test_distance_resolution(self):
        a=advise(dict(SAMPLE,goal='shortest_listed',meaningful_step_m=17,assume_local_thermal_order=True,runs=[run(160),run(130,'fail')]))
        self.assertEqual(a['next_distance_m'],140)
    def test_nan(self):
        with self.assertRaises(ValueError): advise(dict(SAMPLE,preferred_m=float('nan')))


def main():
    p=argparse.ArgumentParser(description=__doc__, epilog='Use --template as the input schema. Only record checked results after engineer review. Keep the same series only for comparable conditions, criteria and horizon. Each distance represents one confirmed layout in that series.')
    m=p.add_mutually_exclusive_group(required=True)
    for k in ('audit','demo','template'): m.add_argument('--'+k,action='store_true')
    m.add_argument('--input',type=Path); p.add_argument('--json',action='store_true'); a=p.parse_args()
    if a.audit: return int(not unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Audit)).wasSuccessful())
    if a.template or a.demo:
        print(json.dumps(SAMPLE if a.template else demo(),indent=2,allow_nan=False)); return 0
    try: o=advise(json.loads(a.input.read_text(encoding='utf-8-sig')))
    except (ValueError,TypeError,OSError) as e: p.error(str(e))
    if a.json: print(json.dumps(o,indent=2,allow_nan=False))
    else:
        print(o['action']+': '+o['reason'])
        for k in ('next_distance_m','shortest_reported_pass_m','tested_thermal_transition_m','outside_decision_goal_m','reported_pass_outside_goal_m','excluded_by_land_m','deferred_m','review_m'):
            if o[k] is not None and o[k]!=[]: print(k+':',o[k])
        for k in ('missing','alerts'):
            if o['geometry'][k]: print(k+':',', '.join(o['geometry'][k]))
        print(o['limitations'])
    return 0

if __name__=='__main__': raise SystemExit(main())
