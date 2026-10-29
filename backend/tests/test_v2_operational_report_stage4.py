from types import SimpleNamespace
from app.services.v2_quality_report import summarize

def test_v2_report_counts_actual_records_not_fake_benchmarks():
    jobs=[SimpleNamespace(id='a',status='completed',job_type='learning_generate'),
          SimpleNamespace(id='b',status='failed',job_type='knowledge_prepare')]
    run=SimpleNamespace(job_id='a',validation_json={'accepted':3,'requested':5,'missing':2})
    result=summarize(jobs,[run])
    assert result['total_jobs']==2
    assert result['accepted_items_in_persisted_runs']==3
    assert result['missing_items_in_persisted_runs']==2
    assert result['gold_accuracy'] is None
    assert result['production_release_approved'] is False
