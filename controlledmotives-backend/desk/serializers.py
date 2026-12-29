import re
from datetime import timedelta

from django.contrib.auth.password_validation import validate_password
from django.utils import timezone
from rest_framework import serializers

from .models import Member, RoomItem, ViewingRoom, WhisperPost, Work
from .security import has_contact_details

THIS_YEAR = lambda: timezone.now().year  # noqa: E731


class RedeemSerializer(serializers.Serializer):
    code = serializers.CharField(max_length=100)
    email = serializers.EmailField()
    password = serializers.CharField(max_length=128, min_length=12)
    full_name = serializers.CharField(max_length=120)
    firm = serializers.CharField(max_length=160)

    def validate_password(self, value):
        validate_password(value)
        return value


class MemberSerializer(serializers.ModelSerializer):
    role_label = serializers.CharField(source='get_role_display', read_only=True)

    class Meta:
        model = Member
        fields = ['email', 'full_name', 'firm', 'role', 'role_label', 'status',
                  'is_operator', 'brand_name', 'brand_accent', 'brand_contact']
        read_only_fields = ['email', 'role', 'status', 'full_name', 'firm', 'is_operator']

    def validate_brand_accent(self, value):
        if not re.fullmatch(r'#[0-9a-fA-F]{6}', value):
            raise serializers.ValidationError('Use a colour such as #6B5A3E.')
        return value


class ProvenanceEntry(serializers.Serializer):
    from_year = serializers.IntegerField(required=False, allow_null=True, min_value=1000, max_value=2100)
    to_year = serializers.IntegerField(required=False, allow_null=True, min_value=1000, max_value=2100)
    holder = serializers.CharField(max_length=240)
    note = serializers.CharField(max_length=500, required=False, allow_blank=True)

    def validate(self, data):
        if data.get('from_year') and data.get('to_year') and data['to_year'] < data['from_year']:
            raise serializers.ValidationError('A provenance entry ends before it begins.')
        return data


class ExhibitionEntry(serializers.Serializer):
    year = serializers.IntegerField(required=False, allow_null=True, min_value=1000, max_value=2100)
    venue = serializers.CharField(max_length=240)
    title = serializers.CharField(max_length=240, required=False, allow_blank=True)


def unaccounted_years(work_year, provenance):
    """
    Advisor-only prompt for further research. It reads recorded dates only and
    is NOT title verification, a stolen-art check or sanctions screening.
    """
    dated = sorted((e for e in provenance if e.get('from_year') or e.get('to_year')),
                   key=lambda e: (e.get('from_year') or e.get('to_year')))
    gaps, covered_to = [], work_year
    for e in dated:
        start = e.get('from_year') or e.get('to_year')
        if covered_to and start - covered_to > 1:
            gaps.append({'from_year': covered_to, 'to_year': start})
        # A missing end year is treated as open only on the final entry.
        end = e.get('to_year') or (THIS_YEAR() if e is dated[-1] else start)
        covered_to = max(covered_to or end, end)
    if covered_to and THIS_YEAR() - covered_to > 1:
        gaps.append({'from_year': covered_to, 'to_year': THIS_YEAR()})
    return gaps


class WorkSerializer(serializers.ModelSerializer):
    provenance = ProvenanceEntry(many=True, required=False, max_length=60)
    exhibitions = ExhibitionEntry(many=True, required=False, max_length=100)
    price_amount = serializers.DecimalField(max_digits=14, decimal_places=2, required=False,
                                            allow_null=True, min_value=0)
    images = serializers.SerializerMethodField()
    readiness = serializers.SerializerMethodField()
    unaccounted = serializers.SerializerMethodField()

    class Meta:
        model = Work
        exclude = ['owner']

    def validate_price_currency(self, value):
        if not re.fullmatch(r'[A-Za-z]{3}', value):
            raise serializers.ValidationError('Use a three-letter currency code.')
        return value.upper()

    def get_images(self, work):
        return [{'id': str(i.id), 'width': i.width, 'height': i.height} for i in work.images.all()]

    def get_readiness(self, work):
        checks = {'Image': bool(work.images.all()), 'Medium': bool(work.medium),
                  'Dimensions': bool(work.dimensions), 'Provenance': bool(work.provenance),
                  'Condition report': bool(work.condition_summary and work.condition_date)}
        return {'missing': [k for k, ok in checks.items() if not ok], 'total': len(checks)}

    def get_unaccounted(self, work):
        return unaccounted_years(work.year, work.provenance)


class RoomItemInput(serializers.Serializer):
    work = serializers.UUIDField()
    price_mode = serializers.ChoiceField(choices=[c[0] for c in RoomItem.PRICE_MODES], default='on_request')
    price_amount = serializers.DecimalField(max_digits=14, decimal_places=2, required=False,
                                            allow_null=True, min_value=0)
    price_currency = serializers.RegexField(r'^[A-Za-z]{3}$', default='USD')

    def validate(self, data):
        if data['price_mode'] == 'shown' and data.get('price_amount') is None:
            raise serializers.ValidationError('Enter the price this room should see.')
        return data


class RoomCreateSerializer(serializers.Serializer):
    title = serializers.CharField(max_length=160)
    note = serializers.CharField(max_length=2000, required=False, allow_blank=True, default='')
    nda_text = serializers.CharField(max_length=8000, min_length=40)
    allow_dossier = serializers.BooleanField(default=True)
    days = serializers.IntegerField(min_value=1, max_value=90, default=14)
    items = RoomItemInput(many=True, allow_empty=False, max_length=30)
    recipients = serializers.ListField(child=serializers.CharField(max_length=120), min_length=1,
                                       max_length=20)

    def validate_items(self, items):
        if len({i['work'] for i in items}) != len(items):
            raise serializers.ValidationError('Each work can appear once.')
        return items

    def expiry(self):
        return timezone.now() + timedelta(days=self.validated_data['days'])


class WhisperSerializer(serializers.ModelSerializer):
    class Meta:
        model = WhisperPost
        fields = ['kind', 'artist_name', 'category', 'year_from', 'year_to', 'band', 'region', 'note']

    def validate(self, data):
        for field in ('artist_name', 'note'):
            if has_contact_details(data.get(field)):
                raise serializers.ValidationError(
                    {field: 'Remove contact details or links so the post stays anonymous.'})
        if data.get('year_from') and data.get('year_to') and data['year_to'] < data['year_from']:
            raise serializers.ValidationError({'year_to': 'Must not be earlier than the first year.'})
        return data