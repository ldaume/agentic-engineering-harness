# Design Tokens

## Format status (2026-10)

- DTCG Format 2025.10 is the first stable release, announced 2025-10-28; it
  is a Community Group report, not a W3C Standard (verified) [SRC-PROD-001].
- The drafts URL is a working draft marked not to implement (supported)
  [SRC-PROD-002].
- The Resolver Module 2025.10 is a Final Community Group report of the same
  date (2025-10-28), also not a W3C Standard. Use resolver documents (sets
  and modifiers) for themes and modes: light, dark, high contrast, density,
  reduced motion (verified) [SRC-PROD-031]. Control heights and target sizes
  are a density mode keyed to the input (`any-pointer: coarse`, because
  `pointer` reports only the primary device and misses touch laptops)
  rather than to a breakpoint, in rem; the sizes come from `frontend-craft`, "Input,
  Density, and Units". Tool support must be tested; the
  Style Dictionary release notes read do not mention it (supported)
  [SRC-PROD-004].
- Style Dictionary is on v5 (5.8.0, 2026-11-03); full 2025.10 support is
  unverified, so pin the version and test the build against your tokens
  (verified) [SRC-PROD-004] [SRC-TOOL-005] [SRC-PROD-005].

## Tiers and naming

| Tier | Example | Who uses it |
|---|---|---|
| Primitive | `color.blue.800` | Only semantic tokens |
| Semantic | `color.text.default`, `color.surface.raised`, `color.border.danger` | Components and product code |
| Component | `button.primary.background` | Only where semantic tokens cannot express the need |

Name semantic tokens by role and state, not by value, because a role
survives a rebrand and a value does not (the reason is a hypothesis; the
sources show the practice, not misuse data) (context-dependent) [SRC-PROD-019]
[SRC-PROD-020]. Avoid component tokens for every component; reuse semantic
ones (context-dependent) [SRC-PROD-020].

## Example (DTCG 2025.10)

```json
{
  "color": {
    "gray": {
      "900": { "$type": "color", "$value": { "colorSpace": "srgb", "components": [0.067, 0.067, 0.067], "hex": "#111111" } },
      "0": { "$type": "color", "$value": { "colorSpace": "srgb", "components": [1, 1, 1], "hex": "#ffffff" } }
    },
    "text": { "default": { "$value": "{color.gray.900}" } },
    "surface": { "default": { "$value": "{color.gray.0}" } }
  }
}
```

Pairs for the contrast gate:

```json
[{ "fg": "color.text.default", "bg": "color.surface.default", "use": "text" }]
```

## Theming and dark mode

- Follow the OS preference (`prefers-color-scheme`) with a three-way control
  (system, light, dark), persisted; a general audience forced to one default
  gets light (supported) [SRC-PROD-036]. Test every semantic pair in both
  modes.
- Themes override semantic tokens only, never component styles
  (context-dependent) [SRC-PROD-023].
- In dark themes, raised surfaces step lighter; a component darker than its
  background reads as a hole (context-dependent) [SRC-PROD-017].
- Shadows are tokens with a value per theme: a popover or menu shadow that
  reads in light mode vanishes on a dark surface, so the dark value is a
  heavier alpha, a 1 px border, or a lighter surface step (hypothesis; the
  mechanism is visible in any dark theme).
- Check every semantic pair in every theme with `scripts/contrast.py`.
- Include the focus ring as a pair (its threshold and the translucent-ring
  trap are in `frontend-craft`, "Frontend Defaults"); `scripts/contrast.py`
  reads `alpha`.

## Target-size tokens

Name the sizes once and let components consume them as a floor token and a
touch token, in rem, switched by density mode. The values, the
`any-pointer: coarse` switch and the hit-area rule are owned by
`frontend-craft`, "Input, Density, and Units"; do not restate them here.

## Where styles live

Tokens are the only global CSS a system must own (Tailwind v4 `@theme` or CSS
custom properties). Component styles live with the component as utility
classes or a module, so a deprecated component takes its styles with it;
global rules are for pseudo-elements, `:has()`, media-feature gates and the
theme cascade. Lint for selectors with no consumer when a component is
removed (`references/governance.md`, deprecation).

## Motion tokens

Expose duration and easing as tokens (for example `motion.duration.short`,
`motion.easing.enter`) and map them to the values in
`design-core/references/motion.md`; reduced motion is a mode of
the same tokens, not an afterthought in components.

## Anti-patterns

Calling DTCG 2025.10 a W3C standard; raw primitives in components; one
component token per property for every component; theme overrides inside
component styles [SRC-PROD-001] [SRC-PROD-020].
