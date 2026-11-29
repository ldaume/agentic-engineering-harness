# Sweep config

`.quality-sweep.json` at the repository root. A repository without it is
never swept and `check` passes, so a hook can run everywhere.

```json
{
  "roots": ["apps/web/src", "packages/shared/src"],
  "pages_dir": "apps/web/src/pages",
  "aliases": {"@shared": "packages/shared/src/index.ts", "@shared/": "packages/shared/src/"},
  "routes": {"apps/web/src/pages/blog/[slug].astro": ["/blog/first-post"]},
  "skip": ["apps/web/src/pages/api/**"],
  "extra": [{"glob": "apps/web/src/content/**", "pages": ["apps/web/src/pages/blog/[slug].astro", "apps/web/src/pages/index.astro"]}],
  "base_url": "http://127.0.0.1:4399",
  "build": "pnpm --filter web build",
  "serve": "pnpm --filter web exec astro preview --host 127.0.0.1 --port 4399",
  "writing": {"artifact": "website_content", "facts": "docs/facts.json", "audience": "who reads the pages"}
}
```

| Key | Meaning |
|---|---|
| `roots` | Watched source trees inside the repository (not `.`). A change outside them and outside `extra` never asks for a sweep. |
| `pages_dir` | File-based routes: `index` maps to its folder, the extension is dropped. Pages are `.astro`, `.md`, `.mdx`, `.html`, `.svelte`, `.vue`, `.tsx`, `.jsx`; endpoints in `.ts` are not visited. |
| `aliases` | Import aliases as in `tsconfig` paths (`"@/*": "src/*"` works). A key ending in `/` is a prefix. |
| `routes` | Sample URLs for a dynamic route, or URLs for a page whose path the file name does not give. A dynamic route without an entry is not visited. |
| `skip` | Globs of page files never visited. |
| `extra` | Files outside the import graph and the page files they feed. |
| `base_url` | Where the built site is served. Use 127.0.0.1, not `localhost`. |
| `build`, `serve` | Run by every sweep, without a shell; the server is stopped after the run. A server already answering at `base_url` stops the sweep unless `--reuse-server` is passed. |
| `writing` | Gate artifact type (`website_content` default), an optional facts file with the audience's terms, and the audience for `--jev`. |

Import detection reads `import ... from`, `import "..."`, `@import` and
`require()` with a regular expression, plus a Markdown page's `layout:` in its frontmatter. It does not evaluate code: a
computed import path or a glob import (`import.meta.glob`) is invisible, so
the files it loads belong in an `extra` rule.
