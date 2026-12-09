"""Simple English / Swahili language detection for short reports.

Reports are short and often mix English, Swahili and Sheng, so a stopword
count works better here than a general-purpose language detector. Ties
default to English.
"""

import re

SWAHILI_WORDS = {
    "na", "ya", "wa", "za", "kwa", "ni", "la", "katika", "hii", "hapa", "kuna", "hakuna",
    "imeharibika", "haifanyi", "haiwaki", "imevunjika", "taka", "takataka", "barabara",
    "mtaa", "taa", "maji", "mfereji", "shimo", "karibu", "sana", "tangu", "wiki", "siku",
    "mwezi", "tafadhali", "kaunti", "hatujapata", "imejaa", "zimejaa", "inanuka", "mbele",
    "nyuma", "kando", "yetu", "wetu", "zetu", "kwenye", "pale", "hapo", "bado", "sasa",
    "iko", "ziko", "kuko", "imekuwa", "haijazolewa", "hazijazolewa", "giza", "usiku",
    "mvua", "mafuriko", "choo", "majitaka", "mashimo", "hali", "msaada", "ripoti", "eneo",
    "soko", "shule", "kanisa", "msikiti", "stage", "hio", "hiyo", "hizi", "zile", "ile",
    "sisi", "wao", "watu", "nini", "lini", "wapi", "kwanini", "mbaya", "kubwa", "ndogo",
    "imefungika", "zimeziba", "imeziba", "inavuja", "imepasuka",
}

ENGLISH_WORDS = {
    "the", "a", "an", "is", "are", "was", "were", "has", "have", "been", "not", "and",
    "of", "in", "on", "at", "to", "for", "near", "since", "there", "this", "that",
    "it", "our", "we", "please", "street", "road", "light", "lights", "garbage",
    "rubbish", "drain", "blocked", "broken", "pothole", "potholes", "collected",
    "weeks", "days", "working", "dark", "flooded", "water", "sewer", "burst", "no",
    "outside", "opposite", "behind", "next", "by", "with", "from", "still", "very",
}

TOKEN_RE = re.compile(r"[a-zA-Z']+")


def tokenize(text):
    return [t.lower() for t in TOKEN_RE.findall(text or "")]


def detect_language(text):
    """Return "sw" or "en" for the given text."""
    tokens = tokenize(text)
    if not tokens:
        return "en"
    sw = sum(1 for t in tokens if t in SWAHILI_WORDS)
    en = sum(1 for t in tokens if t in ENGLISH_WORDS)
    return "sw" if sw > en else "en"
