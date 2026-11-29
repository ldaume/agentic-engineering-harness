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
| `fixed` | Globs of page files with a fixed layout (an A4 one-pager, a print view): `wcag.reflow`, `wcag.overflow` and `layout.phone` are listed as not applicable instead of failing, since they judge the phone width, and so is any finding seen only below `fixed_width` (default 600 px): the design loop also renders the page at widths it never has, and an A4 layout squeezed below its width covers and misaligns its own parts. |
| `fixed_width` | The width a `fixed` page is designed for, in px (an A4 one-pager laid out at 900 px: `900`). |
| `extra` | Files outside the import graph and the page files they feed. |
| `base_url` | Where the built site is served. Use 127.0.0.1, not `localhost`. |
| `build`, `serve` | Run by every sweep, without a shell; the server is stopped after the run. A server already answering at `base_url` stops the sweep unless `--reuse-server` is passed. |
| `writing` | Gate artifact type (`website_content` default), `document_artifact` for PDFs (`prose` default), an optional facts file with the audience's terms, and the audience for `--jev`. |

A PDF in `pages_dir` is swept as a document: its text goes through the writing
gate (`pdftotext`, language guessed from the text), and the design loop does
not run, so its layout, contrast and look stay unchecked and the report says
so. Converting a PDF to HTML for the design loop was tried and dropped: the
converter's grey page background and its font-glyph text produced 94 false
contrast failures and garbled small-text findings on two CVs.

Import detection reads `import ... from`, `import "..."`, `@import` and
`require()` with a regular expression, plus a Markdown page's `layout:` in its frontmatter. It does not evaluate code: a
computed import path or a glob import (`import.meta.glob`) is invisible, so
the files it loads belong in an `extra` rule.
