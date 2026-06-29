# Auto Trade Frontend

Angular 18 + Tailwind CSS frontend for the Python dashboard.

## Install

```bash
npm install
```

## Development

```bash
npm start
```

The dev server runs on `http://localhost:4200`. API calls are written as
same-origin `/api/...`; when using `ng serve`, run the Python dashboard behind a
proxy or build the app and serve it from `dashboard.py`.

## Build

```bash
npm run build
```

The production build writes directly to `../web`, which is the static directory
served by `dashboard.py`.

## Stack

- Angular 18.2
- Tailwind CSS 3.4
- Reactive Forms
- Python backend APIs under `/api`
