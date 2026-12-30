# Device Hub

For a test lab: a web page to manage devices, download images, flash, run tests and schedule, and a server with a tray app that lends each device to one person at a time. It uses the look of [UI Match](../ui-match).

![Overview](docs/images/overview.webp)

**Two parts.** Sharing devices is real: [hub/](hub/README.md) has the server and the proxy ([tiếng Việt](hub/README.vi.md)). Images, flashing, tests and schedules are the frontend only.

Without the server, devices, builds and results are made up and live in the browser (`src/api/mock.ts`). A reload starts them again, and nothing touches a real device. The "Demo data" label in the header says so.

```
npm install
npm run dev      # http://localhost:5173
npm test         # config, schedule, forms, and one style on every page
npm run build    # dist/, static files for any web server
npm run release  # release/: server, web page and proxies, see hub/README.md
```

| To do this | Change this |
|---|---|
| Add a test type, device type, image source or flash method | `public/config/*.json`, then reload. No build. |
| Change the tabs, their order, the sites or the name | `public/config/app.json` |
| Change colours, fonts and text sizes | `src/styles/tokens.css` |
| Connect another backend | write a class that follows `src/api/api.ts`, choose it in `src/main.tsx`. `src/api/hub.ts` is an example. |

The full guide for people who build pages like these: [DESIGN_TEMPLATE.md](DESIGN_TEMPLATE.md), [tiếng Việt](DESIGN_TEMPLATE.vi.md).

Libraries: React (MIT) in the page. Vite, Vitest (MIT) and TypeScript (Apache-2.0) only to build and test. Fonts: Be Vietnam Pro and IBM Plex Mono (SIL OFL 1.1), served locally.
