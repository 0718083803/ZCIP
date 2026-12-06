# ZCIP frontend

React, TypeScript, and Vite frontend for the Zimbabwe Community Intelligence Platform.

From the repository root, copy `.env.example` to `.env`. The frontend API origin is configured with `VITE_API_BASE_URL`; it is public configuration and must never contain a secret.

From this directory:

```powershell
npm ci
npm run dev -- --host 127.0.0.1 --port 5173
npm test
npm run lint
npm run build
```

Implemented screens include challenge discovery/detail/submission, dashboard, cluster discovery/detail, and cluster administration. Cluster groupings are preliminary until human reviewed and verified. Synthetic demo records are labelled and should not be presented as genuine community reports.

Administrative requests send the entered key in `X-Admin-Key`. The UI keeps it in memory only; never expose or store it in browser build configuration.

The frontend is a static application, but the backend is a separate FastAPI service. A public deployment must configure an HTTPS API origin, CORS allowlisting, SPA route fallback, and a production `base`/router basename for the chosen hosting path.
