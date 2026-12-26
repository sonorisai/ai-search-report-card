# The audit record: `REPORT-CARD-DATA.json`

This is the one record of a finished audit. The PDF and `REPORT-CARD.md` are both made from it by
script, so they always agree. Write it at the end of the audit, then make the report as `SKILL.md`
says. The script checks the record first and prints each problem in plain words, with the finding it
belongs to. Correct the record, never the script.

---

## Rules for writing it

1. **Copy, do not invent.** Every number and every finding comes from the audit you just ran.
2. **Write what was found. Never write what to do about it.** There is no field for advice, and the
   checker refuses it in every text: words such as "should" and "needs", sentences that start as an
   order ("Publish a sitemap"), and remedies written as facts ("Pre-rendering would solve this").

   | Refused | The same finding, as a fact |
   |---|---|
   | The owner should add the real profile links. | No profile links were found in the structured data. |
   | Making the text readable without JavaScript is the first fix. | The first HTML holds 12 words. The rest appears only after JavaScript runs. |
   | Give each page a canonical address. | None of the 6 pages names a canonical address. |

3. **Every finding carries one evidence label**, written with hyphens: `measured`, `search-based`,
   `assumed`, `could-not-verify`.
4. **A check that did not complete is never a pass.** `could-not-verify` cannot have the severity
   `pass` or `low`.
5. **The overall score is worked out from the six categories**: AI citability 25%, brand authority
   20%, content 20%, technical 15%, structured data 10%, platforms 10%, rounded to the nearest whole
   number (a half rounds up).
6. **Put text copied from the website in quotation marks**, and only in `evidence` and
   `description`. Quoted text is not read as your own words.
7. **Use an ID from the list below when one fits.** Its title and its "why it matters" are already
   written, so leave `title` and `why_it_matters` out. When none fits, make an ID that starts with
   `CUSTOM-` and write both yourself.
8. **The same problem keeps the same ID** in every audit of the site.

---

## The fields

No other field is accepted, anywhere in the file.

### Top level (all required)

| Field | What goes in it |
|---|---|
| `schema_version` | `"1"` |
| `audit` | See below. |
| `scores` | See below. |
| `crawler_access` | One entry per crawler: `{ "status", "platform", "evidence_label" }`. Status is `Allowed`, `Partly blocked`, `Blocked` or `Could not verify`. |
| `executive_summary` | Three to five plain sentences. The main finding first. |
| `not_measured` | List of what this audit did not measure, for example `"Core Web Vitals"`. |
| `findings` | See below. The report puts them in order of severity. |

### `audit` (all required)

| Field | What goes in it |
|---|---|
| `url` | The address you read. For a local copy or a test site that is the copy's own address, not the public one: the report says "the live site" only when it is true. |
| `brand_name`, `date` | The business that was audited. Date as `YYYY-MM-DD`, from this computer's own clock: run `python3 -c "import datetime; print(datetime.date.today())"`. The date your assistant was given can be a day ahead in the evening. |
| `business_type` | From Step 2. |
| `pages_analyzed` | A whole number. |
| `measurement_mode` | `raw-html`, `rendered` or `both`. |
| `fetched_as` | Which browser or crawler name the content was fetched with. |
| `site_platform` | `{ "name", "evidence" }`. Name is one of `wordpress`, `shopify`, `wix`, `squarespace`, `webflow`, `site-builder`, `custom`, `unknown`. Evidence is what you saw that says so. |
| `tool` | Which assistant ran the audit. |

How to tell the platform, from the raw HTML and headers of the homepage:

| Platform | Signs |
|---|---|
| `wordpress` | `/wp-content/` or `/wp-includes/` in links, a `generator` tag naming WordPress |
| `shopify` | `cdn.shopify.com`, a `Shopify.` script object |
| `wix` | `static.wixstatic.com`, `X-Wix-` headers |
| `squarespace` | `static1.squarespace.com`, `squarespace-cdn.com` |
| `webflow` | `data-wf-site`, `website-files.com` |
| `site-builder` | Signs of another hosted builder. Name it in the evidence. |
| `custom` | Its own code: a bundler's script file and an almost empty page, or plain HTML with none of the signs above |
| `unknown` | You could not tell. Say so. Do not guess. |

### `scores`

`{ "overall", "categories", "platforms" }`. Whole numbers from 0 to 100. `categories` holds all six:
`ai_citability`, `brand_authority`, `content_eeat`, `technical`, `schema`, `platform_optimization`.
`platforms` holds all five: `google_aio`, `chatgpt`, `perplexity`, `gemini`, `bing_copilot`.

### A finding

| Field | What goes in it |
|---|---|
| `id` | From the list below, or `CUSTOM-<CATEGORY>-<SHORT-NAME>`. Capitals, digits and hyphens. No two findings share one. |
| `title` | Only for a `CUSTOM-` finding or a pass. Short, and says what is wrong: "Contact page has no phone number". |
| `severity` | `critical`, `high`, `medium`, `low` or `pass`. |
| `category` | One of the six category names above. |
| `evidence_label` | One of the four labels. |
| `description` | The problem in one to three plain sentences. |
| `evidence` | The proof: counts, status codes, short quotes, and which check showed it. |
| `pages` | List of addresses. Empty for something that is not on the site. |
| `why_it_matters` | Only for a `CUSTOM-` finding or a pass. For the business owner: two plain sentences at most. |

---

## The IDs

