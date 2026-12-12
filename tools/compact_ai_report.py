"""Bounded, shareable audit reports; raw provider/learning payloads stay private."""
import argparse
import json
from pathlib import Path
import shutil

PRIVATE_KEYS = {'password','api_key','openai_api_key','jwt_secret_key','cookie','authorization'}
RAW_KEYS = {'payload','candidate_json','response','raw_response','raw_output','text','claims','evidence','prompt','system_instruction','user_data'}

def compact(value, depth=0):
    if isinstance(value,str):
        return value if len(value)<=240 else value[:200]+f'… [omitted {len(value)-200} characters]'
    if value is None or isinstance(value,(int,float,bool)):
        return value
    if depth>=7:
        return {'omitted':'nested detail','items':len(value)}
    if isinstance(value,list):
        items=[compact(item,depth+1) for item in value[:20]]
        if len(value)>20:items.append({'omitted_items':len(value)-20})
        return items
    if isinstance(value,dict):
        result={}
        for key,item in list(value.items())[:60]:
            if key.lower() in PRIVATE_KEYS:continue
            if key.lower() in RAW_KEYS:
                result[key+'_omitted']=True
            else:result[key[:100]]=compact(item,depth+1)
        return result
    return str(type(value).__name__)

def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('report',type=Path);parser.add_argument('--backup',type=Path,required=True);args=parser.parse_args()
    original=args.report.read_bytes();data=json.loads(original)
    args.backup.parent.mkdir(parents=True,exist_ok=True)
    if not args.backup.exists():shutil.copy2(args.report,args.backup)
    result=compact(data);result['report_compaction']={'original_bytes':len(original),'raw_payloads_omitted':True,'strings_max':240,'list_max':20}
    output=json.dumps(result,ensure_ascii=False,indent=2)+'\n'
    if len(output.encode('utf-8'))>100000:raise ValueError('Compacted report exceeds 100 KB; original left untouched')
    args.report.write_text(output,encoding='utf-8')
    print(json.dumps({'original_bytes':len(original),'compacted_bytes':len(output.encode('utf-8')),'backup_preserved':True}))

if __name__=='__main__':main()
