#!/usr/bin/env python3
"""
Refuse text that tells the reader what to do.

The report says what was found and why it matters. It never says what to do about
it. This module reads one text at a time and names each piece that crosses the line.

Words the website itself uses are not the auditor's advice. They pass when they stand
in quotation marks or backticks, which is how the data format asks for them.

A script knows wording, not meaning. A remedy written as a plain fact gets through.

Standard library only.
"""

import re

STATE_IT = "State what was found. Say nothing about what to do."

_QUOTED = re.compile(
    "\"[^\"\n]*\"|\u201c[^\u201d\n]*\u201d|\u00ab[^\u00bb\n]*\u00bb|`[^`\n]*`"
    "|(?<![\\w])'[^'\n]{2,}'(?!\\w)|(?<![\\w])\u2018[^\n]{2,}?\u2019(?!\\w)")
_ADDRESS = re.compile(r"\bhttps?://\S+?(?=[.,;:!?)]*(?:\s|$))|(?<![\w])/[\w/-]+(?:\.\w+)*")
_ROBOTS_WORDS = re.compile(r"\b(?:Dis)?Allow:|\bSitemap:|\bUser-agent:", re.I)
# A request as it was sent: "GET /sitemap.xml returned 404."
_HTTP_METHOD = re.compile(r"\b(?:GET|HEAD|POST|PUT|DELETE|OPTIONS)\b")
_TAG = re.compile(r"</?[A-Za-z][^<>]*>")
_START = re.compile(r"^(?:[\s\-*\u2022\u00b7>#_(]+|\d{1,2}[.)]\s+)+")

_AI = (r"(?:assistants?|AI|engines?|tools?|platforms?|chatbots?|models?|ChatGPT|Claude|Gemini"
       r"|Perplexity|Copilot|they|systems?)")

# Rule 1: the vocabulary of advice.
_ADVICE = re.compile(
    r"\bfix(?:es|ing)?\b"
    r"|\bfixed\b(?!\s+(?:price|prices|pricing|fee|fees|rate|rates|cost|costs|header|menu|width"
    r"|position|address|term|terms|amount|date|income|asset|assets))"
    r"|\badvis(?:e|es|ed|ing|able)\b"
    r"|\bsuggest(?:ed|ions?)\b|\b(?:we|I) suggest\b"
    r"|\bremed(?:y|ies|iate)\b"
    r"|\bquick[ -]wins?\b|\baction (?:plans?|items?)\b|\bnext steps?\b(?! (?:in|of) the (?:checkout|form|booking|order))"
    r"|\broad ?maps?\b"
    r"|\bbest practices?\b|\bopportunit(?:y|ies)\b|\broom for improvement\b"
    r"|\bto-?do(?: list)?\b"
    r"|\bgood (?:idea|move|way|practice|first step)\b|\bwould be (?:good|better|best|wise|ideal)\b"
    r"|\beasy (?:improvement|win|gain)\b|\bbest (?:way|option|approach|choice)\b|\bway forward\b"
    r"|\bideally\b|\bthe cure\b|\bthe (?:answer|solution) here\b"
    r"|\bworth (?:add|creat|publish|claim|do|fix|consider|writ|mark|mov|chang)\w*ing\b"
    r"|\b(?:step|priority) \d+(?=\s*:)", re.I)
_RECOMMEND = re.compile(r"\brecommend\w*", re.I)
# "Assistants cannot recommend it" is what the audit is about, not advice.
_AI_RECOMMENDS = re.compile(
    _AI + r"\b[^.!?;:]{0,60}?\s(?<!\bwe )(?<!\bI )(?<!\bthe )(?<!\bis )(?<!\bare )"
    r"(?:recommend|recommends|recommending|be recommended|being recommended)$", re.I)
_AI_RECOMMENDATION = re.compile(r"\b(?:AI|assistant|chatbot)(?:'s)?\s+recommendations?$", re.I)

# Rule 2: an obligation.
_OWNER = (r"(?:owners?|sites?|websites?|pages?|business(?:es)?|company|team|you|tags?|files?|robots\.txt"
          r"|text|content|schema|markup|data)")
