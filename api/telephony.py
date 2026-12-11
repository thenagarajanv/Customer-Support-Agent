import hmac
import logging
import os
from time import perf_counter
from urllib.parse import urljoin

from elevenlabs import ElevenLabs
from fastapi import APIRouter, HTTPException, Request, status
from fastapi.responses import Response
from pydantic import BaseModel, ConfigDict, Field
from starlette.concurrency import run_in_threadpool
from twilio.base.exceptions import TwilioRestException
from twilio.request_validator import RequestValidator
from twilio.rest import Client

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/telephony", tags=["Telephony"])


class OutboundCallRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    to_number: str = Field(pattern=r"^\+[1-9]\d{7,14}$")


class OutboundCallResponse(BaseModel):
    call_sid: str
    status: str


def _required_setting(name: str) -> str:
    value = os.getenv(name, "").strip()
    if not value:
        raise HTTPException(status_code=503, detail=f"{name} is not configured")
    return value


def _validate_twilio_request(request: Request, form_data) -> None:
    auth_token = _required_setting("TWILIO_AUTH_TOKEN")
    public_base_url = _required_setting("PUBLIC_BASE_URL").rstrip("/")
    expected_account_sid = _required_setting("TWILIO_ACCOUNT_SID")
    account_sid = form_data.get("AccountSid")
    if account_sid != expected_account_sid:
        raise HTTPException(status_code=403, detail="Invalid Twilio account")
    signature = request.headers.get("X-Twilio-Signature", "")
    if not signature:
        raise HTTPException(status_code=403, detail="Missing Twilio signature")
    url = urljoin(public_base_url + "/", request.url.path.lstrip("/"))
    if request.url.query:
        url = f"{url}?{request.url.query}"
    validator = RequestValidator(auth_token)
    if not validator.validate(url, form_data, signature):
        raise HTTPException(status_code=403, detail="Invalid Twilio signature")


def _elevenlabs_client() -> ElevenLabs:
    timeout_seconds = float(os.getenv("ELEVENLABS_API_TIMEOUT_SECONDS", "15"))
    return ElevenLabs(
        api_key=_required_setting("ELEVENLABS_API_KEY"),
        timeout=timeout_seconds,
    )


def _twilio_client() -> Client:
    return Client(
        _required_setting("TWILIO_ACCOUNT_SID"),
        _required_setting("TWILIO_AUTH_TOKEN"),
        timeout=10,
    )


async def _register_call(request: Request, direction: str) -> Response:
    form_data = await request.form()
    _validate_twilio_request(request, form_data)
    from_number = form_data.get("From")
    to_number = form_data.get("To")
    if not from_number or not to_number:
        raise HTTPException(status_code=400, detail="Twilio call numbers are required")
    agent_id = _required_setting("ELEVENLABS_AGENT_ID")
    started_at = perf_counter()
    try:
        twiml = await run_in_threadpool(
            _elevenlabs_client().conversational_ai.twilio.register_call,
            agent_id=agent_id,
            from_number=from_number,
            to_number=to_number,
            direction=direction,
            conversation_initiation_client_data={
                "dynamic_variables": {
                    "caller_number": from_number,
                    "support_number": to_number,
                }
            },
        )
    except Exception as exc:
        logger.exception(
            "elevenlabs_call_registration_failed direction=%s duration_ms=%.1f",
            direction,
            (perf_counter() - started_at) * 1000,
        )
        raise HTTPException(status_code=502, detail="Voice service is temporarily unavailable") from exc
    logger.info(
        "elevenlabs_call_registered direction=%s duration_ms=%.1f",
        direction,
        (perf_counter() - started_at) * 1000,
    )
    return Response(content=str(twiml), media_type="application/xml")


@router.post("/twilio/inbound", response_class=Response)
async def handle_inbound_call(request: Request) -> Response:
    return await _register_call(request, "inbound")


@router.post("/twilio/outbound", response_class=Response)
async def handle_outbound_call(request: Request) -> Response:
    return await _register_call(request, "outbound")


@router.post("/calls", response_model=OutboundCallResponse, status_code=status.HTTP_202_ACCEPTED)
def create_outbound_call(
    payload: OutboundCallRequest,
    request: Request,
) -> OutboundCallResponse:
    configured_key = _required_setting("TELEPHONY_API_KEY")
    supplied_key = request.headers.get("Authorization", "")
    if not supplied_key.startswith("Bearer ") or not hmac.compare_digest(
        supplied_key[7:], configured_key
    ):
        raise HTTPException(status_code=401, detail="Invalid authorization credentials")
    phone_number = _required_setting("TWILIO_PHONE_NUMBER")
    public_base_url = _required_setting("PUBLIC_BASE_URL").rstrip("/")
    started_at = perf_counter()
    try:
        call = _twilio_client().calls.create(
            from_=phone_number,
            to=payload.to_number,
            url=f"{public_base_url}/telephony/twilio/outbound",
            method="POST",
            status_callback=f"{public_base_url}/telephony/twilio/status",
            status_callback_method="POST",
            status_callback_event=["initiated", "ringing", "answered", "completed"],
        )
    except TwilioRestException as exc:
        logger.warning(
            "twilio_outbound_call_failed status=%s duration_ms=%.1f",
            exc.status,
            (perf_counter() - started_at) * 1000,
        )
        raise HTTPException(status_code=502, detail="Unable to start support call") from exc
    except Exception as exc:
        logger.exception(
            "twilio_outbound_call_error duration_ms=%.1f",
            (perf_counter() - started_at) * 1000,
        )
        raise HTTPException(status_code=502, detail="Unable to start support call") from exc
    logger.info(
        "twilio_outbound_call_started status=%s duration_ms=%.1f",
        call.status,
        (perf_counter() - started_at) * 1000,
    )
    return OutboundCallResponse(call_sid=call.sid, status=call.status)


@router.post("/twilio/status", status_code=status.HTTP_204_NO_CONTENT)
async def handle_call_status(request: Request) -> Response:
    form_data = await request.form()
    _validate_twilio_request(request, form_data)
    call_sid = form_data.get("CallSid")
    call_status = form_data.get("CallStatus")
    if call_sid and call_status:
        logger.info("Twilio call status updated: sid=%s status=%s", call_sid, call_status)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
