"""Proposed ProductIQ business groups, not original BANKING77 annotations.

One primary group per original intent; see docs/banking77_intent_mapping.md.
Original labels, including their capitalization and punctuation, are keys.
"""

MAPPING_VERSION = "1.0"

PROPOSED_GROUPS = {
    "Payments": """apple_pay_or_google_pay card_payment_fee_charged card_payment_not_recognised
        card_payment_wrong_exchange_rate declined_card_payment direct_debit_payment_not_recognised
        extra_charge_on_statement pending_card_payment transaction_charged_twice""".split(),
    "Refunds and reversals": "Refund_not_showing_up request_refund reverted_card_payment?".split(),
    "Cards and PINs": """activate_my_card card_about_to_expire card_acceptance card_arrival
        card_delivery_estimate card_linking card_not_working change_pin contactless_not_working
        disposable_card_limits get_disposable_virtual_card get_physical_card getting_spare_card
        getting_virtual_card order_physical_card pin_blocked virtual_card_not_working visa_or_mastercard""".split(),
    "Transfers": """balance_not_updated_after_bank_transfer beneficiary_not_allowed cancel_transfer
        declined_transfer failed_transfer pending_transfer receiving_money transfer_fee_charged
        transfer_into_account transfer_not_received_by_recipient transfer_timing""".split(),
    "Account funding and deposits": """automatic_top_up balance_not_updated_after_cheque_or_cash_deposit
        pending_top_up supported_cards_and_currencies top_up_by_bank_transfer_charge top_up_by_card_charge
        top_up_by_cash_or_cheque top_up_failed top_up_limits top_up_reverted topping_up_by_card verify_top_up""".split(),
    "Cash and ATMs": """atm_support card_swallowed cash_withdrawal_charge cash_withdrawal_not_recognised
        declined_cash_withdrawal pending_cash_withdrawal wrong_amount_of_cash_received
        wrong_exchange_rate_for_cash_withdrawal""".split(),
    "Account management and eligibility": "age_limit country_support edit_personal_details terminate_account".split(),
    "Identity and security": """compromised_card lost_or_stolen_card lost_or_stolen_phone passcode_forgotten
        unable_to_verify_identity verify_my_identity verify_source_of_funds why_verify_identity""".split(),
    "Currency exchange": "exchange_charge exchange_rate exchange_via_app fiat_currency_support".split(),
}


def intent_mapping():
    """Return a fresh lookup and reject accidental multiple assignments."""
    mapping = {}
    for group, labels in PROPOSED_GROUPS.items():
        for label in labels:
            if label in mapping:
                raise ValueError(f"Intent assigned more than once: {label}")
            mapping[label] = group
    return mapping
