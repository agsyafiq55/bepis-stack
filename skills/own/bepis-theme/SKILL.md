---
name: bepis-theme
description: The user's preferred colour theme, light and dark - paper grey or true black, with one red accent. Use when choosing or applying colours for the user's own websites, apps, dashboards, slides or diagrams, or when they mention "bepis theme", "my theme" or "my colours". Skip it when the project already has its own palette or brand, unless they ask for it.
---

# bepis-theme

Near-monochrome, like ink on LCD paper (light) or a terminal (dark), with one red accent.

This skill covers colour only. Fonts, layout and spacing are up to the project.

## Tokens

```css
:root {
  color-scheme: light dark;
  --bg: #ebece8;
  --fg: #000000;
  --muted: #4b4c48;
  --accent: #db504a;
  --accent-text: #b83a35;
  --on-accent: #000000;
  --line: #000000;
  --field: color-mix(in srgb, var(--accent) 64%, var(--bg));
}

@media (prefers-color-scheme: dark) {
  :root {
    --bg: #000000;
    --fg: #e8e8e3;
    --muted: #9b9c96;
    --accent-text: #db504a;
    --line: #e8e8e3;
    --field: color-mix(in srgb, var(--accent) 55%, var(--bg));
  }
}
```

`--accent` and `--on-accent` are the same in both modes.

| Token | Use for |
|---|---|
| `--bg` | page and panel backgrounds |
| `--fg` | body text and headings |
| `--muted` | secondary text, metadata, dashed dividers |
| `--accent` | badges, active items, focus rings, text selection, decoration |
| `--accent-text` | links and other small red text |
| `--on-accent` | text on an `--accent` background |
| `--line` | solid 1px borders |
| `--field` | soft red tint, decoration only |

## Rules

- Small red text uses `--accent-text`. In light mode `--accent` on `--bg` is only 3.4:1, below the 4.5:1 that WCAG AA asks for.
- Text on red is black, never white (white is just under 4:1).
- Red is the only accent, used sparingly. Don't add a second one.
- Separate panels with a `--line` border on the same `--bg`, not with grey fills, shadows or gradients.
- For a strong contrast block, such as a code block's title bar, swap `--fg` and `--bg`.
- Support both modes. Keep dark mode true black, not dark grey.
- The theme has no success or warning colours. If a project needs them, choose ones that pass AA in both modes, tell the user, and don't rely on colour alone.

## Applying it

- Define the tokens once and use them everywhere, with no hex codes in components.
- If the project has its own token names (Tailwind, shadcn/ui), put these values into those names instead of adding a second set.
- Where CSS variables don't work (slides, images, charts), use the hex values. `--field` is `#e18883` in light mode and `#782c29` in dark.
