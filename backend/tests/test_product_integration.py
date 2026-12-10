"""Presentation, revocation, storage and operator integration, entirely offline."""
from unittest.mock import Mock, patch
from hashlib import sha256
from pathlib import PureWindowsPath

import jwt
import pytest
import redis
from sqlalchemy import select
from sqlalchemy.exc import OperationalError

from test_auth import client, register, login, bearer
from test_v2_stage3 import v2_env
from test_v2_ui_quiz_stage4 import build_mcq
from app.core.rate_limit import RedisAuthRateLimiter
from app.core.security import create_access_token
from app.db.models import AIJobV2, AIQuizSubmissionV2, Document, KnowledgeUnitV2, ProcessingJob, User
from app.db.models.quiz import LearnerMastery
from app.services.storage import document_path, _comparison_path
from app.services.text_display import sanitize_extracted_text, useful_topic
from app.schemas.documents import PageResponse


def test_display_sanitization_preserves_immutable_source_and_structure():
    raw = 'Chương 1: Kiến thức\n\n▯T:\nwe\ndo\nin\nthe right way\n\n• Thứ nhất\n• Thứ hai\n\ue123�□■'
    digest = sha256(raw.encode()).hexdigest()
    text = sanitize_extracted_text(raw)
    assert 'we do in the right way' in text
    assert text.startswith('Chương 1: Kiến thức\n\n')
    assert '• Thứ nhất\n\n• Thứ hai' in text
    assert all(c not in text for c in ['▯', '\ue123', '�', '□', '■'])
    page = PageResponse(page_number=1, raw_text=raw, cleaned_text=None, needs_ocr=False, diagnostics={})
    assert page.model_dump()['display_text'] == text
    assert sha256(page.raw_text.encode()).hexdigest() == digest


@pytest.mark.parametrize('value', ['bức ảnh', 'hình ảnh', 'slide', 'ab', '? + =', '▯T: Router', '\ue000Mạng', 'T: P: E:'])
def test_topic_noise_rejected(value):
    assert useful_topic(value) is None


def test_valid_topic_preserves_vietnamese():
    assert useful_topic('1. Bộ định tuyến') == 'Bộ định tuyến'


def test_windows_extended_paths_compare_correctly_without_allowing_escape():
    root=PureWindowsPath('E:/private/uploads')
    inside=PureWindowsPath('\\\\?\\E:\\private\\uploads\\owner\\doc.pdf')
    outside=PureWindowsPath('\\\\?\\E:\\private\\other\\doc.pdf')
    assert _comparison_path(inside).is_relative_to(root)
    assert not _comparison_path(outside).is_relative_to(root)
    assert not _comparison_path(PureWindowsPath('\\\\?\\GLOBALROOT\\Device\\file')).is_relative_to(root)
    unc=PureWindowsPath('\\\\?\\UNC\\server\\share\\uploads\\file.pdf')
    assert _comparison_path(unc).is_relative_to(PureWindowsPath('\\\\server\\share\\uploads'))


def test_logout_all_revokes_bearer_and_cookie_and_new_login_works(client):
    c, engine = client
    register(c)
    old = login(c).json()['access_token']
    assert c.post('/api/v1/auth/session-login', data={'username':'student@example.com', 'password':'strong-password-123'}).status_code == 200
    cookie = c.cookies.get('edumind_session')
    assert c.post('/api/v1/auth/logout-all', headers=bearer(old)).status_code == 204
    assert c.get('/api/v1/auth/me', headers=bearer(old)).status_code == 401
    c.cookies.set('edumind_session', cookie, path='/api/v1')
    assert c.get('/api/v1/auth/me').status_code == 401
    fresh = login(c).json()['access_token']
    assert jwt.decode(fresh, options={'verify_signature':False})['tv'] == 2
    assert c.get('/api/v1/auth/me', headers=bearer(fresh)).status_code == 200


def test_password_change_is_authenticated_atomic_and_revokes_old_tokens(client):
    c, _ = client
    register(c)
    headers = bearer(login(c).json()['access_token'])
    url='/api/v1/auth/change-password'
    assert c.post(url, json={'current_password':'wrong','new_password':'new-strong-pass'},headers=headers).status_code == 401
    assert c.get('/api/v1/auth/me', headers=headers).status_code == 200
    assert c.post(url, json={'current_password':'strong-password-123','new_password':'new-strong-pass'},headers=headers).status_code == 204
    assert c.get('/api/v1/auth/me',headers=headers).status_code == 401
    assert login(c).status_code == 401
    assert login(c,password='new-strong-pass').status_code == 200