_OBLIGATION = re.compile(
    r"\bshould(?:n't)?\b|\bought to\b|\bhad better\b"
    r"|\b" + _OWNER + r"\s+(?:\w+\s+)?(?:must|has to|have to)\b"
    r"|\b(?:owners?|you|team) (?:is |are )?to (?!the\b)[a-z]+"
    r"|\b(?:owners?|you|team|sites?|websites?|business) (?:\w+ )?wants? to\b"
    r"|\b(?:owners?|you|team) (?:could|can|may|might) (?:also )?"
    r"(?:add|create|publish|claim|include|register|enable|mark|switch|write|remove|replace|update"
    r"|submit|use|set|move|allow)\b"
    r"|\b(?:sites?|websites?|business|pages?) could (?:also )?(?:add|create|publish|claim|include)\b"
    r"|\bneed(?:s|ed)?\b(?! (?:JavaScript|scripts|cookies|a browser)\b)", re.I)
_READER_NEEDS = re.compile(
    r"\b(?:" + _AI[3:-1] + r"|crawlers?|visitors?|customers?|people|readers?|searchers?|machines?"
    r"|patients?|clients?|users?|buyers?|shoppers?)\s+(?:\w+\s+)?need(?:s|ed)?$", re.I)

# Rule 3: an order. The first list can hardly start anything but an order. The words in
# the second list are also nouns ("Support pages have no author").
_ORDER = re.compile(
    r"(?:please\s+|then\s+|also\s+|first,?\s+|instead,?\s+)?"
    r"(?:add|adopt|avoid|clarify|configure|consider|consolidate|convert|create|disclose|enable"
    r"|ensure|expand|explain|expose|give|identify|implement|improve|include|install|keep|make"
    r"|migrate|move|optimi[sz]e|pre-?render|preserve|prioriti[sz]e|provide|publish|put|remove"
    r"|rename|replace|resolve|restore|rewrite|serve|server-render|state|strengthen|submit"
    r"|tell|try|turn|verify|confirm|write|switch|unblock|whitelist|deploy|embed|insert|attach|soften"
    r"|reduce|increase|shorten|simplify|treat|run|start|stop|begin|get|let)\b"
    r"(?!\s+(?:of|is|are|was|were|has|have)\b|\s+to\s+(?:cart|basket|bag)\b)(?!-)", re.I)
_MAYBE_ORDER = re.compile(
    r"(?:allow|answer|ask|back|block|build|change|check|claim|complete|connect|contact|correct|cover"
    r"|display|document|format|host|link|list|mark|match|name|open|point|post|redirect|register"
    r"|render|request|return|review|separate|set|show|split|support|test|update|use|audit|monitor|track)\b(?!-)",
    re.I)
# In a short title these read as orders whatever follows, apart from the nouns named here.
_TITLE_ORDER = re.compile(r"(?:allow|ask|check|connect|correct|update)\s+(?!box|boxes|marks?\b|logs?\b|notes?\b|history|date|dates"
                          r"|frequency|out\b|is\b|are\b|has\b|have\b)", re.I)
_TITLE_REST = re.compile(r"(?:change|set) ", re.I)      # "Title tag: change to ..."
_PLEASE = re.compile(r"please\s+[a-z]+", re.I)
_DETERMINER = re.compile(
    r"\s+(?:up\s+|out\s+|with\s+|for\s+|to\s+)?"
    r"(?:the|that|whether|your|each|every|all|if|a|an|these|this|those|its|their|both|verified)\b",
    re.I)
_PLAIN_VERB = re.compile(
    r"\b(?:is|are|was|were|has|have|had|do|does|did|isn't|aren't|can|cannot|may|might|will"
    r"|returns?|returned|shows?|showed|answers?|answered|lists?|listed|names?|gives?|gave|says?"
    r"|said|found|carry|carries|carried|contains?|contained|lacks?|lacked|loads?|loaded|points?"
    r"|pointed|appears?|appeared|sits?|leads?|led|uses?|used|goes|go|remains?|works?|exists?|reads?|counts?)\b", re.I)

# Rule 4: a remedy stated as a fact.
_REMEDY_VERBS = (r"add|creat|publish|serv|enabl|pre-?render|server-render|replac|remov|includ|correct"
                 r"|rewrit|implement|mark|mov|expos|provid|claim|register|updat|submitt|clarify"
                 r"|consolidat|unblock")
_REMEDY = re.compile(
    r"\b(?:would|will|can|could|might|may)\s+(?:also\s+|greatly\s+|likely\s+)?"
    r"(?:fix|solve|resolve(?! to)|help|improve|address|cure|benefit|raise|boost|strengthen)\b"
    r"|\bby\s+(?:" + _REMEDY_VERBS + r")\w*ing\b"
    r"|\bis (?:the|a) (?:first|next|best|top|main|biggest|quickest|easiest)\s+"
    r"(?:step|thing|priority|change|move|win|job|task)\b"
    r"|\b(?:first|top|highest) priority\b"
    r"|\bcan be (?:easily |quickly )?(?:corrected|solved|resolved|added|changed|repaired|cleared)\b"
    r"|\b(?:standard|usual|normal|easiest) way to\b|\bway to (?:close (?:the|this|that) gap|solve|correct|improve)\b"
    r"|\b(?:removes?|solves?|closes?|clears?) (?:the|this|that) (?:problem|gap|issue)\b", re.I)
