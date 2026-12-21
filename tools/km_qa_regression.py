"""Run the fixed offline contracts; summarize separately reviewed DEV UI records.

No login, source changes, uploads or model calls are performed by this runner.
Use --live-results for private JSON records captured through an authorized UI.
"""
import argparse
import json
import logging
from pathlib import Path
import sys
import time
import unittest

ROOT=Path(__file__).resolve().parents[1]


def flatten(suite):
    for value in suite:
        if isinstance(value,unittest.TestSuite):yield from flatten(value)
        else:yield value


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--manifest',type=Path,default=ROOT/'tests/fixtures/qa_regression.json')
    parser.add_argument('--phase',choices=['P0','P1','P2'])
    parser.add_argument('--live-results',type=Path)
    parser.add_argument('--skip-offline',action='store_true')
    args=parser.parse_args()
    manifest=json.loads(args.manifest.read_text())
    cases=manifest['scenarios']
    if args.phase:cases=[c for c in cases if c['priority']==args.phase]
    report={'schema':1,'offline':{'status':'NOT_RUN'},'live_ui':{'status':'NOT_RUN','success_rate':None,'false_refusals':None,'wrong_citations':None,'model_calls':None,'elapsed_ms':None}}
    ok=True
    if not args.skip_offline:
        sys.path[:0]=[str(ROOT/'tests/knowledge_access'),str(ROOT)]
        logging.disable(logging.CRITICAL)
        tests={}
        for case in cases:
            for name in case['tests']:
                for test in flatten(unittest.defaultTestLoader.loadTestsFromName(name)):tests[test.id()]=test
        started=time.monotonic()
        result=unittest.TextTestRunner(stream=sys.stderr,verbosity=1).run(unittest.TestSuite(tests.values()))
        ok=result.wasSuccessful()
        report['offline']={'status':'PASS' if ok else 'FAIL','kind':'offline_contract_not_ui','tests':result.testsRun,'failures':len(result.failures),'errors':len(result.errors),'runner_ms':round((time.monotonic()-started)*1000,2),'model_calls':None,'answer_latency_ms':None}
    if args.live_results:
        rows=json.loads(args.live_results.read_text())
        expected={c['id'] for c in cases+manifest.get('holdout',[])}
        if len({r['case_id'] for r in rows})!=len(rows):raise ValueError('Duplicate case_id')
        for row in rows:
            if row['case_id'] not in expected or row.get('mode')!='authorized_ui':raise ValueError('Unknown case or non-UI evidence')
            if row['status'] not in {'PASS','FAIL','BLOCKED','NOT_RUN'}:raise ValueError('Invalid status')
            if row['status'] in {'PASS','FAIL'}:
                if not row.get('reviewed') or not row.get('evidence'):raise ValueError('Reviewed evidence required')
                for key in ('false_refusal','wrong_citation'):
                    if not isinstance(row.get(key),bool):raise ValueError('Review flags required')
                if row['status']=='PASS' and (row['false_refusal'] or row['wrong_citation']):raise ValueError('Contradictory PASS')
                for key in ('model_calls','elapsed_ms'):
                    if type(row.get(key)) not in (int,float) or row[key]<0:raise ValueError('Measured metrics required')
        done=[r for r in rows if r['status'] in {'PASS','FAIL'}]
        report['live_ui']={'status':'PARTIAL' if len(done)<len(expected) else 'PASS' if all(r['status']=='PASS' for r in done) else 'FAIL','required':len(expected),'completed':len(done),'missing':sorted(expected-{r['case_id'] for r in done}),'success_rate':sum(r['status']=='PASS' for r in done)/len(done) if done else None,'false_refusals':sum(r['false_refusal'] for r in done) if done else None,'wrong_citations':sum(r['wrong_citation'] for r in done) if done else None,'model_calls':[r['model_calls'] for r in done],'elapsed_ms':[r['elapsed_ms'] for r in done]}
        ok=ok and not any(r['status']=='FAIL' for r in done)
    print(json.dumps(report,ensure_ascii=False,indent=2))
    return 0 if ok else 1


if __name__=='__main__':raise SystemExit(main())
