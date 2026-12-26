# Measurement rules

> **Why this file exists.** An audit is only worth what its measurements are worth. Each rule below closes one way an audit can report something with confidence and still be wrong: a bot-challenge page scored as the site, a "missing" tag that was really present, a number nobody measured.
> **The one idea behind every rule:** a missing or unverified result is never reported as a pass, and never reported as a failure of the site either. "Could not verify" is a valid finding, and often the most honest one.
> **Who must follow it:** whoever runs the audit, and every helper. When a rule here and an older instruction elsewhere disagree, this file wins.
> **How to use it:** read it once before the first audit; then apply the section that matches the stage you are in.
> **The fastest test of any finding:** could you show the reader the exact page, header, or count that proves it?

---

## The four evidence words

Every finding, every score input, and every claim in a report carries exactly one of these labels.

| Word | Meaning | Example |
|---|---|---|
| **measured** | Seen directly on the live site during this run. | "The homepage `<head>` has no meta description (measured, rendered DOM, this run)." |
| **search-based** | Inferred from search results. A search that found nothing is **not** proof that the thing does not exist. | "No third-party review profile appeared in the first page of results (search-based)." |
| **assumed** | Taken from context, an earlier report, or a reasonable default, and not checked this run. | "Hosting is on a CDN (assumed from the `Server` header; not confirmed)." |
| **could not verify** | The check was attempted and could not be completed. Say why. | "Indexing status: could not verify; the site served a bot-challenge to every fetch." |

A finding with no label is treated as **assumed**. A score built only from assumed or could-not-verify inputs must say so next to the score.

---

## Before you score anything

### Rule 1. Confirm you reached the real site
Before scoring any page, prove the fetch returned the real website and not a bot-protection challenge page. A challenge page looks like a broken site: no content, no schema, and a `noindex`.

**How to apply it.** Treat the fetch as a challenge if you see any of these:
- HTTP status **403** or **503** on a page that should be public;
- a `cf-mitigated: challenge` response header (or a similar header from another firewall);
- body text such as **"Just a moment"**, "Checking your browser", `challenge-platform`, or `cf_chl`;
- a very small body (a few KB, a handful of words) for a page that should be full;
- a bare `<meta name="robots" content="noindex,nofollow">` with almost nothing else on the page.

If challenged, do not score that page. Apply Rule 2. If every attempt is challenged, report the page as **could not verify** and say the site sits behind bot protection.

**Why it matters.** A challenge page scored as the site makes a healthy site look broken, and the error repeats on every run until someone checks, so a wrong score can persist for a long time without anyone noticing.

### Rule 2. Try other crawler identities, and record the trail
Detecting a challenge is not enough; you must try to get past it honestly, then say how you got the page you scored.

**How to apply it.** Re-fetch in this order until one returns real HTML (a real `<title>`, real body text): a normal browser user-agent, then an AI crawler user-agent such as `ClaudeBot`, then another such as `PerplexityBot`. Write down each attempt and its result (status, size, challenged yes/no). If all are challenged, stop and report **could not measure** for that page. Never fall back to scoring the challenge page.

**Why it matters.** A collector that detects the challenge but still keeps the challenge page as its measurement shows the warning and ships the wrong score anyway.

### Rule 3. Verify with a different identity that was itself let through
When you confirm a page with a second fetch, the second fetch must use a different user-agent from the first, and it must itself have reached the real site.

**How to apply it.** Before comparing two fetches, apply Rule 1 to the second one too. If the second fetch was challenged, the comparison is void; say **could not verify**.

**Why it matters.** If the second fetch is challenged as well, the check compares one challenge page with another and calls the result confirmed.

### Rule 4. State the measurement mode
Raw server HTML and the browser-rendered page can give very different results. Every report must say which one each finding came from.

**How to apply it.** Label findings **raw HTML** (what a crawler that runs no JavaScript sees) or **rendered DOM** (after JavaScript runs). Put one line in the report's method section stating the mode used for each category. Some fetch tools report raw-HTML values (for example a robots meta) even when they also render the page; check which one your tool returns.

**Why it matters.** The same site can score very differently in the two modes, and without the label nobody can tell which number a report means.

---

## While you measure

### Rule 5. Score a `noindex` only when it is in the HTTP header or `<head>`
The robots meta tag is meant to sit in the page `<head>`. A `noindex` can also turn up in the page body, for example one that a third-party embed (a chat widget, a booking or form embed) injects at runtime.

**How to apply it.** Note where each robots directive sits: HTTP header (`X-Robots-Tag`), `<head>`, or `<body>`. Where it sits is a measured fact; report it. Score only header and `<head>` directives. Report a body-level one as a low-priority note, labelled "effect on indexing not verified", then apply Rule 6. What a search engine does with a `noindex` outside the `<head>` is not established by this audit: before making any claim about indexing, either way, say "effect on indexing not verified". Only the search engine's own console shows it.

**Why it matters.** Scoring a body-level tag as a full block can report a site as de-indexed when it is not; claiming the tag is harmless without checking can be just as wrong.

### Rule 6. Check what is really indexed before any indexing penalty
What a single fetch shows is not what search engines have indexed.

**How to apply it.** Before applying any indexing penalty, check reality: Search Console URL Inspection (measured, if you have access), or failing that a `site:example.com` search (search-based, and weaker). If the pages are indexed, apply no indexing penalty, and report the tag you found and where it sits. Do not state why the search engine indexed the page anyway unless its console says so.

