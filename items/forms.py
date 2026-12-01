from django import forms
from django.utils import timezone

from .models import Category, Claim, Item, Location


class DateInput(forms.DateInput):
    input_type = "date"


class ItemForm(forms.ModelForm):
    class Meta:
        model = Item
        fields = ["title", "category", "location", "event_date", "description", "photo", "hidden_detail"]
        widgets = {
            "event_date": DateInput(),
            "description": forms.Textarea(attrs={"rows": 4}),
            "hidden_detail": forms.Textarea(attrs={"rows": 2}),
        }

    def __init__(self, *args, kind, **kwargs):
        super().__init__(*args, **kwargs)
        self.kind = kind
        if kind == Item.Kind.LOST:
            del self.fields["hidden_detail"]
            self.fields["event_date"].label = "Date you lost it"
            self.fields["location"].label = "Where you think you lost it"
        else:
            self.fields["event_date"].label = "Date found"
            self.fields["location"].label = "Where it was found"
            self.fields["hidden_detail"].required = True
            self.fields["hidden_detail"].label = "Private detail for verification"
            self.fields["description"].help_text = (
                "Describe it in general terms. Keep one distinctive detail back for the private field below."
            )

    def clean_event_date(self):
        d = self.cleaned_data["event_date"]
        if d > timezone.localdate():
            raise forms.ValidationError("The date cannot be in the future.")
        return d


class FoundFilterForm(forms.Form):
    q = forms.CharField(required=False, label="Search")
    category = forms.ModelChoiceField(Category.objects.all(), required=False)
    location = forms.ModelChoiceField(Location.objects.all(), required=False)


class ClaimForm(forms.ModelForm):
    class Meta:
        model = Claim
        fields = ["lost_report", "identifying_details", "where_when_lost"]
        widgets = {
            "identifying_details": forms.Textarea(attrs={"rows": 3}),
            "where_when_lost": forms.Textarea(attrs={"rows": 2}),
        }

    def __init__(self, *args, user, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["lost_report"].queryset = Item.objects.filter(
            kind=Item.Kind.LOST, reported_by=user, status=Item.Status.OPEN
        )
        self.fields["lost_report"].required = False
        self.fields["lost_report"].label = "Link to your lost report (optional)"


class ReviewForm(forms.Form):
    decision = forms.ChoiceField(choices=[("approve", "Approve"), ("reject", "Reject")])
    note = forms.CharField(
        widget=forms.Textarea(attrs={"rows": 2}),
        required=False,
        help_text="Required when rejecting. The claimant will see this.",
    )

    def clean(self):
        data = super().clean()
        if data.get("decision") == "reject" and not data.get("note", "").strip():
            self.add_error("note", "Please give a reason for rejecting the claim.")
        return data


class CollectionForm(forms.Form):
    code = forms.CharField(max_length=6, min_length=6, label="Collection code")


class DisposalForm(forms.Form):
    outcome = forms.ChoiceField(
        choices=[(Item.Status.DONATED, "Donated"), (Item.Status.DISPOSED, "Disposed")]
    )
    note = forms.CharField(required=False, max_length=255)
