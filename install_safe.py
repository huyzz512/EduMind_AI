#!/usr/bin/env python3
"""Edumind Phase 1 installer. Never overwrite a file with unexpected contents."""
from pathlib import Path
import hashlib, json, shutil, argparse, datetime, sys
parser=argparse.ArgumentParser(description='Cài bản sửa Font/Theme EduMind AI, tự sao lưu và từ chối ghi đè file khác phiên bản.')
parser.add_argument('--dry-run',action='store_true',help='Chỉ kiểm tra, không sửa file')
parser.add_argument('--project',default='.',help='Thư mục gốc EduMind_AI-main')
args=parser.parse_args()
project=Path(args.project).resolve()
root=Path(__file__).resolve().parent
manifest=json.loads((root/'checksums.json').read_text(encoding='utf-8'))
frontend=project/'frontend'
if not (frontend/'app/layout.tsx').exists():sys.exit('LỖI: không tìm thấy frontend/app/layout.tsx. Hãy chạy ở thư mục gốc EduMind_AI-main hoặc dùng --project.')
now=datetime.datetime.now().strftime('%Y%m%d_%H%M%S')
backup=project/f'_edumind_frontend_backup_{now}'
result={'install':[], 'unchanged':[], 'conflict':[]}
h=lambda b:hashlib.sha256(b).hexdigest()
for rel,target_hash in manifest['after'].items():
    src=root/'frontend'/rel;dest=frontend/rel
    current=h(dest.read_bytes()) if dest.exists() else None
    base_hash=manifest['before'][rel]
    if current==target_hash:
        result['unchanged'].append(rel)
    elif current==base_hash:
        result['install'].append(rel)
    else:
        result['conflict'].append(rel)
print('\nEduMind AI | Sửa Frontend giai đoạn 1')
print('Dự án:',project)
for tag,key in [('CÓ THỂ CẬP NHẬT','install'),('ĐÃ MỚI','unchanged'),('XUNG ĐỘT - GIỮ NGUYÊN','conflict')]:
    print(f'\n{tag}: {len(result[key])}')
    for rel in result[key]:print('  -',rel)
if args.dry_run:print('\nChế độ kiểm tra: không có file nào bị thay đổi.');sys.exit(0)
if (not result['install']):
    print('\nKhông có file nào cần cập nhật.');sys.exit(0 if not result['conflict'] else 2)
# The core theme must be compatible before replacing TSX with semantic color utilities.
for rel in ('app/globals.css','tailwind.config.ts','app/layout.tsx'):
    if rel in result['conflict']:
        sys.exit('\nDỪNG AN TOÀN: '+rel+' có chỉnh sửa khác. Không cài bản nửa chừng; cần hợp nhất file này bằng tay.')
for rel in result['install']:
    src=root/'frontend'/rel;dest=frontend/rel
    if dest.exists():
        copy=backup/'frontend'/rel
        copy.parent.mkdir(parents=True,exist_ok=True)
        shutil.copy2(dest,copy)
    dest.parent.mkdir(parents=True,exist_ok=True)
    shutil.copy2(src,dest)
print('\nĐÃ CẬP NHẬT:',len(result['install']),'file; tự sao lưu vào:',backup)
if result['conflict']:
    print('\nLƯU Ý: các file xung đột vẫn giữ nguyên, nên một số màn hình chưa có đầy đủ cải tiến. Không ghi đè thủ công nếu chưa đối chiếu.')
else:print('\nHOÀN TẤT: chạy npm run lint:types, npm run test:contracts, node --test tests/theme-a11y.test.mjs và npm run build.')
sys.exit(0 if not result['conflict'] else 2)
