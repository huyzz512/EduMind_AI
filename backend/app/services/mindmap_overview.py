"""Read-only document overview. Structure edges are not semantic knowledge edges."""
from fastapi import HTTPException
from sqlalchemy import select
from app.db.models import LearningArtifact,SourceChunk,AIJobV2
from app.services.learning_sources import artifact_sources
from app.services.v2_generation import public_generation
from app.services.document_topics import source_topics

def accepted_map(db,document):
    rows=db.scalars(select(LearningArtifact).where(LearningArtifact.document_id==document.id,
        LearningArtifact.artifact_type=='mindmap',LearningArtifact.validation_status=='accepted')
        .order_by(LearningArtifact.created_at.desc()).limit(8)).all()
    for row in rows:
        payload=(row.candidate_json or {}).get('payload') or {}
        if payload.get('kind')!='mindmap' or not payload.get('edges'):continue
        try:
            if artifact_sources(db,document.owner_id,document.id,row.id)['references']:
                return {'payload':payload,'artifact_id':row.id,'source':'v1'}
        except HTTPException:continue
    jobs=db.scalars(select(AIJobV2).where(AIJobV2.document_id==document.id,
        AIJobV2.owner_id==document.owner_id,AIJobV2.job_type=='learning_generate',AIJobV2.status=='completed')
        .order_by(AIJobV2.created_at.desc()).limit(25)).all()
    for job in jobs:
        if job.request_json.get('generation',{}).get('kind')!='mindmap':continue
        public=public_generation(db,job)
        for artifact in public.get('artifacts',[]):
            payload=artifact.get('payload') or {}
            if artifact.get('kind')=='mindmap' and payload.get('edges'):
                return {'payload':{'kind':'mindmap',**payload},'source':'v2','source_page':next((p['page_from'] for p in artifact.get('source_pages',[])),None)}
    return None

def document_overview(db,document):
    chunks=db.scalars(select(SourceChunk).where(SourceChunk.document_id==document.id)
        .order_by(SourceChunk.chunk_index,SourceChunk.id).limit(500)).all()
    chunks=[chunk for chunk in chunks if chunk.text and chunk.text.strip()]
    base={'document_id':document.id,'title':document.original_filename,'page_count':document.page_count or 0,
          'knowledge_map':None,'nodes':[],'edges':[],'kind':'document_outline'}
    if not chunks:
        return {**base,'status':'insufficient_data','message':'Chưa đủ văn bản để lập sơ đồ tổng quan. PDF cần xử lý xong hoặc nhận dạng chữ OCR.'}
    knowledge=accepted_map(db,document)
    nodes=[{'id':'document','label':document.original_filename,'kind':'document','page':None,'chunk_id':None}]
    topics=source_topics(document.original_filename,chunks,limit=24)
    for i,topic in enumerate(topics):nodes.append({'id':f'section-{i}','label':topic['label'],'kind':'section','page':topic['page'],'chunk_id':topic['chunk_id']})
    if len(nodes)==1:
        pages=sorted({c.page_from for c in chunks})
        step=max(1,(len(pages)+23)//24)
        for i in range(0,len(pages),step):
            group=pages[i:i+step]
            nodes.append({'id':f'page-{group[0]}','label':f'Trang {group[0]}' if len(group)==1 else f'Trang {group[0]}–{group[-1]}',
                'kind':'page','page':group[0],'chunk_id':next(c.id for c in chunks if c.page_from==group[0])})
    return {**base,'nodes':nodes,'edges':[{'source':'document','target':n['id'],'kind':'contains'} for n in nodes[1:]],
        'knowledge_map':knowledge,'status':'ready' if knowledge else 'outline_only',
        'message':'Đã có sơ đồ kiến thức được kiểm định.' if knowledge else 'Chưa đủ quan hệ kiến thức được kiểm định để vẽ Mindmap. Tổng quan bên dưới chỉ thể hiện bố cục và đề mục thực có trong PDF, không phải quan hệ kiến thức do AI xác nhận.'}