def test_redis_rate_counter_shared_key_ttl_and_safe_outage():
    one=RedisAuthRateLimiter('redis://localhost:1/1',limit=2,window_seconds=60)
    two=RedisAuthRateLimiter('redis://localhost:1/1',limit=2,window_seconds=60)
    shared=Mock()
    shared.eval.side_effect=[[1,60000],[2,59000],[3,58000],redis.ConnectionError('private redis url')]
    one.client=two.client=shared
    assert one.allow('client') == (True,0)
    assert two.allow('client') == (True,0)
    assert one.allow('client') == (False,58)
    keys=[call.args[2] for call in shared.eval.call_args_list]
    assert len(set(keys)) == 1 and 'client' not in keys[0]
    assert two.allow('client') == (False,5)
    assert two.allow('client') == (False,5)
    assert shared.eval.call_count == 4 # Circuit breaker, no request storm.


def test_v2_unknown_concept_mapping_does_not_grade_or_mutate_mastery(v2_env):
    c,factory,alice,_bob,_doc,jobid=build_mcq(v2_env)
    with factory() as db:
        for unit in db.scalars(select(KnowledgeUnitV2)).all(): db.delete(unit)
        db.commit()
    result=c.post(f'/api/v1/pipeline-v2/jobs/{jobid}/quiz/submit',headers=alice,
                  json={'answers':[{'item_id':'q1','selected_option_id':'a'}]})
    assert result.status_code == 409
    assert result.json()['detail'] == 'quiz_concept_mapping_unavailable'
    with factory() as db:
        assert not db.scalars(select(LearnerMastery)).all()
        assert not db.scalars(select(AIQuizSubmissionV2)).all()


def test_v2_bkt_rollback_is_atomic(v2_env):
    c,factory,alice,_bob,_doc,jobid=build_mcq(v2_env)
    def fail(_): raise OperationalError('test',{},Exception('synthetic failure'))
    with patch('app.services.v2_quiz.Session.commit', fail):
        assert c.post(f'/api/v1/pipeline-v2/jobs/{jobid}/quiz/submit',headers=alice,
            json={'answers':[{'item_id':'q1','selected_option_id':'a'}]}).status_code == 500
    with factory() as db:
        assert not db.scalars(select(LearnerMastery)).all()
        assert not db.scalars(select(AIQuizSubmissionV2)).all()


def test_delete_document_enforces_owner_active_jobs_and_removes_private_file(v2_env):
    c,factory,settings,alice,bob,docid,_=v2_env
    with factory() as db:
        document=db.get(Document,docid)
        path=document_path(settings,owner_id=document.owner_id,document_id=docid)
        job=ProcessingJob(document_id=docid,status='queued')
        db.add(job);db.commit();jobid=job.id
    url=f'/api/v1/documents/{docid}'
    assert c.delete(url,headers=bob).status_code == 404
    assert c.delete(url,headers=alice).status_code == 409
    assert path.exists()
    with factory() as db:
        db.get(ProcessingJob,jobid).status='failed';db.commit()
    assert c.delete(url,headers=alice).status_code == 204
    assert not path.exists()
    assert c.get(url,headers=alice).status_code == 404
    with factory() as db: assert db.get(ProcessingJob,jobid) is None


def test_delete_restores_file_when_database_commit_fails(v2_env):
    c,factory,settings,alice,_bob,docid,_=v2_env
    with factory() as db:
        document=db.get(Document,docid)
        path=document_path(settings,owner_id=document.owner_id,document_id=docid)
        original=path.read_bytes()
    with patch('app.api.v1.endpoints.documents.Session.commit',side_effect=OperationalError('test',{},Exception('synthetic'))):
        assert c.delete(f'/api/v1/documents/{docid}',headers=alice).status_code == 500
    assert path.read_bytes() == original
    with factory() as db: assert db.get(Document,docid) is not None


def test_admin_failed_jobs_are_redacted_and_pdf_requeue_is_bounded(v2_env):
    c,factory,settings,alice,bob,docid,_=v2_env
    with factory() as db:
        document=db.get(Document,docid)
        db.get(User,document.owner_id).role='admin'
        job=ProcessingJob(document_id=docid,status='failed',error_message='secret provider text')
        db.add(job);db.commit();jobid=job.id
    assert c.get('/api/v1/admin/jobs/failed',headers=bob).status_code == 403
    result=c.get('/api/v1/admin/jobs/failed',headers=alice)
    assert result.status_code == 200 and len(result.json()) == 1
    assert 'secret provider text' not in result.text
    url=f'/api/v1/admin/jobs/pdf/{jobid}/requeue'
    assert c.post(url,headers=alice).json()['requeued'] is True
    assert c.post(url,headers=alice).json()['requeued'] is False
    with factory() as db:
        job=db.get(ProcessingJob,jobid);job.status='failed';db.commit()
    assert c.post(url,headers=alice).status_code == 200
    with factory() as db:
        job=db.get(ProcessingJob,jobid);job.status='failed';db.commit()
    assert c.post(url,headers=alice).status_code == 409
