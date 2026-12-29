"""Phase 2 endpoints. Every lookup is scoped to request.user through Collection.owner."""
import json
from datetime import date

from django.db import transaction
from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response

from . import anchoring, lender_pack, vault, vault_export
from .models import (Anchor, CheckRun, Collection, Holding, Location, LogEntry, Movement, SanctionsEntry, Valuation,
                     Work)
from .security import DeskView, audit
from .serializers_vault import (CollectionSerializer, HoldingSerializer, LocationSerializer,
                                LogEntrySerializer, ValuationSerializer)

MAX_COLLECTIONS, MAX_LOCATIONS, MAX_HOLDINGS = 20, 100, 2000


def _collection(request, pk):
    return get_object_or_404(Collection, pk=pk, owner=request.user)


def _holding(request, pk):
    return get_object_or_404(Holding.objects.select_related('collection', 'location'),
                             pk=pk, collection__owner=request.user, archived=False)


def _holdings(collection):
    return (collection.holdings.filter(archived=False).select_related('location')
            .prefetch_related('valuations', 'checks'))


def holding_row(h):
    vals = list(h.valuations.all())
    ins = vault.latest(vals, 'insurance')
    return {
        'id': str(h.id), 'artist_name': h.artist_name, 'title': h.title, 'year': h.year,
        'status': h.status, 'status_label': h.get_status_display(),
        'location': str(h.location_id) if h.location_id else None,
        'location_name': h.location.name if h.location else None,
        'insured': {'amount': str(ins.amount), 'currency': ins.currency, 'as_of': ins.as_of} if ins else None,
        'insurance_status': vault.insurance_status(vals),
        'open_checks': sum(1 for c in h.checks.all() if c.is_open),
    }


def check_row(c):
    return {'id': c.id, 'kind': c.kind, 'kind_label': c.get_kind_display(), 'result': c.result,
            'result_label': c.get_result_display(), 'summary': c.summary, 'detail': c.detail,
            'reference': c.reference, 'run_at': c.run_at, 'open': c.is_open,
            'disposition': c.disposition, 'disposition_note': c.disposition_note, 'disposed_at': c.disposed_at}


def record_move(holding, old, new, reason='', expected_return=None, moved_on=None):
    Movement.objects.create(holding=holding, from_name=old.name if old else '', to_name=new.name if new else '',
                            moved_on=moved_on or date.today(), reason=reason[:300],
                            expected_return=expected_return)


def _parse_date(value, label):
    if not value:
        return None
    try:
        return date.fromisoformat(str(value))
    except ValueError:
        raise ValidationError(f'{label} must be a date.')


class Collections(DeskView):
    def get(self, request):
        out = []
        for c in request.user.collections.all():
            hs = list(_holdings(c))
            out.append({**CollectionSerializer(c).data, 'holding_count': len(hs),
                        'totals': vault.totals(hs)})
        return Response(out)

    def post(self, request):
        if request.user.collections.count() >= MAX_COLLECTIONS:
            raise ValidationError('You have reached the limit of collections.')
        s = CollectionSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        c = s.save(owner=request.user)
        audit(request.user, 'collection.created', c.id)
        return Response(CollectionSerializer(c).data, status=201)


class CollectionDetail(DeskView):
    def get(self, request, pk):
        c = _collection(request, pk)
        hs = list(_holdings(c))
        return Response({
            **CollectionSerializer(c).data,
            'locations': LocationSerializer(c.locations.filter(archived=False), many=True).data,
            'holdings': [holding_row(h) for h in hs],
            'totals': vault.totals(hs),
        })

    def patch(self, request, pk):
        s = CollectionSerializer(_collection(request, pk), data=request.data, partial=True)
        s.is_valid(raise_exception=True)
        s.save()
        return Response(s.data)


class Locations(DeskView):
    def post(self, request, pk):
        c = _collection(request, pk)
        if c.locations.count() >= MAX_LOCATIONS:
            raise ValidationError('This collection has reached its location limit.')
        s = LocationSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        loc = s.save(collection=c)
        audit(request.user, 'location.created', loc.id)
        return Response(LocationSerializer(loc).data, status=201)


class LocationDetail(DeskView):
    def patch(self, request, pk):
        loc = get_object_or_404(Location, pk=pk, collection__owner=request.user)
        s = LocationSerializer(loc, data=request.data, partial=True)
        s.is_valid(raise_exception=True)
        s.save()
        return Response(s.data)


