from django import forms
from django.contrib.auth import get_user_model
from django.utils.translation import gettext_lazy as _

from .models import Category, Report, Ward
from .services.notifications import normalise_phone
from .services.references import normalise_reference

NAIROBI_BOUNDS = {"lat": (-1.45, -1.16), "lng": (36.65, 37.11)}
MAX_PHOTO_BYTES = 5 * 1024 * 1024


class ReportForm(forms.Form):
    description = forms.CharField(
        label=_("What is the problem?"),
        widget=forms.Textarea(attrs={"rows": 4, "placeholder": _("For example: the street light outside the school has been off for two weeks.")}),
        min_length=10,
        max_length=2000,
    )
    category = forms.ModelChoiceField(
        label=_("Type of problem"),
        queryset=Category.objects.filter(is_active=True),
        required=False,
        empty_label=_("Not sure, let Sema Nai decide"),
    )
    ward = forms.ModelChoiceField(label=_("Ward"), queryset=Ward.objects.all(), empty_label=_("Choose your ward"))
    location_text = forms.CharField(
        label=_("Nearest landmark or street"),
        max_length=255,
        required=False,
        widget=forms.TextInput(attrs={"placeholder": _("For example: opposite Kenol stage")}),
    )
    latitude = forms.FloatField(required=False, widget=forms.HiddenInput)
    longitude = forms.FloatField(required=False, widget=forms.HiddenInput)
    photo = forms.ImageField(label=_("Photo (optional)"), required=False)
    phone = forms.CharField(
        label=_("Phone number for SMS updates (optional)"),
        max_length=20,
        required=False,
        widget=forms.TextInput(attrs={"inputmode": "tel", "autocomplete": "tel", "placeholder": "07XX XXX XXX"}),
    )
    name = forms.CharField(label=_("Your name (optional)"), max_length=120, required=False)

    def __init__(self, *args, language="en", **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["category"].label_from_instance = lambda c: c.localised_name(language)
        self.fields["ward"].label_from_instance = lambda w: f"{w.name} ({w.sub_county})"

    def clean_phone(self):
        raw = self.cleaned_data.get("phone", "").strip()
        if not raw:
            return ""
        phone = normalise_phone(raw)
        if not phone:
            raise forms.ValidationError(_("Enter a Kenyan mobile number, for example 0712 345 678."))
        return phone

    def clean_photo(self):
        photo = self.cleaned_data.get("photo")
        if photo and photo.size > MAX_PHOTO_BYTES:
            raise forms.ValidationError(_("The photo must be smaller than 5 MB."))
        return photo

    def clean(self):
        data = super().clean()
        lat, lng = data.get("latitude"), data.get("longitude")
        if (lat is None) != (lng is None):
            data["latitude"] = data["longitude"] = None
        elif lat is not None:
            if not (NAIROBI_BOUNDS["lat"][0] <= lat <= NAIROBI_BOUNDS["lat"][1]
                    and NAIROBI_BOUNDS["lng"][0] <= lng <= NAIROBI_BOUNDS["lng"][1]):
                raise forms.ValidationError(_("The map pin must be inside Nairobi County."))
        return data


class TrackForm(forms.Form):
    reference = forms.CharField(
        label=_("Reference number"),
        max_length=20,
        widget=forms.TextInput(attrs={"placeholder": "SN-XXXXXX", "autocapitalize": "characters"}),
    )

    def clean_reference(self):
        ref = normalise_reference(self.cleaned_data["reference"])
        if not ref:
            raise forms.ValidationError(_("A reference looks like SN-4F7K9Q."))
        return ref


# --- Staff ---------------------------------------------------------------


class StatusForm(forms.Form):
    status = forms.ChoiceField(choices=Report.Status.choices)
    note = forms.CharField(
        required=False,
        max_length=300,
        widget=forms.Textarea(attrs={"rows": 2}),
        help_text="Public notes are sent to the resident by SMS, so keep them short.",
    )
    is_public = forms.BooleanField(label="Show note to the resident", required=False, initial=True)
    notify = forms.BooleanField(label="Send SMS update", required=False, initial=True)


class CategoryForm(forms.Form):
    category = forms.ModelChoiceField(queryset=Category.objects.filter(is_active=True).select_related("department"))

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["category"].label_from_instance = lambda c: f"{c.name} ({c.department.name})"


class AssignForm(forms.Form):
    assignee = forms.ModelChoiceField(queryset=get_user_model().objects.none(), label="Assign to")

    def __init__(self, *args, department=None, **kwargs):
        super().__init__(*args, **kwargs)
        users = get_user_model().objects.filter(is_active=True, is_staff=True)
        if department:
            users = users.filter(staff_profile__department=department)
        self.fields["assignee"].queryset = users.order_by("first_name", "username")
        self.fields["assignee"].label_from_instance = lambda u: u.get_full_name() or u.get_username()


class DuplicateForm(forms.Form):
    original = forms.CharField(label="Earlier report reference", max_length=20)

    def __init__(self, *args, report=None, **kwargs):
        self.report = report
        super().__init__(*args, **kwargs)

    def clean_original(self):
        ref = normalise_reference(self.cleaned_data["original"])
        original = Report.objects.filter(reference=ref).first() if ref else None
        if original is None:
            raise forms.ValidationError("No report has that reference.")
        if self.report and original.root.pk == self.report.pk:
            raise forms.ValidationError("A report cannot be grouped with itself.")
        return original


class DashboardFilterForm(forms.Form):
    q = forms.CharField(required=False, label="Search")
    status = forms.ChoiceField(required=False, choices=[("", "All statuses"), ("open", "All open"), *Report.Status.choices])
    category = forms.ModelChoiceField(required=False, queryset=Category.objects.all(), empty_label="All categories")
    ward = forms.ModelChoiceField(required=False, queryset=Ward.objects.all(), empty_label="All wards")
    channel = forms.ChoiceField(required=False, choices=[("", "Web and SMS"), *Report.Channel.choices])
    triage = forms.BooleanField(required=False, label="Needs triage only")
    grouped = forms.BooleanField(required=False, label="Hide grouped duplicates", initial=True)
