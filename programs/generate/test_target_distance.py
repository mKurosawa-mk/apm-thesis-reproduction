#!/usr/bin/env python3
"""Small regression tests for target-distances, no full expensive root enumeration."""
import argparse, json, pathlib, tempfile, subprocess, sys
import apm_construct as A
import apm_d14_condition_solver as S
import run_general_seed as G

H=pathlib.Path(__file__).parent

def ns(d=None,**kw):
    return argparse.Namespace(J=None,L=None,P=None,family=None,target_distance=d,**kw)

for d in (10,12,14,16,18,20):
    doc=G.load_and_normalize(H/'seed_example.json',ns(d))
    assert doc['target_distance']==d
    assert A.make_spec(doc)[0]==192
    assert S.THRESHOLD==12
    assert d-2 in (8,10,12,14,16,18)

for d in (9,11,13,15,17,19,22):
    try:G.load_and_normalize(H/'seed_example.json',ns(d))
    except ValueError:pass
    else:raise AssertionError('Unsupported d accepted: '+str(d))

# Full small-domain enumerate 2^4 words. Threshold chooses exact <=bound subset.
sm={'n':4,'m':1,'s':1,'B_X_rows':[0],'B_Z_rows':[0],
    'T_X_0_rows':[0],'T_Z_0_rows':[0],
    'T_X_direction_rows':[[0]],'T_Z_direction_rows':[[0]]}
m=S.parse_model(sm)
for threshold in (8,10,12,14,16,18):
    cat,exact,_=S.make_catalog(m,'full',threshold=threshold)
    assert exact
    assert len(cat['X'])==15 and len(cat['Z'])==15
    safe,_,_=S.analyze(m,cat,max_kernel_dim=2,progress_every=0,threshold=threshold)
    assert not safe

# Synthetic target-specific threshold: a word > cutoff must be rejected.
model=S.parse_model({'n':12,'m':1,'s':1,'B_X_rows':[0],'B_Z_rows':[0],
    'T_X_0_rows':[0],'T_Z_0_rows':[0],
    'T_X_direction_rows':[[0]],'T_Z_direction_rows':[[0]],
    'catalog':{'X':[list(range(12))],'Z':[]}})
try:S.make_catalog(model,'given',threshold=10)
except ValueError:pass
else:raise AssertionError('Above-threshold catalog passed')
assert len(S.make_catalog(model,'given',threshold=12)[0]['X'])==1
assert len(S.make_catalog(model,'given',threshold=18)[0]['X'])==1

# Check CLI target overrides JSON, separate output domain hash per d.
raw=G.load_and_normalize(H/'known_d14_reachable_family.json',ns(12))
assert raw['target_distance']==12
raw14=G.load_and_normalize(H/'known_d14_reachable_family.json',ns(14))
assert G.digest(raw)!=G.digest(raw14)
print('PASS_TARGET_DISTANCE_STATIC_AND_SOLVER_THRESHOLD_TESTS')

# Target 10/12: avoid d14-specific Stage D & W6 false negatives;
# a deliberately partial root set must not issue a positive certificate.
for d in (10,12):
    with tempfile.TemporaryDirectory(prefix='apm-target-test-') as t:
        cmd=[sys.executable,str(H/'run_general_seed.py'),
             '--input',str(H/'known_d14_reachable_family.json'),
             '--out',t,'--d',str(d), '--workers','1','--root-batch','1',
             '--node-limit','50','--seconds-limit','0.3','--max-rounds','1']
        proc=subprocess.run(cmd,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,
                            encoding='utf8',timeout=120)
        st=json.loads((pathlib.Path(t)/'GENERAL_STATUS.json').read_text())
        assert proc.returncode==0 and st['status']=='PARTIAL_SAFE_TO_RESUME',proc.stdout
        assert st['target_distance']==d and not st['positive_certificate']
        w6=json.loads((pathlib.Path(t)/'algebraic_w6_report.json').read_text())
        assert w6['status']=='SKIPPED_TARGET_LT_14',w6
print('PASS_TARGET10_12_NO_FALSE_W6_NOGO_AND_PARTIAL_FAIL_CLOSED')
