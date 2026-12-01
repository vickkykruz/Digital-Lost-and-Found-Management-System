from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Count, Q
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from datetime import timedelta

from django.utils import timezone
from django.views.decorators.http import require_POST

from . import journey
from .audit import log_action
from .forms import ClaimForm, CollectionForm, DisposalForm, FoundFilterForm, ItemForm, ReviewForm
from .matching import find_matches, score as match_score
from .models import AuditLog, Claim, Item
from .notify import notify
from .permissions import admin_required, security_required

CLAIMABLE = (Item.Status.OPEN, Item.Status.CLAIM_PENDING)


def how_it_works(request):
    return render(request, "items/how_it_works.html", {"steps": journey.STEPS})


def home(request):
    recent = Item.objects.filter(kind=Item.Kind.FOUND, status__in=CLAIMABLE).select_related(
        "category", "location"
    )[:6]
    stats = {
        "found_open": Item.objects.filter(kind=Item.Kind.FOUND, status__in=CLAIMABLE).count(),
        "returned": Item.objects.filter(kind=Item.Kind.FOUND, status=Item.Status.RETURNED).count(),
    }
    return render(request, "items/home.html", {"recent": recent, "stats": stats})


@login_required
def dashboard(request):
    user = request.user
    lost = list(user.items.filter(kind=Item.Kind.LOST).select_related("category", "location"))
    for item in lost:
        item.match_count = len(find_matches(item)) if item.is_open else 0
        item.journey = journey.for_lost(item, item.match_count)
    claims = list(user.claims.select_related("found_item", "found_item__category"))
    context = {
        "lost": lost,
        "found": user.items.filter(kind=Item.Kind.FOUND).select_related("category", "location"),
        "claims": claims,
        "ready": [c for c in claims if c.status == Claim.Status.APPROVED],
        "first_visit": not lost and not claims and not user.items.exists(),
    }
    if user.is_security:
        context["pending_claims"] = Claim.objects.filter(status=Claim.Status.PENDING).count()
        context["awaiting_collection"] = Claim.objects.filter(status=Claim.Status.APPROVED).count()
    return render(request, "items/dashboard.html", context)


@login_required
def report_item(request, kind):
    if kind not in Item.Kind.values:
        raise Http404
    form = ItemForm(request.POST or None, request.FILES or None, kind=kind)
    if request.method == "POST" and form.is_valid():
        item = form.save(commit=False)
        item.kind = kind
        item.reported_by = request.user
        item.save()
        log_action(request, f"item.reported_{kind}", item, item.title)
        matches = find_matches(item)
        if kind == Item.Kind.FOUND:
            # Tell owners of matching lost reports, without revealing the private detail.
            for lost, score in matches:
                notify(
                    lost.reported_by,
                    "A possible match for your lost item",
                    f"A found item ('{item.title}') looks similar to your report "
                    f"'{lost.title}'. Sign in to view it and submit a claim.",
                )
            messages.success(
                request,
                "Thank you. Please hand the item to the security office so it can be "
                "kept safe until the owner collects it.",
            )
        else:
            messages.success(request, "Your lost item has been reported.")
            if matches:
                n = len(matches)
                messages.info(request, f"Good news: {n} similar item{'s have' if n > 1 else ' has'} already been handed in. Check {'them' if n > 1 else 'it'} below.")
        return redirect("items:detail", pk=item.pk)
    return render(request, "items/report_form.html", {"form": form, "kind": kind})


