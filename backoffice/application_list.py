import json

from django import forms
from django.contrib.admin.views.main import ORDER_VAR, ChangeList
from django.core.exceptions import ValidationError
from django.db.models import Case, Count, F, Q, Value, When
from django.utils import timezone

from .models import Application


COLUMN_FIELDS = {
    "role_link": "role",
    "company": "company",
    "stage_badge": "stage",
    "job_location": "job_location",
    "work_arrangement": "work_arrangement",
    "office_days_per_week": "office_days_per_week",
    "interview_at": "interview_at",
    "updated_at": "updated_at",
}
COUNTED_FIELDS = {"stage", "work_arrangement"}
DATE_FIELDS = {"interview_at", "updated_at"}
COLUMN_PARAMETERS = {field: f"column_{field}" for field in COLUMN_FIELDS.values()}


class ApplicationChangeList(ChangeList):
    def __init__(self, request, *args, **kwargs):
        self.request = request
        super().__init__(request, *args, **kwargs)

    def get_filters_params(self, params=None):
        lookups = super().get_filters_params(params)
        for parameter in COLUMN_PARAMETERS.values():
            lookups.pop(parameter, None)
        return lookups

    def get_queryset(self, request, exclude_parameters=None):
        queryset = super().get_queryset(request, exclude_parameters)
        self.has_filters = False
        active = [parameter for parameter in COLUMN_PARAMETERS.values() if parameter in request.GET]
        if active:
            self.has_active_filters = True
            self.clear_all_filters_qs = self.get_query_string(
                remove=[*self.get_filters_params(), *active]
            )
        excluded_field = next(
            (spec.field_path for spec in self.filter_specs
             if spec.expected_parameters() == exclude_parameters),
            None,
        )
        return filter_application_columns(request, queryset, excluded_field)

    def get_ordering(self, request, queryset):
        rejected_last = Case(When(stage=Application.Stage.REJECTED, then=Value(1)), default=Value(0))
        if self.params.get(ORDER_VAR):
            return [rejected_last, *super().get_ordering(request, queryset)]

        upcoming = Case(
            When(
                Q(interview_at__gte=timezone.now()) & ~Q(stage__in=Application.CLOSED),
                then=F("interview_at"),
            ),
        )
        return [rejected_last, upcoming.asc(nulls_last=True), "-updated_at", "-pk"]

    def column_filters(self):
        facet_parameters = {
            spec.field_path: spec.expected_parameters() for spec in self.filter_specs
        }
        filters = {}
        for column, field in COLUMN_FIELDS.items():
            parameter = COLUMN_PARAMETERS[field]
            model_field = Application._meta.get_field(field)
            config = {
                "parameter": parameter,
                "date": field in DATE_FIELDS,
                "label": str(model_field.verbose_name).capitalize(),
            }
            if field not in DATE_FIELDS:
                labels = dict(model_field.flatchoices)
                values = self.root_queryset.order_by(field).values_list(field, flat=True).distinct()
                config["options"] = [
                    {"value": "" if value is None else str(value),
                     "label": labels.get(value, value) if value not in (None, "") else "(Blank)"}
                    for value in values
                ]
                if field in COUNTED_FIELDS:
                    counts = dict(
                        self.get_queryset(self.request, facet_parameters[field])
                        .order_by().values_list(field).annotate(total=Count("pk", distinct=True))
                    )
                    options = {option["value"]: option for option in config["options"]}
                    for value, label in labels.items():
                        options.setdefault(value, {"value": value, "label": label})
                    for value, option in options.items():
                        option["count"] = counts.get(value, 0)
                    config["options"] = sorted(options.values(), key=lambda option: option["label"])
            filters[column] = config
        return filters


def filter_application_columns(request, queryset, excluded_field=None):
    for field, parameter in COLUMN_PARAMETERS.items():
        if field == excluded_field or parameter not in request.GET:
            continue
        raw_value = request.GET[parameter]
        try:
            if field in DATE_FIELDS:
                day = forms.DateField(required=False, input_formats=["%Y-%m-%d"]).clean(raw_value)
                if day is not None:
                    queryset = queryset.filter(**{f"{field}__date": day})
                continue
            values = json.loads(raw_value)
            if not isinstance(values, list) or not all(isinstance(value, str) for value in values):
                return queryset.none()
            if not values:
                continue
            matches = Q()
            if field == "office_days_per_week":
                if "" in values:
                    matches |= Q(office_days_per_week__isnull=True)
                values = [forms.IntegerField(min_value=0, max_value=32767).clean(value)
                          for value in values if value != ""]
            if values:
                matches |= Q(**{f"{field}__in": values})
            queryset = queryset.filter(matches)
        except (ValidationError, ValueError):
            return queryset.none()
    return queryset
