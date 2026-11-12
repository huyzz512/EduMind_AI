"""Standalone private human-review form; no network, storage or inferred labels."""
import json


def render_qa_review_form(bundle):
    data=bundle.model_dump(mode="json")
    for case,original in zip(data["cases"],bundle.cases):
        case["case_sha256"]=original.case_sha256
    encoded=json.dumps(data,ensure_ascii=False).replace("&","\\u0026").replace("<","\\u003c").replace(">","\\u003e").replace("\u2028","\\u2028").replace("\u2029","\\u2029")
    return _HTML.replace("__REVIEW_BUNDLE_JSON__",encoded)


_HTML='''<!doctype html>
<html lang="vi"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; connect-src 'none'; form-action 'none'; base-uri 'none'">
<title>Chấm QA tiếng Việt · EduMind</title>
<style>
body{font:16px/1.65 system-ui,sans-serif;max-width:1000px;margin:auto;padding:24px;color:#172034;background:#f6f8fc}
h1,h2,h3{line-height:1.3}section,article{background:white;border:1px solid #cbd5e1;border-radius:12px;padding:20px;margin:16px 0}
label{display:block;margin:12px 0;font-weight:600}input,select,textarea,button{font:inherit;box-sizing:border-box;max-width:100%;padding:9px;border:1px solid #94a3b8;border-radius:6px}
textarea{display:block;width:100%;min-height:100px}button{background:#4432a8;color:white;cursor:pointer;margin:5px 8px 5px 0}button:disabled{opacity:.5;cursor:default}
:focus-visible{outline:3px solid #1d4ed8;outline-offset:3px}pre,.text{white-space:pre-wrap;overflow-wrap:anywhere;font-family:inherit}.muted{color:#475569;font-size:14px}#message{font-weight:600}fieldset{border:1px solid #cbd5e1;border-radius:8px;margin:12px 0}legend{font-weight:700}a{color:#352294}
</style>
<h1>Đánh giá QA tiếng Việt</h1>
<p>Đọc câu hỏi và nguồn, tự viết đáp án chuẩn trước khi xem câu trả lời AI. Điểm Quality Gate không phải nhãn của người chấm.</p>
<p class="muted">Gói này chứa nội dung tài liệu riêng. Trang hoạt động offline, không gửi dữ liệu và không tự lưu. Tải JSON trước khi đóng trang; chia sẻ gói chấm qua kênh riêng.</p>
<label>Mã người chấm <input id="reviewer" maxlength="150" autocomplete="off" placeholder="Ví dụ: reviewer-01"></label>
<label>Chọn câu hỏi <select id="case"></select></label><p id="progress" role="status"></p>
<main id="view"></main><p id="message" role="status" aria-live="polite"></p>
<button id="download" disabled>Tải JSON các câu đã chấm</button>
<script type="application/json" id="bundle">__REVIEW_BUNDLE_JSON__</script>
<script>
"use strict";
const bundle=JSON.parse(document.getElementById("bundle").textContent),saved=new Map();let dirty=false,activeIndex="0";
const $=id=>document.getElementById(id), view=$("view");
function el(tag,text,parent){const node=document.createElement(tag);if(text!==undefined)node.textContent=text;if(parent)parent.append(node);return node;}
function field(parent,title,choices){const label=el("label",title+" ",parent), select=el("select",undefined,label);for(const [value,text] of choices){const o=el("option",text,select);o.value=value;}return select;}
function message(text){$("message").textContent=text;}
function progress(){$("progress").textContent=`Đã chấm ${saved.size}/${bundle.cases.length} câu. Nhãn trống không được tính là kết quả.`;$("download").disabled=saved.size===0;}
bundle.cases.forEach((c,i)=>{const option=el("option",`Câu ${i+1} · ${c.document_name}`,$("case"));option.value=String(i);});
function render(){
 dirty=false;activeIndex=$("case").value;
 view.replaceChildren();message("");const c=bundle.cases[Number($("case").value)];if(!c){el("p","Chưa có QA run phù hợp để chấm. Gói không tạo dữ liệu mẫu hay nhãn tự động.",view);return;}
 const heading=el("section",undefined,view);el("h2",c.question,heading);el("p",`Tài liệu: ${c.document_name}`,heading);
 el("p",`Mã câu: ${c.case_id} · SHA-256 PDF: ${c.document_sha256}`,heading).className="muted";
 if(saved.has(c.case_id))el("p","Câu này đã lưu trong bộ nhớ. Chấm lại sẽ thay bản trong JSON sắp tải.",heading);
 const source=el("section",undefined,view);el("h2","1. Đọc nguồn và xây đáp án chuẩn",source);
 el("p","Đánh dấu từng đoạn có/không chứa bằng chứng cần để trả lời. Kiểm tra PDF gốc khi bố cục, bảng hoặc phần trích xuất chưa rõ. Chỉ khóa khi đã đọc đủ nguồn.",source);
 const choices=c.source_chunks.map((chunk,index)=>{
  const article=el("article",undefined,source);article.id=`source-${index}`;
  el("h3",`Đoạn ${index+1} · Trang ${chunk.page_from}${chunk.page_to!==chunk.page_from?'–'+chunk.page_to:''}`,article);
  el("p",chunk.text,article).className="text";
  return [chunk.chunk_id,field(article,"Đoạn này chứa bằng chứng cho câu hỏi?",[["","Chưa chấm"],["yes","Có"],["no","Không"]])];
 });
 const answerable=field(source,"Tài liệu có đủ bằng chứng để trả lời?",[["","Chưa chọn"],["yes","Có"],["no","Không"]]);
 const goldLabel=el("label","Đáp án chuẩn từ nguồn, hoặc lý do không thể trả lời",source),reference=el("textarea",undefined,goldLabel);reference.maxLength=12000;
 const confirmLabel=el("label",undefined,source),confirmRead=el("input",undefined,confirmLabel);confirmRead.type="checkbox";confirmLabel.append(document.createTextNode(" Tôi đã kiểm tra đầy đủ nguồn và tự viết đáp án chuẩn."));
 const freeze=el("button","Khóa phần nguồn, xem câu trả lời AI",source);freeze.type="button";
 freeze.onclick=()=>{
  if(choices.some(([,value])=>!value.value)||!answerable.value||reference.value.trim().length<5||!confirmRead.checked){message("Cần đọc, chấm đủ các đoạn và viết đáp án chuẩn trước.");return;}
  const relevant=choices.filter(([,value])=>value.value==="yes").map(([id])=>id),hasAnswer=answerable.value==="yes";
  if(hasAnswer!==Boolean(relevant.length)){message("Nhãn có thể trả lời phải khớp với các đoạn bằng chứng đã chọn.");return;}
  for(const input of source.querySelectorAll("input,select,textarea,button"))input.disabled=true;
  const panel=el("section",undefined,view);el("h2","2. Chấm câu trả lời đã lưu",panel);
  el("p",c.artifact.payload.answer,panel).className="text";
  el("p",c.artifact.payload.abstained?"Hệ thống đã từ chối trả lời vì thiếu bằng chứng.":"Hệ thống đã đưa ra câu trả lời.",panel);
  for(const claim of c.artifact.claims){const row=el("article",undefined,panel);el("p",claim.text,row).className="text";
   for(const eid of claim.evidence_ids){const ref=c.evidence.find(e=>e.reference.evidence_id===eid)?.reference;
    el("p",ref?`Trích dẫn ${eid} · trang ${ref.page_from}: ${ref.quote}`:`Trích dẫn ${eid}: không có nguồn đã xác minh trong gói.`,row).className="text muted";}
  }
  const correct=field(panel,"Kết quả trả lời có đúng và phù hợp câu hỏi?",[["","Chưa chấm"],["yes","Đúng"],["no","Sai hoặc chưa đủ"]]);
  el("p","Nếu tài liệu không có câu trả lời, chỉ tính đúng khi hệ thống từ chối trả lời đúng. Điểm: 1 rất kém, 2 kém, 3 cần sửa, 4 tốt, 5 đầy đủ/chính xác.",panel).className="muted";
  const rubric={};for(const [key,title] of Object.entries({correctness:"Độ đúng",grounding:"Bám nguồn",coverage:"Đủ ý",clarity:"Rõ ràng",pedagogy:"Hữu ích cho học tập",non_duplication:"Không lặp nội dung"}))rubric[key]=field(panel,title,[["","Chưa chấm"],...[1,2,3,4,5].map(n=>[String(n),String(n)])]);
  function number(title){const label=el("label",title+" ",panel),input=el("input",undefined,label);input.type="number";input.min="0";input.step="1";return input;}
  const factual=number("Số phát biểu thực tế trong câu trả lời"),unsupported=number("Số phát biểu không được nguồn hỗ trợ");
  const save=el("button","Lưu đánh giá câu này",panel);save.type="button";
  save.onclick=()=>{
   const reviewer=$("reviewer").value.trim(),nf=Number(factual.value),nu=Number(unsupported.value);
   if(!reviewer||!correct.value||Object.values(rubric).some(v=>!v.value)||!factual.value||!unsupported.value||!Number.isSafeInteger(nf)||!Number.isSafeInteger(nu)||nf<0||nu<0||nu>nf){message("Điền mã người chấm, đủ điểm và số phát biểu hợp lệ.");return;}
   const isCorrect=correct.value==="yes";
   if(c.artifact.payload.abstained?(nf!==0||nu!==0||(hasAnswer&&isCorrect)):(nf<c.artifact.claims.length||(!hasAnswer&&isCorrect))){message("Kiểm tra lại nhãn đúng/sai, khả năng trả lời và số phát biểu. Từ chối khi có bằng chứng không được tính đúng.");return;}
   const scores={};for(const [key,value] of Object.entries(rubric))scores[key]=Number(value.value);
   saved.set(c.case_id,{case_id:c.case_id,case_sha256:c.case_sha256,reviewer_ref:reviewer,reviewed_at:new Date().toISOString(),source_review_complete:true,answerable:hasAnswer,relevant_chunk_ids:relevant,reference_answer:reference.value.trim(),answer_correct:isCorrect,scores,factual_claims:nf,unsupported_claims:nu});
   dirty=false;progress();message("Đã lưu trong bộ nhớ trang. Tải JSON để giữ kết quả.");
  };panel.scrollIntoView({behavior:"smooth",block:"start"});message("");
 };
}
view.addEventListener("input",()=>{dirty=true;});view.addEventListener("change",()=>{dirty=true;});
$("case").onchange=()=>{if(dirty&&!window.confirm("Phần đang chấm chưa lưu. Chuyển câu sẽ bỏ phần này; các câu đã lưu vẫn giữ.")){$("case").value=activeIndex;return;}render();};
$("download").onclick=()=>{const data=JSON.stringify(Array.from(saved.values()),null,2),url=URL.createObjectURL(new Blob([data],{type:"application/json"})),link=el("a");link.href=url;link.download="qa-annotations.json";link.click();setTimeout(()=>URL.revokeObjectURL(url),1000);};
window.addEventListener("beforeunload",event=>{if(saved.size||dirty){event.preventDefault();event.returnValue="";}});
progress();render();
</script></html>'''
