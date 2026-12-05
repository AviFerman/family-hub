# Dashboard — conventions

- Next.js 15 App Router, TypeScript strict, Tailwind v4, `lucide-react` icons. pnpm only.
- **Hebrew + RTL**: `<html lang="he" dir="rtl">`. Use logical classes (`ms-/me-`, `ps-/pe-`, `start-/end-`,
  `border-s/e`) — never `ml-/mr-/left-/right-`. Numbers and amounts use `tabular-nums`; format money with
  `Intl.NumberFormat("he-IL", { style: "currency", currency: "ILS" })`, dates with `timeZone: "Asia/Jerusalem"`.
- All UI text in Hebrew. Keep copy short and friendly.
- Pages map to `lib/nav.ts`; real pages replace the `[section]` placeholder as phases land.
- Data comes from the FastAPI backend (`lib/api.ts`, server components by default). No secrets in the client bundle.
- Components: shadcn/ui (added per phase with `pnpm dlx shadcn@latest add <component>`), charts with Recharts.
- Design: light + dark, rounded-2xl cards, generous spacing, one accent colour (`brand-*`), red only for things that need action.
- Health page (phase 7) must require the second unlock and must not prefetch health data.
- Before a PR: `pnpm lint && pnpm build`, and attach a screenshot of changed pages (RTL, light + dark).
