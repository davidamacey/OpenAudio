"""The feature table against the contract: a field nobody decided about must not be sent."""

from __future__ import annotations

from google.protobuf.descriptor import Descriptor

from app.engine._gen import engine_pb2 as pb
from app.engine.contract import FIELD_FEATURES, StampedRequest, needed_features


def fields_below(message: Descriptor, found: dict[str, object]) -> dict[str, object]:
    for field in message.fields:
        name = f"{message.name}.{field.name}"
        if name not in found:
            found[name] = field.enum_type
            if field.message_type is not None:
                fields_below(field.message_type, found)
    return found


def test_every_request_field_has_a_decision() -> None:
    contract: dict[str, object] = {}
    for request in StampedRequest.__args__:
        fields_below(request.DESCRIPTOR, contract)
    assert set(FIELD_FEATURES) == set(contract)


def test_every_value_of_a_deciding_enum_has_a_decision() -> None:
    contract: dict[str, object] = {}
    fields_below(pb.SubmitRequest.DESCRIPTOR, contract)
    fields_below(pb.SeparateRequest.DESCRIPTOR, contract)
    fields_below(pb.DenoiseRequest.DESCRIPTOR, contract)
    by_value = {name: entry for name, entry in FIELD_FEATURES.items() if isinstance(entry, dict)}
    assert by_value
    for name, entry in by_value.items():
        assert set(entry) == {value.name for value in contract[name].values}, name


def test_features_come_from_what_is_filled_in() -> None:
    request = pb.SubmitRequest(
        job_id="x",
        source=pb.Source(scratch_path="p"),
        asr=pb.AsrOptions(family=pb.ASR_FAMILY_EXTERNAL),
        diarization=pb.DiarizationOptions(enabled=True, request_gender=True),
        analysis=pb.AnalysisOptions(events="auto", windows=[pb.AnalysisWindow(id="1")]),
    )
    assert needed_features(request) == {"jobs.diarize", "jobs.gender", "jobs.analysis.events"}
    request.asr.family = pb.ASR_FAMILY_AUTO
    request.catalog_profile = pb.CATALOG_PROFILE_HOSTED
    assert needed_features(request) >= {"jobs.asr", "jobs.catalog_profile"}
