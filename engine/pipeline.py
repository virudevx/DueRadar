"""End-to-end deterministic engine pipeline: run_all(invoices, settings)."""

from collections import defaultdict
from datetime import timedelta

from engine.actions import effective_stage_for_buyer, recommended_action
from engine.clock import (
    acceptance_date_for,
    agreed_due_date,
    overdue_days,
    statutory_due_date,
)
from engine.constants import (
    DAYS_NO_AGREEMENT,
    DAYS_STATUTORY,
    RATE_MULTIPLIER,
    STAGE_LABELS,
    STAGE_TONES,
    format_inr,
)
from engine.exposure import exposure
from engine.interest import compute_interest
from engine.models import BuyerResult, EngineResult, Invoice, InvoiceResult, Settings
from engine.priority import priority
from engine.stage import stage


def _evaluate_invoice(invoice: Invoice, settings: Settings) -> InvoiceResult:
    """Compute due dates, interest, 43B(h) exposure, stage, and reasons for one invoice."""
    as_of = settings.as_of_date
    acc_date = acceptance_date_for(invoice)
    stat_due = statutory_due_date(invoice)
    agr_due = agreed_due_date(invoice)

    reasons: list[str] = []
    if invoice.acceptance_assumed:
        reasons.append(
            f"Acceptance date omitted; defaulted to invoice date ({acc_date.isoformat()}) [assumption]."
        )
    else:
        reasons.append(f"Acceptance date: {acc_date.isoformat()}.")

    if invoice.written_agreement:
        if invoice.credit_days_capped:
            reasons.append(
                f"Written agreement credit period capped at statutory maximum {DAYS_STATUTORY} days; "
                f"43B(h) deadline {agr_due.isoformat()}."
            )
        else:
            reasons.append(
                f"Written agreement ({invoice.agreed_credit_days} days); "
                f"43B(h) deadline {agr_due.isoformat()}."
            )
    else:
        reasons.append(
            f"No written agreement; 43B(h) deadline is {DAYS_NO_AGREEMENT} days from acceptance ({agr_due.isoformat()})."
        )

    payment_applied = (
        invoice.paid_amount > 0
        and (invoice.payment_date is None or as_of >= invoice.payment_date)
    )
    effective_paid = round(invoice.paid_amount, 2) if payment_applied else 0.0
    outstanding = round(max(0.0, invoice.amount - effective_paid), 2)

    interest_start = stat_due + timedelta(days=1)

    if effective_paid == 0:
        od_days = overdue_days(stat_due, as_of)
        interest_accrued, schedule = compute_interest(
            invoice.amount, interest_start, as_of, settings.bank_rate
        )
    elif outstanding == 0:
        # Fully paid: overdue count for open collection is 0, while interest accrues up to payment_date.
        od_days = 0
        end_date = min(as_of, invoice.payment_date) if invoice.payment_date else as_of
        interest_accrued, schedule = compute_interest(
            invoice.amount, interest_start, end_date, settings.bank_rate
        )
    else:
        # Partial payment: pre-payment balance on original amount, post-payment balance on outstanding.
        od_days = overdue_days(stat_due, as_of)
        pay_dt = invoice.payment_date
        if pay_dt is None or pay_dt <= stat_due:
            interest_accrued, schedule = compute_interest(
                outstanding, interest_start, as_of, settings.bank_rate
            )
        else:
            seg1_int, seg1_sched = compute_interest(
                invoice.amount, interest_start, pay_dt, settings.bank_rate
            )
            seg2_int, seg2_sched = compute_interest(
                outstanding, pay_dt + timedelta(days=1), as_of, settings.bank_rate
            )
            interest_accrued = round(seg1_int + seg2_int, 2)
            schedule = seg1_sched + seg2_sched

    if outstanding == 0 and invoice.payment_date is not None:
        stg = 0
        stg_reason = (
            f"Paid in full ({format_inr(effective_paid)}) on {invoice.payment_date.isoformat()}; "
            f"interest stopped at payment date ({format_inr(interest_accrued)})."
        )
    else:
        stg, stg_reason = stage(od_days, buyer_unresponsive=invoice.buyer_unresponsive)
        if effective_paid > 0 and invoice.payment_date is not None:
            reasons.append(
                f"Part-payment of {format_inr(effective_paid)} recorded on {invoice.payment_date.isoformat()}; "
                f"remaining principal {format_inr(outstanding)}."
            )

    reasons.append(f"Statutory 45-day due date: {stat_due.isoformat()}.")
    reasons.append(stg_reason)
    if interest_accrued > 0:
        annual_pct = settings.bank_rate * RATE_MULTIPLIER * 100.0
        reasons.append(
            f"Section 16 interest accrued: {format_inr(interest_accrued)} at {annual_pct:.2f}% p.a. "
            f"(3 x {settings.bank_rate * 100:.2f}% bank rate assumption)."
        )

    exp = exposure(invoice, settings, as_of, agreed_due=agr_due, outstanding=outstanding)
    reasons.extend(exp.reasons)

    return InvoiceResult(
        invoice=invoice,
        acceptance_date=acc_date,
        acceptance_assumed=invoice.acceptance_assumed,
        statutory_due_date=stat_due,
        agreed_due_date=agr_due,
        overdue_days=od_days,
        effective_paid_amount=effective_paid,
        outstanding=outstanding,
        interest_accrued=interest_accrued,
        interest_schedule=schedule,
        exposure=exp,
        stage=stg,
        stage_label=STAGE_LABELS[stg],
        stage_tone=STAGE_TONES[stg],
        reasons=reasons,
    )


