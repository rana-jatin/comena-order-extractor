"""Retry, timeout and error classification on the authoritative pass."""

from datetime import date
from unittest.mock import MagicMock, patch

import httpx
import pytest
from openai import APIConnectionError, AuthenticationError, NotFoundError, RateLimitError

from extraction import openai_client
from extraction.openai_client import (
    ExtractionConfigError,
    ExtractionRefused,
    ExtractionUnavailable,
)

REFERENCE = date(2026, 7, 16)


def _request():
    return httpx.Request("POST", "https://api.openai.com/v1/chat/completions")


def _response(status_code):
    return httpx.Response(status_code, request=_request())


def _api_error(cls, status_code):
    return cls("boom", response=_response(status_code), body=None)


def _client_returning(parsed, refusal=None):
    client = MagicMock()
    message = MagicMock(parsed=parsed, refusal=refusal)
    client.chat.completions.parse.return_value = MagicMock(choices=[MagicMock(message=message)])
    return client


def _client_raising(*errors):
    """A client whose parse() raises the given errors in sequence."""
    client = MagicMock()
    client.chat.completions.parse.side_effect = errors
    return client


@pytest.fixture(autouse=True)
def no_sleeping():
    with patch("extraction.openai_client.time.sleep"):
        yield


def test_a_transient_failure_is_retried_and_can_succeed(sample_llm_extraction):
    success = MagicMock(
        choices=[MagicMock(message=MagicMock(parsed=sample_llm_extraction, refusal=None))]
    )
    client = _client_raising(APIConnectionError(request=_request()), success)

    with patch("extraction.openai_client.OpenAI", return_value=client):
        extraction, metrics = openai_client.validate_extraction("email", None, REFERENCE)

    assert extraction is sample_llm_extraction
    assert metrics.attempts == 2
    assert metrics.ok is True


def test_transient_failures_give_up_after_the_attempt_limit(sample_llm_extraction):
    client = _client_raising(*[_api_error(RateLimitError, 429) for _ in range(5)])

    with patch("extraction.openai_client.OpenAI", return_value=client):
        with pytest.raises(ExtractionUnavailable):
            openai_client.validate_extraction("email", None, REFERENCE)

    assert client.chat.completions.parse.call_count == openai_client.MAX_ATTEMPTS


def test_a_bad_api_key_fails_immediately_without_burning_retries():
    client = _client_raising(*[_api_error(AuthenticationError, 401) for _ in range(5)])

    with patch("extraction.openai_client.OpenAI", return_value=client):
        with pytest.raises(ExtractionConfigError):
            openai_client.validate_extraction("email", None, REFERENCE)

    assert client.chat.completions.parse.call_count == 1


def test_an_unavailable_model_says_which_model_and_where_to_change_it():
    client = _client_raising(_api_error(NotFoundError, 404))

    with patch("extraction.openai_client.OpenAI", return_value=client):
        with pytest.raises(ExtractionConfigError) as excinfo:
            openai_client.validate_extraction("email", None, REFERENCE)

    message = excinfo.value.user_message
    assert openai_client.get_model() in message
    assert "OPENAI_MODEL" in message


def test_a_refusal_is_reported_as_a_refusal_not_a_generic_failure():
    client = _client_returning(parsed=None, refusal="I can't help with that.")

    with patch("extraction.openai_client.OpenAI", return_value=client):
        with pytest.raises(ExtractionRefused):
            openai_client.validate_extraction("email", None, REFERENCE)


def test_errors_carry_a_user_message_distinct_from_their_technical_detail():
    client = _client_raising(_api_error(AuthenticationError, 401))

    with patch("extraction.openai_client.OpenAI", return_value=client):
        with pytest.raises(ExtractionConfigError) as excinfo:
            openai_client.validate_extraction("email", None, REFERENCE)

    assert "AuthenticationError" in str(excinfo.value)
    assert "AuthenticationError" not in excinfo.value.user_message


def test_the_draft_is_serialized_into_the_prompt_when_present(sample_llm_extraction):
    from extraction.schemas import DraftOrder

    client = _client_returning(parsed=sample_llm_extraction)

    with patch("extraction.openai_client.OpenAI", return_value=client):
        openai_client.validate_extraction("email", DraftOrder(po_number="PO-7"), REFERENCE)

    messages = client.chat.completions.parse.call_args.kwargs["messages"]
    assert "PO-7" in messages[1]["content"]
