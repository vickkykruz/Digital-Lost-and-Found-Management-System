from django import forms
from django.db.models import Case, IntegerField, When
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
            "category": forms.RadioSelect(),
            "photo": forms.FileInput(attrs={"accept": "image/*"}),
            "description": forms.Textarea(attrs={"rows": 4}),
            "hidden_detail": forms.Textarea(attrs={"rows": 3}),
        }

    def __init__(self, *args, kind, **kwargs):
        super().__init__(*args, **kwargs)
        self.kind = kind
        self.fields["event_date"].widget.attrs["max"] = timezone.localdate().isoformat()
        self.fields["category"].label = "What kind of item is it?"
        self.fields["title"].label = "Give it a short name"
        self.fields["title"].help_text = ""
        self.fields["category"].queryset = Category.objects.annotate(
            last=Case(When(name="Other", then=1), default=0, output_field=IntegerField())
        ).order_by("last", "name")
        self.fields["photo"].label = "Photo"
        self.fields["location"].empty_label = "Choose a place on campus"
        if kind == Item.Kind.LOST:
            del self.fields["hidden_detail"]
            self.fields["title"].widget.attrs["placeholder"] = "e.g. Black Tecno Spark phone"
            self.fields["description"].label = "Describe it"
            self.fields["description"].help_text = (
                "Colour, brand, case, stickers, scratches, what was inside. Details help us find a match."
            )
            self.fields["event_date"].label = "When did you last have it?"
            self.fields["location"].label = "Where do you think you lost it?"
            self.fields["location"].help_text = "Your best guess is fine."
            self.fields["photo"].help_text = "An old photo of the item, or one like it, helps staff recognise it."
        else:
            self.fields["title"].widget.attrs["placeholder"] = "e.g. Phone in a blue case"
            self.fields["description"].label = "Describe it in general terms"
            self.fields["description"].help_text = (
                "This is shown to everyone. Keep one distinctive detail back for the private question later."
            )
            self.fields["event_date"].label = "When did you find it?"
            self.fields["location"].label = "Where did you find it?"
            self.fields["photo"].help_text = "A clear photo helps the owner recognise it."
            self.fields["hidden_detail"].required = True
            self.fields["hidden_detail"].label = "What's one detail only the owner would know?"
            self.fields["hidden_detail"].help_text = (
                "For example the phone wallpaper, a name written inside, a sticker, or what's in the bag. "
                "Only security staff will see this. They use it to check that a claim is genuine."
            )
            self.fields["hidden_detail"].widget.attrs["placeholder"] = "e.g. Lock screen is a photo of a brown dog"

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
        self.fields["lost_report"].label = "Is this for one of your lost reports?"
        self.fields["lost_report"].empty_label = "No, I didn't report it"
        self.fields["lost_report"].label_from_instance = lambda i: f"{i.title} (lost {i.event_date.day} {i.event_date:%b})"
        self.fields["lost_report"].help_text = "Linking it closes your lost report when you collect the item."
        self.fields["identifying_details"].label = "What makes this item yours?"
        self.fields["identifying_details"].help_text = (
            "Mention things that aren't in the public description: a wallpaper, a name inside, "
            "a scratch, what's in the pockets. The more specific, the faster we can approve it."
        )
        self.fields["where_when_lost"].label = "Where and when did you lose it?"
        self.fields["where_when_lost"].widget.attrs["placeholder"] = "e.g. Main library, second floor, Monday afternoon"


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