def run_all(invoices: list[Invoice], settings: Settings) -> EngineResult:
    """Run the full deterministic recovery pipeline across all invoices."""
    invoice_results = [_evaluate_invoice(inv, settings) for inv in invoices]

    grouped: dict[str, list[InvoiceResult]] = defaultdict(list)
    for res in invoice_results:
        grouped[res.invoice.buyer_name].append(res)

    buyer_results: list[BuyerResult] = []
    for buyer_name, inv_list in grouped.items():
        inv_list_sorted = sorted(inv_list, key=lambda r: (r.statutory_due_date, r.invoice.invoice_no))
        gstin = next((r.invoice.buyer_gstin for r in inv_list_sorted if r.invoice.buyer_gstin), None)
        buyer_email = next((r.invoice.buyer_email for r in inv_list_sorted if r.invoice.buyer_email), None)
        buyer_whatsapp = next(
            (r.invoice.buyer_whatsapp for r in inv_list_sorted if r.invoice.buyer_whatsapp),
            None,
        )
        outstanding = round(sum(r.outstanding for r in inv_list_sorted), 2)
        overdue_outstanding = round(
            sum(r.outstanding for r in inv_list_sorted if r.outstanding > 0 and r.overdue_days > 0),
            2,
        )
        oldest_od = max((r.overdue_days for r in inv_list_sorted if r.outstanding > 0), default=0)
        interest_total = round(sum(r.interest_accrued for r in inv_list_sorted), 2)
        exposed_invs = [r for r in inv_list_sorted if r.exposure.exposed]
        exposure_active = bool(exposed_invs)
        exposure_amount = round(sum(r.exposure.amount for r in exposed_invs), 2)
        fy_labels = sorted({r.exposure.fy_label for r in exposed_invs})
        highest_stg = max((r.stage for r in inv_list_sorted if r.outstanding > 0), default=0)

        buyer_results.append(
            BuyerResult(
                buyer_name=buyer_name,
                buyer_gstin=gstin,
                buyer_email=buyer_email,
                buyer_whatsapp=buyer_whatsapp,
                outstanding=outstanding,
                overdue_outstanding=overdue_outstanding,
                oldest_overdue_days=oldest_od,
                interest_total=interest_total,
                exposure_active=exposure_active,
                exposure_amount=exposure_amount,
                exposure_fy_labels=fy_labels,
                highest_stage=highest_stg,
                highest_stage_label=STAGE_LABELS[highest_stg],
                effective_stage=highest_stg,
                invoices=inv_list_sorted,
            )
        )

    scored_buyers = priority(buyer_results)

    final_buyers: list[BuyerResult] = []
    for buyer in scored_buyers:
        eff_stage, _ = effective_stage_for_buyer(buyer, settings)
        action_title, action_detail, action_reasons = recommended_action(buyer, settings)
        combined_reasons = list(buyer.reasons) + list(action_reasons)
        final_buyers.append(
            buyer.model_copy(
                update={
                    "effective_stage": eff_stage,
                    "action_title": action_title,
                    "action_detail": action_detail,
                    "recommended_action": action_title,
                    "reasons": combined_reasons,
                }
            )
        )

    final_buyers.sort(key=lambda b: (-b.priority_score, -b.outstanding, b.buyer_name))

    total_outstanding = round(sum(b.outstanding for b in final_buyers), 2)
    total_overdue = round(sum(b.overdue_outstanding for b in final_buyers), 2)
    total_interest = round(sum(b.interest_total for b in final_buyers), 2)
    exposed_buyers = sum(1 for b in final_buyers if b.exposure_active)
    totals = {
        "outstanding": total_outstanding,
        "overdue": total_overdue,
        "interest": total_interest,
        "exposed_buyers": exposed_buyers,
        "total_claim": round(total_outstanding + total_interest, 2),
        "invoice_count": len(invoice_results),
        "buyer_count": len(final_buyers),
    }

    warnings: list[str] = []
    assumed_count = sum(1 for r in invoice_results if r.acceptance_assumed)
    if assumed_count > 0:
        warnings.append(
            f"{assumed_count} invoice(s) had no acceptance date and defaulted to invoice_date (assumption)."
        )
    warnings.append(
        f"Statutory interest uses an RBI bank rate assumption of {settings.bank_rate * 100:.2f}% p.a. "
        f"(effective {settings.bank_rate * RATE_MULTIPLIER * 100:.2f}% p.a.). Confirm on rbi.org.in."
    )
    if not settings.udyam_registered:
        warnings.append(
            "Supplier is marked as not Udyam-registered: MSEFC filing and Section 43B(h) protection require Udyam registration."
        )
    if settings.supplier_classification == "Medium" or settings.supplier_is_trader:
        warnings.append(
            "Section 43B(h) deduction-disallowance leverage is disabled for Medium enterprises and traders."
        )

    return EngineResult(
        totals=totals,
        buyers=final_buyers,
        as_of_date=settings.as_of_date,
        bank_rate=settings.bank_rate,
        warnings=warnings,
    )
