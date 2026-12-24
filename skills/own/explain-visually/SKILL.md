---
name: explain-visually
description: Explain something as a one-page visual in the browser, cheaply. Use when the user asks to visualise, diagram, draw or "show me" a system, flow, change, plan or comparison, or when a picture would clearly beat a long text answer.
---

# explain-visually

Write only the page's content. `render.py` adds the styling, dark mode and Mermaid.

1. Pipe an HTML fragment to the script in this skill's folder:

   ```bash
   python3 <this skill's folder>/render.py "Cache hits skip Postgres" <<'EOF'
   <p class="lead">One-sentence answer.</p>
   <figure><pre class="mermaid">
   flowchart LR
     A[Browser] -->|GET /item| B[API] -->|reads| C[(Redis)]
     B -->|on miss| D[(Postgres)]
   </pre><figcaption>What this figure proves, in one sentence.</figcaption></figure>
   EOF
   ```

2. It prints the file's path and opens it. Reply with the path and one sentence; don't repeat the page in chat.

To change a page, edit the printed file instead of writing it again.

## Content

- Answer first: title and lead state the takeaway, not the topic.
- One to three figures, one claim each. Pictures carry it; prose is captions.
- Draw the mechanism, and put a verb on every arrow. At most about 10 nodes per diagram.
- Only draw what you know from the code or the user. Mark guesses as guesses.

## Building blocks

- **Mermaid** first, as the cheapest diagram: `flowchart`, `sequenceDiagram`, `stateDiagram-v2`, `erDiagram`, `gantt`. Quote labels with punctuation: `A["foo(bar)"]`. Write `<` as `&lt;`.
- `<div class="grid">` of `<div class="card">`: options or before/after, side by side. Add `good`, `bad` or `warn` to a card, and say so in words too.
- `<div class="bar" style="--v:72">Label: 72 ms</div>`: compare numbers; `--v` is 0 to 100.
- Plain `<table>`, `<ol>`, `<pre>`, `<h2>`, `<details>` are already styled.

No custom CSS, scripts or hand-drawn SVG unless the user asks or no block fits.
