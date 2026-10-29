import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
const root = path.resolve(import.meta.dirname, "..");
const read = p => fs.readFileSync(path.join(root,p), "utf8");
test("home explains data verification process without fabricated statistics", () => {
  const text = read("app/page.tsx");
  assert.match(text, /EduMind AI hoạt động như thế nào/);
  for (const part of ["Tải giáo trình PDF", "AI trích xuất & kiểm định", "Tạo học liệu có nguồn", "Luyện tập & theo dõi"]) assert.ok(text.includes(part));
  assert.ok(!/10[,.]000 người dùng|99% hài lòng/.test(text));
});
test("library has an accessible skeleton and still uses real documents", () => {
  const s=read("app/documents/page.tsx");
  assert.match(s,/edm-document-skeleton/);
  assert.match(s,/api\.listDocuments/);
  assert.match(s,/aria-label="Đang tải danh sách tài liệu"/);
});
test("document workspace tabs are mobile scrollable and route safely", () => {
  const s=read("components/document-detail.tsx");
  assert.match(s,/edm-doc-tabs/);
  assert.match(s,/aria-current=/);
  for (const item of ["reader","summary","flashcards","mindmap","quiz","quality","sources"]) assert.ok(s.includes(`id:"${item}"`));
  assert.match(read("app/globals.css"),/overflow-x-auto/);
});
test("auth pages remain functional and avoid unsupported pricing claims", () => {
  assert.match(read("app/login/page.tsx"),/signIn\(email\.trim\(\), password\)/);
  assert.match(read("app/register/page.tsx"),/api\.register/);
  assert.ok(!read("app/register/page.tsx").includes("Bắt đầu hoàn toàn miễn phí"));
});
test("semantic tokens and accessibility are retained", () => {
  const css=read("app/globals.css");
  assert.match(css,/--surface:/);
  assert.match(css,/--text:/);
  assert.match(css,/edm-skip-link/);
  assert.match(css,/prefers-reduced-motion/);
  assert.match(read("components/site-shell.tsx"),/id="main-content"/);
});
