# Device Hub

Web frontend for a test lab: manage devices, download images, flash, run tests, and schedule all of it. It uses the look of [UI Match](../ui-match).

![Overview](docs/images/overview.webp)

**This is the frontend only.** Devices, builds and results are made up and live in the browser (`src/api/mock.ts`). A reload starts them again, and nothing touches a real device. The "Demo data" label in the header says so.

```
npm install
npm run dev      # http://localhost:5173
npm test         # config, schedule, forms, and one style on every page
npm run build    # dist/, static files for any web server
```

| To do this | Change this |
|---|---|
| Add a test type, device type, image source or flash method | `public/config/*.json`, then reload. No build. |
| Change the tabs, their order, the sites or the name | `public/config/app.json` |
| Change colours, fonts and text sizes | `src/styles/tokens.css` |
| Connect a real backend | write a class that follows `src/api/api.ts`, choose it in `src/main.tsx` |

The full guide for people who build pages like these: [DESIGN_TEMPLATE.md](DESIGN_TEMPLATE.md), [tiếng Việt](DESIGN_TEMPLATE.vi.md).

Libraries: React (MIT) in the page. Vite, Vitest (MIT) and TypeScript (Apache-2.0) only to build and test. Fonts: Be Vietnam Pro and IBM Plex Mono (SIL OFL 1.1), served locally.