@login_required
def found_list(request):
    form = FoundFilterForm(request.GET or None)
    filtering = any(request.GET.get(k) for k in ("q", "category", "location"))
    qs = Item.objects.filter(kind=Item.Kind.FOUND, status__in=CLAIMABLE).select_related(
        "category", "location"
    )
    if form.is_valid():
        q = form.cleaned_data.get("q")
        if q:
            qs = qs.filter(Q(title__icontains=q) | Q(description__icontains=q))
        if form.cleaned_data.get("category"):
            qs = qs.filter(category=form.cleaned_data["category"])
        if form.cleaned_data.get("location"):
            qs = qs.filter(location=form.cleaned_data["location"])
    page = Paginator(qs, 12).get_page(request.GET.get("page"))
    keep = request.GET.copy()
    keep.pop("page", None)
    return render(request, "items/found_list.html", {
        "form": form, "page": page, "filtering": filtering, "keep": keep.urlencode(),
    })


@security_required
def lost_list(request):
    qs = Item.objects.filter(kind=Item.Kind.LOST, status=Item.Status.OPEN).select_related(
        "category", "location", "reported_by"
    )
    q = request.GET.get("q", "").strip()
    if q:
        qs = qs.filter(Q(title__icontains=q) | Q(description__icontains=q))
    page = Paginator(qs, 20).get_page(request.GET.get("page"))
    for item in page:
        matches = find_matches(item, limit=1)
        item.best = matches[0] if matches else None
    return render(request, "staff/lost_reports.html", {"page": page, "q": q})


def _can_view(user, item):
    if item.kind == Item.Kind.FOUND:
        return True
    return item.reported_by_id == user.pk or user.is_security


@login_required
def item_detail(request, pk):
    item = get_object_or_404(Item.objects.select_related("category", "location", "reported_by"), pk=pk)
    if not _can_view(request.user, item):
        raise PermissionDenied
    is_owner = item.reported_by_id == request.user.pk
    show_matches = (is_owner or request.user.is_security) and item.is_open
    matches = find_matches(item) if show_matches else []
    context = {
        "item": item,
        "journey": journey.for_lost(item, len(matches)) if is_owner and not item.is_found else None,
        "is_owner": is_owner,
        "matches": matches,
        "show_hidden": request.user.is_security or (is_owner and item.is_found),
        "can_claim": item.is_found and item.status in CLAIMABLE and not is_owner,
        "my_claim": item.claims.filter(claimant=request.user).first() if item.is_found else None,
    }
    if request.user.is_security and item.is_found:
        context["claims"] = item.claims.select_related("claimant")
    return render(request, "items/item_detail.html", context)


@login_required
@require_POST
def close_item(request, pk):
    item = get_object_or_404(Item, pk=pk, reported_by=request.user, kind=Item.Kind.LOST)
    if item.is_open:
        item.status = Item.Status.CLOSED
        item.save(update_fields=["status", "updated_at"])
        log_action(request, "item.closed", item)
        messages.success(request, "Report closed. We're glad it turned up.")
    return redirect("items:dashboard")


@login_required
def claim_create(request, pk):
    item = get_object_or_404(Item, pk=pk, kind=Item.Kind.FOUND)
    if item.reported_by_id == request.user.pk:
        raise PermissionDenied
    if item.status not in CLAIMABLE:
        messages.error(request, "This item can no longer be claimed.")
        return redirect("items:detail", pk=pk)
    previous = item.claims.filter(claimant=request.user)
    if previous.filter(status__in=[Claim.Status.PENDING, Claim.Status.APPROVED]).exists():
        messages.info(request, "You already have an active claim on this item.")
        return redirect("items:detail", pk=pk)
    if previous.count() >= settings.MAX_CLAIMS_PER_ITEM:
        messages.error(request, "You have reached the claim limit for this item. Please visit the security office.")
        return redirect("items:detail", pk=pk)

    # Pre-select the student's own lost report that best matches this item.
    best = None
    if request.method != "POST":
        mine = Item.objects.filter(kind=Item.Kind.LOST, reported_by=request.user, status=Item.Status.OPEN)
        scored = sorted(((match_score(l, item), l) for l in mine), key=lambda p: p[0], reverse=True)
        if scored and scored[0][0] >= settings.MATCH_THRESHOLD:
            best = scored[0][1].pk
    form = ClaimForm(request.POST or None, user=request.user, initial={"lost_report": best})
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            claim = form.save(commit=False)
            claim.found_item = item
            claim.claimant = request.user
            claim.save()
            Item.objects.filter(pk=item.pk, status=Item.Status.OPEN).update(
                status=Item.Status.CLAIM_PENDING
            )
        log_action(request, "claim.submitted", claim, f"on item #{item.pk}")
        messages.success(request, "Your claim has been sent for review. We'll email you the decision.")
        return redirect("items:claim_detail", pk=claim.pk)
    return render(request, "items/claim_form.html", {"form": form, "item": item})