**Why it matters.** A site can be fully indexed while every fetch shows a `noindex` (for example a challenge page's tag), and an audit that skips this check reports a block that does not exist.

### Rule 7. A spoofed user-agent cannot prove a real crawler is blocked
Firewalls identify real crawlers by IP address and reverse DNS, not by the user-agent string. A probe that only pretends to be a crawler will often be challenged even when the real crawler is let in.

**How to apply it.** Report exactly what you saw: "challenged on a spoofed-user-agent probe". Do not write "GPTBot is blocked" (or any named crawler) on that evidence. A `Disallow` in robots.txt is different: that is a measured block of that crawler's permission.

**Why it matters.** A spoofed probe can be refused while the real crawler is let in, so a "blocked" finding on that evidence can be simply false.

### Rule 8. What the firewall does with real AI crawlers is not measured
Only the owner's firewall or CDN dashboard shows whether the real AI crawlers get in. The audit cannot see it.

**How to apply it.** Put one line under "not measured": "how the site's firewall treats the real AI crawlers". Say nothing about it as a fact.

**Why it matters.** Without that line, a report either guesses at crawler blocking or hides the gap.

### Rule 9. No "missing" finding without a positive control
A finding that something is absent ("0 of N pages have a meta description") is really a claim that your detector works. Prove it first.

**How to apply it.**
- Before any "0 of N", "missing" or "not present" finding, run the same detector on a page you know has the thing. If it does not find it there, the detector is broken: fix it, and do not report the absence.
- Parse HTML attributes with a parser; never assume attributes appear in a particular order.
- Write any re-check differently from the original check, so the two do not share the same mistake.
- Before searching for a phrase in extracted PDF or page text, collapse line breaks and repeated spaces.

**Why it matters.** A broken detector reports "missing" on every page, and the result looks like a serious finding. For example, a pattern that expects `name=` before `content=` misses every meta tag written the other way round.

### Rule 10. Empty `alt` text is often correct; name the images and the denominator
Decorative images should have an empty `alt=""`. Counting them as failures inflates the problem.

**How to apply it.** Separate decorative images (empty `alt` is correct) from content images with no `alt` attribute at all. Name the content images that have none. Always state the denominator, in the form "N of M content images have no alt attribute (measured, raw HTML)", not "alt-text gap".

**Why it matters.** Without the split and the denominator, the gap looks far larger than it is.

### Rule 11. Search-result order is not a ranking
The order in which a search API returns results is not a search engine's ranking for a real user.

**How to apply it.** Never write "ranks #1 for ..." from a search API's ordering. A ranking claim needs a real search-engine results check, labelled with date, location and device, or Search Console position data. Otherwise say "appeared in the results" (search-based).

**Why it matters.** A ranking taken from search-API order can be contradicted by the first manual check.

---

## When you write the report

### Rule 12. Recompute the composite score; warn, do not rewrite
The composite GEO score is a weighted average (25 / 20 / 20 / 15 / 10 / 10). Recompute it from the category scores before the report goes out.

**How to apply it.** Recalculate from the category scores. If your result differs from the headline score by more than rounding, stop and show a clear warning. Do not silently replace the number; the mismatch is the defect to explain.

**Why it matters.** If the method text and the arithmetic are never cross-checked, a wrong headline score can go out unnoticed.

### Rule 13. Name what was not measured; never cite a standard you did not apply
Do not list a standard or metric as part of the method unless this run actually measured it.

**How to apply it.** The report has a **Scope** paragraph, which the script writes from the record. List in `not_measured` everything this run left out (for example "Core Web Vitals field data was not measured; speed notes are estimates (assumed)"). Estimates of a metric are labelled assumed, never presented as the metric.

**Why it matters.** Citing a standard the run never measured tells the reader something was checked that was not.

### Rule 14. Sign the work instead of hedging it, but only with true words
A footer like "results should be validated with platform-specific testing" undermines a report that was in fact checked. Replace it with a plain statement of what was done.

**How to apply it.** The script writes this sentence from the evidence labels, so give every finding its true label. In your own messages say the same thing in the same plain tone, and never "every finding was measured" when some were not.

**Why it matters.** A boilerplate disclaimer tells the reader the report may not be reliable, and can itself be false about how the work was done.

### Rule 15. Never claim a method the run did not use
Every description of the method, in the report or in a message, must match what the run actually did.

**How to apply it.** Before sending, read the method sentences against the run log: fetch tool, user-agent, raw or rendered, logged-in or not, dates. Change the sentence, not the facts.

**Why it matters.** A method sentence written from memory (for example "used site credentials" when the run used a crawler user-agent) misstates how the evidence was gathered.

---

## When a finding looks wrong

### Rule 16. A mismatch does not say which side is right
An audit that finds two different values for a business detail does not know which one is correct.

**How to apply it.** Report both values and where each one was seen. Never call one of them wrong unless the audit has the owner's own confirmation.

**Why it matters.** A mismatch only shows that two sources disagree.

### Rule 17. When the check is wrong, withdraw the finding
If a finding turns out to be a false positive, the defect is in the audit.

**How to apply it.** Look again at a surprising finding on the live page before you report it. If the site is fine, take the finding out and tell the user which check misread it.

**Why it matters.** Otherwise the report names a problem the site does not have.

### Rule 18. Report the problem and stop there
This audit ends at what was found, where, and why it matters.

**How to apply it.** Write every finding as a fact. Leave out steps, advice, sample text, sample code and any sentence about what the owner should do. The checker refuses such wording.

**Why it matters.** The report card is a record of the site as it is today.
