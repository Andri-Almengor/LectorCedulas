from unittest.mock import AsyncMock
from uuid import UUID

import json
import pytest

from tools.idc_diagnostic import photoid_candidate as candidate
from tools.idc_diagnostic.presentation_diagnostics import summarize_presentation


@pytest.mark.parametrize("flags, expected", [
    ({}, "no_device_evidence"),
    ({"device_found": True}, "device_found_connection_not_established"),
    ({"ble_connected": True}, "connected_service_not_found"),
    ({"gatt_service_found": True}, "gatt_profile_incomplete"),
    ({"state_start_sent": True}, "request_not_fully_transmitted"),
    ({"encrypted_request_transmitted": True}, "request_sent_no_authenticated_reply"),
    ({"holder_end_observed": True}, "holder_ended_without_authenticated_reply"),
    ({"response_timeout": True}, "response_wait_expired"),
    ({"invalid_fragment_received": True}, "invalid_response_fragment"),
    ({"session_data_received": True}, "session_data_not_authenticated"),
    ({"encrypted_reply_authenticated": True,
      "response_document_error_category": "data_not_returned"},
     "authenticated_reply_data_not_disclosed"),
    ({"encrypted_reply_authenticated": True,
      "response_document_count_category": "one"},
     "authenticated_document_observed_not_verified"),
    ({"encrypted_reply_authenticated": 1}, "no_device_evidence"),
])
def test_fixed_stage_labels(flags, expected):
    assert summarize_presentation(flags) == expected


@pytest.mark.parametrize("authenticated, expected", [
    (False, "holder_ended_without_authenticated_reply"),
    (True, "authenticated_reply_data_not_disclosed"),
])
def test_candidate_report_keeps_transport_evidence(monkeypatch, authenticated, expected):
    monkeypatch.setattr(candidate, "_get_transport_options", lambda *_a, **_k: (
        "ok", True, False, UUID(int=1)
    ))
    monkeypatch.setattr(candidate, "prepare_reader_session", lambda _: object())
    monkeypatch.setattr(candidate, "build_session_establishment", lambda *_: b"test")
    transport = AsyncMock(return_value={
        "device_found": True,
        "ble_connected": True,
        "gatt_service_found": True,
        "state_start_sent": True,
        "encrypted_request_transmitted": True,
        "holder_end_observed": True,
        "encrypted_reply_authenticated": authenticated,
        "response_status_code": 0,
        "response_document_count_category": "one",
        "response_document_errors_present": True,
        "response_document_error_category": "data_not_returned",
        "response_structure_acceptable": True,
        "unexpected": "PRIVATE_TEST_SENTINEL",
    })
    monkeypatch.setattr(candidate, "_ble_exchange", transport)
    result = candidate.probe_candidate(
        b"synthetic", consent=True, allow_candidate=True, profile="mdl",
    )
    assert result["presentation_stage"] == expected
    assert result["encrypted_request_transmitted"] is True
    assert result["holder_end_observed"] is True
    assert result["verified_identity"] is False
    assert result["idc_verification_available"] is False
    assert "PRIVATE_TEST_SENTINEL" not in json.dumps(result)
    transport.assert_awaited_once()


def test_missing_permission_does_not_start_transport(monkeypatch):
    transport = AsyncMock(side_effect=AssertionError("must not connect"))
    monkeypatch.setattr(candidate, "_ble_exchange", transport)
    report = candidate.probe_candidate(b"synthetic", consent=False, allow_candidate=True)
    assert report["presentation_stage"] == "not_started"
    transport.assert_not_awaited()


@pytest.mark.parametrize("not_returned, expected", [
    (True, "authenticated_reply_data_not_disclosed"),
    (False, "authenticated_reply_document_error"),
])
def test_item_error_overrides_successful_document_status(not_returned, expected):
    report = {
        "encrypted_reply_authenticated": True,
        "response_status_code": 0,
        "response_document_count_category": "one",
        "response_document_error_category": "absent",
        "response_document_errors_present": False,
        "mdl_requested_country_error_present": True,
        "mdl_requested_country_error_data_not_returned": not_returned,
        "mdl_issuing_country_present": False,
    }
    assert summarize_presentation(report) == expected
