import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { resolve, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';
const root = resolve(dirname(fileURLToPath(import.meta.url)), '..');
const src = (path) => readFileSync(resolve(root, path), 'utf8');
const css = src('app/globals.css');
const theme = (blockName) => {
  const re = new RegExp(`${blockName.replace('.', '\\.') }\\s*\\{([^}]+)\\}`);
  const match = css.match(re);
  assert.ok(match, `Missing theme: ${blockName}`);
  return Object.fromEntries([...match[1].matchAll(/--([\w-]+):\s*(\d+)\s+(\d+)\s+(\d+)\s*;/g)].map(v => [v[1], [Number(v[2]),Number(v[3]),Number(v[4])]]));
};
const luminance = rgb => {
  const c = rgb.map(v => { const x = v / 255; return x <= 0.04045 ? x / 12.92 : ((x + 0.055)/1.055) ** 2.4; });
  return c[0]*0.2126 + c[1]*0.7152 + c[2]*0.0722;
};
const ratio = (a,b) => (Math.max(luminance(a),luminance(b)) + 0.05) / (Math.min(luminance(a),luminance(b)) + 0.05);
test('Font has Vietnamese+Latin, four weights, swap and Next self-hosting', () => {
  const layout=src('app/layout.tsx');
  assert.match(layout, /from "next\/font\/google"/);
  assert.match(layout, /subsets: \["vietnamese", "latin"\]/);
  assert.match(layout, /weight: \["400", "500", "600", "700"\]/);
  assert.match(layout, /display: "swap"/);
  assert.match(layout, /suppressHydrationWarning/);
  assert.match(css, /font-family: var\(--font-sans\)/);
});
test('Light and dark tokens meet WCAG AA for normal text, muted labels and brand links', () => {
  for(const name of [':root','html.dark']) {
    const t=theme(name);
    for(const pair of [['text','bg'],['text','surface'],['text-muted','bg'],['text-muted','surface'],['primary','surface'],['primary','primary-soft'],['success','success-soft'],['danger','danger-soft'],['info','info-soft'],['warning','warning-soft']]) {
      assert.ok(t[pair[0]] && t[pair[1]], `${name}: missing ${pair.join('/')}`);
      const value=ratio(t[pair[0]],t[pair[1]]);
      assert.ok(value >= 4.5, `${name} ${pair.join(' on ')} contrast ${value.toFixed(2)} < 4.5`);
    }
  }
});
test('No brittle dark fallback selectors, no fixed light-only learning components', () => {
  assert.ok(!css.includes('html.dark .bg-white:not('));
  assert.ok(!css.includes('html.dark .text-slate-700:not('));
  assert.ok(!css.includes('.edm-learning-form {\n  background: #'));
});
test('Theme choice applies before hydration, gracefully handles blocked localStorage', () => {
  const layout=src('app/layout.tsx'), shell=src('components/site-shell.tsx');
  assert.match(layout, /dangerouslySetInnerHTML/);
  assert.match(layout, /localStorage.getItem\("edumind-theme"\)/);
  assert.match(layout, /try\{/);
  assert.match(shell, /function toggleTheme\(\)/);
  assert.match(shell, /"moon-star"/);
  assert.match(shell, /"edumind-theme"/);
  assert.match(shell, /query.addEventListener\("change", sync\)/);
});
test('Mindmap keeps sourced edges and changes visual theme', () => {
  const mm=src('components/learning-mindmap.tsx');
  assert.match(mm, /prepareMindmap\(content\)/);
  assert.match(mm, /visibleEdges/);
  assert.match(mm, /colorMode=\{colorMode\}/);
  assert.match(mm, /MutationObserver/);
  assert.ok(!mm.includes('background: "#f5f3ff"'));
});
test('Reader retains PDF paper white; status badges, forms, quiz feedback use accessible semantics', () => {
  assert.match(src('components/document-reader.tsx'), /view=FitH/);
  assert.match(src('components/document-reader.tsx'), /edm-pdf-frame/);
  assert.match(css, /\.edm-pdf-frame \{ background: #fff/);
  assert.match(src('components/status-badge.tsx'), /bg-danger-soft/);
  assert.match(src('components/error-message.tsx'), /role="alert"/);
  assert.match(src('components/document-quiz.tsx'), /edm-answer-correct/);
  assert.match(src('app/login/page.tsx'), /aria-label=\{showPassword \? "Ẩn mật khẩu"/);
  assert.match(css, /prefers-reduced-motion: reduce/);
});
