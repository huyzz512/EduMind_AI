#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Merge Quality Gate diagnostics into an already customized EduMind frontend.

Usage from EduMind_AI-main root: python fix_edumind_learning_quality_merge.py
Changes only 4 frontend files, saves per-file .before_quality_merge backups.
No backend / AI core / database touched.
"""
from __future__ import annotations
import sys
from pathlib import Path


def replace_once(source: str, original: str, replacement: str, description: str) -> str:
    count = source.count(original)
    if count != 1:
        raise ValueError(f"{description}: dự kiến 1 vị trí; thực tế {count}. Không sửa file để tránh ghi đè phiên bản khác.")
    return source.replace(original, replacement, 1)


def merge_card(source: str) -> str:
    warnings_line = '  const warnings = reasonsForUser([...item.rejection_reasons, ...item.warnings]);'
    if 'const missingMetrics =' not in source:
        extra = '''\n  // Only report missing scores that the backend actually returned.\n  const metricLabels: Record<string, string> = {\n    grounding: "Bám sát nguồn", completeness: "Đầy đủ cấu trúc", consistency: "Nhất quán",\n    coverage: "Bao phủ khái niệm", uniqueness: "Không trùng lặp", format_validity: "Đúng định dạng",\n  };\n  const components = Object.entries(item.quality_components ?? {});\n  const missingMetrics = components\n    .filter(([, score]) => score == null)\n    .map(([key]) => metricLabels[key] ?? key);'''
        source = replace_once(source, warnings_line, warnings_line + extra, 'Thêm missingMetrics')
    # Replace only outdated generic explanation. Preserve all other UI features.
    old = '<p>Hệ thống cần kiểm tra lại độ phù hợp và bằng chứng từ PDF.</p>'
    new = '<p>Học liệu đã được tạo nhưng chưa hoàn tất hoặc chưa vượt Quality Gate. Chủ đề do Gemini gợi ý không đảm bảo học liệu đạt kiểm định bằng chứng từ PDF.</p>'
    if old in source:
        source = replace_once(source, old, new, 'Giải thích Quality Gate')
    elif 'Quality Gate' not in source:
        raise ValueError('Không thấy câu thông báo cũ hoặc Quality Gate; cần hợp nhất thủ công.')

    detail_line = '        {warnings.length > 0 && <ul className="mt-2 list-disc pl-5">{warnings.map((reason, i) => <li key={i}>{reason}</li>)}</ul>}'
    if 'Chưa đánh giá được:' not in source:
        extra = '''\n        <p className="mt-2 font-medium">Điểm chất lượng (DQS): {item.dqs == null ? "Chưa tính được" : `${(item.dqs * 100).toFixed(0)}%`}.</p>\n        {missingMetrics.length > 0 && <p className="mt-1">Chưa đánh giá được: {missingMetrics.join(", ")}.</p>}\n        {components.length > 0 && <details className="mt-3 text-xs">\n          <summary className="cursor-pointer font-semibold">Chi tiết điểm kiểm định</summary>\n          <ul className="mt-2 list-disc pl-5">{components.map(([key, score]) => (\n            <li key={key}>{metricLabels[key] ?? key}: {typeof score === "number" ? `${(score * 100).toFixed(0)}%` : "Chưa đánh giá"}</li>\n          ))}</ul>\n        </details>}'''
        source = replace_once(source, detail_line, detail_line + extra, 'Hiển thị DQS/điểm thành phần')
    return source


def merge_types(source: str) -> str:
    start = source.find('export type LearningArtifact = {')
    if start == -1:
        raise ValueError('Không tìm thấy type LearningArtifact')
    end = source.find('\n};', start)
    if end == -1:
        raise ValueError('Không tìm thấy cuối type LearningArtifact')
    block = source[start:end]
    if 'quality_components?' not in block:
        block = replace_once(block, '  warnings: string[]; rejection_reasons: string[];', '''  warnings: string[]; rejection_reasons: string[];\n  // Optional: older deployments may not return Quality Gate component scores.\n  quality_components?: Partial<Record<"grounding" | "completeness" | "consistency" | "coverage" | "uniqueness" | "format_validity", number | null>>;''', 'Thêm type quality_components')
    return source[:start] + block + source[end:]


def merge_labels(source: str) -> str:
    labels = '''  components_not_evaluated: "Chưa đủ điểm đánh giá để tính chất lượng học liệu",\n  mindmap_no_sourced_relations: "Chưa tìm được quan hệ trực tiếp giữa các khái niệm có trích dẫn PDF",\n  knowledge_unit_needs_review: "Kiến thức gốc chưa qua xác thực đầy đủ",\n  semantic_duplicate_requires_review: "Nội dung có thể bị trùng, cần kiểm tra thêm",\n  grounding_below_configured_threshold: "Nội dung chưa bám sát bằng chứng PDF ở mức yêu cầu",\n  dqs_below_configured_threshold: "Điểm chất lượng chưa đạt ngưỡng cho phép",\n  unsupported_answer_claim: "Một phát biểu trong câu trả lời chưa được PDF chứng minh",\n  unknown_evidence_id: "Đang tham chiếu bằng chứng không tồn tại",\n  unknown_knowledge_unit: "Đang tham chiếu đơn vị kiến thức không tồn tại",\n  mindmap_node_concept_mismatch: "Nút sơ đồ không phù hợp với khái niệm nguồn",\n  mindmap_node_evidence_mismatch: "Nút sơ đồ chưa liên kết đúng bằng chứng PDF",\n  mindmap_edge_relation_not_grounded: "Quan hệ giữa hai nút sơ đồ chưa được PDF chứng minh",\n  candidate_knowledge_concept_mismatch: "Khái niệm chưa khớp kiến thức nguồn",\n  candidate_knowledge_lineage_mismatch: "Liên kết nguồn giữa kiến thức và học liệu chưa khớp",\n  invalid_candidate_schema: "Học liệu do AI trả về sai cấu trúc",\n  confirmed_duplicate_mcq: "Câu hỏi trắc nghiệm trùng với câu đã được chấp nhận",\n'''
    if 'components_not_evaluated:' not in source:
        insertion_point = '  duplicate_candidate: "Nội dung bị trùng lặp",\n'
        source = replace_once(source, insertion_point, insertion_point + labels, 'Nhãn Quality Gate')
    elif 'mindmap_no_sourced_relations:' not in source:
        source = replace_once(source, '  components_not_evaluated:', '  mindmap_no_sourced_relations: "Chưa tìm được quan hệ trực tiếp giữa các khái niệm có trích dẫn PDF",\n  components_not_evaluated:', 'Nhãn Mindmap')
    old = '  return [...new Set(codes.map(reasonLabel).filter(Boolean))];'
    new = '''  // These are engineering notices on every candidate; not individual rejection reasons.\n  const nonBlockingNotices = new Set(["acceptance_thresholds_not_calibrated", "answer_content_grounding_rubric"]);\n  return [...new Set(codes.filter(code => !nonBlockingNotices.has(code)).map(reasonLabel).filter(Boolean))];'''
    if old in source:
        source = replace_once(source, old, new, 'Lọc cảnh báo không chặn')
    return source


def merge_api(source: str) -> str:
    original = 'AI chưa trích xuất được kiến thức đủ điều kiện từ PDF. Hãy chọn một chủ đề và câu hỏi cụ thể hơn.'
    if original in source:
        source = replace_once(source, original, 'AI chưa đối chiếu được kiến thức với bằng chứng trong PDF. Hãy kiểm tra nguồn và Quality Gate; không nhất thiết do chủ đề.', 'Thông báo lỗi 409')
    start = source.find('  generateLearning(token: string, docId: string, kind: ArtifactType,')
    if start == -1:
        raise ValueError('Không tìm thấy generateLearning()')
    # Scope changes to generateLearning only; never overwrite admin/quiz methods.
    end = source.find('\n  },', start)
    if end == -1:
        raise ValueError('Không tìm thấy cuối generateLearning()')
    end += len('\n  },')
    block = source[start:end]
    if 'kind === "mindmap" ? 2600' not in block:
        block = replace_once(block, '    return request<LearningArtifact>(', '''    // Larger local-PDF retrieval window for relational mindmaps and summaries.\n    const topK = kind === "mindmap" ? 8 : kind === "summary" ? 7 : 5;\n    const tokenBudget = kind === "mindmap" ? 2600 : kind === "summary" ? 2100 : 1024;\n    return request<LearningArtifact>(''', 'Ngân sách RAG')
        block = replace_once(block, 'top_k: 5, token_budget: 1024,', 'top_k: topK, token_budget: tokenBudget,', 'Cấu hình truy xuất')
    return source[:start] + block + source[end:]


def main() -> int:
    root = Path.cwd()
    if not (root / 'frontend' / 'package.json').is_file():
        print('LỖI: Chạy script từ thư mục gốc EduMind_AI-main, không phải trong frontend/.')
        return 2
    operations = {
        'frontend/components/document-learning.tsx': merge_card,
        'frontend/lib/types.ts': merge_types,
        'frontend/lib/vi-labels.ts': merge_labels,
        'frontend/lib/api.ts': merge_api,
    }
    plans = {}
    try:
        for rel, f in operations.items():
            path = root / rel
            before = path.read_text(encoding='utf-8')
            after = f(before)
            plans[path] = (before, after)
    except (OSError, ValueError) as exc:
        print(f'DỪNG AN TOÀN: {exc}\nChưa có file nào bị thay đổi.')
        return 1
    for path, (before, after) in plans.items():
        if before == after:
            print(f'Đã đúng, không sửa: {path.relative_to(root)}')
            continue
        backup = path.with_name(path.name + '.before_quality_merge')
        if not backup.exists():
            backup.write_text(before, encoding='utf-8')
        path.write_text(after, encoding='utf-8')
        print(f'Đã hợp nhất: {path.relative_to(root)} (sao lưu: {backup.name})')
    print('\nXong. Chạy: cd frontend && npm run lint:types && npm run test:contracts')
    return 0


if __name__ == '__main__':
    sys.exit(main())
