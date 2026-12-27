# AI Search Report Card

Type one command with a website's address. About 5 to 15 minutes later you have a PDF that scores how well
AI search tools (ChatGPT, Claude, Perplexity, Gemini, Google AI Overviews, Bing Copilot) can find,
read and cite that site, and lists the problems found.

By Sonoris AI. Works in Claude Code and Codex.

## Get it

**The easy way.** Open Claude Code or Codex, paste this and press Enter:

> Install this for me: https://github.com/sonorisai/ai-search-report-card

Say yes when it asks for permission. When it is done, open a new session.

**With one line.** In a terminal (on Windows, use Git Bash):

```bash
curl -fsSL https://raw.githubusercontent.com/sonorisai/ai-search-report-card/main/install.sh | bash -s -- --target both
```

`--target both` installs it for Claude Code and Codex. Use `claude` or `codex` for one of them. It
needs Git and Python 3.10 or newer, and keeps its Python packages in its own folder.

## Use it

In Claude Code:

```
/ai-search-report-card https://example.com
```

In Codex:

```
$ai-search-report-card https://example.com
```

Run it in an empty folder. It reads up to 50 pages, slowly, and follows the site's robots.txt.

Your assistant will ask before it runs things. Keep those prompts on, and read each one before you say yes.

## What you get

| File | What it is |
|---|---|
| `AI-Search-Report-Card-<business>-<date>.pdf` | The report card: the score, the problems with their evidence and why each one matters, the five AI platforms, and which AI crawlers the site lets in |
| `REPORT-CARD.md` | The same findings as text, with the page addresses |
| `REPORT-CARD-DATA.json` | The record both were made from |

Run it again later and you get a fresh report card. The earlier one moves to `report-card-history`.

## How the score works

The GEO Score (0 to 100) says how well AI search tools can find, read and cite a site. It is a
weighted average of six category scores.

| Category | Share | What it looks at |
|---|---|---|
| AI citability | 25% | Passages an assistant could quote |
| Brand authority | 20% | Mentions of the business on other sites |
| Content | 20% | Experience, expertise, authority and trust |
| Technical | 15% | Whether crawlers can reach and read the pages |
| Structured data | 10% | Machine-readable facts about the business |
| Platforms | 10% | How ready the site is for the five AI platforms |

An AI assistant gives the six scores from what it found, so they are estimates. Two runs on the same
site can differ by some points. Every finding says how it is known: measured, search-based, assumed,
or could not verify. The report also lists what was not measured.

The PDF prints Western European letters. It swaps others for the nearest plain letter and tells you
so; `REPORT-CARD.md` has every letter as written.

## Remove it

```bash
curl -fsSL https://raw.githubusercontent.com/sonorisai/ai-search-report-card/main/uninstall.sh | bash
```

It removes only what the installer put there. Your report cards stay where they are.

## License

MIT, see [LICENSE](LICENSE). Based on geo-seo-claude by Zubair Trabzada.