class HoldingCreate(DeskView):
    def post(self, request, pk):
        c = _collection(request, pk)
        if c.holdings.count() >= MAX_HOLDINGS:
            raise ValidationError('This collection has reached its work limit.')
        data = dict(request.data) if not hasattr(request.data, 'dict') else request.data.dict()
        data = {k: (v[0] if isinstance(v, list) and k not in ('provenance',) else v) for k, v in data.items()}
        if data.get('from_work'):
            w = get_object_or_404(Work, pk=data['from_work'], owner=request.user)
            base = {k: getattr(w, k) for k in ('artist_name', 'title', 'year', 'medium', 'dimensions', 'edition',
                                               'provenance')}
            data = {**base, **{k: v for k, v in data.items() if v not in ('', None)}}
        s = HoldingSerializer(data=data, context={'collection': c})
        s.is_valid(raise_exception=True)
        with transaction.atomic():
            h = s.save(collection=c)
            if h.location:
                record_move(h, None, h.location, 'Recorded in the vault')
        audit(request.user, 'holding.created', h.id)
        return Response({'id': str(h.id)}, status=201)


class HoldingDetail(DeskView):
    def get(self, request, pk):
        h = _holding(request, pk)
        c = h.collection
        vals = list(h.valuations.all())
        gaps = vault.provenance_report(h.year, h.provenance)
        names = [e.get('holder', '') for e in h.provenance] + [h.acquired_from]
        return Response({
            'holding': {**HoldingSerializer(h, context={'collection': c}).data, 'id': str(h.id)},
            'collection': {'id': str(c.id), 'name': c.name},
            'locations': LocationSerializer(c.locations.filter(archived=False), many=True).data,
            'valuations': ValuationSerializer(vals, many=True).data,
            'insurance_status': vault.insurance_status(vals),
            'log': LogEntrySerializer(h.log.all(), many=True).data,
            'movements': [{'id': m.id, 'from': m.from_name, 'to': m.to_name, 'moved_on': m.moved_on,
                           'reason': m.reason, 'expected_return': m.expected_return} for m in h.movements.all()],
            'checks': [check_row(x) for x in h.checks.all()],
            'gaps': gaps,
            'suggested_names': sorted({n.strip() for n in names if n and n.strip()}),
            'checklist': [{'key': k, 'label': v} for k, v in vault.TITLE_CHECKLIST],
            'lists': vault.list_status(),
        })

    def patch(self, request, pk):
        h = _holding(request, pk)
        old = h.location
        s = HoldingSerializer(h, data=request.data, partial=True, context={'collection': h.collection})
        s.is_valid(raise_exception=True)
        with transaction.atomic():
            h = s.save()
            if (h.location_id or None) != (old.id if old else None):
                record_move(h, old, h.location, str(request.data.get('move_reason', '')),
                            _parse_date(request.data.get('expected_return'), 'Expected return'))
        audit(request.user, 'holding.updated', h.id)
        return Response(status=204)

    def delete(self, request, pk):
        h = _holding(request, pk)
        h.archived = True
        h.save(update_fields=['archived', 'updated_at'])
        audit(request.user, 'holding.archived', h.id)
        return Response(status=204)


class Valuations(DeskView):
    def post(self, request, pk):
        h = _holding(request, pk)
        if h.valuations.count() >= 200:
            raise ValidationError('Too many valuations recorded for one work.')
        s = ValuationSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        v = s.save(holding=h)
        audit(request.user, 'valuation.added', h.id)
        return Response(ValuationSerializer(v).data, status=201)


class ValuationDelete(DeskView):
    def delete(self, request, pk):
        v = get_object_or_404(Valuation, pk=pk, holding__collection__owner=request.user)
        audit(request.user, 'valuation.deleted', v.holding_id)
        v.delete()
        return Response(status=204)


class Log(DeskView):
    def post(self, request, pk):
        h = _holding(request, pk)
        s = LogEntrySerializer(data=request.data)
        s.is_valid(raise_exception=True)
        e = s.save(holding=h)
        audit(request.user, 'log.added', h.id)
        return Response(LogEntrySerializer(e).data, status=201)