@login_required
def claim_detail(request, pk):
    claim = get_object_or_404(Claim.objects.select_related("found_item", "claimant"), pk=pk)
    if claim.claimant_id != request.user.pk and not request.user.is_security:
        raise PermissionDenied
    return render(request, "items/claim_detail.html", {"claim": claim, "new_code": None, "journey": journey.for_claim(claim)})


@login_required
@require_POST
def reveal_code(request, pk):
    """Claimant gets a fresh code. Any earlier code stops working."""
    claim = get_object_or_404(Claim, pk=pk, claimant=request.user, status=Claim.Status.APPROVED)
    code = claim.issue_code()
    log_action(request, "claim.code_reissued", claim)
    return render(request, "items/claim_detail.html", {"claim": claim, "new_code": code, "journey": journey.for_claim(claim)})


IN_CUSTODY = (Item.Status.OPEN, Item.Status.CLAIM_PENDING, Item.Status.AWAITING_COLLECTION)


@security_required
def staff_home(request):
    today = timezone.localdate()
    pending = Claim.objects.filter(status=Claim.Status.PENDING).select_related("found_item", "claimant", "found_item__category")
    approved = Claim.objects.filter(status=Claim.Status.APPROVED)
    shelf = Item.objects.filter(kind=Item.Kind.FOUND, status__in=IN_CUSTODY)
    context = {
        "pending_count": pending.count(),
        "oldest_pending": pending.order_by("created_at").first(),
        "next_claims": pending.order_by("created_at")[:4],
        "approved_count": approved.count(),
        "shelf_count": shelf.count(),
        "due_soon": shelf.filter(holding_until__lte=today + timedelta(days=7)).count(),
        "expired_count": Item.objects.filter(kind=Item.Kind.FOUND, status=Item.Status.EXPIRED).count(),
        "logged_today": Item.objects.filter(kind=Item.Kind.FOUND, created_at__date=today).count(),
        "returned_week": Claim.objects.filter(status=Claim.Status.COLLECTED, collected_at__gte=timezone.now() - timedelta(days=7)).count(),
        "recent": AuditLog.objects.select_related("actor")[:6],
    }
    return render(request, "staff/home.html", context)


@security_required
def shelf(request):
    today = timezone.localdate()
    items = list(
        Item.objects.filter(kind=Item.Kind.FOUND, status__in=IN_CUSTODY)
        .select_related("category", "location").order_by("holding_until")
    )
    for i in items:
        i.days_left = (i.holding_until - today).days if i.holding_until else None
    return render(request, "staff/shelf.html", {"items": items})


@security_required
def review_queue(request):
    pending = Claim.objects.filter(status=Claim.Status.PENDING).select_related(
        "found_item", "claimant", "found_item__category").order_by("created_at")
    approved = Claim.objects.filter(status=Claim.Status.APPROVED).select_related(
        "found_item", "claimant", "found_item__category").order_by("code_expires_at")
    recent = Claim.objects.filter(status__in=[Claim.Status.REJECTED, Claim.Status.COLLECTED]).select_related(
        "found_item", "claimant", "reviewed_by").order_by("-decided_at")[:8]
    return render(request, "staff/claims.html", {"pending": pending, "approved": approved, "recent": recent})


