# Proposed BANKING77 business-category mapping

Mapping version: **1.0**.

This is a ProductIQ analytical proposal, not a label supplied by BANKING77. The original `category` field is never replaced. Each of the 77 original labels has one primary group so counts are additive. The canonical editable mapping is `services/intent_mapping.py`; this document is generated from it.

Choices to review with stakeholders: lost/stolen cards belong to Identity and security; reverted card payments to Refunds and reversals; supported cards/currencies to Account funding and deposits. Unknown future labels are flagged as Unmapped / review rather than guessed. No mapping to CFPB customers, companies, or issue labels is implied.

| Original intent (unchanged) | Display label | Proposed business category |
| --- | --- | --- |
| Refund_not_showing_up | Refund Not Showing Up | Refunds and reversals |
| activate_my_card | Activate My Card | Cards and PINs |
| age_limit | Age Limit | Account management and eligibility |
| apple_pay_or_google_pay | Apple Pay Or Google Pay | Payments |
| atm_support | ATM Support | Cash and ATMs |
| automatic_top_up | Automatic Top Up | Account funding and deposits |
| balance_not_updated_after_bank_transfer | Balance Not Updated After Bank Transfer | Transfers |
| balance_not_updated_after_cheque_or_cash_deposit | Balance Not Updated After Cheque Or Cash Deposit | Account funding and deposits |
| beneficiary_not_allowed | Beneficiary Not Allowed | Transfers |
| cancel_transfer | Cancel Transfer | Transfers |
| card_about_to_expire | Card About To Expire | Cards and PINs |
| card_acceptance | Card Acceptance | Cards and PINs |
| card_arrival | Card Arrival | Cards and PINs |
| card_delivery_estimate | Card Delivery Estimate | Cards and PINs |
| card_linking | Card Linking | Cards and PINs |
| card_not_working | Card Not Working | Cards and PINs |
| card_payment_fee_charged | Card Payment Fee Charged | Payments |
| card_payment_not_recognised | Card Payment Not Recognised | Payments |
| card_payment_wrong_exchange_rate | Card Payment Wrong Exchange Rate | Payments |
| card_swallowed | Card Swallowed | Cash and ATMs |
| cash_withdrawal_charge | Cash Withdrawal Charge | Cash and ATMs |
| cash_withdrawal_not_recognised | Cash Withdrawal Not Recognised | Cash and ATMs |
| change_pin | Change PIN | Cards and PINs |
| compromised_card | Compromised Card | Identity and security |
| contactless_not_working | Contactless Not Working | Cards and PINs |
| country_support | Country Support | Account management and eligibility |
| declined_card_payment | Declined Card Payment | Payments |
| declined_cash_withdrawal | Declined Cash Withdrawal | Cash and ATMs |
| declined_transfer | Declined Transfer | Transfers |
| direct_debit_payment_not_recognised | Direct Debit Payment Not Recognised | Payments |
| disposable_card_limits | Disposable Card Limits | Cards and PINs |
| edit_personal_details | Edit Personal Details | Account management and eligibility |
| exchange_charge | Exchange Charge | Currency exchange |
| exchange_rate | Exchange Rate | Currency exchange |
| exchange_via_app | Exchange Via App | Currency exchange |
| extra_charge_on_statement | Extra Charge On Statement | Payments |
| failed_transfer | Failed Transfer | Transfers |
| fiat_currency_support | Fiat Currency Support | Currency exchange |
| get_disposable_virtual_card | Get Disposable Virtual Card | Cards and PINs |
| get_physical_card | Get Physical Card | Cards and PINs |
| getting_spare_card | Getting Spare Card | Cards and PINs |
| getting_virtual_card | Getting Virtual Card | Cards and PINs |
| lost_or_stolen_card | Lost Or Stolen Card | Identity and security |
| lost_or_stolen_phone | Lost Or Stolen Phone | Identity and security |
| order_physical_card | Order Physical Card | Cards and PINs |
| passcode_forgotten | Passcode Forgotten | Identity and security |
| pending_card_payment | Pending Card Payment | Payments |
| pending_cash_withdrawal | Pending Cash Withdrawal | Cash and ATMs |
| pending_top_up | Pending Top Up | Account funding and deposits |
| pending_transfer | Pending Transfer | Transfers |
| pin_blocked | PIN Blocked | Cards and PINs |
| receiving_money | Receiving Money | Transfers |
| request_refund | Request Refund | Refunds and reversals |
| reverted_card_payment? | Reverted Card Payment? | Refunds and reversals |
| supported_cards_and_currencies | Supported Cards And Currencies | Account funding and deposits |
| terminate_account | Terminate Account | Account management and eligibility |
| top_up_by_bank_transfer_charge | Top Up By Bank Transfer Charge | Account funding and deposits |
| top_up_by_card_charge | Top Up By Card Charge | Account funding and deposits |
| top_up_by_cash_or_cheque | Top Up By Cash Or Cheque | Account funding and deposits |
| top_up_failed | Top Up Failed | Account funding and deposits |
| top_up_limits | Top Up Limits | Account funding and deposits |
| top_up_reverted | Top Up Reverted | Account funding and deposits |
| topping_up_by_card | Topping Up By Card | Account funding and deposits |
| transaction_charged_twice | Transaction Charged Twice | Payments |
| transfer_fee_charged | Transfer Fee Charged | Transfers |
| transfer_into_account | Transfer Into Account | Transfers |
| transfer_not_received_by_recipient | Transfer Not Received By Recipient | Transfers |
| transfer_timing | Transfer Timing | Transfers |
| unable_to_verify_identity | Unable To Verify Identity | Identity and security |
| verify_my_identity | Verify My Identity | Identity and security |
| verify_source_of_funds | Verify Source Of Funds | Identity and security |
| verify_top_up | Verify Top Up | Account funding and deposits |
| virtual_card_not_working | Virtual Card Not Working | Cards and PINs |
| visa_or_mastercard | Visa Or Mastercard | Cards and PINs |
| why_verify_identity | Why Verify Identity | Identity and security |
| wrong_amount_of_cash_received | Wrong Amount Of Cash Received | Cash and ATMs |
| wrong_exchange_rate_for_cash_withdrawal | Wrong Exchange Rate For Cash Withdrawal | Cash and ATMs |
