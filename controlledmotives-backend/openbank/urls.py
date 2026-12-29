from django.urls import path

from . import demo, taxes as tx, views as v

app_name = "openbank"

urlpatterns = [
    path("openapi.json", v.OpenApiDoc.as_view()),
    path("auth/bank-session/", v.BankSession.as_view()),
    path("customers/me/", v.Me.as_view()),
    path("customers/eligibility/", v.Eligibility.as_view()),
    path("artworks/", v.ArtCreate.as_view()),
    path("artworks/<uuid:pk>/", v.ArtDetail.as_view()),
    path("artworks/<uuid:pk>/verification/", v.ArtVerification.as_view()),
    path("verifications/<uuid:pk>/outcome/", v.VerificationOutcome.as_view()),
    path("valuations/", v.ValuationCreate.as_view()),
    path("finance/applications/", v.ApplicationCreate.as_view()),
    path("finance/applications/<uuid:pk>/", v.ApplicationDetail.as_view()),
    path("escrow/transactions/", v.EscrowCreate.as_view()),
    path("escrow/quote/", v.EscrowQuote.as_view()),
    path("escrow/rates/", v.EscrowRates.as_view()),
    path("escrow/tax/", tx.EscrowTax.as_view()),
    path("escrow/tax/regions/", tx.EscrowTaxRegions.as_view()),
    path("escrow/transactions/<uuid:pk>/dispatch/", v.EscrowDispatch.as_view()),
    path("escrow/transactions/<uuid:pk>/allocations/", v.EscrowAllocations.as_view()),
    path("escrow/transactions/<uuid:pk>/release-request/", v.ReleaseRequest.as_view()),
    path("escrow/transactions/<uuid:pk>/refund-request/", v.RefundRequest.as_view()),
    path("escrow/transactions/<uuid:pk>/status/", v.EscrowStatus.as_view()),
    path("escrow/transactions/<uuid:pk>/conditions/<slug:key>/confirm/", v.ConditionConfirm.as_view()),
    path("escrow/actions/<uuid:pk>/decision/", v.ActionDecision.as_view()),
    path("bank/payments/", v.BankPaymentCreate.as_view()),
    path("bank/payments/<uuid:pk>/", v.BankPaymentDetail.as_view()),
    path("bank/escrow-instructions/", v.BankEscrowInstruction.as_view()),
    path("bank/reconciliation/", v.BankReconciliation.as_view()),
    path("webhooks/nmb/", v.NmbWebhook.as_view()),
    path("sandbox/demo-session/", demo.DemoSession.as_view()),
    path("sandbox/demo-bank/", demo.DemoBank.as_view()),
    path("sandbox/register-client/", demo.RegisterSandboxClient.as_view()),
]