| ID | Use it when |
|---|---|
| `TECH-BOT-CHALLENGE` | A firewall answered with a challenge or block page instead of the site. |
| `TECH-AI-CRAWLERS-BLOCKED` | robots.txt disallows AI crawlers. |
| `TECH-ROBOTS-MISSING` | There is no real robots.txt. |
| `TECH-ROBOTS-NO-AI-RULES` | robots.txt works but names no AI crawler or no sitemap. |
| `TECH-JS-ONLY-CONTENT` | The page text only exists after JavaScript runs. |
| `TECH-NOINDEX-HEAD` | A noindex in the HTTP header or the page head. |
| `TECH-SITEMAP-MISSING` | No sitemap at the usual addresses or in robots.txt. |
| `TECH-SITEMAP-FAKE` | The sitemap address returns something that is not a sitemap. |
| `TECH-LLMS-TXT-MISSING` | No llms.txt. |
| `TECH-LLMS-TXT-FAKE` | The llms.txt address returns something else, such as the homepage. |
| `TECH-SOFT-404` | Addresses that do not exist answer with status 200. |
| `TECH-CANONICAL-MISSING` | Pages have no canonical tag. |
| `TECH-DUPLICATE-HOST` | The site answers on more than one host name without redirecting. |
| `TECH-META-DESCRIPTION-MISSING` | Pages have no meta description. |
| `TECH-SECURITY-HEADERS` | Standard security headers are missing. |
| `SCHEMA-NONE` | No structured data anywhere. |
| `SCHEMA-ORG-MISSING` | There is structured data, but none for the organization. |
| `SCHEMA-LOCALBUSINESS-MISSING` | A local business with no LocalBusiness data. |
| `SCHEMA-FAQ-MISSING` | A visible FAQ with no FAQ data. |
| `SCHEMA-INVALID` | Structured data that does not parse or breaks the rules. |
| `CITE-FAQ-ANSWERS-NOT-IN-HTML` | FAQ questions are in the page, the answers are not. |
| `CITE-NO-ANSWER-BLOCKS` | No short, self-contained answers an assistant could quote. |
| `EEAT-NO-AUTHOR` | Content with no named author or responsible person. |
| `EEAT-ABOUT-WEAK` | No About page, or one that does not say who is behind the business. |
| `BRAND-FEW-THIRD-PARTY-MENTIONS` | Few or no mentions of the business on other sites. |
| `BRAND-GBP-MISSING-OR-UNCLAIMED` | No Google Business Profile found, or not claimed. |
| `BRAND-LISTINGS-INCONSISTENT` | Name, address or phone differ between listings. |
| `PLAT-SEARCH-CONSOLE-NOT-SET-UP` | Google Search Console is not set up, or nobody knows. |
| `PLAT-BING-WEBMASTER-NOT-SET-UP` | Bing Webmaster Tools is not set up, or nobody knows. |

---

## A complete small example

A made-up business. This example passes the checker.

```json
{
  "schema_version": "1",
  "audit": {
    "url": "https://www.example.com",
    "brand_name": "Harbor Lane Bakery",
    "date": "2026-01-15",
    "business_type": "Local business",
    "pages_analyzed": 6,
    "measurement_mode": "raw-html",
    "fetched_as": "a normal browser user-agent",
    "site_platform": {
      "name": "custom",
      "evidence": "The homepage loads one bundled script and has none of the known builders' file addresses."
    },
    "tool": "the assistant that ran the audit"
  },
  "scores": {
    "overall": 41,
    "categories": {
      "ai_citability": 40,
      "brand_authority": 30,
      "content_eeat": 50,
      "technical": 60,
      "schema": 20,
      "platform_optimization": 40
    },
    "platforms": {
      "google_aio": 45,
      "chatgpt": 38,
      "perplexity": 40,
      "gemini": 42,
      "bing_copilot": 36
    }
  },
  "crawler_access": {
    "GPTBot": {
      "status": "Allowed",
      "platform": "ChatGPT",
      "evidence_label": "measured"
    }
  },
  "executive_summary": "The site loads quickly and AI crawlers can read its pages. It has no structured data, so an assistant is left to guess what the business is. Two pages give different opening hours.",
  "not_measured": [
    "Core Web Vitals",
    "rendering in a browser",
    "how the site's firewall treats the real AI crawlers"
  ],
  "findings": [
    {
      "id": "SCHEMA-NONE",
      "severity": "high",
      "category": "schema",
      "evidence_label": "measured",
      "evidence": "0 of 6 pages contain an application/ld+json block. The same check found one on a page known to have it.",
      "pages": [
        "https://www.example.com/"
      ],
      "description": "None of the 6 pages read has structured data in its HTML."
    },
    {
      "id": "CUSTOM-CONTENT-OPENING-HOURS-CONFLICT",
      "title": "Two pages give different opening hours",
      "severity": "medium",
      "category": "content_eeat",
      "evidence_label": "measured",
      "evidence": "The contact page says \"7 to 3\". The homepage footer says \"8 to 4\".",
      "pages": [
        "https://www.example.com/",
        "https://www.example.com/contact"
      ],
      "why_it_matters": "An assistant that finds two answers may give a customer the wrong one.",
      "description": "The footer and the contact page disagree on opening hours. The audit does not know which is right."
    },
    {
      "id": "CUSTOM-TECH-HTTPS-OK",
      "title": "The site is served over HTTPS",
      "severity": "pass",
      "category": "technical",
      "evidence_label": "measured",
      "evidence": "The http address redirects to https with a 301.",
      "pages": [
        "https://www.example.com/"
      ],
      "why_it_matters": "Visitors and crawlers reach a secure copy of the site.",
      "description": "http redirects to https on every page read."
    }
  ]
}
```