class Checks(DeskView):
    def post(self, request, pk):
        h = _holding(request, pk)
        d = request.data if hasattr(request.data, 'get') else {}
        kind = d.get('kind')
        ref, note = '', str(d.get('note', ''))[:1000]

        if kind == 'provenance':
            gaps = vault.provenance_report(h.year, h.provenance)
            result = 'review' if gaps else 'no_flags'
            nazi = any(g['nazi_era'] for g in gaps)
            summary = ('Years with no recorded owner: ' + ', '.join(f'{g["from_year"]}–{g["to_year"]}' for g in gaps)
                       + ('. One overlaps 1933–1945; for a work made before 1946 that period usually needs specific '
                          'documentation.' if nazi else '.')
                       ) if gaps else 'The recorded dates leave no unexplained years. This reads dates only.'
            detail = {'gaps': gaps}

        elif kind == 'sanctions':
            names = d.get('names')
            if not isinstance(names, list) or not names or len(names) > 20:
                raise ValidationError('Provide between 1 and 20 names to screen.')
            names = [str(n)[:200] for n in names]
            lists = vault.list_status()
            if not lists:
                raise ValidationError('No sanctions list is loaded on this server yet. Ask the operator to run '
                                      'desk_import_sanctions.')
            detail = {'screened': vault.screen_names(names), 'lists': lists}
            result = vault.sanctions_result(detail['screened'])
            as_of = ', '.join(f'{x["source"]} {x["list_date"]} ({x["entries"]:,} entries)' for x in lists)
            n = sum(len(x['matches']) for x in detail['screened'])
            summary = (f'{n} possible name match{"es" if n != 1 else ""} against {as_of}. A person decides.' if n else
                       f'No candidate name matches against {as_of}. This is not clearance: names, aliases and '
                       f'spellings can be missing, and lists change daily.')

        elif kind == 'alr':
            ref = str(d.get('reference', ''))[:120]
            outcome = d.get('outcome')
            if outcome not in ('no_match', 'possible_match', 'pending'):
                raise ValidationError('Choose the search outcome.')
            searched = _parse_date(d.get('searched_on'), 'Search date')
            if outcome != 'pending' and (not ref or not searched):
                raise ValidationError('Enter the certificate reference and the date it was searched.')
            result = {'no_match': 'no_flags', 'possible_match': 'review', 'pending': 'pending'}[outcome]
            summary = ('Search recorded by the advisor' + (f', dated {searched:%d %b %Y}' if searched else '') +
                       '. The platform did not query the Art Loss Register; attach the certificate to your file. '
                       'A register search is not a guarantee of title.')
            detail = {'outcome': outcome, 'searched_on': searched.isoformat() if searched else None, 'note': note}

        elif kind == 'title':
            ticks = d.get('items') if isinstance(d.get('items'), dict) else {}
            done = {k: bool(ticks.get(k)) for k, _ in vault.TITLE_CHECKLIST}
            result = 'no_flags' if all(done.values()) else 'review'
            missing = [label for k, label in vault.TITLE_CHECKLIST if not done[k]]
            summary = 'Every checklist item confirmed by the advisor.' if not missing else 'Not yet confirmed: ' + '; '.join(missing) + '.'
            detail = {'items': done, 'note': note}

        else:
            raise ValidationError('Choose a check to run.')

        c = CheckRun.objects.create(holding=h, kind=kind, result=result, summary=summary, detail=detail,
                                    reference=ref, run_by=request.user)
        audit(request.user, f'check.{kind}', h.id)
        return Response(check_row(c), status=201)


class CheckDisposition(DeskView):
    def post(self, request, pk):
        c = get_object_or_404(CheckRun, pk=pk, holding__collection__owner=request.user)
        decision = request.data.get('decision')
        note = str(request.data.get('note', '')).strip()
        if decision not in ('cleared', 'escalated', 'confirmed'):
            raise ValidationError('Choose a decision.')
        if c.result == 'no_flags':
            raise ValidationError('This check raised no flags, so there is nothing to decide.')
        if len(note) < 10:
            raise ValidationError('Record why, in at least a sentence, so the file shows your reasoning.')
        c.disposition, c.disposition_note, c.disposed_at = decision, note[:2000], timezone.now()
        c.save(update_fields=['disposition', 'disposition_note', 'disposed_at'])
        audit(request.user, f'check.{decision}', c.holding_id)
        return Response(check_row(c))


class Schedule(DeskView):
    def get(self, request, pk, fmt):
        c = _collection(request, pk)
        hs = list(_holdings(c))
        audit(request.user, f'schedule.{fmt}', c.id)
        name = ''.join(ch if ch.isascii() and ch.isalnum() else '-' for ch in c.name)[:60] or 'schedule'
        if fmt == 'pdf':
            r = HttpResponse(vault_export.schedule_pdf(c, hs, request.user), content_type='application/pdf')
        elif fmt == 'csv':
            r = HttpResponse(vault_export.schedule_csv(c, hs), content_type='text/csv; charset=utf-8')
        else:
            return Response(status=404)
        r['Content-Disposition'] = f'attachment; filename="{name}-schedule.{fmt}"'
        return r


