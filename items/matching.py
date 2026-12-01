"""Scores how likely a lost report and a found report describe the same item.

Score out of 100:
  category match      35
  same location       15
  date proximity      15  (found on or after the loss, within MATCH_WINDOW_DAYS)
  text similarity     35  (trigram similarity of title + description)

Text similarity uses the same trigram idea as PostgreSQL's pg_trgm, written in
Python so it behaves the same on SQLite during development and on PostgreSQL
in production. It tolerates typos and different word order, which exact
string matching does not.
"""

import re

from django.conf import settings

from .models import Item

STOPWORDS = {
    "a", "an", "the", "and", "or", "of", "with", "in", "on", "at", "my", "is",
    "it", "to", "for", "was", "has", "had", "near", "some", "colour", "color",
}


def _words(text):
    words = re.findall(r"[a-z0-9]+", (text or "").lower())
    return [w for w in words if w not in STOPWORDS]


def trigrams(text):
    grams = set()
    for word in _words(text):
        padded = f"  {word} "
        for i in range(len(padded) - 2):
            grams.add(padded[i : i + 3])
    return grams


def similarity(a, b):
    ta, tb = trigrams(a), trigrams(b)
    if not ta or not tb:
        return 0.0
    return len(ta & tb) / len(ta | tb)


def score(lost, found):
    total = 0.0
    if lost.category_id == found.category_id:
        total += 35
    if lost.location_id == found.location_id:
        total += 15

    window = settings.MATCH_WINDOW_DAYS
    gap = (found.event_date - lost.event_date).days
    if -1 <= gap <= window:  # allow one day for people misremembering
        total += 15 * (1 - max(gap, 0) / window)

    text_a = f"{lost.title} {lost.title} {lost.description}"  # title counts double
    text_b = f"{found.title} {found.title} {found.description}"
    # Raw trigram overlap rarely exceeds ~0.6 for genuine matches, so scale it.
    total += 35 * min(similarity(text_a, text_b) / 0.6, 1.0)
    return round(total)


def find_matches(item, limit=10):
    """Return [(other_item, score)] for open reports of the opposite kind."""
    other_kind = Item.Kind.FOUND if item.kind == Item.Kind.LOST else Item.Kind.LOST
    candidates = Item.objects.filter(kind=other_kind, status=Item.Status.OPEN).exclude(
        reported_by=item.reported_by
    ).select_related("category", "location")
    results = []
    for other in candidates:
        lost, found = (item, other) if item.kind == Item.Kind.LOST else (other, item)
        s = score(lost, found)
        if s >= settings.MATCH_THRESHOLD:
            results.append((other, s))
    results.sort(key=lambda pair: pair[1], reverse=True)
    return results[:limit]
