"""Build the complete reviewable release using only authorized local input files."""
import json,runpy
from pathlib import Path
import professor_framework as p

ROOT=Path(__file__).resolve().parent

def integrate_historical(report):
    path=p.ASSETS/'professor.json';study=json.loads(path.read_text())
    study['historicalStudy']={'status':report['status'],'start':report['start'],'end':report['end'],'universeCount':report['universeCount'],'actualDelistings':report['actualDelistings'],'artifact':'historical-study.json'}
    for row in study['requirements']:
        if row['requirement']=='Historical liquid universe with delistings':
            row.update(status='partial',detail=f"Evaluated a separate top-{report['universeCount']} universe formed Oct 31, 2023, through Dec 31, 2024, retaining {report['actualDelistings']} genuine delisting. CRSP's available vintage still cannot support a broad 2025-26 holdout.")
        if row['requirement']=='Event/source/company-size/liquidity comparisons':
            row.update(status='partial',detail='Event/source/liquidity checks are available for the six-company study; company-size and formation-liquidity groups are now evaluated in the separate historical 25-stock sample. Recent-period historical capitalization remains unavailable.')
    study['limitations'][0]='Six-company recent development panel; a separate historically formed 25-stock robustness sample ends Dec 31, 2024. No broad 2025-26 result is claimed.'
    path.write_text(json.dumps(study,separators=(',',':'),allow_nan=False))


def build():
    prepared = p.prepare_inputs()
    p.build(prepared)
    manifest=p.PRIVATE/'data/historical_top25/manifest.json'
    if manifest.exists():
        import historical_robustness as h
        report=h.build();integrate_historical(report)
    elif (p.ASSETS/'historical-study.json').exists():
        integrate_historical(json.loads((p.ASSETS/'historical-study.json').read_text()))
    import cash_reversal
    cash_study = cash_reversal.build()
    import tune_reversal
    tune_reversal.build(prepared, cash_study)
    runpy.run_path(str(ROOT/'write_validation.py'),run_name='__main__')
    runpy.run_path(str(ROOT/'build_brief.py'),run_name='__main__')
    print(json.dumps({'release':'built','historicalInputsPresent':manifest.exists()}))

if __name__=='__main__':build()