@security_required
def claim_review(request, pk):
    claim = get_object_or_404(Claim.objects.select_related("found_item", "claimant", "lost_report"), pk=pk)
    if claim.claimant_id == request.user.pk:
        raise PermissionDenied("You cannot review your own claim.")
    form = ReviewForm(request.POST or None)
    if request.method == "POST" and claim.status == Claim.Status.PENDING and form.is_valid():
        decision, note = form.cleaned_data["decision"], form.cleaned_data["note"]
        with transaction.atomic():
            claim = Claim.objects.select_for_update().get(pk=claim.pk)
            item = Item.objects.select_for_update().get(pk=claim.found_item_id)
            if claim.status != Claim.Status.PENDING:
                messages.error(request, "This claim has already been decided.")
                return redirect("items:review_queue")
            claim.reviewed_by = request.user
            claim.review_note = note
            claim.decided_at = timezone.now()
            if decision == "approve":
                claim.status = Claim.Status.APPROVED
                claim.save()
                code = claim.issue_code()
                item.status = Item.Status.AWAITING_COLLECTION
                item.save(update_fields=["status", "updated_at"])
                others = item.claims.filter(status=Claim.Status.PENDING).exclude(pk=claim.pk)
                for other in others:
                    other.status = Claim.Status.REJECTED
                    other.review_note = "Another claim for this item was verified."
                    other.decided_at = timezone.now()
                    other.reviewed_by = request.user
                    other.save()
                    notify(other.claimant, "Update on your claim", f"Your claim for '{item.title}' was not approved: another claim was verified.")
                    log_action(request, "claim.auto_rejected", other)
            else:
                claim.status = Claim.Status.REJECTED
                claim.save()
                if not item.claims.filter(status=Claim.Status.PENDING).exists():
                    item.status = Item.Status.OPEN
                    item.save(update_fields=["status", "updated_at"])
        log_action(request, f"claim.{claim.status}", claim, note)
        if claim.status == Claim.Status.APPROVED:
            notify(
                claim.claimant,
                "Your claim was approved",
                f"Your claim for '{item.title}' has been approved.\n\n"
                f"Collection code: {code}\n\nShow this code at the security office within "
                f"{settings.COLLECTION_CODE_DAYS} days. Do not share it with anyone.",
            )
            messages.success(request, "Claim approved. The claimant has been emailed a collection code.")
        else:
            notify(claim.claimant, "Update on your claim", f"Your claim for '{item.title}' was not approved.\n\nReason: {note}")
            messages.info(request, "Claim rejected and the claimant notified.")
        return redirect("items:review_queue")
    item = claim.found_item
    context = {
        "claim": claim,
        "form": form,
        "item": item,
        "match_score": match_score(claim.lost_report, item) if claim.lost_report else None,
        "competing": item.claims.filter(status=Claim.Status.PENDING).exclude(pk=claim.pk).select_related("claimant"),
        "past_rejections": Claim.objects.filter(claimant=claim.claimant, status=Claim.Status.REJECTED).exclude(pk=claim.pk).count(),
        "is_finder": item.reported_by_id == request.user.pk,
    }
    return render(request, "staff/claim_review.html", context)


@security_required
def collect(request, pk):
    claim = get_object_or_404(Claim.objects.select_related("found_item", "claimant"), pk=pk, status=Claim.Status.APPROVED)
    form = CollectionForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        if claim.code_locked:
            messages.error(request, "Too many wrong codes. The claimant must request a new code.")
        elif claim.check_code(form.cleaned_data["code"]):
            with transaction.atomic():
                claim.status = Claim.Status.COLLECTED
                claim.collected_at = timezone.now()
                claim.released_by = request.user
                claim.code_hash = ""
                claim.save()
                claim.found_item.status = Item.Status.RETURNED
                claim.found_item.save(update_fields=["status", "updated_at"])
                if claim.lost_report_id:
                    Item.objects.filter(pk=claim.lost_report_id).update(status=Item.Status.RETURNED)
            log_action(request, "claim.collected", claim, f"released by {request.user}")
            notify(claim.claimant, "Item collected", f"'{claim.found_item.title}' has been released to you. Thank you!")
            messages.success(request, "Code accepted. Item released and recorded.")
            return redirect("items:review_queue")
        else:
            log_action(request, "claim.code_failed", claim)
            messages.error(request, "That code is not valid or has expired.")
    attempts_left = max(settings.MAX_CODE_ATTEMPTS - claim.failed_code_attempts, 0)
    return render(request, "staff/collect.html", {"claim": claim, "form": form, "attempts_left": attempts_left})


