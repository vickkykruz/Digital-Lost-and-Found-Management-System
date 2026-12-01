"""The student's journey from 'I lost something' to 'I have it back'.

Shown on lost reports and claims so students always know where they are
and what happens next.
"""

from .models import Claim, Item

STEPS = [
    {
        "key": "reported",
        "title": "Reported",
        "icon": "clipboard-check",
        "now": "Your report is live. Every new found item is checked against it automatically, "
        "and we'll email you if one looks similar.",
    },
    {
        "key": "matched",
        "title": "Possible match",
        "icon": "sparkles",
        "now": "Something similar has been handed in. Open the match, and if it's yours, "
        "start a claim. You'll answer a few questions only the owner could know.",
    },
    {
        "key": "claimed",
        "title": "Claim checked",
        "icon": "shield-check",
        "now": "A security officer is comparing your answers with a private detail recorded "
        "when the item was handed in. This usually takes a day or two.",
    },
    {
        "key": "approved",
        "title": "Ready to collect",
        "icon": "ticket",
        "now": "Your claim was approved. Take your collection code and your student ID card "
        "to the security office to pick up your item.",
    },
    {
        "key": "collected",
        "title": "Back with you",
        "icon": "hand-heart",
        "now": "Your item has been returned. Glad it found its way home.",
    },
]


def build(current_key, problem=None):
    keys = [s["key"] for s in STEPS]
    idx = keys.index(current_key)
    steps = []
    for i, s in enumerate(STEPS):
        state = "done" if i < idx else "current" if i == idx else "todo"
        if current_key == "collected" and i == idx:
            state = "done"
        steps.append({**s, "state": state, "number": i + 1})
    return {"steps": steps, "current": steps[idx], "problem": problem}


def for_claim(claim):
    if claim.status == Claim.Status.COLLECTED:
        return build("collected")
    if claim.status == Claim.Status.APPROVED:
        return build("approved")
    if claim.status == Claim.Status.REJECTED:
        return build(
            "claimed",
            problem="This claim wasn't approved. Read the note from staff below. If you still "
            "believe it's yours, you can claim again with more detail or visit the security office.",
        )
    return build("claimed")


def for_lost(item, match_count):
    if item.status == Item.Status.RETURNED:
        return build("collected")
    claim = (
        Claim.objects.filter(lost_report=item, claimant=item.reported_by)
        .exclude(status=Claim.Status.CANCELLED)
        .order_by("-created_at")
        .first()
    )
    if claim and claim.status != Claim.Status.REJECTED:
        return for_claim(claim)
    if match_count:
        return build("matched")
    return build("reported")