class LenderPack(DeskView):
    """POST: build an information pack for a prospective lender from selected works. Nothing is sent anywhere."""

    def post(self, request, pk):
        c = _collection(request, pk)
        d = request.data
        fmt = d.get('format', 'pdf')
        if fmt not in ('pdf', 'csv'):
            raise ValidationError('Choose PDF or CSV.')
        ids = d.get('holdings')
        if not isinstance(ids, list) or not ids:
            raise ValidationError('Choose at least one work.')
        if len(ids) > 200:
            raise ValidationError('Choose up to 200 works for one pack.')
        lender = str(d.get('lender', '')).strip()[:160]
        if len(lender) < 2:
            raise ValidationError('Say which lender the pack is for.')
        consent = str(d.get('consent_name', '')).strip()[:160]
        if len(consent) < 3:
            raise ValidationError('Type the name of the person who agreed to share these works.')
        consent_on = _parse_date(d.get('consent_date'), 'Consent date')
        if not consent_on or consent_on > date.today():
            raise ValidationError('Enter the date the owner agreed to this. It cannot be in the future.')
        wanted = {str(i) for i in ids}
        hs = [h for h in _holdings(c).prefetch_related('log') if str(h.id) in wanted and h.status != 'sold']
        if len(hs) != len(wanted):
            raise ValidationError('Some chosen works are not in this collection or have been sold.')
        include_cost = d.get('include_cost') is True
        rows = lender_pack.gather(hs, include_cost)
        digest = lender_pack.content_hash(rows)
        audit(request.user, f'lenderpack.{fmt}', f'{c.id}:{digest[:16]}')
        name = ''.join(ch if ch.isascii() and ch.isalnum() else '-' for ch in c.name)[:60] or 'collection'
        if fmt == 'pdf':
            r = HttpResponse(lender_pack.pack_pdf(c, rows, request.user, lender, consent, consent_on,
                                                  include_cost, digest), content_type='application/pdf')
        else:
            r = HttpResponse(lender_pack.pack_csv(rows, include_cost), content_type='text/csv; charset=utf-8')
        r['Content-Disposition'] = f'attachment; filename="{name}-lender-pack.{fmt}"'
        return r


def seal_row(a, holding):
    current = anchoring.leaf_hash(a.salt, anchoring.canonical(anchoring.snapshot_of(holding)))
    b = a.batch
    return {'id': str(a.id), 'sealed_at': a.created_at, 'leaf': a.leaf,
            'changed_since': current != a.leaf,
            'status': 'anchored' if b and b.status == 'published' else ('batched' if b else 'pending'),
            'root': b.root if b else None,
            'chain_id': b.chain_id if b else None, 'contract': b.contract if b else None,
            'tx_hash': b.tx_hash if b else None, 'block_number': b.block_number if b else None,
            'anchored_at': b.published_at if b else None}


class Seals(DeskView):
    """List a work's sealed records, or seal the work as it stands now."""

    def get(self, request, pk):
        h = _holding(request, pk)
        return Response([seal_row(a, h) for a in h.anchors.filter(owner=request.user).select_related('batch')])

    def post(self, request, pk):
        h = _holding(request, pk)
        if h.anchors.filter(owner=request.user, batch__isnull=True).exists():
            raise ValidationError('This work already has a seal waiting to be published.')
        if h.anchors.filter(owner=request.user).count() >= 50:
            raise ValidationError('This work has reached the limit of 50 seals.')
        snap = anchoring.canonical(anchoring.snapshot_of(h))
        salt = anchoring.new_salt()
        a = Anchor.objects.create(owner=request.user, holding=h, snapshot=snap, salt=salt,
                                  leaf=anchoring.leaf_hash(salt, snap))
        audit(request.user, 'seal.create', a.id)
        return Response(seal_row(a, h), status=201)


class SealProof(DeskView):
    def get(self, request, pk):
        a = get_object_or_404(Anchor.objects.select_related('batch', 'holding'), pk=pk, owner=request.user)
        b = a.batch
        if not b or b.status != 'published':
            raise ValidationError('This seal has not been published yet, so there is no proof to download.')
        audit(request.user, 'seal.proof', a.id)
        bundle = {'format': 'provenance-anchor-proof', 'version': anchoring.VERSION, 'hash': 'sha256',
                  'leaf_rule': 'sha256(0x00 || salt || canonical_json(record))',
                  'node_rule': 'sha256(0x01 || left || right)',
                  'record': json.loads(a.snapshot), 'salt': a.salt, 'leaf': a.leaf, 'proof': a.proof, 'root': b.root,
                  'chain_id': b.chain_id, 'contract': b.contract, 'tx_hash': b.tx_hash,
                  'block_number': b.block_number, 'anchored_at': b.published_at.isoformat(),
                  'note': 'Read the root from the contract yourself (anchoredAt(root) must be non-zero). '
                          'This proves the record existed unchanged by that time. It does not prove ownership.'}
        r = HttpResponse(json.dumps(bundle, indent=1, ensure_ascii=False), content_type='application/json')
        r['Content-Disposition'] = 'attachment; filename="provenance-proof.json"'
        return r