@admin_required
def expired_items(request):
    items = Item.objects.filter(kind=Item.Kind.FOUND, status=Item.Status.EXPIRED).select_related("category", "location")
    done = Item.objects.filter(kind=Item.Kind.FOUND, status__in=[Item.Status.DONATED, Item.Status.DISPOSED]).order_by("-updated_at")[:10]
    return render(request, "staff/expired.html", {"items": items, "done": done, "form": DisposalForm()})


@admin_required
@require_POST
def dispose_item(request, pk):
    item = get_object_or_404(Item, pk=pk, kind=Item.Kind.FOUND, status=Item.Status.EXPIRED)
    form = DisposalForm(request.POST)
    if form.is_valid():
        item.status = form.cleaned_data["outcome"]
        item.save(update_fields=["status", "updated_at"])
        log_action(request, f"item.{item.status}", item, form.cleaned_data["note"])
        messages.success(request, f"'{item.title}' marked as {item.get_status_display().lower()}.")
    return redirect("items:expired")


@admin_required
def audit_log(request):
    qs = AuditLog.objects.select_related("actor")
    action = request.GET.get("action", "").strip()
    if action:
        qs = qs.filter(action__icontains=action)
    page = Paginator(qs, 50).get_page(request.GET.get("page"))
    keep = request.GET.copy()
    keep.pop("page", None)
    filters = [("", "Everything"), ("claim", "Claims"), ("item", "Items"), ("code", "Codes"), ("user", "Accounts")]
    return render(request, "staff/audit_log.html", {"page": page, "action": action, "filters": filters, "keep": keep.urlencode()})


@security_required
def reports(request):
    found = Item.objects.filter(kind=Item.Kind.FOUND)
    total_found = found.count()
    returned = found.filter(status=Item.Status.RETURNED).count()
    by_category = found.values("category__name").annotate(
        total=Count("id"), returned=Count("id", filter=Q(status=Item.Status.RETURNED))
    ).order_by("-total")
    by_location = Item.objects.values("location__name").annotate(
        lost=Count("id", filter=Q(kind=Item.Kind.LOST)), found=Count("id", filter=Q(kind=Item.Kind.FOUND))
    ).order_by("-lost", "-found")
    context = {
        "total_found": total_found,
        "returned": returned,
        "recovery_rate": round(100 * returned / total_found) if total_found else 0,
        "total_lost": Item.objects.filter(kind=Item.Kind.LOST).count(),
        "claims": Claim.objects.values("status").annotate(n=Count("id")),
        "by_category": by_category,
        "by_location": by_location,
    }
    top = max([r["total"] for r in by_category] + [1])
    for r in by_category:
        r["pct"] = round(100 * r["total"] / top)
        r["ret_pct"] = round(100 * r["returned"] / top)
    top_loc = max([r["lost"] + r["found"] for r in by_location] + [1])
    for r in by_location:
        r["lost_pct"] = round(100 * r["lost"] / top_loc)
        r["found_pct"] = round(100 * r["found"] / top_loc)
    context["by_category"], context["by_location"] = list(by_category), list(by_location)
    context["claim_counts"] = {c["status"]: c["n"] for c in context.pop("claims")}
    return render(request, "staff/reports.html", context)
