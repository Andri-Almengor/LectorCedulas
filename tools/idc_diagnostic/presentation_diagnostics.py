"""Fixed stage labels for a single, explicitly authorized diagnostic attempt.

No raw data, certificates, device IDs or consent inference. A transport reply
is not proof that the user authorized disclosure or that identity is valid.
"""
from __future__ import annotations

from collections.abc import Mapping


def summarize_presentation(report: Mapping[str, object]) -> str:
    """Return the furthest evidenced stage or a specific terminal outcome."""
    def flag(name: str) -> bool:
        return report.get(name) is True

    if flag("encrypted_reply_authenticated"):
        if (report.get("response_document_error_category") == "data_not_returned"
                or flag("mdl_requested_country_error_data_not_returned")):
            return "authenticated_reply_data_not_disclosed"
        if flag("response_document_errors_present") or flag("mdl_requested_country_error_present"):
            return "authenticated_reply_document_error"
        if report.get("response_document_count_category") == "one":
            return "authenticated_document_observed_not_verified"
        return "authenticated_reply_not_verified"
    if flag("invalid_fragment_received"):
        return "invalid_response_fragment"
    if flag("session_data_received"):
        return "session_data_not_authenticated"
    if flag("holder_end_observed"):
        return "holder_ended_without_authenticated_reply"
    if flag("response_timeout"):
        return "response_wait_expired"
    if flag("encrypted_request_transmitted"):
        return "request_sent_no_authenticated_reply"
    if flag("state_start_sent"):
        return "request_not_fully_transmitted"
    if flag("notifications_subscribed"):
        return "notifications_ready"
    if flag("gatt_properties_match"):
        return "gatt_profile_matched"
    if flag("gatt_service_found"):
        return "gatt_profile_incomplete"
    if flag("ble_connected"):
        return "connected_service_not_found"
    if flag("device_found"):
        return "device_found_connection_not_established"
    return "no_device_evidence"
