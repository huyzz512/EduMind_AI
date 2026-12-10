# Frontend EduMind

Next.js/React, system sans-serif fonts (with Vietnamese coverage), semantic light/dark colors in `app/globals.css`.

## Shared controls

Use `components/select-field.tsx` for application selection menus. Supply a visible
label (`label htmlFor`), a unique `id`, an accessible `label`, string `value`, an
options array and `onChange`. Numeric values convert at the call site. Topics use
`TopicPicker`, which delegates to the same control and removes duplicate options.

The trigger is rounded at 12px; popup at 16px; options at 12px. Popup colors follow
the root theme. It renders in a body portal, flips at viewport edges and scrolls
within its own surface. Long selected labels truncate; full option labels wrap.
Inline-size containment prevents long PDF headings from widening grid/flex cards.
Disabled/empty controls do not open. Keyboard support includes arrows, Home/End,
Enter/Space, Escape, Tab/Shift+Tab and Vietnamese typeahead. Accent-preserving
matches take priority, with an accent-insensitive fallback.

Header search, activity and mobile navigation share `useDismissibleLayer`: outside
pointer/focus and Escape dismissal, with focus restoration for Escape. New panels
use `edm-overlay-panel`; use semantic color classes for both themes. Notification
loading/failure are distinct from an empty history, and stale responses cannot
repopulate another account's activity after auth changes.

Document filters use `documentMatchesStatus`, including `processing` and legacy
`queued`/`running` states. Filtered-empty results offer reset rather than showing
an empty library. Mindmap code loads dynamically when rendered.

## Checks

From repository root:

```powershell
node --test frontend/tests/*.test.mjs
npm.cmd run lint:types --prefix frontend
```

Real-browser checks use **synthetic data**, an isolated headless Edge profile and
the temporary `ui-review-preview` fixture. They do not submit AI jobs or require
account credentials. Prepare **before** starting a separate development server:

```powershell
node tools/check_frontend_select.mjs --prepare
$env:BACKEND_INTERNAL_URL='http://127.0.0.1:8000'
node frontend/node_modules/next/dist/bin/next dev frontend --hostname 127.0.0.1 --port 3101
```

In another terminal at repository root, start a separate headless Edge instance
on debugging port 9227 with a new temporary profile, then run the checks:

```powershell
$uiProfile = Join-Path (Resolve-Path tmp).Path 'frontend-ui-browser'
$uiEdge = Join-Path ${env:ProgramFiles(x86)} 'Microsoft/Edge/Application/msedge.exe'
Start-Process -FilePath $uiEdge -WindowStyle Hidden -ArgumentList @('--headless=new','--no-first-run','--remote-debugging-address=127.0.0.1','--remote-debugging-port=9227',"--user-data-dir=$uiProfile",'about:blank')
node tools/check_frontend_select.mjs
```

The script exercises the real component in desktop light/dark themes and 390px /
320px mobile layouts, including touch, keyboard focus, clipping and long labels.
Screenshots/results go to ignored `tmp/frontend-ui-review/`. It removes only its
own identical fixture route in `finally`; it refuses to overwrite an existing
route. Stop the test server and isolated browser afterwards. If the test process
was forcibly terminated, remove its fixture before building a production image.
An old dev-generated `.next/types/app/ui-review-preview/page.ts` can be removed
after stopping dev if it remains after fixture removal. The fixture is not a
production feature and must not appear in the build's route table.

Build the production frontend with Docker Compose as described in the repository
deployment files; local `.env` files and model assets are excluded from images.
