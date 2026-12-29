from django.db import models


class CatalogueExclusion(models.Model):
    """A marketplace artwork an operator has withheld from advisors.

    Every artwork that is for sale and unsold is offered, the same ones the public home feed shows. This table only
    holds the exceptions. Stored as a plain id (no foreign key) so the desk never depends on the marketplace migrations.
    """
    artwork_id = models.PositiveIntegerField(unique=True)
    hidden_by = models.ForeignKey('desk.Member', null=True, blank=True, on_delete=models.SET_NULL, related_name='+')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']