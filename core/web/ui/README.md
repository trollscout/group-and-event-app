# The user interface

What every page is built from: the tokens, the base styles, the icons and the components. Modules take the components from `@core`.

**See them all with `pnpm dev --ui`** (`pnpm app-dev --ui` in an app of its own), which opens <http://localhost:5173/ui>: each component in its states, with the code to copy. It needs no keys and no sign-in, and it is left out of what is built. While `pnpm dev` runs, the page is at the same address.

The colors and the typeface are Scouterna's, from its graphic guide (Grafisk guide, December 2026).

## How the styles fit together

- `layers.css`, imported first in `core/web/main.tsx`, names the cascade layers before any other rule: `tokens, reset, base, component, screen`. Every rule is written into one of them, so the order of the files never decides which rule wins.
- Raw values (colors, sizes, spaces) live in `tokens.css` and nowhere else. A rule names a role, such as `--color-theme-ink`, never a hex code.
- The fonts, Inter and Season Mix, come from Scouterna's CDN, linked in the app's `index.html`. Page titles use Season Mix (`--font-family-display`), the rest Inter.
- Sizes are `rem` against a 17-point base, `calc(<N>rem / 17)`, so the reader's own text size scales everything together.
- A module's own styles go in the `screen` layer, in a stylesheet beside its pages.

## Adding a component

Most pages need none: look at the component page first. A new one is worth it when a second page needs the same thing. Write it in `components.tsx`, its styles in `components.css`, export it from `index.ts`, and give it an example in `core/web/ComponentPage.tsx`.

The components follow the look and, where they do the same thing, the names of Campfire, the app for WSJ27. They are fewer and take less to use. Where ours behaves differently, such as `Tabs`, it is for the keyboard and the screen reader.
