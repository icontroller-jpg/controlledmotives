import re
from datetime import date

from rest_framework import serializers

from .models import Collection, Holding, Location, LogEntry, Valuation
from .serializers import ProvenanceEntry


def _currency(value):
    if not re.fullmatch(r'[A-Za-z]{3}', value or ''):
        raise serializers.ValidationError('Use a three-letter currency code.')
    return value.upper()


class CollectionSerializer(serializers.ModelSerializer):
    class Meta:
        model = Collection
        fields = ['id', 'name', 'principal']


class LocationSerializer(serializers.ModelSerializer):
    class Meta:
        model = Location
        fields = ['id', 'kind', 'name', 'city', 'country', 'custodian', 'note', 'archived']


class HoldingSerializer(serializers.ModelSerializer):
    provenance = ProvenanceEntry(many=True, required=False, max_length=60)
    cost_basis = serializers.DecimalField(max_digits=14, decimal_places=2, required=False, allow_null=True, min_value=0)

    class Meta:
        model = Holding
        fields = ['id', 'location', 'artist_name', 'title', 'year', 'medium', 'dimensions', 'edition',
                  'provenance', 'acquired_on', 'acquired_from', 'cost_basis', 'cost_currency', 'status', 'notes']

    def validate_cost_currency(self, value):
        return _currency(value)

    def validate_location(self, value):
        if value and (value.collection_id != self.context['collection'].id or value.archived):
            raise serializers.ValidationError('Choose one of this collection’s locations.')
        return value

    def validate_acquired_on(self, value):
        if value and value > date.today():
            raise serializers.ValidationError('The acquisition date is in the future.')
        return value


class ValuationSerializer(serializers.ModelSerializer):
    amount = serializers.DecimalField(max_digits=14, decimal_places=2, min_value=1)

    class Meta:
        model = Valuation
        fields = ['id', 'kind', 'amount', 'currency', 'as_of', 'appraiser', 'note']

    def validate_currency(self, value):
        return _currency(value)

    def validate_as_of(self, value):
        if value > date.today():
            raise serializers.ValidationError('A valuation cannot be dated in the future.')
        return value


class LogEntrySerializer(serializers.ModelSerializer):
    cost = serializers.DecimalField(max_digits=14, decimal_places=2, required=False, allow_null=True, min_value=0)

    class Meta:
        model = LogEntry
        fields = ['id', 'kind', 'on', 'by', 'summary', 'cost', 'currency']

    def validate_currency(self, value):
        return _currency(value)

    def validate_on(self, value):
        if value > date.today():
            raise serializers.ValidationError('That date is in the future.')
        return value