_REMEDY_START = re.compile(r"(?:" + _REMEDY_VERBS + r"|allow|switch|chang)\w*ing\b[^.!?]*\b(?:would|will|can|could|is|"
                           r"gives?|lets?|makes?|helps?|removes?|allows?|tells?)\b", re.I)


def own_text(text, names=()):
    """The auditor's own words: without quoted text, addresses, marks and given names."""
    text = _TAG.sub(" ", str(text))
    for name in names:
        if name and name.strip():
            text = re.sub(r"(?<!\w)" + re.escape(name.strip()) + r"(?!\w)", "X", text, flags=re.I)
    text = _QUOTED.sub(" X ", text)
    text = _HTTP_METHOD.sub("X", text)
    text = _ADDRESS.sub(" X ", text)
    return _ROBOTS_WORDS.sub(" X ", text)


def _sentences(text):
    """(sentence, whether it starts one). A piece after ; or : is not a real start."""
    for whole in re.split(r"(?<=[.!?])\s+|\n+", text):
        for number, piece in enumerate(re.split(r"[;:]\s+|\s[\u2014\u2013-]\s", whole)):
            piece = _START.sub("", piece).strip()
            if piece:
                yield piece, number == 0


def _advice(text):
    for match in _ADVICE.finditer(text):
        yield match.group(0)
    for match in _RECOMMEND.finditer(text):
        before = text[:match.end()]
        if not (_AI_RECOMMENDS.search(before) or _AI_RECOMMENDATION.search(before)):
            yield match.group(0)


def _obligation(text):
    for match in _OBLIGATION.finditer(text):
        if match.group(0).lower().startswith("need") and _READER_NEEDS.search(text[:match.end()]):
            continue
        yield match.group(0)


def _order(text, kind):
    for sentence, is_start in _sentences(text):
        shown = " ".join(sentence.split()[:6])
        if (_ORDER.match(sentence) or _PLEASE.match(sentence)
                or (kind == "label" and (_TITLE_ORDER if is_start else _TITLE_REST).match(sentence))):
            yield shown
            continue
        match = _MAYBE_ORDER.match(sentence)
        if not match or not is_start:
            continue
        rest = sentence[match.end():]
        if _DETERMINER.match(rest) or (kind == "prose" and not _PLAIN_VERB.search(rest)):
            yield shown


def _remedy(text):
    for match in _REMEDY.finditer(text):
        yield match.group(0)
    for sentence, _ in _sentences(text):
        if _REMEDY_START.match(sentence):
            yield " ".join(sentence.split()[:6])


def hits(text, kind="prose", names=()):
    """[(rule, the words)] for one text. kind is "prose" for whole sentences, or "label"
    for short pieces, where a missing verb means nothing."""
    text = own_text(text, names)
    return ([("R1", words) for words in _advice(text)]
            + [("R2", words) for words in _obligation(text)]
            + [("R3", words) for words in _order(text, kind)]
            + [("R4", words) for words in _remedy(text)])


_NAMES = {"R1": "advice", "R2": "an obligation", "R3": "an order", "R4": "a remedy"}


def problems(text, kind="prose", names=()):
    """The same, as sentences for the person who corrects the data file."""
    return ['"%s" reads as %s (%s). %s If the words come from the website, put them in '
            "quotation marks." % (" ".join(words.split()), _NAMES[rule], rule, STATE_IT)
            for rule, words in hits(text, kind, names)]


# Headings and names that must not appear in anything the tool makes.
_FORBIDDEN = re.compile(r"\brecommend(?:ation|ed)s?\b|\baction[\s-]+(?:items?|plans?)\b"
                        r"|\bquick[\s-]+wins?\b|\bhow to (?:fix|solve|correct|improve)\b|\bfixes\b|\broad\s?maps?\b|\bnext\s+steps?\b", re.I)


def scan_output(text, names=()):
    """What a finished report must not contain. [] means clean."""
    text = own_text(re.sub(r"[ \t]+", " ", text), names)
    return sorted({" ".join(match.group(0).split()).lower() for match in _FORBIDDEN.finditer(text)
                   if not _AI_RECOMMENDATION.search(text[:match.end()])
                   and not _AI_RECOMMENDS.search(text[:match.end()])})
