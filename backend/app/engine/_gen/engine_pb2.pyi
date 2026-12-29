from google.protobuf.internal import containers as _containers
from google.protobuf.internal import enum_type_wrapper as _enum_type_wrapper
from google.protobuf import descriptor as _descriptor
from google.protobuf import message as _message
from collections.abc import Iterable as _Iterable, Mapping as _Mapping
from typing import ClassVar as _ClassVar, Optional as _Optional, Union as _Union

DESCRIPTOR: _descriptor.FileDescriptor

class Priority(int, metaclass=_enum_type_wrapper.EnumTypeWrapper):
    __slots__ = ()
    PRIORITY_UNSPECIFIED: _ClassVar[Priority]
    PRIORITY_INTERACTIVE: _ClassVar[Priority]
    PRIORITY_BULK: _ClassVar[Priority]
    PRIORITY_BACKFILL: _ClassVar[Priority]

class CatalogProfile(int, metaclass=_enum_type_wrapper.EnumTypeWrapper):
    __slots__ = ()
    CATALOG_PROFILE_UNSPECIFIED: _ClassVar[CatalogProfile]
    CATALOG_PROFILE_SELF_HOSTED: _ClassVar[CatalogProfile]
    CATALOG_PROFILE_HOSTED: _ClassVar[CatalogProfile]

class AnalysisScores(int, metaclass=_enum_type_wrapper.EnumTypeWrapper):
    __slots__ = ()
    ANALYSIS_SCORES_UNSPECIFIED: _ClassVar[AnalysisScores]
    ANALYSIS_SCORES_NONE: _ClassVar[AnalysisScores]
    ANALYSIS_SCORES_TOP: _ClassVar[AnalysisScores]
    ANALYSIS_SCORES_ALL: _ClassVar[AnalysisScores]

class AsrFamily(int, metaclass=_enum_type_wrapper.EnumTypeWrapper):
    __slots__ = ()
    ASR_FAMILY_UNSPECIFIED: _ClassVar[AsrFamily]
    ASR_FAMILY_AUTO: _ClassVar[AsrFamily]
    ASR_FAMILY_PARAKEET: _ClassVar[AsrFamily]
    ASR_FAMILY_WHISPER: _ClassVar[AsrFamily]
    ASR_FAMILY_EXTERNAL: _ClassVar[AsrFamily]

class OnUnsupported(int, metaclass=_enum_type_wrapper.EnumTypeWrapper):
    __slots__ = ()
    ON_UNSUPPORTED_UNSPECIFIED: _ClassVar[OnUnsupported]
    ON_UNSUPPORTED_REROUTE: _ClassVar[OnUnsupported]
    ON_UNSUPPORTED_FAIL: _ClassVar[OnUnsupported]

class AsrTask(int, metaclass=_enum_type_wrapper.EnumTypeWrapper):
    __slots__ = ()
    ASR_TASK_UNSPECIFIED: _ClassVar[AsrTask]
    ASR_TASK_TRANSCRIBE: _ClassVar[AsrTask]
    ASR_TASK_TRANSLATE: _ClassVar[AsrTask]

class AssemblyMode(int, metaclass=_enum_type_wrapper.EnumTypeWrapper):
    __slots__ = ()
    ASSEMBLY_MODE_UNSPECIFIED: _ClassVar[AssemblyMode]
    ASSEMBLY_MODE_RAW: _ClassVar[AssemblyMode]
    ASSEMBLY_MODE_ASSIGNED: _ClassVar[AssemblyMode]

class ProgressStage(int, metaclass=_enum_type_wrapper.EnumTypeWrapper):
    __slots__ = ()
    PROGRESS_STAGE_UNSPECIFIED: _ClassVar[ProgressStage]
    PROGRESS_STAGE_FETCH: _ClassVar[ProgressStage]
    PROGRESS_STAGE_DECODE: _ClassVar[ProgressStage]
    PROGRESS_STAGE_TRANSCRIBE: _ClassVar[ProgressStage]
    PROGRESS_STAGE_DIARIZE: _ClassVar[ProgressStage]
    PROGRESS_STAGE_ASSEMBLE: _ClassVar[ProgressStage]
    PROGRESS_STAGE_ANALYSE: _ClassVar[ProgressStage]

class RoomWait(int, metaclass=_enum_type_wrapper.EnumTypeWrapper):
    __slots__ = ()
    ROOM_WAIT_UNSPECIFIED: _ClassVar[RoomWait]
    ROOM_WAIT_LIVE_SESSION: _ClassVar[RoomWait]
    ROOM_WAIT_OTHER_WORK: _ClassVar[RoomWait]
    ROOM_WAIT_PLACE: _ClassVar[RoomWait]

class ErrorCode(int, metaclass=_enum_type_wrapper.EnumTypeWrapper):
    __slots__ = ()
    ERROR_CODE_UNSPECIFIED: _ClassVar[ErrorCode]
    ERROR_CODE_INVALID_ARGUMENT: _ClassVar[ErrorCode]
    ERROR_CODE_DEADLINE_EXCEEDED: _ClassVar[ErrorCode]
    ERROR_CODE_RESOURCE_EXHAUSTED: _ClassVar[ErrorCode]
    ERROR_CODE_FAILED_PRECONDITION: _ClassVar[ErrorCode]
    ERROR_CODE_INTERNAL: _ClassVar[ErrorCode]
    ERROR_CODE_UNAVAILABLE: _ClassVar[ErrorCode]

class ErrorAction(int, metaclass=_enum_type_wrapper.EnumTypeWrapper):
    __slots__ = ()
    ERROR_ACTION_UNSPECIFIED: _ClassVar[ErrorAction]
    ERROR_ACTION_WAIT: _ClassVar[ErrorAction]
    ERROR_ACTION_COUNTED_RETRY: _ClassVar[ErrorAction]
    ERROR_ACTION_FINAL: _ClassVar[ErrorAction]

class ErrorReason(int, metaclass=_enum_type_wrapper.EnumTypeWrapper):
    __slots__ = ()
    ERROR_REASON_UNSPECIFIED: _ClassVar[ErrorReason]
    ERROR_REASON_QUEUE_FULL: _ClassVar[ErrorReason]
    ERROR_REASON_AUDIO_BUDGET: _ClassVar[ErrorReason]
    ERROR_REASON_DEVICE_BYTES: _ClassVar[ErrorReason]
    ERROR_REASON_NOT_READY: _ClassVar[ErrorReason]
    ERROR_REASON_DRAINING: _ClassVar[ErrorReason]
    ERROR_REASON_UNKNOWN_FEATURE: _ClassVar[ErrorReason]
    ERROR_REASON_MODEL_REVISION: _ClassVar[ErrorReason]
    ERROR_REASON_MEDIA_UNREADABLE: _ClassVar[ErrorReason]
    ERROR_REASON_NO_AUDIO_TRACK: _ClassVar[ErrorReason]
    ERROR_REASON_DURATION_LIMIT: _ClassVar[ErrorReason]
    ERROR_REASON_GPU_FAULT: _ClassVar[ErrorReason]
    ERROR_REASON_MODEL_NOT_SERVED: _ClassVar[ErrorReason]
    ERROR_REASON_MODEL_NOT_OFFERED: _ClassVar[ErrorReason]
    ERROR_REASON_LICENCE_NOT_ACCEPTED: _ClassVar[ErrorReason]
    ERROR_REASON_INSTALL_IN_PROGRESS: _ClassVar[ErrorReason]
    ERROR_REASON_MODEL_IN_USE: _ClassVar[ErrorReason]
    ERROR_REASON_MODEL_REQUIRED: _ClassVar[ErrorReason]
    ERROR_REASON_MODEL_STORE_NOT_WRITABLE: _ClassVar[ErrorReason]
    ERROR_REASON_MODEL_NOT_INSTALLED: _ClassVar[ErrorReason]
    ERROR_REASON_PRECISION_UNSUPPORTED: _ClassVar[ErrorReason]
    ERROR_REASON_EXCEEDS_VRAM_BUDGET: _ClassVar[ErrorReason]
    ERROR_REASON_RESULT_TOO_LARGE: _ClassVar[ErrorReason]
    ERROR_REASON_UNDECLARED_CLOCK: _ClassVar[ErrorReason]
    ERROR_REASON_ROOM_WAIT_OVER: _ClassVar[ErrorReason]
    ERROR_REASON_SOURCE_REFUSED: _ClassVar[ErrorReason]
    ERROR_REASON_SOURCE_MISSING: _ClassVar[ErrorReason]
    ERROR_REASON_DECODE_LIMIT: _ClassVar[ErrorReason]
    ERROR_REASON_RESULTS_UNCOLLECTED: _ClassVar[ErrorReason]
    ERROR_REASON_DEVICE_MEMORY_REFUSED: _ClassVar[ErrorReason]
    ERROR_REASON_INVALID_REQUEST: _ClassVar[ErrorReason]
    ERROR_REASON_ENGINE_SETUP: _ClassVar[ErrorReason]
    ERROR_REASON_UNAVAILABLE: _ClassVar[ErrorReason]
    ERROR_REASON_DEVICE_FAULT: _ClassVar[ErrorReason]
    ERROR_REASON_DEADLINE_OVER: _ClassVar[ErrorReason]
    ERROR_REASON_CANCELLED: _ClassVar[ErrorReason]
    ERROR_REASON_INTERNAL: _ClassVar[ErrorReason]
    ERROR_REASON_SCRATCH_FULL: _ClassVar[ErrorReason]
    ERROR_REASON_PROMPT_TOO_LONG: _ClassVar[ErrorReason]
    ERROR_REASON_NO_SPAN_MODEL: _ClassVar[ErrorReason]
    ERROR_REASON_SPAN_OUTSIDE: _ClassVar[ErrorReason]
    ERROR_REASON_AUDIO_TOO_SHORT: _ClassVar[ErrorReason]
    ERROR_REASON_TOO_MANY_CHANNELS: _ClassVar[ErrorReason]
    ERROR_REASON_LENGTH_UNKNOWN: _ClassVar[ErrorReason]
    ERROR_REASON_FORMAT_UNSUPPORTED: _ClassVar[ErrorReason]
    ERROR_REASON_MEDIA_PROTECTED: _ClassVar[ErrorReason]
    ERROR_REASON_SPAN_SEARCH_LIMIT: _ClassVar[ErrorReason]
    ERROR_REASON_NO_VIDEO_TRACK: _ClassVar[ErrorReason]
    ERROR_REASON_REQUEST_TOO_LARGE: _ClassVar[ErrorReason]
    ERROR_REASON_JOB_UNKNOWN: _ClassVar[ErrorReason]
    ERROR_REASON_NOT_ALLOWED: _ClassVar[ErrorReason]
    ERROR_REASON_DECODE_FAILED: _ClassVar[ErrorReason]
    ERROR_REASON_TEXT_DOES_NOT_FIT: _ClassVar[ErrorReason]

class AnalysisSlotState(int, metaclass=_enum_type_wrapper.EnumTypeWrapper):
    __slots__ = ()
    ANALYSIS_SLOT_STATE_UNSPECIFIED: _ClassVar[AnalysisSlotState]
    ANALYSIS_SLOT_STATE_DONE: _ClassVar[AnalysisSlotState]
    ANALYSIS_SLOT_STATE_PARTIAL: _ClassVar[AnalysisSlotState]
    ANALYSIS_SLOT_STATE_SKIPPED: _ClassVar[AnalysisSlotState]
    ANALYSIS_SLOT_STATE_FAILED: _ClassVar[AnalysisSlotState]

class AffectUnscored(int, metaclass=_enum_type_wrapper.EnumTypeWrapper):
    __slots__ = ()
    AFFECT_UNSCORED_UNSPECIFIED: _ClassVar[AffectUnscored]
    AFFECT_UNSCORED_NO_SPEECH: _ClassVar[AffectUnscored]
    AFFECT_UNSCORED_TOO_SHORT: _ClassVar[AffectUnscored]
    AFFECT_UNSCORED_NEVER_ALONE: _ClassVar[AffectUnscored]

class TableEncoding(int, metaclass=_enum_type_wrapper.EnumTypeWrapper):
    __slots__ = ()
    TABLE_ENCODING_UNSPECIFIED: _ClassVar[TableEncoding]
    TABLE_ENCODING_F32LE: _ClassVar[TableEncoding]
    TABLE_ENCODING_F16LE: _ClassVar[TableEncoding]

class ScoreLabels(int, metaclass=_enum_type_wrapper.EnumTypeWrapper):
    __slots__ = ()
    SCORE_LABELS_UNSPECIFIED: _ClassVar[ScoreLabels]
    SCORE_LABELS_SHOWN: _ClassVar[ScoreLabels]

class EventsFromScores(int, metaclass=_enum_type_wrapper.EnumTypeWrapper):
    __slots__ = ()
    EVENTS_FROM_SCORES_UNSPECIFIED: _ClassVar[EventsFromScores]
    EVENTS_FROM_SCORES_NOT_REPRODUCIBLE: _ClassVar[EventsFromScores]
    EVENTS_FROM_SCORES_WINDOW_RULE: _ClassVar[EventsFromScores]

class TimesClock(int, metaclass=_enum_type_wrapper.EnumTypeWrapper):
    __slots__ = ()
    TIMES_CLOCK_UNSPECIFIED: _ClassVar[TimesClock]
    TIMES_CLOCK_FIRST_SAMPLE: _ClassVar[TimesClock]
    TIMES_CLOCK_PLAYER: _ClassVar[TimesClock]

class SkipReason(int, metaclass=_enum_type_wrapper.EnumTypeWrapper):
    __slots__ = ()
    SKIP_REASON_UNSPECIFIED: _ClassVar[SkipReason]
    SKIP_REASON_NO_WINDOWS: _ClassVar[SkipReason]
    SKIP_REASON_TOO_SHORT: _ClassVar[SkipReason]
    SKIP_REASON_OUT_OF_RANGE: _ClassVar[SkipReason]

class RedactStyle(int, metaclass=_enum_type_wrapper.EnumTypeWrapper):
    __slots__ = ()
    REDACT_STYLE_UNSPECIFIED: _ClassVar[RedactStyle]
    REDACT_STYLE_MUTE: _ClassVar[RedactStyle]
    REDACT_STYLE_TONE: _ClassVar[RedactStyle]

class MediaStreamKind(int, metaclass=_enum_type_wrapper.EnumTypeWrapper):
    __slots__ = ()
    MEDIA_STREAM_KIND_UNSPECIFIED: _ClassVar[MediaStreamKind]
    MEDIA_STREAM_KIND_AUDIO: _ClassVar[MediaStreamKind]
    MEDIA_STREAM_KIND_VIDEO: _ClassVar[MediaStreamKind]
    MEDIA_STREAM_KIND_SUBTITLE: _ClassVar[MediaStreamKind]

class RenderKind(int, metaclass=_enum_type_wrapper.EnumTypeWrapper):
    __slots__ = ()
    RENDER_KIND_UNSPECIFIED: _ClassVar[RenderKind]
    RENDER_KIND_PLAYBACK_AAC: _ClassVar[RenderKind]
    RENDER_KIND_WAV_16K_MONO: _ClassVar[RenderKind]
    RENDER_KIND_AUDIO_EXPORT: _ClassVar[RenderKind]
    RENDER_KIND_SUBTITLE_MUX: _ClassVar[RenderKind]

class AudioExportFormat(int, metaclass=_enum_type_wrapper.EnumTypeWrapper):
    __slots__ = ()
    AUDIO_EXPORT_FORMAT_UNSPECIFIED: _ClassVar[AudioExportFormat]
    AUDIO_EXPORT_FORMAT_MP3: _ClassVar[AudioExportFormat]
    AUDIO_EXPORT_FORMAT_WAV: _ClassVar[AudioExportFormat]
    AUDIO_EXPORT_FORMAT_ORIGINAL: _ClassVar[AudioExportFormat]
    AUDIO_EXPORT_FORMAT_FLAC: _ClassVar[AudioExportFormat]

class SubtitleContainer(int, metaclass=_enum_type_wrapper.EnumTypeWrapper):
    __slots__ = ()
    SUBTITLE_CONTAINER_UNSPECIFIED: _ClassVar[SubtitleContainer]
    SUBTITLE_CONTAINER_MP4: _ClassVar[SubtitleContainer]
    SUBTITLE_CONTAINER_MKV: _ClassVar[SubtitleContainer]

class RenderWarningCode(int, metaclass=_enum_type_wrapper.EnumTypeWrapper):
    __slots__ = ()
    RENDER_WARNING_CODE_UNSPECIFIED: _ClassVar[RenderWarningCode]
    RENDER_WARNING_CODE_GAIN_LIMITED: _ClassVar[RenderWarningCode]
    RENDER_WARNING_CODE_GAIN_SPANS_JOINED: _ClassVar[RenderWarningCode]

class FindSpans(int, metaclass=_enum_type_wrapper.EnumTypeWrapper):
    __slots__ = ()
    FIND_SPANS_UNSPECIFIED: _ClassVar[FindSpans]
    FIND_SPANS_AUTO: _ClassVar[FindSpans]
    FIND_SPANS_ON: _ClassVar[FindSpans]
    FIND_SPANS_OFF: _ClassVar[FindSpans]

class AudioPart(int, metaclass=_enum_type_wrapper.EnumTypeWrapper):
    __slots__ = ()
    AUDIO_PART_UNSPECIFIED: _ClassVar[AudioPart]
    AUDIO_PART_TARGET: _ClassVar[AudioPart]
    AUDIO_PART_RESIDUAL: _ClassVar[AudioPart]

class ModelSetState(int, metaclass=_enum_type_wrapper.EnumTypeWrapper):
    __slots__ = ()
    MODEL_SET_STATE_UNSPECIFIED: _ClassVar[ModelSetState]
    MODEL_SET_STATE_NOT_INSTALLED: _ClassVar[ModelSetState]
    MODEL_SET_STATE_INSTALLED: _ClassVar[ModelSetState]
    MODEL_SET_STATE_STALE: _ClassVar[ModelSetState]
    MODEL_SET_STATE_FAILED: _ClassVar[ModelSetState]

class ModelPrecision(int, metaclass=_enum_type_wrapper.EnumTypeWrapper):
    __slots__ = ()
    MODEL_PRECISION_UNSPECIFIED: _ClassVar[ModelPrecision]
    MODEL_PRECISION_FP16: _ClassVar[ModelPrecision]
    MODEL_PRECISION_INT8: _ClassVar[ModelPrecision]
    MODEL_PRECISION_FP32: _ClassVar[ModelPrecision]

class ModelInstallPhase(int, metaclass=_enum_type_wrapper.EnumTypeWrapper):
    __slots__ = ()
    MODEL_INSTALL_PHASE_UNSPECIFIED: _ClassVar[ModelInstallPhase]
    MODEL_INSTALL_PHASE_PULLING: _ClassVar[ModelInstallPhase]
    MODEL_INSTALL_PHASE_CONVERTING: _ClassVar[ModelInstallPhase]
    MODEL_INSTALL_PHASE_EXPORTING: _ClassVar[ModelInstallPhase]
    MODEL_INSTALL_PHASE_VERIFYING: _ClassVar[ModelInstallPhase]
    MODEL_INSTALL_PHASE_INSTALLED: _ClassVar[ModelInstallPhase]
    MODEL_INSTALL_PHASE_FAILED: _ClassVar[ModelInstallPhase]
    MODEL_INSTALL_PHASE_CANCELLED: _ClassVar[ModelInstallPhase]

class ModelInstallFailure(int, metaclass=_enum_type_wrapper.EnumTypeWrapper):
    __slots__ = ()
    MODEL_INSTALL_FAILURE_UNSPECIFIED: _ClassVar[ModelInstallFailure]
    MODEL_INSTALL_FAILURE_DOWNLOAD: _ClassVar[ModelInstallFailure]
    MODEL_INSTALL_FAILURE_MISMATCH: _ClassVar[ModelInstallFailure]
    MODEL_INSTALL_FAILURE_LICENCE: _ClassVar[ModelInstallFailure]
    MODEL_INSTALL_FAILURE_DISK_FULL: _ClassVar[ModelInstallFailure]
    MODEL_INSTALL_FAILURE_NOT_WRITABLE: _ClassVar[ModelInstallFailure]
    MODEL_INSTALL_FAILURE_CONVERT: _ClassVar[ModelInstallFailure]
    MODEL_INSTALL_FAILURE_OTHER: _ClassVar[ModelInstallFailure]

class ArchiveLayout(int, metaclass=_enum_type_wrapper.EnumTypeWrapper):
    __slots__ = ()
    ARCHIVE_LAYOUT_UNSPECIFIED: _ClassVar[ArchiveLayout]
    ARCHIVE_LAYOUT_MULTIPART_WAV: _ClassVar[ArchiveLayout]
    ARCHIVE_LAYOUT_SEGMENTS: _ClassVar[ArchiveLayout]
PRIORITY_UNSPECIFIED: Priority
PRIORITY_INTERACTIVE: Priority
PRIORITY_BULK: Priority
PRIORITY_BACKFILL: Priority
CATALOG_PROFILE_UNSPECIFIED: CatalogProfile
CATALOG_PROFILE_SELF_HOSTED: CatalogProfile
CATALOG_PROFILE_HOSTED: CatalogProfile
ANALYSIS_SCORES_UNSPECIFIED: AnalysisScores
ANALYSIS_SCORES_NONE: AnalysisScores
ANALYSIS_SCORES_TOP: AnalysisScores
ANALYSIS_SCORES_ALL: AnalysisScores
ASR_FAMILY_UNSPECIFIED: AsrFamily
ASR_FAMILY_AUTO: AsrFamily
ASR_FAMILY_PARAKEET: AsrFamily
ASR_FAMILY_WHISPER: AsrFamily
ASR_FAMILY_EXTERNAL: AsrFamily
ON_UNSUPPORTED_UNSPECIFIED: OnUnsupported
ON_UNSUPPORTED_REROUTE: OnUnsupported
ON_UNSUPPORTED_FAIL: OnUnsupported
ASR_TASK_UNSPECIFIED: AsrTask
ASR_TASK_TRANSCRIBE: AsrTask
ASR_TASK_TRANSLATE: AsrTask
ASSEMBLY_MODE_UNSPECIFIED: AssemblyMode
ASSEMBLY_MODE_RAW: AssemblyMode
ASSEMBLY_MODE_ASSIGNED: AssemblyMode
PROGRESS_STAGE_UNSPECIFIED: ProgressStage
PROGRESS_STAGE_FETCH: ProgressStage
PROGRESS_STAGE_DECODE: ProgressStage
PROGRESS_STAGE_TRANSCRIBE: ProgressStage
PROGRESS_STAGE_DIARIZE: ProgressStage
PROGRESS_STAGE_ASSEMBLE: ProgressStage
PROGRESS_STAGE_ANALYSE: ProgressStage
ROOM_WAIT_UNSPECIFIED: RoomWait
ROOM_WAIT_LIVE_SESSION: RoomWait
ROOM_WAIT_OTHER_WORK: RoomWait
ROOM_WAIT_PLACE: RoomWait
ERROR_CODE_UNSPECIFIED: ErrorCode
ERROR_CODE_INVALID_ARGUMENT: ErrorCode
ERROR_CODE_DEADLINE_EXCEEDED: ErrorCode
ERROR_CODE_RESOURCE_EXHAUSTED: ErrorCode
ERROR_CODE_FAILED_PRECONDITION: ErrorCode
ERROR_CODE_INTERNAL: ErrorCode
ERROR_CODE_UNAVAILABLE: ErrorCode
ERROR_ACTION_UNSPECIFIED: ErrorAction
ERROR_ACTION_WAIT: ErrorAction
ERROR_ACTION_COUNTED_RETRY: ErrorAction
ERROR_ACTION_FINAL: ErrorAction
ERROR_REASON_UNSPECIFIED: ErrorReason
ERROR_REASON_QUEUE_FULL: ErrorReason
ERROR_REASON_AUDIO_BUDGET: ErrorReason
ERROR_REASON_DEVICE_BYTES: ErrorReason
ERROR_REASON_NOT_READY: ErrorReason
ERROR_REASON_DRAINING: ErrorReason
ERROR_REASON_UNKNOWN_FEATURE: ErrorReason
ERROR_REASON_MODEL_REVISION: ErrorReason
ERROR_REASON_MEDIA_UNREADABLE: ErrorReason
ERROR_REASON_NO_AUDIO_TRACK: ErrorReason
ERROR_REASON_DURATION_LIMIT: ErrorReason
ERROR_REASON_GPU_FAULT: ErrorReason
ERROR_REASON_MODEL_NOT_SERVED: ErrorReason
ERROR_REASON_MODEL_NOT_OFFERED: ErrorReason
ERROR_REASON_LICENCE_NOT_ACCEPTED: ErrorReason
ERROR_REASON_INSTALL_IN_PROGRESS: ErrorReason
ERROR_REASON_MODEL_IN_USE: ErrorReason
ERROR_REASON_MODEL_REQUIRED: ErrorReason
ERROR_REASON_MODEL_STORE_NOT_WRITABLE: ErrorReason
ERROR_REASON_MODEL_NOT_INSTALLED: ErrorReason
ERROR_REASON_PRECISION_UNSUPPORTED: ErrorReason
ERROR_REASON_EXCEEDS_VRAM_BUDGET: ErrorReason
ERROR_REASON_RESULT_TOO_LARGE: ErrorReason
ERROR_REASON_UNDECLARED_CLOCK: ErrorReason
ERROR_REASON_ROOM_WAIT_OVER: ErrorReason
ERROR_REASON_SOURCE_REFUSED: ErrorReason
ERROR_REASON_SOURCE_MISSING: ErrorReason
ERROR_REASON_DECODE_LIMIT: ErrorReason
ERROR_REASON_RESULTS_UNCOLLECTED: ErrorReason
ERROR_REASON_DEVICE_MEMORY_REFUSED: ErrorReason
ERROR_REASON_INVALID_REQUEST: ErrorReason
ERROR_REASON_ENGINE_SETUP: ErrorReason
ERROR_REASON_UNAVAILABLE: ErrorReason
ERROR_REASON_DEVICE_FAULT: ErrorReason
ERROR_REASON_DEADLINE_OVER: ErrorReason
ERROR_REASON_CANCELLED: ErrorReason
ERROR_REASON_INTERNAL: ErrorReason
ERROR_REASON_SCRATCH_FULL: ErrorReason
ERROR_REASON_PROMPT_TOO_LONG: ErrorReason
ERROR_REASON_NO_SPAN_MODEL: ErrorReason
ERROR_REASON_SPAN_OUTSIDE: ErrorReason
ERROR_REASON_AUDIO_TOO_SHORT: ErrorReason
ERROR_REASON_TOO_MANY_CHANNELS: ErrorReason
ERROR_REASON_LENGTH_UNKNOWN: ErrorReason
ERROR_REASON_FORMAT_UNSUPPORTED: ErrorReason
ERROR_REASON_MEDIA_PROTECTED: ErrorReason
ERROR_REASON_SPAN_SEARCH_LIMIT: ErrorReason
ERROR_REASON_NO_VIDEO_TRACK: ErrorReason
ERROR_REASON_REQUEST_TOO_LARGE: ErrorReason
ERROR_REASON_JOB_UNKNOWN: ErrorReason
ERROR_REASON_NOT_ALLOWED: ErrorReason
ERROR_REASON_DECODE_FAILED: ErrorReason
ERROR_REASON_TEXT_DOES_NOT_FIT: ErrorReason
ANALYSIS_SLOT_STATE_UNSPECIFIED: AnalysisSlotState
ANALYSIS_SLOT_STATE_DONE: AnalysisSlotState
ANALYSIS_SLOT_STATE_PARTIAL: AnalysisSlotState
ANALYSIS_SLOT_STATE_SKIPPED: AnalysisSlotState
ANALYSIS_SLOT_STATE_FAILED: AnalysisSlotState
AFFECT_UNSCORED_UNSPECIFIED: AffectUnscored
AFFECT_UNSCORED_NO_SPEECH: AffectUnscored
AFFECT_UNSCORED_TOO_SHORT: AffectUnscored
AFFECT_UNSCORED_NEVER_ALONE: AffectUnscored
TABLE_ENCODING_UNSPECIFIED: TableEncoding
TABLE_ENCODING_F32LE: TableEncoding
TABLE_ENCODING_F16LE: TableEncoding
SCORE_LABELS_UNSPECIFIED: ScoreLabels
SCORE_LABELS_SHOWN: ScoreLabels
EVENTS_FROM_SCORES_UNSPECIFIED: EventsFromScores
EVENTS_FROM_SCORES_NOT_REPRODUCIBLE: EventsFromScores
EVENTS_FROM_SCORES_WINDOW_RULE: EventsFromScores
TIMES_CLOCK_UNSPECIFIED: TimesClock
TIMES_CLOCK_FIRST_SAMPLE: TimesClock
TIMES_CLOCK_PLAYER: TimesClock
SKIP_REASON_UNSPECIFIED: SkipReason
SKIP_REASON_NO_WINDOWS: SkipReason
SKIP_REASON_TOO_SHORT: SkipReason
SKIP_REASON_OUT_OF_RANGE: SkipReason
REDACT_STYLE_UNSPECIFIED: RedactStyle
REDACT_STYLE_MUTE: RedactStyle
REDACT_STYLE_TONE: RedactStyle
MEDIA_STREAM_KIND_UNSPECIFIED: MediaStreamKind
MEDIA_STREAM_KIND_AUDIO: MediaStreamKind
MEDIA_STREAM_KIND_VIDEO: MediaStreamKind
MEDIA_STREAM_KIND_SUBTITLE: MediaStreamKind
RENDER_KIND_UNSPECIFIED: RenderKind
RENDER_KIND_PLAYBACK_AAC: RenderKind
RENDER_KIND_WAV_16K_MONO: RenderKind
RENDER_KIND_AUDIO_EXPORT: RenderKind
RENDER_KIND_SUBTITLE_MUX: RenderKind
AUDIO_EXPORT_FORMAT_UNSPECIFIED: AudioExportFormat
AUDIO_EXPORT_FORMAT_MP3: AudioExportFormat
AUDIO_EXPORT_FORMAT_WAV: AudioExportFormat
AUDIO_EXPORT_FORMAT_ORIGINAL: AudioExportFormat
AUDIO_EXPORT_FORMAT_FLAC: AudioExportFormat
SUBTITLE_CONTAINER_UNSPECIFIED: SubtitleContainer
SUBTITLE_CONTAINER_MP4: SubtitleContainer
SUBTITLE_CONTAINER_MKV: SubtitleContainer
RENDER_WARNING_CODE_UNSPECIFIED: RenderWarningCode
RENDER_WARNING_CODE_GAIN_LIMITED: RenderWarningCode
RENDER_WARNING_CODE_GAIN_SPANS_JOINED: RenderWarningCode
FIND_SPANS_UNSPECIFIED: FindSpans
FIND_SPANS_AUTO: FindSpans
FIND_SPANS_ON: FindSpans
FIND_SPANS_OFF: FindSpans
AUDIO_PART_UNSPECIFIED: AudioPart
AUDIO_PART_TARGET: AudioPart
AUDIO_PART_RESIDUAL: AudioPart
MODEL_SET_STATE_UNSPECIFIED: ModelSetState
MODEL_SET_STATE_NOT_INSTALLED: ModelSetState
MODEL_SET_STATE_INSTALLED: ModelSetState
MODEL_SET_STATE_STALE: ModelSetState
MODEL_SET_STATE_FAILED: ModelSetState
MODEL_PRECISION_UNSPECIFIED: ModelPrecision
MODEL_PRECISION_FP16: ModelPrecision
MODEL_PRECISION_INT8: ModelPrecision
MODEL_PRECISION_FP32: ModelPrecision
MODEL_INSTALL_PHASE_UNSPECIFIED: ModelInstallPhase
MODEL_INSTALL_PHASE_PULLING: ModelInstallPhase
MODEL_INSTALL_PHASE_CONVERTING: ModelInstallPhase
MODEL_INSTALL_PHASE_EXPORTING: ModelInstallPhase
MODEL_INSTALL_PHASE_VERIFYING: ModelInstallPhase
MODEL_INSTALL_PHASE_INSTALLED: ModelInstallPhase
MODEL_INSTALL_PHASE_FAILED: ModelInstallPhase
MODEL_INSTALL_PHASE_CANCELLED: ModelInstallPhase
MODEL_INSTALL_FAILURE_UNSPECIFIED: ModelInstallFailure
MODEL_INSTALL_FAILURE_DOWNLOAD: ModelInstallFailure
MODEL_INSTALL_FAILURE_MISMATCH: ModelInstallFailure
MODEL_INSTALL_FAILURE_LICENCE: ModelInstallFailure
MODEL_INSTALL_FAILURE_DISK_FULL: ModelInstallFailure
MODEL_INSTALL_FAILURE_NOT_WRITABLE: ModelInstallFailure
MODEL_INSTALL_FAILURE_CONVERT: ModelInstallFailure
MODEL_INSTALL_FAILURE_OTHER: ModelInstallFailure
ARCHIVE_LAYOUT_UNSPECIFIED: ArchiveLayout
ARCHIVE_LAYOUT_MULTIPART_WAV: ArchiveLayout
ARCHIVE_LAYOUT_SEGMENTS: ArchiveLayout

class S3Object(_message.Message):
    __slots__ = ("bucket", "key", "version_id")
    BUCKET_FIELD_NUMBER: _ClassVar[int]
    KEY_FIELD_NUMBER: _ClassVar[int]
    VERSION_ID_FIELD_NUMBER: _ClassVar[int]
    bucket: str
    key: str
    version_id: str
    def __init__(self, bucket: _Optional[str] = ..., key: _Optional[str] = ..., version_id: _Optional[str] = ...) -> None: ...

class Source(_message.Message):
    __slots__ = ("s3", "scratch_path", "presigned_url", "reduced_to_hz")
    S3_FIELD_NUMBER: _ClassVar[int]
    SCRATCH_PATH_FIELD_NUMBER: _ClassVar[int]
    PRESIGNED_URL_FIELD_NUMBER: _ClassVar[int]
    REDUCED_TO_HZ_FIELD_NUMBER: _ClassVar[int]
    s3: S3Object
    scratch_path: str
    presigned_url: str
    reduced_to_hz: int
    def __init__(self, s3: _Optional[_Union[S3Object, _Mapping]] = ..., scratch_path: _Optional[str] = ..., presigned_url: _Optional[str] = ..., reduced_to_hz: _Optional[int] = ...) -> None: ...

class TimeSpan(_message.Message):
    __slots__ = ("start_s", "end_s")
    START_S_FIELD_NUMBER: _ClassVar[int]
    END_S_FIELD_NUMBER: _ClassVar[int]
    start_s: float
    end_s: float
    def __init__(self, start_s: _Optional[float] = ..., end_s: _Optional[float] = ...) -> None: ...

class SubmitRequest(_message.Message):
    __slots__ = ("job_id", "file_ref", "source", "audio_stream_index", "declared_duration_s", "asr", "diarization", "assembly", "priority", "fairness_key", "deadline_s", "required_features", "return_waveform", "catalog_profile", "analysis", "hold_until_collected")
    JOB_ID_FIELD_NUMBER: _ClassVar[int]
    FILE_REF_FIELD_NUMBER: _ClassVar[int]
    SOURCE_FIELD_NUMBER: _ClassVar[int]
    AUDIO_STREAM_INDEX_FIELD_NUMBER: _ClassVar[int]
    DECLARED_DURATION_S_FIELD_NUMBER: _ClassVar[int]
    ASR_FIELD_NUMBER: _ClassVar[int]
    DIARIZATION_FIELD_NUMBER: _ClassVar[int]
    ASSEMBLY_FIELD_NUMBER: _ClassVar[int]
    PRIORITY_FIELD_NUMBER: _ClassVar[int]
    FAIRNESS_KEY_FIELD_NUMBER: _ClassVar[int]
    DEADLINE_S_FIELD_NUMBER: _ClassVar[int]
    REQUIRED_FEATURES_FIELD_NUMBER: _ClassVar[int]
    RETURN_WAVEFORM_FIELD_NUMBER: _ClassVar[int]
    CATALOG_PROFILE_FIELD_NUMBER: _ClassVar[int]
    ANALYSIS_FIELD_NUMBER: _ClassVar[int]
    HOLD_UNTIL_COLLECTED_FIELD_NUMBER: _ClassVar[int]
    job_id: str
    file_ref: str
    source: Source
    audio_stream_index: int
    declared_duration_s: float
    asr: AsrOptions
    diarization: DiarizationOptions
    assembly: AssemblyOptions
    priority: Priority
    fairness_key: bytes
    deadline_s: int
    required_features: _containers.RepeatedScalarFieldContainer[str]
    return_waveform: bool
    catalog_profile: CatalogProfile
    analysis: AnalysisOptions
    hold_until_collected: bool
    def __init__(self, job_id: _Optional[str] = ..., file_ref: _Optional[str] = ..., source: _Optional[_Union[Source, _Mapping]] = ..., audio_stream_index: _Optional[int] = ..., declared_duration_s: _Optional[float] = ..., asr: _Optional[_Union[AsrOptions, _Mapping]] = ..., diarization: _Optional[_Union[DiarizationOptions, _Mapping]] = ..., assembly: _Optional[_Union[AssemblyOptions, _Mapping]] = ..., priority: _Optional[_Union[Priority, str]] = ..., fairness_key: _Optional[bytes] = ..., deadline_s: _Optional[int] = ..., required_features: _Optional[_Iterable[str]] = ..., return_waveform: _Optional[bool] = ..., catalog_profile: _Optional[_Union[CatalogProfile, str]] = ..., analysis: _Optional[_Union[AnalysisOptions, _Mapping]] = ..., hold_until_collected: _Optional[bool] = ...) -> None: ...

class AnalysisOptions(_message.Message):
    __slots__ = ("events", "affect", "quality", "language", "audio_embed", "sound_spans", "windows", "sound_prompts", "event_thresholds", "scores", "top_k", "delivery", "embeddings_f16", "grace_s", "voice_report", "event_threshold", "noise")
    EVENTS_FIELD_NUMBER: _ClassVar[int]
    AFFECT_FIELD_NUMBER: _ClassVar[int]
    QUALITY_FIELD_NUMBER: _ClassVar[int]
    LANGUAGE_FIELD_NUMBER: _ClassVar[int]
    AUDIO_EMBED_FIELD_NUMBER: _ClassVar[int]
    SOUND_SPANS_FIELD_NUMBER: _ClassVar[int]
    WINDOWS_FIELD_NUMBER: _ClassVar[int]
    SOUND_PROMPTS_FIELD_NUMBER: _ClassVar[int]
    EVENT_THRESHOLDS_FIELD_NUMBER: _ClassVar[int]
    SCORES_FIELD_NUMBER: _ClassVar[int]
    TOP_K_FIELD_NUMBER: _ClassVar[int]
    DELIVERY_FIELD_NUMBER: _ClassVar[int]
    EMBEDDINGS_F16_FIELD_NUMBER: _ClassVar[int]
    GRACE_S_FIELD_NUMBER: _ClassVar[int]
    VOICE_REPORT_FIELD_NUMBER: _ClassVar[int]
    EVENT_THRESHOLD_FIELD_NUMBER: _ClassVar[int]
    NOISE_FIELD_NUMBER: _ClassVar[int]
    events: str
    affect: str
    quality: str
    language: str
    audio_embed: str
    sound_spans: str
    windows: _containers.RepeatedCompositeFieldContainer[AnalysisWindow]
    sound_prompts: _containers.RepeatedScalarFieldContainer[str]
    event_thresholds: _containers.RepeatedCompositeFieldContainer[LabelThreshold]
    scores: AnalysisScores
    top_k: int
    delivery: bool
    embeddings_f16: bool
    grace_s: int
    voice_report: bool
    event_threshold: float
    noise: bool
    def __init__(self, events: _Optional[str] = ..., affect: _Optional[str] = ..., quality: _Optional[str] = ..., language: _Optional[str] = ..., audio_embed: _Optional[str] = ..., sound_spans: _Optional[str] = ..., windows: _Optional[_Iterable[_Union[AnalysisWindow, _Mapping]]] = ..., sound_prompts: _Optional[_Iterable[str]] = ..., event_thresholds: _Optional[_Iterable[_Union[LabelThreshold, _Mapping]]] = ..., scores: _Optional[_Union[AnalysisScores, str]] = ..., top_k: _Optional[int] = ..., delivery: _Optional[bool] = ..., embeddings_f16: _Optional[bool] = ..., grace_s: _Optional[int] = ..., voice_report: _Optional[bool] = ..., event_threshold: _Optional[float] = ..., noise: _Optional[bool] = ...) -> None: ...

class AnalysisWindow(_message.Message):
    __slots__ = ("id", "start_s", "end_s", "speaker", "slots")
    ID_FIELD_NUMBER: _ClassVar[int]
    START_S_FIELD_NUMBER: _ClassVar[int]
    END_S_FIELD_NUMBER: _ClassVar[int]
    SPEAKER_FIELD_NUMBER: _ClassVar[int]
    SLOTS_FIELD_NUMBER: _ClassVar[int]
    id: str
    start_s: float
    end_s: float
    speaker: str
    slots: _containers.RepeatedScalarFieldContainer[str]
    def __init__(self, id: _Optional[str] = ..., start_s: _Optional[float] = ..., end_s: _Optional[float] = ..., speaker: _Optional[str] = ..., slots: _Optional[_Iterable[str]] = ...) -> None: ...

class LabelThreshold(_message.Message):
    __slots__ = ("label", "threshold")
    LABEL_FIELD_NUMBER: _ClassVar[int]
    THRESHOLD_FIELD_NUMBER: _ClassVar[int]
    label: str
    threshold: float
    def __init__(self, label: _Optional[str] = ..., threshold: _Optional[float] = ...) -> None: ...

class AsrOptions(_message.Message):
    __slots__ = ("family", "model", "on_unsupported", "language", "task", "beam", "batch_class_cap", "vad", "hotwords", "initial_prompt", "hallucination_silence_threshold", "repetition_penalty", "word_timestamps", "align_languages", "whisper_model", "deployment_choice")
    FAMILY_FIELD_NUMBER: _ClassVar[int]
    MODEL_FIELD_NUMBER: _ClassVar[int]
    ON_UNSUPPORTED_FIELD_NUMBER: _ClassVar[int]
    LANGUAGE_FIELD_NUMBER: _ClassVar[int]
    TASK_FIELD_NUMBER: _ClassVar[int]
    BEAM_FIELD_NUMBER: _ClassVar[int]
    BATCH_CLASS_CAP_FIELD_NUMBER: _ClassVar[int]
    VAD_FIELD_NUMBER: _ClassVar[int]
    HOTWORDS_FIELD_NUMBER: _ClassVar[int]
    INITIAL_PROMPT_FIELD_NUMBER: _ClassVar[int]
    HALLUCINATION_SILENCE_THRESHOLD_FIELD_NUMBER: _ClassVar[int]
    REPETITION_PENALTY_FIELD_NUMBER: _ClassVar[int]
    WORD_TIMESTAMPS_FIELD_NUMBER: _ClassVar[int]
    ALIGN_LANGUAGES_FIELD_NUMBER: _ClassVar[int]
    WHISPER_MODEL_FIELD_NUMBER: _ClassVar[int]
    DEPLOYMENT_CHOICE_FIELD_NUMBER: _ClassVar[int]
    family: AsrFamily
    model: str
    on_unsupported: OnUnsupported
    language: str
    task: AsrTask
    beam: int
    batch_class_cap: int
    vad: Vad
    hotwords: _containers.RepeatedScalarFieldContainer[str]
    initial_prompt: str
    hallucination_silence_threshold: float
    repetition_penalty: float
    word_timestamps: bool
    align_languages: _containers.RepeatedScalarFieldContainer[str]
    whisper_model: str
    deployment_choice: bool
    def __init__(self, family: _Optional[_Union[AsrFamily, str]] = ..., model: _Optional[str] = ..., on_unsupported: _Optional[_Union[OnUnsupported, str]] = ..., language: _Optional[str] = ..., task: _Optional[_Union[AsrTask, str]] = ..., beam: _Optional[int] = ..., batch_class_cap: _Optional[int] = ..., vad: _Optional[_Union[Vad, _Mapping]] = ..., hotwords: _Optional[_Iterable[str]] = ..., initial_prompt: _Optional[str] = ..., hallucination_silence_threshold: _Optional[float] = ..., repetition_penalty: _Optional[float] = ..., word_timestamps: _Optional[bool] = ..., align_languages: _Optional[_Iterable[str]] = ..., whisper_model: _Optional[str] = ..., deployment_choice: _Optional[bool] = ...) -> None: ...

class Vad(_message.Message):
    __slots__ = ("enabled", "onset", "offset", "min_silence_ms", "min_speech_ms", "speech_pad_ms")
    ENABLED_FIELD_NUMBER: _ClassVar[int]
    ONSET_FIELD_NUMBER: _ClassVar[int]
    OFFSET_FIELD_NUMBER: _ClassVar[int]
    MIN_SILENCE_MS_FIELD_NUMBER: _ClassVar[int]
    MIN_SPEECH_MS_FIELD_NUMBER: _ClassVar[int]
    SPEECH_PAD_MS_FIELD_NUMBER: _ClassVar[int]
    enabled: bool
    onset: float
    offset: float
    min_silence_ms: int
    min_speech_ms: int
    speech_pad_ms: int
    def __init__(self, enabled: _Optional[bool] = ..., onset: _Optional[float] = ..., offset: _Optional[float] = ..., min_silence_ms: _Optional[int] = ..., min_speech_ms: _Optional[int] = ..., speech_pad_ms: _Optional[int] = ...) -> None: ...

class DiarizationOptions(_message.Message):
    __slots__ = ("enabled", "return_centroids", "request_gender", "detect_overlap", "overlap_min_duration_s")
    ENABLED_FIELD_NUMBER: _ClassVar[int]
    RETURN_CENTROIDS_FIELD_NUMBER: _ClassVar[int]
    REQUEST_GENDER_FIELD_NUMBER: _ClassVar[int]
    DETECT_OVERLAP_FIELD_NUMBER: _ClassVar[int]
    OVERLAP_MIN_DURATION_S_FIELD_NUMBER: _ClassVar[int]
    enabled: bool
    return_centroids: bool
    request_gender: bool
    detect_overlap: bool
    overlap_min_duration_s: float
    def __init__(self, enabled: _Optional[bool] = ..., return_centroids: _Optional[bool] = ..., request_gender: _Optional[bool] = ..., detect_overlap: _Optional[bool] = ..., overlap_min_duration_s: _Optional[float] = ...) -> None: ...

class AssemblyOptions(_message.Message):
    __slots__ = ("mode", "boundary", "deduplicate", "smoothing", "drop_fillers")
    MODE_FIELD_NUMBER: _ClassVar[int]
    BOUNDARY_FIELD_NUMBER: _ClassVar[int]
    DEDUPLICATE_FIELD_NUMBER: _ClassVar[int]
    SMOOTHING_FIELD_NUMBER: _ClassVar[int]
    DROP_FILLERS_FIELD_NUMBER: _ClassVar[int]
    mode: AssemblyMode
    boundary: BoundaryOptions
    deduplicate: bool
    smoothing: SmoothingOptions
    drop_fillers: bool
    def __init__(self, mode: _Optional[_Union[AssemblyMode, str]] = ..., boundary: _Optional[_Union[BoundaryOptions, _Mapping]] = ..., deduplicate: _Optional[bool] = ..., smoothing: _Optional[_Union[SmoothingOptions, _Mapping]] = ..., drop_fillers: _Optional[bool] = ...) -> None: ...

class SmoothingOptions(_message.Message):
    __slots__ = ("enabled", "max_island_words", "max_island_duration_s", "min_flank_words", "min_silent_gap_s", "margin_threshold")
    ENABLED_FIELD_NUMBER: _ClassVar[int]
    MAX_ISLAND_WORDS_FIELD_NUMBER: _ClassVar[int]
    MAX_ISLAND_DURATION_S_FIELD_NUMBER: _ClassVar[int]
    MIN_FLANK_WORDS_FIELD_NUMBER: _ClassVar[int]
    MIN_SILENT_GAP_S_FIELD_NUMBER: _ClassVar[int]
    MARGIN_THRESHOLD_FIELD_NUMBER: _ClassVar[int]
    enabled: bool
    max_island_words: int
    max_island_duration_s: float
    min_flank_words: int
    min_silent_gap_s: float
    margin_threshold: float
    def __init__(self, enabled: _Optional[bool] = ..., max_island_words: _Optional[int] = ..., max_island_duration_s: _Optional[float] = ..., min_flank_words: _Optional[int] = ..., min_silent_gap_s: _Optional[float] = ..., margin_threshold: _Optional[float] = ...) -> None: ...

class BoundaryOptions(_message.Message):
    __slots__ = ("acoustic_recheck_enabled", "acoustic_cosine_margin", "acoustic_max_word_dur_s")
    ACOUSTIC_RECHECK_ENABLED_FIELD_NUMBER: _ClassVar[int]
    ACOUSTIC_COSINE_MARGIN_FIELD_NUMBER: _ClassVar[int]
    ACOUSTIC_MAX_WORD_DUR_S_FIELD_NUMBER: _ClassVar[int]
    acoustic_recheck_enabled: bool
    acoustic_cosine_margin: float
    acoustic_max_word_dur_s: float
    def __init__(self, acoustic_recheck_enabled: _Optional[bool] = ..., acoustic_cosine_margin: _Optional[float] = ..., acoustic_max_word_dur_s: _Optional[float] = ...) -> None: ...

class JobEvent(_message.Message):
    __slots__ = ("accepted", "progress", "result", "result_chunk", "error", "cancelled", "analysis_part")
    ACCEPTED_FIELD_NUMBER: _ClassVar[int]
    PROGRESS_FIELD_NUMBER: _ClassVar[int]
    RESULT_FIELD_NUMBER: _ClassVar[int]
    RESULT_CHUNK_FIELD_NUMBER: _ClassVar[int]
    ERROR_FIELD_NUMBER: _ClassVar[int]
    CANCELLED_FIELD_NUMBER: _ClassVar[int]
    ANALYSIS_PART_FIELD_NUMBER: _ClassVar[int]
    accepted: Accepted
    progress: Progress
    result: JobResult
    result_chunk: ResultChunk
    error: JobError
    cancelled: Cancelled
    analysis_part: AnalysisPart
    def __init__(self, accepted: _Optional[_Union[Accepted, _Mapping]] = ..., progress: _Optional[_Union[Progress, _Mapping]] = ..., result: _Optional[_Union[JobResult, _Mapping]] = ..., result_chunk: _Optional[_Union[ResultChunk, _Mapping]] = ..., error: _Optional[_Union[JobError, _Mapping]] = ..., cancelled: _Optional[_Union[Cancelled, _Mapping]] = ..., analysis_part: _Optional[_Union[AnalysisPart, _Mapping]] = ...) -> None: ...

class AnalysisPart(_message.Message):
    __slots__ = ("slot", "events", "turns", "quality", "languages")
    SLOT_FIELD_NUMBER: _ClassVar[int]
    EVENTS_FIELD_NUMBER: _ClassVar[int]
    TURNS_FIELD_NUMBER: _ClassVar[int]
    QUALITY_FIELD_NUMBER: _ClassVar[int]
    LANGUAGES_FIELD_NUMBER: _ClassVar[int]
    slot: AnalysisSlotReport
    events: _containers.RepeatedCompositeFieldContainer[SoundEvent]
    turns: _containers.RepeatedCompositeFieldContainer[TurnVoice]
    quality: _containers.RepeatedCompositeFieldContainer[QualityWindow]
    languages: _containers.RepeatedCompositeFieldContainer[LanguageWindow]
    def __init__(self, slot: _Optional[_Union[AnalysisSlotReport, _Mapping]] = ..., events: _Optional[_Iterable[_Union[SoundEvent, _Mapping]]] = ..., turns: _Optional[_Iterable[_Union[TurnVoice, _Mapping]]] = ..., quality: _Optional[_Iterable[_Union[QualityWindow, _Mapping]]] = ..., languages: _Optional[_Iterable[_Union[LanguageWindow, _Mapping]]] = ...) -> None: ...

class SubmitResponse(_message.Message):
    __slots__ = ("event",)
    EVENT_FIELD_NUMBER: _ClassVar[int]
    event: JobEvent
    def __init__(self, event: _Optional[_Union[JobEvent, _Mapping]] = ...) -> None: ...

class GetResponse(_message.Message):
    __slots__ = ("event",)
    EVENT_FIELD_NUMBER: _ClassVar[int]
    event: JobEvent
    def __init__(self, event: _Optional[_Union[JobEvent, _Mapping]] = ...) -> None: ...

class RedactResponse(_message.Message):
    __slots__ = ("data", "last", "bytes", "sha256")
    DATA_FIELD_NUMBER: _ClassVar[int]
    LAST_FIELD_NUMBER: _ClassVar[int]
    BYTES_FIELD_NUMBER: _ClassVar[int]
    SHA256_FIELD_NUMBER: _ClassVar[int]
    data: bytes
    last: bool
    bytes: int
    sha256: str
    def __init__(self, data: _Optional[bytes] = ..., last: _Optional[bool] = ..., bytes: _Optional[int] = ..., sha256: _Optional[str] = ...) -> None: ...

class Accepted(_message.Message):
    __slots__ = ("queue_position", "reattached")
    QUEUE_POSITION_FIELD_NUMBER: _ClassVar[int]
    REATTACHED_FIELD_NUMBER: _ClassVar[int]
    queue_position: int
    reattached: bool
    def __init__(self, queue_position: _Optional[int] = ..., reattached: _Optional[bool] = ...) -> None: ...

class Progress(_message.Message):
    __slots__ = ("stage", "fraction", "waiting")
    STAGE_FIELD_NUMBER: _ClassVar[int]
    FRACTION_FIELD_NUMBER: _ClassVar[int]
    WAITING_FIELD_NUMBER: _ClassVar[int]
    stage: ProgressStage
    fraction: float
    waiting: RoomWait
    def __init__(self, stage: _Optional[_Union[ProgressStage, str]] = ..., fraction: _Optional[float] = ..., waiting: _Optional[_Union[RoomWait, str]] = ...) -> None: ...

class ResultChunk(_message.Message):
    __slots__ = ("seq", "last", "data")
    SEQ_FIELD_NUMBER: _ClassVar[int]
    LAST_FIELD_NUMBER: _ClassVar[int]
    DATA_FIELD_NUMBER: _ClassVar[int]
    seq: int
    last: bool
    data: bytes
    def __init__(self, seq: _Optional[int] = ..., last: _Optional[bool] = ..., data: _Optional[bytes] = ...) -> None: ...

class JobError(_message.Message):
    __slots__ = ("code", "retryable", "message", "retry_after_ms", "reason", "action")
    CODE_FIELD_NUMBER: _ClassVar[int]
    RETRYABLE_FIELD_NUMBER: _ClassVar[int]
    MESSAGE_FIELD_NUMBER: _ClassVar[int]
    RETRY_AFTER_MS_FIELD_NUMBER: _ClassVar[int]
    REASON_FIELD_NUMBER: _ClassVar[int]
    ACTION_FIELD_NUMBER: _ClassVar[int]
    code: ErrorCode
    retryable: bool
    message: str
    retry_after_ms: int
    reason: ErrorReason
    action: ErrorAction
    def __init__(self, code: _Optional[_Union[ErrorCode, str]] = ..., retryable: _Optional[bool] = ..., message: _Optional[str] = ..., retry_after_ms: _Optional[int] = ..., reason: _Optional[_Union[ErrorReason, str]] = ..., action: _Optional[_Union[ErrorAction, str]] = ...) -> None: ...

class Cancelled(_message.Message):
    __slots__ = ()
    def __init__(self) -> None: ...

class JobResult(_message.Message):
    __slots__ = ("language", "segments", "diarize_records", "overlap", "centroids", "centroids_normalised", "speaker_gender", "provenance", "stage_timings", "waveform", "assigned_segments", "audio_duration_s", "analysis", "skipped_capabilities")
    class SpeakerGenderEntry(_message.Message):
        __slots__ = ("key", "value")
        KEY_FIELD_NUMBER: _ClassVar[int]
        VALUE_FIELD_NUMBER: _ClassVar[int]
        key: str
        value: Gender
        def __init__(self, key: _Optional[str] = ..., value: _Optional[_Union[Gender, _Mapping]] = ...) -> None: ...
    class WaveformEntry(_message.Message):
        __slots__ = ("key", "value")
        KEY_FIELD_NUMBER: _ClassVar[int]
        VALUE_FIELD_NUMBER: _ClassVar[int]
        key: str
        value: WaveformResolution
        def __init__(self, key: _Optional[str] = ..., value: _Optional[_Union[WaveformResolution, _Mapping]] = ...) -> None: ...
    LANGUAGE_FIELD_NUMBER: _ClassVar[int]
    SEGMENTS_FIELD_NUMBER: _ClassVar[int]
    DIARIZE_RECORDS_FIELD_NUMBER: _ClassVar[int]
    OVERLAP_FIELD_NUMBER: _ClassVar[int]
    CENTROIDS_FIELD_NUMBER: _ClassVar[int]
    CENTROIDS_NORMALISED_FIELD_NUMBER: _ClassVar[int]
    SPEAKER_GENDER_FIELD_NUMBER: _ClassVar[int]
    PROVENANCE_FIELD_NUMBER: _ClassVar[int]
    STAGE_TIMINGS_FIELD_NUMBER: _ClassVar[int]
    WAVEFORM_FIELD_NUMBER: _ClassVar[int]
    ASSIGNED_SEGMENTS_FIELD_NUMBER: _ClassVar[int]
    AUDIO_DURATION_S_FIELD_NUMBER: _ClassVar[int]
    ANALYSIS_FIELD_NUMBER: _ClassVar[int]
    SKIPPED_CAPABILITIES_FIELD_NUMBER: _ClassVar[int]
    language: str
    segments: _containers.RepeatedCompositeFieldContainer[Segment]
    diarize_records: _containers.RepeatedCompositeFieldContainer[DiarizeRecord]
    overlap: Overlap
    centroids: _containers.RepeatedCompositeFieldContainer[Centroid]
    centroids_normalised: bool
    speaker_gender: _containers.MessageMap[str, Gender]
    provenance: Provenance
    stage_timings: StageTimings
    waveform: _containers.MessageMap[str, WaveformResolution]
    assigned_segments: _containers.RepeatedCompositeFieldContainer[AssignedSegment]
    audio_duration_s: float
    analysis: Analysis
    skipped_capabilities: _containers.RepeatedCompositeFieldContainer[CapabilitySkip]
    def __init__(self, language: _Optional[str] = ..., segments: _Optional[_Iterable[_Union[Segment, _Mapping]]] = ..., diarize_records: _Optional[_Iterable[_Union[DiarizeRecord, _Mapping]]] = ..., overlap: _Optional[_Union[Overlap, _Mapping]] = ..., centroids: _Optional[_Iterable[_Union[Centroid, _Mapping]]] = ..., centroids_normalised: _Optional[bool] = ..., speaker_gender: _Optional[_Mapping[str, Gender]] = ..., provenance: _Optional[_Union[Provenance, _Mapping]] = ..., stage_timings: _Optional[_Union[StageTimings, _Mapping]] = ..., waveform: _Optional[_Mapping[str, WaveformResolution]] = ..., assigned_segments: _Optional[_Iterable[_Union[AssignedSegment, _Mapping]]] = ..., audio_duration_s: _Optional[float] = ..., analysis: _Optional[_Union[Analysis, _Mapping]] = ..., skipped_capabilities: _Optional[_Iterable[_Union[CapabilitySkip, _Mapping]]] = ...) -> None: ...

class CapabilitySkip(_message.Message):
    __slots__ = ("capability", "reason", "message")
    CAPABILITY_FIELD_NUMBER: _ClassVar[int]
    REASON_FIELD_NUMBER: _ClassVar[int]
    MESSAGE_FIELD_NUMBER: _ClassVar[int]
    capability: str
    reason: str
    message: str
    def __init__(self, capability: _Optional[str] = ..., reason: _Optional[str] = ..., message: _Optional[str] = ...) -> None: ...

class Analysis(_message.Message):
    __slots__ = ("slots", "events", "turns", "quality", "languages", "scores", "embeddings", "sound_spans", "noise", "loud_sounds")
    SLOTS_FIELD_NUMBER: _ClassVar[int]
    EVENTS_FIELD_NUMBER: _ClassVar[int]
    TURNS_FIELD_NUMBER: _ClassVar[int]
    QUALITY_FIELD_NUMBER: _ClassVar[int]
    LANGUAGES_FIELD_NUMBER: _ClassVar[int]
    SCORES_FIELD_NUMBER: _ClassVar[int]
    EMBEDDINGS_FIELD_NUMBER: _ClassVar[int]
    SOUND_SPANS_FIELD_NUMBER: _ClassVar[int]
    NOISE_FIELD_NUMBER: _ClassVar[int]
    LOUD_SOUNDS_FIELD_NUMBER: _ClassVar[int]
    slots: _containers.RepeatedCompositeFieldContainer[AnalysisSlotReport]
    events: _containers.RepeatedCompositeFieldContainer[SoundEvent]
    turns: _containers.RepeatedCompositeFieldContainer[TurnVoice]
    quality: _containers.RepeatedCompositeFieldContainer[QualityWindow]
    languages: _containers.RepeatedCompositeFieldContainer[LanguageWindow]
    scores: _containers.RepeatedCompositeFieldContainer[ScoreTable]
    embeddings: _containers.RepeatedCompositeFieldContainer[EmbeddingTable]
    sound_spans: _containers.RepeatedCompositeFieldContainer[SoundEvent]
    noise: NoiseReport
    loud_sounds: _containers.RepeatedCompositeFieldContainer[SoundEvent]
    def __init__(self, slots: _Optional[_Iterable[_Union[AnalysisSlotReport, _Mapping]]] = ..., events: _Optional[_Iterable[_Union[SoundEvent, _Mapping]]] = ..., turns: _Optional[_Iterable[_Union[TurnVoice, _Mapping]]] = ..., quality: _Optional[_Iterable[_Union[QualityWindow, _Mapping]]] = ..., languages: _Optional[_Iterable[_Union[LanguageWindow, _Mapping]]] = ..., scores: _Optional[_Iterable[_Union[ScoreTable, _Mapping]]] = ..., embeddings: _Optional[_Iterable[_Union[EmbeddingTable, _Mapping]]] = ..., sound_spans: _Optional[_Iterable[_Union[SoundEvent, _Mapping]]] = ..., noise: _Optional[_Union[NoiseReport, _Mapping]] = ..., loud_sounds: _Optional[_Iterable[_Union[SoundEvent, _Mapping]]] = ...) -> None: ...

class NoiseReport(_message.Message):
    __slots__ = ("background_db", "speech_over_noise_db", "pauses_muted", "windows")
    BACKGROUND_DB_FIELD_NUMBER: _ClassVar[int]
    SPEECH_OVER_NOISE_DB_FIELD_NUMBER: _ClassVar[int]
    PAUSES_MUTED_FIELD_NUMBER: _ClassVar[int]
    WINDOWS_FIELD_NUMBER: _ClassVar[int]
    background_db: float
    speech_over_noise_db: float
    pauses_muted: bool
    windows: _containers.RepeatedCompositeFieldContainer[NoiseWindow]
    def __init__(self, background_db: _Optional[float] = ..., speech_over_noise_db: _Optional[float] = ..., pauses_muted: _Optional[bool] = ..., windows: _Optional[_Iterable[_Union[NoiseWindow, _Mapping]]] = ...) -> None: ...

class NoiseWindow(_message.Message):
    __slots__ = ("start_s", "end_s", "background_db")
    START_S_FIELD_NUMBER: _ClassVar[int]
    END_S_FIELD_NUMBER: _ClassVar[int]
    BACKGROUND_DB_FIELD_NUMBER: _ClassVar[int]
    start_s: float
    end_s: float
    background_db: float
    def __init__(self, start_s: _Optional[float] = ..., end_s: _Optional[float] = ..., background_db: _Optional[float] = ...) -> None: ...

class FailedWindow(_message.Message):
    __slots__ = ("id", "start_s", "end_s", "reason")
    ID_FIELD_NUMBER: _ClassVar[int]
    START_S_FIELD_NUMBER: _ClassVar[int]
    END_S_FIELD_NUMBER: _ClassVar[int]
    REASON_FIELD_NUMBER: _ClassVar[int]
    id: str
    start_s: float
    end_s: float
    reason: str
    def __init__(self, id: _Optional[str] = ..., start_s: _Optional[float] = ..., end_s: _Optional[float] = ..., reason: _Optional[str] = ...) -> None: ...

class AnalysisSlotReport(_message.Message):
    __slots__ = ("slot", "state", "reason", "message", "model", "windows", "windows_failed", "seconds", "transfer", "failed_windows", "windows_silent", "silent_windows", "band_limited")
    SLOT_FIELD_NUMBER: _ClassVar[int]
    STATE_FIELD_NUMBER: _ClassVar[int]
    REASON_FIELD_NUMBER: _ClassVar[int]
    MESSAGE_FIELD_NUMBER: _ClassVar[int]
    MODEL_FIELD_NUMBER: _ClassVar[int]
    WINDOWS_FIELD_NUMBER: _ClassVar[int]
    WINDOWS_FAILED_FIELD_NUMBER: _ClassVar[int]
    SECONDS_FIELD_NUMBER: _ClassVar[int]
    TRANSFER_FIELD_NUMBER: _ClassVar[int]
    FAILED_WINDOWS_FIELD_NUMBER: _ClassVar[int]
    WINDOWS_SILENT_FIELD_NUMBER: _ClassVar[int]
    SILENT_WINDOWS_FIELD_NUMBER: _ClassVar[int]
    BAND_LIMITED_FIELD_NUMBER: _ClassVar[int]
    slot: str
    state: AnalysisSlotState
    reason: str
    message: str
    model: AnalysisModel
    windows: int
    windows_failed: int
    seconds: float
    transfer: Transfer
    failed_windows: _containers.RepeatedCompositeFieldContainer[FailedWindow]
    windows_silent: int
    silent_windows: _containers.RepeatedCompositeFieldContainer[AnalysisWindow]
    band_limited: bool
    def __init__(self, slot: _Optional[str] = ..., state: _Optional[_Union[AnalysisSlotState, str]] = ..., reason: _Optional[str] = ..., message: _Optional[str] = ..., model: _Optional[_Union[AnalysisModel, _Mapping]] = ..., windows: _Optional[int] = ..., windows_failed: _Optional[int] = ..., seconds: _Optional[float] = ..., transfer: _Optional[_Union[Transfer, _Mapping]] = ..., failed_windows: _Optional[_Iterable[_Union[FailedWindow, _Mapping]]] = ..., windows_silent: _Optional[int] = ..., silent_windows: _Optional[_Iterable[_Union[AnalysisWindow, _Mapping]]] = ..., band_limited: _Optional[bool] = ...) -> None: ...

class AnalysisModel(_message.Message):
    __slots__ = ("id", "repository", "revision", "licence", "licence_use", "device", "precision", "rules_version")
    ID_FIELD_NUMBER: _ClassVar[int]
    REPOSITORY_FIELD_NUMBER: _ClassVar[int]
    REVISION_FIELD_NUMBER: _ClassVar[int]
    LICENCE_FIELD_NUMBER: _ClassVar[int]
    LICENCE_USE_FIELD_NUMBER: _ClassVar[int]
    DEVICE_FIELD_NUMBER: _ClassVar[int]
    PRECISION_FIELD_NUMBER: _ClassVar[int]
    RULES_VERSION_FIELD_NUMBER: _ClassVar[int]
    id: str
    repository: str
    revision: str
    licence: str
    licence_use: str
    device: str
    precision: str
    rules_version: str
    def __init__(self, id: _Optional[str] = ..., repository: _Optional[str] = ..., revision: _Optional[str] = ..., licence: _Optional[str] = ..., licence_use: _Optional[str] = ..., device: _Optional[str] = ..., precision: _Optional[str] = ..., rules_version: _Optional[str] = ...) -> None: ...

class SoundEvent(_message.Message):
    __slots__ = ("label", "start_s", "end_s", "score", "speaker", "loudness_db", "over_background_db")
    LABEL_FIELD_NUMBER: _ClassVar[int]
    START_S_FIELD_NUMBER: _ClassVar[int]
    END_S_FIELD_NUMBER: _ClassVar[int]
    SCORE_FIELD_NUMBER: _ClassVar[int]
    SPEAKER_FIELD_NUMBER: _ClassVar[int]
    LOUDNESS_DB_FIELD_NUMBER: _ClassVar[int]
    OVER_BACKGROUND_DB_FIELD_NUMBER: _ClassVar[int]
    label: str
    start_s: float
    end_s: float
    score: float
    speaker: str
    loudness_db: float
    over_background_db: float
    def __init__(self, label: _Optional[str] = ..., start_s: _Optional[float] = ..., end_s: _Optional[float] = ..., score: _Optional[float] = ..., speaker: _Optional[str] = ..., loudness_db: _Optional[float] = ..., over_background_db: _Optional[float] = ...) -> None: ...

class LabelScore(_message.Message):
    __slots__ = ("label", "score")
    LABEL_FIELD_NUMBER: _ClassVar[int]
    SCORE_FIELD_NUMBER: _ClassVar[int]
    label: str
    score: float
    def __init__(self, label: _Optional[str] = ..., score: _Optional[float] = ...) -> None: ...

class TurnVoice(_message.Message):
    __slots__ = ("id", "start_s", "end_s", "speaker", "affect", "delivery", "voice", "speech_over_noise_db", "affect_unscored")
    ID_FIELD_NUMBER: _ClassVar[int]
    START_S_FIELD_NUMBER: _ClassVar[int]
    END_S_FIELD_NUMBER: _ClassVar[int]
    SPEAKER_FIELD_NUMBER: _ClassVar[int]
    AFFECT_FIELD_NUMBER: _ClassVar[int]
    DELIVERY_FIELD_NUMBER: _ClassVar[int]
    VOICE_FIELD_NUMBER: _ClassVar[int]
    SPEECH_OVER_NOISE_DB_FIELD_NUMBER: _ClassVar[int]
    AFFECT_UNSCORED_FIELD_NUMBER: _ClassVar[int]
    id: str
    start_s: float
    end_s: float
    speaker: str
    affect: _containers.RepeatedCompositeFieldContainer[LabelScore]
    delivery: Delivery
    voice: VoiceReport
    speech_over_noise_db: float
    affect_unscored: AffectUnscored
    def __init__(self, id: _Optional[str] = ..., start_s: _Optional[float] = ..., end_s: _Optional[float] = ..., speaker: _Optional[str] = ..., affect: _Optional[_Iterable[_Union[LabelScore, _Mapping]]] = ..., delivery: _Optional[_Union[Delivery, _Mapping]] = ..., voice: _Optional[_Union[VoiceReport, _Mapping]] = ..., speech_over_noise_db: _Optional[float] = ..., affect_unscored: _Optional[_Union[AffectUnscored, str]] = ...) -> None: ...

class VoiceReport(_message.Message):
    __slots__ = ("pitch_min_hz", "pitch_max_hz", "voiced_share", "jitter", "shimmer", "hnr_db", "f1_hz", "f2_hz", "f3_hz")
    PITCH_MIN_HZ_FIELD_NUMBER: _ClassVar[int]
    PITCH_MAX_HZ_FIELD_NUMBER: _ClassVar[int]
    VOICED_SHARE_FIELD_NUMBER: _ClassVar[int]
    JITTER_FIELD_NUMBER: _ClassVar[int]
    SHIMMER_FIELD_NUMBER: _ClassVar[int]
    HNR_DB_FIELD_NUMBER: _ClassVar[int]
    F1_HZ_FIELD_NUMBER: _ClassVar[int]
    F2_HZ_FIELD_NUMBER: _ClassVar[int]
    F3_HZ_FIELD_NUMBER: _ClassVar[int]
    pitch_min_hz: float
    pitch_max_hz: float
    voiced_share: float
    jitter: float
    shimmer: float
    hnr_db: float
    f1_hz: float
    f2_hz: float
    f3_hz: float
    def __init__(self, pitch_min_hz: _Optional[float] = ..., pitch_max_hz: _Optional[float] = ..., voiced_share: _Optional[float] = ..., jitter: _Optional[float] = ..., shimmer: _Optional[float] = ..., hnr_db: _Optional[float] = ..., f1_hz: _Optional[float] = ..., f2_hz: _Optional[float] = ..., f3_hz: _Optional[float] = ...) -> None: ...

class Delivery(_message.Message):
    __slots__ = ("words_per_minute", "pause_s", "pitch_hz", "pitch_spread_st", "loudness_db", "loudness_delta_db")
    WORDS_PER_MINUTE_FIELD_NUMBER: _ClassVar[int]
    PAUSE_S_FIELD_NUMBER: _ClassVar[int]
    PITCH_HZ_FIELD_NUMBER: _ClassVar[int]
    PITCH_SPREAD_ST_FIELD_NUMBER: _ClassVar[int]
    LOUDNESS_DB_FIELD_NUMBER: _ClassVar[int]
    LOUDNESS_DELTA_DB_FIELD_NUMBER: _ClassVar[int]
    words_per_minute: float
    pause_s: float
    pitch_hz: float
    pitch_spread_st: float
    loudness_db: float
    loudness_delta_db: float
    def __init__(self, words_per_minute: _Optional[float] = ..., pause_s: _Optional[float] = ..., pitch_hz: _Optional[float] = ..., pitch_spread_st: _Optional[float] = ..., loudness_db: _Optional[float] = ..., loudness_delta_db: _Optional[float] = ...) -> None: ...

class QualityWindow(_message.Message):
    __slots__ = ("id", "start_s", "end_s", "scores")
    ID_FIELD_NUMBER: _ClassVar[int]
    START_S_FIELD_NUMBER: _ClassVar[int]
    END_S_FIELD_NUMBER: _ClassVar[int]
    SCORES_FIELD_NUMBER: _ClassVar[int]
    id: str
    start_s: float
    end_s: float
    scores: _containers.RepeatedCompositeFieldContainer[LabelScore]
    def __init__(self, id: _Optional[str] = ..., start_s: _Optional[float] = ..., end_s: _Optional[float] = ..., scores: _Optional[_Iterable[_Union[LabelScore, _Mapping]]] = ...) -> None: ...

class LanguageWindow(_message.Message):
    __slots__ = ("id", "start_s", "end_s", "languages")
    ID_FIELD_NUMBER: _ClassVar[int]
    START_S_FIELD_NUMBER: _ClassVar[int]
    END_S_FIELD_NUMBER: _ClassVar[int]
    LANGUAGES_FIELD_NUMBER: _ClassVar[int]
    id: str
    start_s: float
    end_s: float
    languages: _containers.RepeatedCompositeFieldContainer[LabelScore]
    def __init__(self, id: _Optional[str] = ..., start_s: _Optional[float] = ..., end_s: _Optional[float] = ..., languages: _Optional[_Iterable[_Union[LabelScore, _Mapping]]] = ...) -> None: ...

class WindowRule(_message.Message):
    __slots__ = ("on", "off", "off_of_on", "min_steps", "gap_steps", "offset_ms", "step_s", "audio_s")
    ON_FIELD_NUMBER: _ClassVar[int]
    OFF_FIELD_NUMBER: _ClassVar[int]
    OFF_OF_ON_FIELD_NUMBER: _ClassVar[int]
    MIN_STEPS_FIELD_NUMBER: _ClassVar[int]
    GAP_STEPS_FIELD_NUMBER: _ClassVar[int]
    OFFSET_MS_FIELD_NUMBER: _ClassVar[int]
    STEP_S_FIELD_NUMBER: _ClassVar[int]
    AUDIO_S_FIELD_NUMBER: _ClassVar[int]
    on: _containers.RepeatedScalarFieldContainer[float]
    off: _containers.RepeatedScalarFieldContainer[float]
    off_of_on: float
    min_steps: int
    gap_steps: int
    offset_ms: int
    step_s: float
    audio_s: float
    def __init__(self, on: _Optional[_Iterable[float]] = ..., off: _Optional[_Iterable[float]] = ..., off_of_on: _Optional[float] = ..., min_steps: _Optional[int] = ..., gap_steps: _Optional[int] = ..., offset_ms: _Optional[int] = ..., step_s: _Optional[float] = ..., audio_s: _Optional[float] = ...) -> None: ...

class ScoreTable(_message.Message):
    __slots__ = ("slot", "labels", "start_s", "window_s", "encoding", "values", "label_index", "label_names", "events_from_scores", "window_rule")
    SLOT_FIELD_NUMBER: _ClassVar[int]
    LABELS_FIELD_NUMBER: _ClassVar[int]
    START_S_FIELD_NUMBER: _ClassVar[int]
    WINDOW_S_FIELD_NUMBER: _ClassVar[int]
    ENCODING_FIELD_NUMBER: _ClassVar[int]
    VALUES_FIELD_NUMBER: _ClassVar[int]
    LABEL_INDEX_FIELD_NUMBER: _ClassVar[int]
    LABEL_NAMES_FIELD_NUMBER: _ClassVar[int]
    EVENTS_FROM_SCORES_FIELD_NUMBER: _ClassVar[int]
    WINDOW_RULE_FIELD_NUMBER: _ClassVar[int]
    slot: str
    labels: _containers.RepeatedScalarFieldContainer[str]
    start_s: _containers.RepeatedScalarFieldContainer[float]
    window_s: float
    encoding: TableEncoding
    values: bytes
    label_index: bytes
    label_names: ScoreLabels
    events_from_scores: EventsFromScores
    window_rule: WindowRule
    def __init__(self, slot: _Optional[str] = ..., labels: _Optional[_Iterable[str]] = ..., start_s: _Optional[_Iterable[float]] = ..., window_s: _Optional[float] = ..., encoding: _Optional[_Union[TableEncoding, str]] = ..., values: _Optional[bytes] = ..., label_index: _Optional[bytes] = ..., label_names: _Optional[_Union[ScoreLabels, str]] = ..., events_from_scores: _Optional[_Union[EventsFromScores, str]] = ..., window_rule: _Optional[_Union[WindowRule, _Mapping]] = ...) -> None: ...

class EmbeddingTable(_message.Message):
    __slots__ = ("slot", "dim", "normalised", "windows", "encoding", "values")
    SLOT_FIELD_NUMBER: _ClassVar[int]
    DIM_FIELD_NUMBER: _ClassVar[int]
    NORMALISED_FIELD_NUMBER: _ClassVar[int]
    WINDOWS_FIELD_NUMBER: _ClassVar[int]
    ENCODING_FIELD_NUMBER: _ClassVar[int]
    VALUES_FIELD_NUMBER: _ClassVar[int]
    slot: str
    dim: int
    normalised: bool
    windows: _containers.RepeatedCompositeFieldContainer[AnalysisWindow]
    encoding: TableEncoding
    values: bytes
    def __init__(self, slot: _Optional[str] = ..., dim: _Optional[int] = ..., normalised: _Optional[bool] = ..., windows: _Optional[_Iterable[_Union[AnalysisWindow, _Mapping]]] = ..., encoding: _Optional[_Union[TableEncoding, str]] = ..., values: _Optional[bytes] = ...) -> None: ...

class Word(_message.Message):
    __slots__ = ("word", "start_s", "end_s", "probability")
    WORD_FIELD_NUMBER: _ClassVar[int]
    START_S_FIELD_NUMBER: _ClassVar[int]
    END_S_FIELD_NUMBER: _ClassVar[int]
    PROBABILITY_FIELD_NUMBER: _ClassVar[int]
    word: str
    start_s: float
    end_s: float
    probability: float
    def __init__(self, word: _Optional[str] = ..., start_s: _Optional[float] = ..., end_s: _Optional[float] = ..., probability: _Optional[float] = ...) -> None: ...

class Segment(_message.Message):
    __slots__ = ("text", "start_s", "end_s", "words")
    TEXT_FIELD_NUMBER: _ClassVar[int]
    START_S_FIELD_NUMBER: _ClassVar[int]
    END_S_FIELD_NUMBER: _ClassVar[int]
    WORDS_FIELD_NUMBER: _ClassVar[int]
    text: str
    start_s: float
    end_s: float
    words: _containers.RepeatedCompositeFieldContainer[Word]
    def __init__(self, text: _Optional[str] = ..., start_s: _Optional[float] = ..., end_s: _Optional[float] = ..., words: _Optional[_Iterable[_Union[Word, _Mapping]]] = ...) -> None: ...

class DiarizeRecord(_message.Message):
    __slots__ = ("start_s", "end_s", "speaker")
    START_S_FIELD_NUMBER: _ClassVar[int]
    END_S_FIELD_NUMBER: _ClassVar[int]
    SPEAKER_FIELD_NUMBER: _ClassVar[int]
    start_s: float
    end_s: float
    speaker: str
    def __init__(self, start_s: _Optional[float] = ..., end_s: _Optional[float] = ..., speaker: _Optional[str] = ...) -> None: ...

class Overlap(_message.Message):
    __slots__ = ("count", "duration_s", "regions")
    COUNT_FIELD_NUMBER: _ClassVar[int]
    DURATION_S_FIELD_NUMBER: _ClassVar[int]
    REGIONS_FIELD_NUMBER: _ClassVar[int]
    count: int
    duration_s: float
    regions: _containers.RepeatedCompositeFieldContainer[TimeSpan]
    def __init__(self, count: _Optional[int] = ..., duration_s: _Optional[float] = ..., regions: _Optional[_Iterable[_Union[TimeSpan, _Mapping]]] = ...) -> None: ...

class Centroid(_message.Message):
    __slots__ = ("label", "vector", "chunk_count", "speech_seconds")
    LABEL_FIELD_NUMBER: _ClassVar[int]
    VECTOR_FIELD_NUMBER: _ClassVar[int]
    CHUNK_COUNT_FIELD_NUMBER: _ClassVar[int]
    SPEECH_SECONDS_FIELD_NUMBER: _ClassVar[int]
    label: str
    vector: _containers.RepeatedScalarFieldContainer[float]
    chunk_count: int
    speech_seconds: float
    def __init__(self, label: _Optional[str] = ..., vector: _Optional[_Iterable[float]] = ..., chunk_count: _Optional[int] = ..., speech_seconds: _Optional[float] = ...) -> None: ...

class Gender(_message.Message):
    __slots__ = ("label", "confidence", "windows")
    LABEL_FIELD_NUMBER: _ClassVar[int]
    CONFIDENCE_FIELD_NUMBER: _ClassVar[int]
    WINDOWS_FIELD_NUMBER: _ClassVar[int]
    label: str
    confidence: float
    windows: int
    def __init__(self, label: _Optional[str] = ..., confidence: _Optional[float] = ..., windows: _Optional[int] = ...) -> None: ...

class Provenance(_message.Message):
    __slots__ = ("diarization_provider", "diarization_model", "asr_provider", "asr_model", "asr_routing_reason", "engine_version", "kernel_tier", "segmentation_math", "embedding_math", "embed_window_rule", "word_timing", "asr_task", "asr_warnings", "clock")
    DIARIZATION_PROVIDER_FIELD_NUMBER: _ClassVar[int]
    DIARIZATION_MODEL_FIELD_NUMBER: _ClassVar[int]
    ASR_PROVIDER_FIELD_NUMBER: _ClassVar[int]
    ASR_MODEL_FIELD_NUMBER: _ClassVar[int]
    ASR_ROUTING_REASON_FIELD_NUMBER: _ClassVar[int]
    ENGINE_VERSION_FIELD_NUMBER: _ClassVar[int]
    KERNEL_TIER_FIELD_NUMBER: _ClassVar[int]
    SEGMENTATION_MATH_FIELD_NUMBER: _ClassVar[int]
    EMBEDDING_MATH_FIELD_NUMBER: _ClassVar[int]
    EMBED_WINDOW_RULE_FIELD_NUMBER: _ClassVar[int]
    WORD_TIMING_FIELD_NUMBER: _ClassVar[int]
    ASR_TASK_FIELD_NUMBER: _ClassVar[int]
    ASR_WARNINGS_FIELD_NUMBER: _ClassVar[int]
    CLOCK_FIELD_NUMBER: _ClassVar[int]
    diarization_provider: str
    diarization_model: str
    asr_provider: str
    asr_model: str
    asr_routing_reason: str
    engine_version: str
    kernel_tier: str
    segmentation_math: str
    embedding_math: str
    embed_window_rule: str
    word_timing: str
    asr_task: AsrTask
    asr_warnings: _containers.RepeatedScalarFieldContainer[str]
    clock: TimesClock
    def __init__(self, diarization_provider: _Optional[str] = ..., diarization_model: _Optional[str] = ..., asr_provider: _Optional[str] = ..., asr_model: _Optional[str] = ..., asr_routing_reason: _Optional[str] = ..., engine_version: _Optional[str] = ..., kernel_tier: _Optional[str] = ..., segmentation_math: _Optional[str] = ..., embedding_math: _Optional[str] = ..., embed_window_rule: _Optional[str] = ..., word_timing: _Optional[str] = ..., asr_task: _Optional[_Union[AsrTask, str]] = ..., asr_warnings: _Optional[_Iterable[str]] = ..., clock: _Optional[_Union[TimesClock, str]] = ...) -> None: ...

class StageTimings(_message.Message):
    __slots__ = ("seconds", "transfer", "decode", "started_at")
    class SecondsEntry(_message.Message):
        __slots__ = ("key", "value")
        KEY_FIELD_NUMBER: _ClassVar[int]
        VALUE_FIELD_NUMBER: _ClassVar[int]
        key: str
        value: float
        def __init__(self, key: _Optional[str] = ..., value: _Optional[float] = ...) -> None: ...
    class StartedAtEntry(_message.Message):
        __slots__ = ("key", "value")
        KEY_FIELD_NUMBER: _ClassVar[int]
        VALUE_FIELD_NUMBER: _ClassVar[int]
        key: str
        value: float
        def __init__(self, key: _Optional[str] = ..., value: _Optional[float] = ...) -> None: ...
    SECONDS_FIELD_NUMBER: _ClassVar[int]
    TRANSFER_FIELD_NUMBER: _ClassVar[int]
    DECODE_FIELD_NUMBER: _ClassVar[int]
    STARTED_AT_FIELD_NUMBER: _ClassVar[int]
    seconds: _containers.ScalarMap[str, float]
    transfer: Transfer
    decode: Decode
    started_at: _containers.ScalarMap[str, float]
    def __init__(self, seconds: _Optional[_Mapping[str, float]] = ..., transfer: _Optional[_Union[Transfer, _Mapping]] = ..., decode: _Optional[_Union[Decode, _Mapping]] = ..., started_at: _Optional[_Mapping[str, float]] = ...) -> None: ...

class Transfer(_message.Message):
    __slots__ = ("h2d_bytes", "d2h_bytes", "pcie_copies", "upstream_h2d_bytes", "host_waits")
    H2D_BYTES_FIELD_NUMBER: _ClassVar[int]
    D2H_BYTES_FIELD_NUMBER: _ClassVar[int]
    PCIE_COPIES_FIELD_NUMBER: _ClassVar[int]
    UPSTREAM_H2D_BYTES_FIELD_NUMBER: _ClassVar[int]
    HOST_WAITS_FIELD_NUMBER: _ClassVar[int]
    h2d_bytes: int
    d2h_bytes: int
    pcie_copies: int
    upstream_h2d_bytes: int
    host_waits: int
    def __init__(self, h2d_bytes: _Optional[int] = ..., d2h_bytes: _Optional[int] = ..., pcie_copies: _Optional[int] = ..., upstream_h2d_bytes: _Optional[int] = ..., host_waits: _Optional[int] = ...) -> None: ...

class Decode(_message.Message):
    __slots__ = ("first_audio_s", "bytes_read", "object_bytes")
    FIRST_AUDIO_S_FIELD_NUMBER: _ClassVar[int]
    BYTES_READ_FIELD_NUMBER: _ClassVar[int]
    OBJECT_BYTES_FIELD_NUMBER: _ClassVar[int]
    first_audio_s: float
    bytes_read: int
    object_bytes: int
    def __init__(self, first_audio_s: _Optional[float] = ..., bytes_read: _Optional[int] = ..., object_bytes: _Optional[int] = ...) -> None: ...

class WaveformResolution(_message.Message):
    __slots__ = ("data", "samples", "duration", "sample_rate")
    DATA_FIELD_NUMBER: _ClassVar[int]
    SAMPLES_FIELD_NUMBER: _ClassVar[int]
    DURATION_FIELD_NUMBER: _ClassVar[int]
    SAMPLE_RATE_FIELD_NUMBER: _ClassVar[int]
    data: _containers.RepeatedScalarFieldContainer[int]
    samples: int
    duration: float
    sample_rate: int
    def __init__(self, data: _Optional[_Iterable[int]] = ..., samples: _Optional[int] = ..., duration: _Optional[float] = ..., sample_rate: _Optional[int] = ...) -> None: ...

class AssignedWord(_message.Message):
    __slots__ = ("word", "start_s", "end_s", "probability", "speaker")
    WORD_FIELD_NUMBER: _ClassVar[int]
    START_S_FIELD_NUMBER: _ClassVar[int]
    END_S_FIELD_NUMBER: _ClassVar[int]
    PROBABILITY_FIELD_NUMBER: _ClassVar[int]
    SPEAKER_FIELD_NUMBER: _ClassVar[int]
    word: str
    start_s: float
    end_s: float
    probability: float
    speaker: str
    def __init__(self, word: _Optional[str] = ..., start_s: _Optional[float] = ..., end_s: _Optional[float] = ..., probability: _Optional[float] = ..., speaker: _Optional[str] = ...) -> None: ...

class AssignedSegment(_message.Message):
    __slots__ = ("text", "start_s", "end_s", "speaker", "words")
    TEXT_FIELD_NUMBER: _ClassVar[int]
    START_S_FIELD_NUMBER: _ClassVar[int]
    END_S_FIELD_NUMBER: _ClassVar[int]
    SPEAKER_FIELD_NUMBER: _ClassVar[int]
    WORDS_FIELD_NUMBER: _ClassVar[int]
    text: str
    start_s: float
    end_s: float
    speaker: str
    words: _containers.RepeatedCompositeFieldContainer[AssignedWord]
    def __init__(self, text: _Optional[str] = ..., start_s: _Optional[float] = ..., end_s: _Optional[float] = ..., speaker: _Optional[str] = ..., words: _Optional[_Iterable[_Union[AssignedWord, _Mapping]]] = ...) -> None: ...

class CancelRequest(_message.Message):
    __slots__ = ("job_id",)
    JOB_ID_FIELD_NUMBER: _ClassVar[int]
    job_id: str
    def __init__(self, job_id: _Optional[str] = ...) -> None: ...

class CancelResponse(_message.Message):
    __slots__ = ("found",)
    FOUND_FIELD_NUMBER: _ClassVar[int]
    found: bool
    def __init__(self, found: _Optional[bool] = ...) -> None: ...

class CollectRequest(_message.Message):
    __slots__ = ("job_ids",)
    JOB_IDS_FIELD_NUMBER: _ClassVar[int]
    job_ids: _containers.RepeatedScalarFieldContainer[str]
    def __init__(self, job_ids: _Optional[_Iterable[str]] = ...) -> None: ...

class CollectResponse(_message.Message):
    __slots__ = ("released",)
    RELEASED_FIELD_NUMBER: _ClassVar[int]
    released: int
    def __init__(self, released: _Optional[int] = ...) -> None: ...

class GetRequest(_message.Message):
    __slots__ = ("job_id",)
    JOB_ID_FIELD_NUMBER: _ClassVar[int]
    job_id: str
    def __init__(self, job_id: _Optional[str] = ...) -> None: ...

class ForgetRequest(_message.Message):
    __slots__ = ("file_ref",)
    FILE_REF_FIELD_NUMBER: _ClassVar[int]
    file_ref: str
    def __init__(self, file_ref: _Optional[str] = ...) -> None: ...

class ForgetResponse(_message.Message):
    __slots__ = ("results_dropped", "journal_entries_dropped", "spool_files_removed")
    RESULTS_DROPPED_FIELD_NUMBER: _ClassVar[int]
    JOURNAL_ENTRIES_DROPPED_FIELD_NUMBER: _ClassVar[int]
    SPOOL_FILES_REMOVED_FIELD_NUMBER: _ClassVar[int]
    results_dropped: int
    journal_entries_dropped: int
    spool_files_removed: int
    def __init__(self, results_dropped: _Optional[int] = ..., journal_entries_dropped: _Optional[int] = ..., spool_files_removed: _Optional[int] = ...) -> None: ...

class HoldingsRequest(_message.Message):
    __slots__ = ("file_refs",)
    FILE_REFS_FIELD_NUMBER: _ClassVar[int]
    file_refs: _containers.RepeatedScalarFieldContainer[str]
    def __init__(self, file_refs: _Optional[_Iterable[str]] = ...) -> None: ...

class HoldingsResponse(_message.Message):
    __slots__ = ("results_held", "spool_files_held", "jobs_running")
    RESULTS_HELD_FIELD_NUMBER: _ClassVar[int]
    SPOOL_FILES_HELD_FIELD_NUMBER: _ClassVar[int]
    JOBS_RUNNING_FIELD_NUMBER: _ClassVar[int]
    results_held: int
    spool_files_held: int
    jobs_running: int
    def __init__(self, results_held: _Optional[int] = ..., spool_files_held: _Optional[int] = ..., jobs_running: _Optional[int] = ...) -> None: ...

class EmbedRequest(_message.Message):
    __slots__ = ("source", "samples_f32le", "audio_stream_index", "items", "priority", "fairness_key", "required_features", "request_gender")
    SOURCE_FIELD_NUMBER: _ClassVar[int]
    SAMPLES_F32LE_FIELD_NUMBER: _ClassVar[int]
    AUDIO_STREAM_INDEX_FIELD_NUMBER: _ClassVar[int]
    ITEMS_FIELD_NUMBER: _ClassVar[int]
    PRIORITY_FIELD_NUMBER: _ClassVar[int]
    FAIRNESS_KEY_FIELD_NUMBER: _ClassVar[int]
    REQUIRED_FEATURES_FIELD_NUMBER: _ClassVar[int]
    REQUEST_GENDER_FIELD_NUMBER: _ClassVar[int]
    source: Source
    samples_f32le: bytes
    audio_stream_index: int
    items: _containers.RepeatedCompositeFieldContainer[EmbedItem]
    priority: Priority
    fairness_key: bytes
    required_features: _containers.RepeatedScalarFieldContainer[str]
    request_gender: bool
    def __init__(self, source: _Optional[_Union[Source, _Mapping]] = ..., samples_f32le: _Optional[bytes] = ..., audio_stream_index: _Optional[int] = ..., items: _Optional[_Iterable[_Union[EmbedItem, _Mapping]]] = ..., priority: _Optional[_Union[Priority, str]] = ..., fairness_key: _Optional[bytes] = ..., required_features: _Optional[_Iterable[str]] = ..., request_gender: _Optional[bool] = ...) -> None: ...

class EmbedItem(_message.Message):
    __slots__ = ("item_id", "windows")
    ITEM_ID_FIELD_NUMBER: _ClassVar[int]
    WINDOWS_FIELD_NUMBER: _ClassVar[int]
    item_id: str
    windows: _containers.RepeatedCompositeFieldContainer[TimeSpan]
    def __init__(self, item_id: _Optional[str] = ..., windows: _Optional[_Iterable[_Union[TimeSpan, _Mapping]]] = ...) -> None: ...

class EmbedResponse(_message.Message):
    __slots__ = ("vectors", "provenance")
    VECTORS_FIELD_NUMBER: _ClassVar[int]
    PROVENANCE_FIELD_NUMBER: _ClassVar[int]
    vectors: _containers.RepeatedCompositeFieldContainer[EmbedVector]
    provenance: Provenance
    def __init__(self, vectors: _Optional[_Iterable[_Union[EmbedVector, _Mapping]]] = ..., provenance: _Optional[_Union[Provenance, _Mapping]] = ...) -> None: ...

class EmbedVector(_message.Message):
    __slots__ = ("item_id", "vector", "quality", "windows_used", "skipped", "gender")
    ITEM_ID_FIELD_NUMBER: _ClassVar[int]
    VECTOR_FIELD_NUMBER: _ClassVar[int]
    QUALITY_FIELD_NUMBER: _ClassVar[int]
    WINDOWS_USED_FIELD_NUMBER: _ClassVar[int]
    SKIPPED_FIELD_NUMBER: _ClassVar[int]
    GENDER_FIELD_NUMBER: _ClassVar[int]
    item_id: str
    vector: _containers.RepeatedScalarFieldContainer[float]
    quality: float
    windows_used: int
    skipped: SkipReason
    gender: Gender
    def __init__(self, item_id: _Optional[str] = ..., vector: _Optional[_Iterable[float]] = ..., quality: _Optional[float] = ..., windows_used: _Optional[int] = ..., skipped: _Optional[_Union[SkipReason, str]] = ..., gender: _Optional[_Union[Gender, _Mapping]] = ...) -> None: ...

class ClusterRequest(_message.Message):
    __slots__ = ("options", "ids", "vectors_f32le")
    OPTIONS_FIELD_NUMBER: _ClassVar[int]
    IDS_FIELD_NUMBER: _ClassVar[int]
    VECTORS_F32LE_FIELD_NUMBER: _ClassVar[int]
    options: ClusterOptions
    ids: _containers.RepeatedScalarFieldContainer[bytes]
    vectors_f32le: bytes
    def __init__(self, options: _Optional[_Union[ClusterOptions, _Mapping]] = ..., ids: _Optional[_Iterable[bytes]] = ..., vectors_f32le: _Optional[bytes] = ...) -> None: ...

class ClusterOptions(_message.Message):
    __slots__ = ("dim", "min_raw_cosine", "priority", "required_features")
    DIM_FIELD_NUMBER: _ClassVar[int]
    MIN_RAW_COSINE_FIELD_NUMBER: _ClassVar[int]
    PRIORITY_FIELD_NUMBER: _ClassVar[int]
    REQUIRED_FEATURES_FIELD_NUMBER: _ClassVar[int]
    dim: int
    min_raw_cosine: float
    priority: Priority
    required_features: _containers.RepeatedScalarFieldContainer[str]
    def __init__(self, dim: _Optional[int] = ..., min_raw_cosine: _Optional[float] = ..., priority: _Optional[_Union[Priority, str]] = ..., required_features: _Optional[_Iterable[str]] = ...) -> None: ...

class ClusterResponse(_message.Message):
    __slots__ = ("labels", "clusters", "diagnostics", "invalid_rows")
    LABELS_FIELD_NUMBER: _ClassVar[int]
    CLUSTERS_FIELD_NUMBER: _ClassVar[int]
    DIAGNOSTICS_FIELD_NUMBER: _ClassVar[int]
    INVALID_ROWS_FIELD_NUMBER: _ClassVar[int]
    labels: _containers.RepeatedScalarFieldContainer[int]
    clusters: _containers.RepeatedCompositeFieldContainer[ClusterGeometry]
    diagnostics: ClusterDiagnostics
    invalid_rows: _containers.RepeatedScalarFieldContainer[int]
    def __init__(self, labels: _Optional[_Iterable[int]] = ..., clusters: _Optional[_Iterable[_Union[ClusterGeometry, _Mapping]]] = ..., diagnostics: _Optional[_Union[ClusterDiagnostics, _Mapping]] = ..., invalid_rows: _Optional[_Iterable[int]] = ...) -> None: ...

class ClusterGeometry(_message.Message):
    __slots__ = ("label", "size", "min_cosine", "mean_cosine_to_centroid")
    LABEL_FIELD_NUMBER: _ClassVar[int]
    SIZE_FIELD_NUMBER: _ClassVar[int]
    MIN_COSINE_FIELD_NUMBER: _ClassVar[int]
    MEAN_COSINE_TO_CENTROID_FIELD_NUMBER: _ClassVar[int]
    label: int
    size: int
    min_cosine: float
    mean_cosine_to_centroid: float
    def __init__(self, label: _Optional[int] = ..., size: _Optional[int] = ..., min_cosine: _Optional[float] = ..., mean_cosine_to_centroid: _Optional[float] = ...) -> None: ...

class ClusterDiagnostics(_message.Message):
    __slots__ = ("vectors", "components", "largest_component", "band_pairs", "backend", "seconds")
    VECTORS_FIELD_NUMBER: _ClassVar[int]
    COMPONENTS_FIELD_NUMBER: _ClassVar[int]
    LARGEST_COMPONENT_FIELD_NUMBER: _ClassVar[int]
    BAND_PAIRS_FIELD_NUMBER: _ClassVar[int]
    BACKEND_FIELD_NUMBER: _ClassVar[int]
    SECONDS_FIELD_NUMBER: _ClassVar[int]
    vectors: int
    components: int
    largest_component: int
    band_pairs: int
    backend: str
    seconds: float
    def __init__(self, vectors: _Optional[int] = ..., components: _Optional[int] = ..., largest_component: _Optional[int] = ..., band_pairs: _Optional[int] = ..., backend: _Optional[str] = ..., seconds: _Optional[float] = ...) -> None: ...

class RedactRequest(_message.Message):
    __slots__ = ("file_ref", "source", "audio_stream_index", "intervals", "style", "fade_ms", "deadline_s", "required_features", "bitrate_kbps", "copy_video", "clock")
    FILE_REF_FIELD_NUMBER: _ClassVar[int]
    SOURCE_FIELD_NUMBER: _ClassVar[int]
    AUDIO_STREAM_INDEX_FIELD_NUMBER: _ClassVar[int]
    INTERVALS_FIELD_NUMBER: _ClassVar[int]
    STYLE_FIELD_NUMBER: _ClassVar[int]
    FADE_MS_FIELD_NUMBER: _ClassVar[int]
    DEADLINE_S_FIELD_NUMBER: _ClassVar[int]
    REQUIRED_FEATURES_FIELD_NUMBER: _ClassVar[int]
    BITRATE_KBPS_FIELD_NUMBER: _ClassVar[int]
    COPY_VIDEO_FIELD_NUMBER: _ClassVar[int]
    CLOCK_FIELD_NUMBER: _ClassVar[int]
    file_ref: str
    source: Source
    audio_stream_index: int
    intervals: _containers.RepeatedCompositeFieldContainer[TimeSpan]
    style: RedactStyle
    fade_ms: int
    deadline_s: int
    required_features: _containers.RepeatedScalarFieldContainer[str]
    bitrate_kbps: int
    copy_video: bool
    clock: TimesClock
    def __init__(self, file_ref: _Optional[str] = ..., source: _Optional[_Union[Source, _Mapping]] = ..., audio_stream_index: _Optional[int] = ..., intervals: _Optional[_Iterable[_Union[TimeSpan, _Mapping]]] = ..., style: _Optional[_Union[RedactStyle, str]] = ..., fade_ms: _Optional[int] = ..., deadline_s: _Optional[int] = ..., required_features: _Optional[_Iterable[str]] = ..., bitrate_kbps: _Optional[int] = ..., copy_video: _Optional[bool] = ..., clock: _Optional[_Union[TimesClock, str]] = ...) -> None: ...

class AlignRequest(_message.Message):
    __slots__ = ("source", "audio_stream_index", "span", "text", "language", "priority", "fairness_key", "required_features")
    SOURCE_FIELD_NUMBER: _ClassVar[int]
    AUDIO_STREAM_INDEX_FIELD_NUMBER: _ClassVar[int]
    SPAN_FIELD_NUMBER: _ClassVar[int]
    TEXT_FIELD_NUMBER: _ClassVar[int]
    LANGUAGE_FIELD_NUMBER: _ClassVar[int]
    PRIORITY_FIELD_NUMBER: _ClassVar[int]
    FAIRNESS_KEY_FIELD_NUMBER: _ClassVar[int]
    REQUIRED_FEATURES_FIELD_NUMBER: _ClassVar[int]
    source: Source
    audio_stream_index: int
    span: TimeSpan
    text: str
    language: str
    priority: Priority
    fairness_key: bytes
    required_features: _containers.RepeatedScalarFieldContainer[str]
    def __init__(self, source: _Optional[_Union[Source, _Mapping]] = ..., audio_stream_index: _Optional[int] = ..., span: _Optional[_Union[TimeSpan, _Mapping]] = ..., text: _Optional[str] = ..., language: _Optional[str] = ..., priority: _Optional[_Union[Priority, str]] = ..., fairness_key: _Optional[bytes] = ..., required_features: _Optional[_Iterable[str]] = ...) -> None: ...

class AlignResponse(_message.Message):
    __slots__ = ("words", "provenance")
    WORDS_FIELD_NUMBER: _ClassVar[int]
    PROVENANCE_FIELD_NUMBER: _ClassVar[int]
    words: _containers.RepeatedCompositeFieldContainer[Word]
    provenance: Provenance
    def __init__(self, words: _Optional[_Iterable[_Union[Word, _Mapping]]] = ..., provenance: _Optional[_Union[Provenance, _Mapping]] = ...) -> None: ...

class ProbeRequest(_message.Message):
    __slots__ = ("file_ref", "source", "deadline_s", "required_features", "sound_start_of")
    FILE_REF_FIELD_NUMBER: _ClassVar[int]
    SOURCE_FIELD_NUMBER: _ClassVar[int]
    DEADLINE_S_FIELD_NUMBER: _ClassVar[int]
    REQUIRED_FEATURES_FIELD_NUMBER: _ClassVar[int]
    SOUND_START_OF_FIELD_NUMBER: _ClassVar[int]
    file_ref: str
    source: Source
    deadline_s: int
    required_features: _containers.RepeatedScalarFieldContainer[str]
    sound_start_of: int
    def __init__(self, file_ref: _Optional[str] = ..., source: _Optional[_Union[Source, _Mapping]] = ..., deadline_s: _Optional[int] = ..., required_features: _Optional[_Iterable[str]] = ..., sound_start_of: _Optional[int] = ...) -> None: ...

class MediaStream(_message.Message):
    __slots__ = ("kind", "codec", "sample_rate", "channels", "index", "bits_per_sample", "width", "height", "frame_rate", "frame_count", "duration_s", "bit_rate", "is_default", "tags", "pix_fmt", "profile", "level", "is_attached_picture", "display_aspect_ratio")
    class TagsEntry(_message.Message):
        __slots__ = ("key", "value")
        KEY_FIELD_NUMBER: _ClassVar[int]
        VALUE_FIELD_NUMBER: _ClassVar[int]
        key: str
        value: str
        def __init__(self, key: _Optional[str] = ..., value: _Optional[str] = ...) -> None: ...
    KIND_FIELD_NUMBER: _ClassVar[int]
    CODEC_FIELD_NUMBER: _ClassVar[int]
    SAMPLE_RATE_FIELD_NUMBER: _ClassVar[int]
    CHANNELS_FIELD_NUMBER: _ClassVar[int]
    INDEX_FIELD_NUMBER: _ClassVar[int]
    BITS_PER_SAMPLE_FIELD_NUMBER: _ClassVar[int]
    WIDTH_FIELD_NUMBER: _ClassVar[int]
    HEIGHT_FIELD_NUMBER: _ClassVar[int]
    FRAME_RATE_FIELD_NUMBER: _ClassVar[int]
    FRAME_COUNT_FIELD_NUMBER: _ClassVar[int]
    DURATION_S_FIELD_NUMBER: _ClassVar[int]
    BIT_RATE_FIELD_NUMBER: _ClassVar[int]
    IS_DEFAULT_FIELD_NUMBER: _ClassVar[int]
    TAGS_FIELD_NUMBER: _ClassVar[int]
    PIX_FMT_FIELD_NUMBER: _ClassVar[int]
    PROFILE_FIELD_NUMBER: _ClassVar[int]
    LEVEL_FIELD_NUMBER: _ClassVar[int]
    IS_ATTACHED_PICTURE_FIELD_NUMBER: _ClassVar[int]
    DISPLAY_ASPECT_RATIO_FIELD_NUMBER: _ClassVar[int]
    kind: MediaStreamKind
    codec: str
    sample_rate: int
    channels: int
    index: int
    bits_per_sample: int
    width: int
    height: int
    frame_rate: float
    frame_count: int
    duration_s: float
    bit_rate: int
    is_default: bool
    tags: _containers.ScalarMap[str, str]
    pix_fmt: str
    profile: str
    level: int
    is_attached_picture: bool
    display_aspect_ratio: str
    def __init__(self, kind: _Optional[_Union[MediaStreamKind, str]] = ..., codec: _Optional[str] = ..., sample_rate: _Optional[int] = ..., channels: _Optional[int] = ..., index: _Optional[int] = ..., bits_per_sample: _Optional[int] = ..., width: _Optional[int] = ..., height: _Optional[int] = ..., frame_rate: _Optional[float] = ..., frame_count: _Optional[int] = ..., duration_s: _Optional[float] = ..., bit_rate: _Optional[int] = ..., is_default: _Optional[bool] = ..., tags: _Optional[_Mapping[str, str]] = ..., pix_fmt: _Optional[str] = ..., profile: _Optional[str] = ..., level: _Optional[int] = ..., is_attached_picture: _Optional[bool] = ..., display_aspect_ratio: _Optional[str] = ...) -> None: ...

class ProbeResponse(_message.Message):
    __slots__ = ("format_name", "major_brand", "duration_s", "streams", "format_long_name", "bit_rate", "tags", "sound_start_s", "start_s")
    class TagsEntry(_message.Message):
        __slots__ = ("key", "value")
        KEY_FIELD_NUMBER: _ClassVar[int]
        VALUE_FIELD_NUMBER: _ClassVar[int]
        key: str
        value: str
        def __init__(self, key: _Optional[str] = ..., value: _Optional[str] = ...) -> None: ...
    FORMAT_NAME_FIELD_NUMBER: _ClassVar[int]
    MAJOR_BRAND_FIELD_NUMBER: _ClassVar[int]
    DURATION_S_FIELD_NUMBER: _ClassVar[int]
    STREAMS_FIELD_NUMBER: _ClassVar[int]
    FORMAT_LONG_NAME_FIELD_NUMBER: _ClassVar[int]
    BIT_RATE_FIELD_NUMBER: _ClassVar[int]
    TAGS_FIELD_NUMBER: _ClassVar[int]
    SOUND_START_S_FIELD_NUMBER: _ClassVar[int]
    START_S_FIELD_NUMBER: _ClassVar[int]
    format_name: str
    major_brand: str
    duration_s: float
    streams: _containers.RepeatedCompositeFieldContainer[MediaStream]
    format_long_name: str
    bit_rate: int
    tags: _containers.ScalarMap[str, str]
    sound_start_s: float
    start_s: float
    def __init__(self, format_name: _Optional[str] = ..., major_brand: _Optional[str] = ..., duration_s: _Optional[float] = ..., streams: _Optional[_Iterable[_Union[MediaStream, _Mapping]]] = ..., format_long_name: _Optional[str] = ..., bit_rate: _Optional[int] = ..., tags: _Optional[_Mapping[str, str]] = ..., sound_start_s: _Optional[float] = ..., start_s: _Optional[float] = ...) -> None: ...

class ThumbnailRequest(_message.Message):
    __slots__ = ("file_ref", "source", "seek_s", "sample_fps", "candidate_frames", "black_percent", "max_dimension", "quality", "deadline_s", "required_features")
    FILE_REF_FIELD_NUMBER: _ClassVar[int]
    SOURCE_FIELD_NUMBER: _ClassVar[int]
    SEEK_S_FIELD_NUMBER: _ClassVar[int]
    SAMPLE_FPS_FIELD_NUMBER: _ClassVar[int]
    CANDIDATE_FRAMES_FIELD_NUMBER: _ClassVar[int]
    BLACK_PERCENT_FIELD_NUMBER: _ClassVar[int]
    MAX_DIMENSION_FIELD_NUMBER: _ClassVar[int]
    QUALITY_FIELD_NUMBER: _ClassVar[int]
    DEADLINE_S_FIELD_NUMBER: _ClassVar[int]
    REQUIRED_FEATURES_FIELD_NUMBER: _ClassVar[int]
    file_ref: str
    source: Source
    seek_s: float
    sample_fps: int
    candidate_frames: int
    black_percent: int
    max_dimension: int
    quality: int
    deadline_s: int
    required_features: _containers.RepeatedScalarFieldContainer[str]
    def __init__(self, file_ref: _Optional[str] = ..., source: _Optional[_Union[Source, _Mapping]] = ..., seek_s: _Optional[float] = ..., sample_fps: _Optional[int] = ..., candidate_frames: _Optional[int] = ..., black_percent: _Optional[int] = ..., max_dimension: _Optional[int] = ..., quality: _Optional[int] = ..., deadline_s: _Optional[int] = ..., required_features: _Optional[_Iterable[str]] = ...) -> None: ...

class ThumbnailResponse(_message.Message):
    __slots__ = ("webp",)
    WEBP_FIELD_NUMBER: _ClassVar[int]
    webp: bytes
    def __init__(self, webp: _Optional[bytes] = ...) -> None: ...

class RenderRequest(_message.Message):
    __slots__ = ("file_ref", "source", "audio_stream_index", "bitrate_kbps", "deadline_s", "required_features", "kind", "audio_format", "subtitle_container", "subtitles", "gain_db", "gain_spans")
    FILE_REF_FIELD_NUMBER: _ClassVar[int]
    SOURCE_FIELD_NUMBER: _ClassVar[int]
    AUDIO_STREAM_INDEX_FIELD_NUMBER: _ClassVar[int]
    BITRATE_KBPS_FIELD_NUMBER: _ClassVar[int]
    DEADLINE_S_FIELD_NUMBER: _ClassVar[int]
    REQUIRED_FEATURES_FIELD_NUMBER: _ClassVar[int]
    KIND_FIELD_NUMBER: _ClassVar[int]
    AUDIO_FORMAT_FIELD_NUMBER: _ClassVar[int]
    SUBTITLE_CONTAINER_FIELD_NUMBER: _ClassVar[int]
    SUBTITLES_FIELD_NUMBER: _ClassVar[int]
    GAIN_DB_FIELD_NUMBER: _ClassVar[int]
    GAIN_SPANS_FIELD_NUMBER: _ClassVar[int]
    file_ref: str
    source: Source
    audio_stream_index: int
    bitrate_kbps: int
    deadline_s: int
    required_features: _containers.RepeatedScalarFieldContainer[str]
    kind: RenderKind
    audio_format: AudioExportFormat
    subtitle_container: SubtitleContainer
    subtitles: bytes
    gain_db: float
    gain_spans: _containers.RepeatedCompositeFieldContainer[GainSpan]
    def __init__(self, file_ref: _Optional[str] = ..., source: _Optional[_Union[Source, _Mapping]] = ..., audio_stream_index: _Optional[int] = ..., bitrate_kbps: _Optional[int] = ..., deadline_s: _Optional[int] = ..., required_features: _Optional[_Iterable[str]] = ..., kind: _Optional[_Union[RenderKind, str]] = ..., audio_format: _Optional[_Union[AudioExportFormat, str]] = ..., subtitle_container: _Optional[_Union[SubtitleContainer, str]] = ..., subtitles: _Optional[bytes] = ..., gain_db: _Optional[float] = ..., gain_spans: _Optional[_Iterable[_Union[GainSpan, _Mapping]]] = ...) -> None: ...

class GainSpan(_message.Message):
    __slots__ = ("start_s", "end_s", "gain_db")
    START_S_FIELD_NUMBER: _ClassVar[int]
    END_S_FIELD_NUMBER: _ClassVar[int]
    GAIN_DB_FIELD_NUMBER: _ClassVar[int]
    start_s: float
    end_s: float
    gain_db: float
    def __init__(self, start_s: _Optional[float] = ..., end_s: _Optional[float] = ..., gain_db: _Optional[float] = ...) -> None: ...

class StitchRequest(_message.Message):
    __slots__ = ("parts", "extension", "deadline_s", "required_features")
    PARTS_FIELD_NUMBER: _ClassVar[int]
    EXTENSION_FIELD_NUMBER: _ClassVar[int]
    DEADLINE_S_FIELD_NUMBER: _ClassVar[int]
    REQUIRED_FEATURES_FIELD_NUMBER: _ClassVar[int]
    parts: _containers.RepeatedCompositeFieldContainer[Source]
    extension: str
    deadline_s: int
    required_features: _containers.RepeatedScalarFieldContainer[str]
    def __init__(self, parts: _Optional[_Iterable[_Union[Source, _Mapping]]] = ..., extension: _Optional[str] = ..., deadline_s: _Optional[int] = ..., required_features: _Optional[_Iterable[str]] = ...) -> None: ...

class WaveformRequest(_message.Message):
    __slots__ = ("file_ref", "source", "audio_stream_index", "deadline_s", "required_features")
    FILE_REF_FIELD_NUMBER: _ClassVar[int]
    SOURCE_FIELD_NUMBER: _ClassVar[int]
    AUDIO_STREAM_INDEX_FIELD_NUMBER: _ClassVar[int]
    DEADLINE_S_FIELD_NUMBER: _ClassVar[int]
    REQUIRED_FEATURES_FIELD_NUMBER: _ClassVar[int]
    file_ref: str
    source: Source
    audio_stream_index: int
    deadline_s: int
    required_features: _containers.RepeatedScalarFieldContainer[str]
    def __init__(self, file_ref: _Optional[str] = ..., source: _Optional[_Union[Source, _Mapping]] = ..., audio_stream_index: _Optional[int] = ..., deadline_s: _Optional[int] = ..., required_features: _Optional[_Iterable[str]] = ...) -> None: ...

class WaveformResponse(_message.Message):
    __slots__ = ("waveform", "audio_duration_s")
    class WaveformEntry(_message.Message):
        __slots__ = ("key", "value")
        KEY_FIELD_NUMBER: _ClassVar[int]
        VALUE_FIELD_NUMBER: _ClassVar[int]
        key: str
        value: WaveformResolution
        def __init__(self, key: _Optional[str] = ..., value: _Optional[_Union[WaveformResolution, _Mapping]] = ...) -> None: ...
    WAVEFORM_FIELD_NUMBER: _ClassVar[int]
    AUDIO_DURATION_S_FIELD_NUMBER: _ClassVar[int]
    waveform: _containers.MessageMap[str, WaveformResolution]
    audio_duration_s: float
    def __init__(self, waveform: _Optional[_Mapping[str, WaveformResolution]] = ..., audio_duration_s: _Optional[float] = ...) -> None: ...

class LoudnessRequest(_message.Message):
    __slots__ = ("file_ref", "source", "audio_stream_index", "deadline_s", "required_features")
    FILE_REF_FIELD_NUMBER: _ClassVar[int]
    SOURCE_FIELD_NUMBER: _ClassVar[int]
    AUDIO_STREAM_INDEX_FIELD_NUMBER: _ClassVar[int]
    DEADLINE_S_FIELD_NUMBER: _ClassVar[int]
    REQUIRED_FEATURES_FIELD_NUMBER: _ClassVar[int]
    file_ref: str
    source: Source
    audio_stream_index: int
    deadline_s: int
    required_features: _containers.RepeatedScalarFieldContainer[str]
    def __init__(self, file_ref: _Optional[str] = ..., source: _Optional[_Union[Source, _Mapping]] = ..., audio_stream_index: _Optional[int] = ..., deadline_s: _Optional[int] = ..., required_features: _Optional[_Iterable[str]] = ...) -> None: ...

class LoudnessResponse(_message.Message):
    __slots__ = ("integrated_lufs", "true_peak_dbtp", "peaks_dbtp", "audio_duration_s")
    INTEGRATED_LUFS_FIELD_NUMBER: _ClassVar[int]
    TRUE_PEAK_DBTP_FIELD_NUMBER: _ClassVar[int]
    PEAKS_DBTP_FIELD_NUMBER: _ClassVar[int]
    AUDIO_DURATION_S_FIELD_NUMBER: _ClassVar[int]
    integrated_lufs: float
    true_peak_dbtp: float
    peaks_dbtp: bytes
    audio_duration_s: float
    def __init__(self, integrated_lufs: _Optional[float] = ..., true_peak_dbtp: _Optional[float] = ..., peaks_dbtp: _Optional[bytes] = ..., audio_duration_s: _Optional[float] = ...) -> None: ...

class RenderWarning(_message.Message):
    __slots__ = ("code",)
    CODE_FIELD_NUMBER: _ClassVar[int]
    code: RenderWarningCode
    def __init__(self, code: _Optional[_Union[RenderWarningCode, str]] = ...) -> None: ...

class RenderResponse(_message.Message):
    __slots__ = ("data", "last", "bytes", "sha256", "extension", "content_type", "warnings")
    DATA_FIELD_NUMBER: _ClassVar[int]
    LAST_FIELD_NUMBER: _ClassVar[int]
    BYTES_FIELD_NUMBER: _ClassVar[int]
    SHA256_FIELD_NUMBER: _ClassVar[int]
    EXTENSION_FIELD_NUMBER: _ClassVar[int]
    CONTENT_TYPE_FIELD_NUMBER: _ClassVar[int]
    WARNINGS_FIELD_NUMBER: _ClassVar[int]
    data: bytes
    last: bool
    bytes: int
    sha256: str
    extension: str
    content_type: str
    warnings: _containers.RepeatedCompositeFieldContainer[RenderWarning]
    def __init__(self, data: _Optional[bytes] = ..., last: _Optional[bool] = ..., bytes: _Optional[int] = ..., sha256: _Optional[str] = ..., extension: _Optional[str] = ..., content_type: _Optional[str] = ..., warnings: _Optional[_Iterable[_Union[RenderWarning, _Mapping]]] = ...) -> None: ...

class StitchResponse(_message.Message):
    __slots__ = ("data", "last", "bytes", "sha256")
    DATA_FIELD_NUMBER: _ClassVar[int]
    LAST_FIELD_NUMBER: _ClassVar[int]
    BYTES_FIELD_NUMBER: _ClassVar[int]
    SHA256_FIELD_NUMBER: _ClassVar[int]
    data: bytes
    last: bool
    bytes: int
    sha256: str
    def __init__(self, data: _Optional[bytes] = ..., last: _Optional[bool] = ..., bytes: _Optional[int] = ..., sha256: _Optional[str] = ...) -> None: ...

class SeparateRequest(_message.Message):
    __slots__ = ("file_ref", "source", "audio_stream_index", "span", "prompt", "sound_spans", "find_spans", "model", "preset", "residual", "seed", "audio_format", "deadline_s", "priority", "fairness_key", "required_features", "catalog_profile")
    FILE_REF_FIELD_NUMBER: _ClassVar[int]
    SOURCE_FIELD_NUMBER: _ClassVar[int]
    AUDIO_STREAM_INDEX_FIELD_NUMBER: _ClassVar[int]
    SPAN_FIELD_NUMBER: _ClassVar[int]
    PROMPT_FIELD_NUMBER: _ClassVar[int]
    SOUND_SPANS_FIELD_NUMBER: _ClassVar[int]
    FIND_SPANS_FIELD_NUMBER: _ClassVar[int]
    MODEL_FIELD_NUMBER: _ClassVar[int]
    PRESET_FIELD_NUMBER: _ClassVar[int]
    RESIDUAL_FIELD_NUMBER: _ClassVar[int]
    SEED_FIELD_NUMBER: _ClassVar[int]
    AUDIO_FORMAT_FIELD_NUMBER: _ClassVar[int]
    DEADLINE_S_FIELD_NUMBER: _ClassVar[int]
    PRIORITY_FIELD_NUMBER: _ClassVar[int]
    FAIRNESS_KEY_FIELD_NUMBER: _ClassVar[int]
    REQUIRED_FEATURES_FIELD_NUMBER: _ClassVar[int]
    CATALOG_PROFILE_FIELD_NUMBER: _ClassVar[int]
    file_ref: str
    source: Source
    audio_stream_index: int
    span: TimeSpan
    prompt: str
    sound_spans: _containers.RepeatedCompositeFieldContainer[TimeSpan]
    find_spans: FindSpans
    model: str
    preset: str
    residual: bool
    seed: int
    audio_format: AudioExportFormat
    deadline_s: int
    priority: Priority
    fairness_key: bytes
    required_features: _containers.RepeatedScalarFieldContainer[str]
    catalog_profile: CatalogProfile
    def __init__(self, file_ref: _Optional[str] = ..., source: _Optional[_Union[Source, _Mapping]] = ..., audio_stream_index: _Optional[int] = ..., span: _Optional[_Union[TimeSpan, _Mapping]] = ..., prompt: _Optional[str] = ..., sound_spans: _Optional[_Iterable[_Union[TimeSpan, _Mapping]]] = ..., find_spans: _Optional[_Union[FindSpans, str]] = ..., model: _Optional[str] = ..., preset: _Optional[str] = ..., residual: _Optional[bool] = ..., seed: _Optional[int] = ..., audio_format: _Optional[_Union[AudioExportFormat, str]] = ..., deadline_s: _Optional[int] = ..., priority: _Optional[_Union[Priority, str]] = ..., fairness_key: _Optional[bytes] = ..., required_features: _Optional[_Iterable[str]] = ..., catalog_profile: _Optional[_Union[CatalogProfile, str]] = ...) -> None: ...

class SeparateResponse(_message.Message):
    __slots__ = ("fraction", "part", "data", "last", "bytes", "sha256", "extension", "content_type", "sample_rate_hz", "model", "seed", "preset", "watermark")
    FRACTION_FIELD_NUMBER: _ClassVar[int]
    PART_FIELD_NUMBER: _ClassVar[int]
    DATA_FIELD_NUMBER: _ClassVar[int]
    LAST_FIELD_NUMBER: _ClassVar[int]
    BYTES_FIELD_NUMBER: _ClassVar[int]
    SHA256_FIELD_NUMBER: _ClassVar[int]
    EXTENSION_FIELD_NUMBER: _ClassVar[int]
    CONTENT_TYPE_FIELD_NUMBER: _ClassVar[int]
    SAMPLE_RATE_HZ_FIELD_NUMBER: _ClassVar[int]
    MODEL_FIELD_NUMBER: _ClassVar[int]
    SEED_FIELD_NUMBER: _ClassVar[int]
    PRESET_FIELD_NUMBER: _ClassVar[int]
    WATERMARK_FIELD_NUMBER: _ClassVar[int]
    fraction: float
    part: AudioPart
    data: bytes
    last: bool
    bytes: int
    sha256: str
    extension: str
    content_type: str
    sample_rate_hz: int
    model: AnalysisModel
    seed: int
    preset: str
    watermark: str
    def __init__(self, fraction: _Optional[float] = ..., part: _Optional[_Union[AudioPart, str]] = ..., data: _Optional[bytes] = ..., last: _Optional[bool] = ..., bytes: _Optional[int] = ..., sha256: _Optional[str] = ..., extension: _Optional[str] = ..., content_type: _Optional[str] = ..., sample_rate_hz: _Optional[int] = ..., model: _Optional[_Union[AnalysisModel, _Mapping]] = ..., seed: _Optional[int] = ..., preset: _Optional[str] = ..., watermark: _Optional[str] = ...) -> None: ...

class DenoiseRequest(_message.Message):
    __slots__ = ("file_ref", "source", "audio_stream_index", "span", "model", "audio_format", "deadline_s", "priority", "fairness_key", "required_features", "catalog_profile", "strength")
    FILE_REF_FIELD_NUMBER: _ClassVar[int]
    SOURCE_FIELD_NUMBER: _ClassVar[int]
    AUDIO_STREAM_INDEX_FIELD_NUMBER: _ClassVar[int]
    SPAN_FIELD_NUMBER: _ClassVar[int]
    MODEL_FIELD_NUMBER: _ClassVar[int]
    AUDIO_FORMAT_FIELD_NUMBER: _ClassVar[int]
    DEADLINE_S_FIELD_NUMBER: _ClassVar[int]
    PRIORITY_FIELD_NUMBER: _ClassVar[int]
    FAIRNESS_KEY_FIELD_NUMBER: _ClassVar[int]
    REQUIRED_FEATURES_FIELD_NUMBER: _ClassVar[int]
    CATALOG_PROFILE_FIELD_NUMBER: _ClassVar[int]
    STRENGTH_FIELD_NUMBER: _ClassVar[int]
    file_ref: str
    source: Source
    audio_stream_index: int
    span: TimeSpan
    model: str
    audio_format: AudioExportFormat
    deadline_s: int
    priority: Priority
    fairness_key: bytes
    required_features: _containers.RepeatedScalarFieldContainer[str]
    catalog_profile: CatalogProfile
    strength: float
    def __init__(self, file_ref: _Optional[str] = ..., source: _Optional[_Union[Source, _Mapping]] = ..., audio_stream_index: _Optional[int] = ..., span: _Optional[_Union[TimeSpan, _Mapping]] = ..., model: _Optional[str] = ..., audio_format: _Optional[_Union[AudioExportFormat, str]] = ..., deadline_s: _Optional[int] = ..., priority: _Optional[_Union[Priority, str]] = ..., fairness_key: _Optional[bytes] = ..., required_features: _Optional[_Iterable[str]] = ..., catalog_profile: _Optional[_Union[CatalogProfile, str]] = ..., strength: _Optional[float] = ...) -> None: ...

class DenoiseResponse(_message.Message):
    __slots__ = ("fraction", "data", "last", "bytes", "sha256", "extension", "content_type", "sample_rate_hz", "model")
    FRACTION_FIELD_NUMBER: _ClassVar[int]
    DATA_FIELD_NUMBER: _ClassVar[int]
    LAST_FIELD_NUMBER: _ClassVar[int]
    BYTES_FIELD_NUMBER: _ClassVar[int]
    SHA256_FIELD_NUMBER: _ClassVar[int]
    EXTENSION_FIELD_NUMBER: _ClassVar[int]
    CONTENT_TYPE_FIELD_NUMBER: _ClassVar[int]
    SAMPLE_RATE_HZ_FIELD_NUMBER: _ClassVar[int]
    MODEL_FIELD_NUMBER: _ClassVar[int]
    fraction: float
    data: bytes
    last: bool
    bytes: int
    sha256: str
    extension: str
    content_type: str
    sample_rate_hz: int
    model: AnalysisModel
    def __init__(self, fraction: _Optional[float] = ..., data: _Optional[bytes] = ..., last: _Optional[bool] = ..., bytes: _Optional[int] = ..., sha256: _Optional[str] = ..., extension: _Optional[str] = ..., content_type: _Optional[str] = ..., sample_rate_hz: _Optional[int] = ..., model: _Optional[_Union[AnalysisModel, _Mapping]] = ...) -> None: ...

class EmbedAudioQueryRequest(_message.Message):
    __slots__ = ("model_id", "texts", "priority", "fairness_key", "required_features")
    MODEL_ID_FIELD_NUMBER: _ClassVar[int]
    TEXTS_FIELD_NUMBER: _ClassVar[int]
    PRIORITY_FIELD_NUMBER: _ClassVar[int]
    FAIRNESS_KEY_FIELD_NUMBER: _ClassVar[int]
    REQUIRED_FEATURES_FIELD_NUMBER: _ClassVar[int]
    model_id: str
    texts: _containers.RepeatedScalarFieldContainer[str]
    priority: Priority
    fairness_key: bytes
    required_features: _containers.RepeatedScalarFieldContainer[str]
    def __init__(self, model_id: _Optional[str] = ..., texts: _Optional[_Iterable[str]] = ..., priority: _Optional[_Union[Priority, str]] = ..., fairness_key: _Optional[bytes] = ..., required_features: _Optional[_Iterable[str]] = ...) -> None: ...

class EmbedAudioQueryResponse(_message.Message):
    __slots__ = ("model", "dim", "values")
    MODEL_FIELD_NUMBER: _ClassVar[int]
    DIM_FIELD_NUMBER: _ClassVar[int]
    VALUES_FIELD_NUMBER: _ClassVar[int]
    model: AnalysisModel
    dim: int
    values: bytes
    def __init__(self, model: _Optional[_Union[AnalysisModel, _Mapping]] = ..., dim: _Optional[int] = ..., values: _Optional[bytes] = ...) -> None: ...

class CapacityRequest(_message.Message):
    __slots__ = ()
    def __init__(self) -> None: ...

class ContractVersion(_message.Message):
    __slots__ = ("major", "minor")
    MAJOR_FIELD_NUMBER: _ClassVar[int]
    MINOR_FIELD_NUMBER: _ClassVar[int]
    major: int
    minor: int
    def __init__(self, major: _Optional[int] = ..., minor: _Optional[int] = ...) -> None: ...

class Gpu(_message.Message):
    __slots__ = ("name", "total_mb", "profile")
    NAME_FIELD_NUMBER: _ClassVar[int]
    TOTAL_MB_FIELD_NUMBER: _ClassVar[int]
    PROFILE_FIELD_NUMBER: _ClassVar[int]
    name: str
    total_mb: int
    profile: str
    def __init__(self, name: _Optional[str] = ..., total_mb: _Optional[int] = ..., profile: _Optional[str] = ...) -> None: ...

class CapabilityStatus(_message.Message):
    __slots__ = ("name", "state", "reason", "label", "sets", "disk_bytes", "lease_bytes", "lease_measured", "choices")
    NAME_FIELD_NUMBER: _ClassVar[int]
    STATE_FIELD_NUMBER: _ClassVar[int]
    REASON_FIELD_NUMBER: _ClassVar[int]
    LABEL_FIELD_NUMBER: _ClassVar[int]
    SETS_FIELD_NUMBER: _ClassVar[int]
    DISK_BYTES_FIELD_NUMBER: _ClassVar[int]
    LEASE_BYTES_FIELD_NUMBER: _ClassVar[int]
    LEASE_MEASURED_FIELD_NUMBER: _ClassVar[int]
    CHOICES_FIELD_NUMBER: _ClassVar[int]
    name: str
    state: str
    reason: str
    label: str
    sets: _containers.RepeatedScalarFieldContainer[str]
    disk_bytes: int
    lease_bytes: int
    lease_measured: bool
    choices: _containers.RepeatedCompositeFieldContainer[CapabilityChoice]
    def __init__(self, name: _Optional[str] = ..., state: _Optional[str] = ..., reason: _Optional[str] = ..., label: _Optional[str] = ..., sets: _Optional[_Iterable[str]] = ..., disk_bytes: _Optional[int] = ..., lease_bytes: _Optional[int] = ..., lease_measured: _Optional[bool] = ..., choices: _Optional[_Iterable[_Union[CapabilityChoice, _Mapping]]] = ...) -> None: ...

class CapabilityChoice(_message.Message):
    __slots__ = ("set", "is_default", "state", "reason", "disk_bytes", "lease_bytes", "lease_measured")
    SET_FIELD_NUMBER: _ClassVar[int]
    IS_DEFAULT_FIELD_NUMBER: _ClassVar[int]
    STATE_FIELD_NUMBER: _ClassVar[int]
    REASON_FIELD_NUMBER: _ClassVar[int]
    DISK_BYTES_FIELD_NUMBER: _ClassVar[int]
    LEASE_BYTES_FIELD_NUMBER: _ClassVar[int]
    LEASE_MEASURED_FIELD_NUMBER: _ClassVar[int]
    set: str
    is_default: bool
    state: str
    reason: str
    disk_bytes: int
    lease_bytes: int
    lease_measured: bool
    def __init__(self, set: _Optional[str] = ..., is_default: _Optional[bool] = ..., state: _Optional[str] = ..., reason: _Optional[str] = ..., disk_bytes: _Optional[int] = ..., lease_bytes: _Optional[int] = ..., lease_measured: _Optional[bool] = ...) -> None: ...

class CapacityResponse(_message.Message):
    __slots__ = ("contract_version", "features", "engine_id", "engine_version", "gpu", "config_sha256", "free_audio_seconds", "queue_depth", "loaded_models", "live_slots_free", "live_slots_free_by_kind", "resident_models", "capabilities")
    class QueueDepthEntry(_message.Message):
        __slots__ = ("key", "value")
        KEY_FIELD_NUMBER: _ClassVar[int]
        VALUE_FIELD_NUMBER: _ClassVar[int]
        key: str
        value: int
        def __init__(self, key: _Optional[str] = ..., value: _Optional[int] = ...) -> None: ...
    class LiveSlotsFreeByKindEntry(_message.Message):
        __slots__ = ("key", "value")
        KEY_FIELD_NUMBER: _ClassVar[int]
        VALUE_FIELD_NUMBER: _ClassVar[int]
        key: str
        value: int
        def __init__(self, key: _Optional[str] = ..., value: _Optional[int] = ...) -> None: ...
    CONTRACT_VERSION_FIELD_NUMBER: _ClassVar[int]
    FEATURES_FIELD_NUMBER: _ClassVar[int]
    ENGINE_ID_FIELD_NUMBER: _ClassVar[int]
    ENGINE_VERSION_FIELD_NUMBER: _ClassVar[int]
    GPU_FIELD_NUMBER: _ClassVar[int]
    CONFIG_SHA256_FIELD_NUMBER: _ClassVar[int]
    FREE_AUDIO_SECONDS_FIELD_NUMBER: _ClassVar[int]
    QUEUE_DEPTH_FIELD_NUMBER: _ClassVar[int]
    LOADED_MODELS_FIELD_NUMBER: _ClassVar[int]
    LIVE_SLOTS_FREE_FIELD_NUMBER: _ClassVar[int]
    LIVE_SLOTS_FREE_BY_KIND_FIELD_NUMBER: _ClassVar[int]
    RESIDENT_MODELS_FIELD_NUMBER: _ClassVar[int]
    CAPABILITIES_FIELD_NUMBER: _ClassVar[int]
    contract_version: ContractVersion
    features: _containers.RepeatedScalarFieldContainer[str]
    engine_id: str
    engine_version: str
    gpu: Gpu
    config_sha256: str
    free_audio_seconds: float
    queue_depth: _containers.ScalarMap[str, int]
    loaded_models: _containers.RepeatedScalarFieldContainer[str]
    live_slots_free: int
    live_slots_free_by_kind: _containers.ScalarMap[str, int]
    resident_models: _containers.RepeatedScalarFieldContainer[str]
    capabilities: _containers.RepeatedCompositeFieldContainer[CapabilityStatus]
    def __init__(self, contract_version: _Optional[_Union[ContractVersion, _Mapping]] = ..., features: _Optional[_Iterable[str]] = ..., engine_id: _Optional[str] = ..., engine_version: _Optional[str] = ..., gpu: _Optional[_Union[Gpu, _Mapping]] = ..., config_sha256: _Optional[str] = ..., free_audio_seconds: _Optional[float] = ..., queue_depth: _Optional[_Mapping[str, int]] = ..., loaded_models: _Optional[_Iterable[str]] = ..., live_slots_free: _Optional[int] = ..., live_slots_free_by_kind: _Optional[_Mapping[str, int]] = ..., resident_models: _Optional[_Iterable[str]] = ..., capabilities: _Optional[_Iterable[_Union[CapabilityStatus, _Mapping]]] = ...) -> None: ...

class ListModelSetsRequest(_message.Message):
    __slots__ = ()
    def __init__(self) -> None: ...

class ListModelSetsResponse(_message.Message):
    __slots__ = ("sets",)
    SETS_FIELD_NUMBER: _ClassVar[int]
    sets: _containers.RepeatedCompositeFieldContainer[ModelSetStatus]
    def __init__(self, sets: _Optional[_Iterable[_Union[ModelSetStatus, _Mapping]]] = ...) -> None: ...

class ModelSetStatus(_message.Message):
    __slots__ = ("name", "optional", "licence_required", "licence_accepted", "offered", "bytes_total", "state", "reason", "job", "served", "precisions", "precision", "precision_pending", "licence_use", "licence_checked", "in_stack", "slot", "resident", "device_bytes", "off_reason", "off_message", "missing_helpers", "sounds")
    NAME_FIELD_NUMBER: _ClassVar[int]
    OPTIONAL_FIELD_NUMBER: _ClassVar[int]
    LICENCE_REQUIRED_FIELD_NUMBER: _ClassVar[int]
    LICENCE_ACCEPTED_FIELD_NUMBER: _ClassVar[int]
    OFFERED_FIELD_NUMBER: _ClassVar[int]
    BYTES_TOTAL_FIELD_NUMBER: _ClassVar[int]
    STATE_FIELD_NUMBER: _ClassVar[int]
    REASON_FIELD_NUMBER: _ClassVar[int]
    JOB_FIELD_NUMBER: _ClassVar[int]
    SERVED_FIELD_NUMBER: _ClassVar[int]
    PRECISIONS_FIELD_NUMBER: _ClassVar[int]
    PRECISION_FIELD_NUMBER: _ClassVar[int]
    PRECISION_PENDING_FIELD_NUMBER: _ClassVar[int]
    LICENCE_USE_FIELD_NUMBER: _ClassVar[int]
    LICENCE_CHECKED_FIELD_NUMBER: _ClassVar[int]
    IN_STACK_FIELD_NUMBER: _ClassVar[int]
    SLOT_FIELD_NUMBER: _ClassVar[int]
    RESIDENT_FIELD_NUMBER: _ClassVar[int]
    DEVICE_BYTES_FIELD_NUMBER: _ClassVar[int]
    OFF_REASON_FIELD_NUMBER: _ClassVar[int]
    OFF_MESSAGE_FIELD_NUMBER: _ClassVar[int]
    MISSING_HELPERS_FIELD_NUMBER: _ClassVar[int]
    SOUNDS_FIELD_NUMBER: _ClassVar[int]
    name: str
    optional: bool
    licence_required: bool
    licence_accepted: bool
    offered: bool
    bytes_total: int
    state: ModelSetState
    reason: str
    job: ModelInstallJob
    served: bool
    precisions: _containers.RepeatedScalarFieldContainer[ModelPrecision]
    precision: ModelPrecision
    precision_pending: bool
    licence_use: str
    licence_checked: str
    in_stack: bool
    slot: str
    resident: bool
    device_bytes: int
    off_reason: str
    off_message: str
    missing_helpers: _containers.RepeatedScalarFieldContainer[str]
    sounds: _containers.RepeatedCompositeFieldContainer[SoundName]
    def __init__(self, name: _Optional[str] = ..., optional: _Optional[bool] = ..., licence_required: _Optional[bool] = ..., licence_accepted: _Optional[bool] = ..., offered: _Optional[bool] = ..., bytes_total: _Optional[int] = ..., state: _Optional[_Union[ModelSetState, str]] = ..., reason: _Optional[str] = ..., job: _Optional[_Union[ModelInstallJob, _Mapping]] = ..., served: _Optional[bool] = ..., precisions: _Optional[_Iterable[_Union[ModelPrecision, str]]] = ..., precision: _Optional[_Union[ModelPrecision, str]] = ..., precision_pending: _Optional[bool] = ..., licence_use: _Optional[str] = ..., licence_checked: _Optional[str] = ..., in_stack: _Optional[bool] = ..., slot: _Optional[str] = ..., resident: _Optional[bool] = ..., device_bytes: _Optional[int] = ..., off_reason: _Optional[str] = ..., off_message: _Optional[str] = ..., missing_helpers: _Optional[_Iterable[str]] = ..., sounds: _Optional[_Iterable[_Union[SoundName, _Mapping]]] = ...) -> None: ...

class SoundName(_message.Message):
    __slots__ = ("name", "on", "threshold", "needs_set", "needs_met")
    NAME_FIELD_NUMBER: _ClassVar[int]
    ON_FIELD_NUMBER: _ClassVar[int]
    THRESHOLD_FIELD_NUMBER: _ClassVar[int]
    NEEDS_SET_FIELD_NUMBER: _ClassVar[int]
    NEEDS_MET_FIELD_NUMBER: _ClassVar[int]
    name: str
    on: bool
    threshold: float
    needs_set: str
    needs_met: bool
    def __init__(self, name: _Optional[str] = ..., on: _Optional[bool] = ..., threshold: _Optional[float] = ..., needs_set: _Optional[str] = ..., needs_met: _Optional[bool] = ...) -> None: ...

class ModelInstallJob(_message.Message):
    __slots__ = ("phase", "bytes_done", "bytes_total", "failure", "message", "step_done", "step_total")
    PHASE_FIELD_NUMBER: _ClassVar[int]
    BYTES_DONE_FIELD_NUMBER: _ClassVar[int]
    BYTES_TOTAL_FIELD_NUMBER: _ClassVar[int]
    FAILURE_FIELD_NUMBER: _ClassVar[int]
    MESSAGE_FIELD_NUMBER: _ClassVar[int]
    STEP_DONE_FIELD_NUMBER: _ClassVar[int]
    STEP_TOTAL_FIELD_NUMBER: _ClassVar[int]
    phase: ModelInstallPhase
    bytes_done: int
    bytes_total: int
    failure: ModelInstallFailure
    message: str
    step_done: int
    step_total: int
    def __init__(self, phase: _Optional[_Union[ModelInstallPhase, str]] = ..., bytes_done: _Optional[int] = ..., bytes_total: _Optional[int] = ..., failure: _Optional[_Union[ModelInstallFailure, str]] = ..., message: _Optional[str] = ..., step_done: _Optional[int] = ..., step_total: _Optional[int] = ...) -> None: ...

class InstallModelSetRequest(_message.Message):
    __slots__ = ("set",)
    SET_FIELD_NUMBER: _ClassVar[int]
    set: str
    def __init__(self, set: _Optional[str] = ...) -> None: ...

class InstallModelSetResponse(_message.Message):
    __slots__ = ("job", "off_reason", "off_message")
    JOB_FIELD_NUMBER: _ClassVar[int]
    OFF_REASON_FIELD_NUMBER: _ClassVar[int]
    OFF_MESSAGE_FIELD_NUMBER: _ClassVar[int]
    job: ModelInstallJob
    off_reason: str
    off_message: str
    def __init__(self, job: _Optional[_Union[ModelInstallJob, _Mapping]] = ..., off_reason: _Optional[str] = ..., off_message: _Optional[str] = ...) -> None: ...

class CancelModelInstallRequest(_message.Message):
    __slots__ = ("set",)
    SET_FIELD_NUMBER: _ClassVar[int]
    set: str
    def __init__(self, set: _Optional[str] = ...) -> None: ...

class CancelModelInstallResponse(_message.Message):
    __slots__ = ("found",)
    FOUND_FIELD_NUMBER: _ClassVar[int]
    found: bool
    def __init__(self, found: _Optional[bool] = ...) -> None: ...

class UninstallModelSetRequest(_message.Message):
    __slots__ = ("set",)
    SET_FIELD_NUMBER: _ClassVar[int]
    set: str
    def __init__(self, set: _Optional[str] = ...) -> None: ...

class UninstallModelSetResponse(_message.Message):
    __slots__ = ("removed",)
    REMOVED_FIELD_NUMBER: _ClassVar[int]
    removed: bool
    def __init__(self, removed: _Optional[bool] = ...) -> None: ...

class SetModelPrecisionRequest(_message.Message):
    __slots__ = ("set", "precision")
    SET_FIELD_NUMBER: _ClassVar[int]
    PRECISION_FIELD_NUMBER: _ClassVar[int]
    set: str
    precision: ModelPrecision
    def __init__(self, set: _Optional[str] = ..., precision: _Optional[_Union[ModelPrecision, str]] = ...) -> None: ...

class PauseAnalysisRequest(_message.Message):
    __slots__ = ("paused", "sets")
    PAUSED_FIELD_NUMBER: _ClassVar[int]
    SETS_FIELD_NUMBER: _ClassVar[int]
    paused: bool
    sets: _containers.RepeatedScalarFieldContainer[str]
    def __init__(self, paused: _Optional[bool] = ..., sets: _Optional[_Iterable[str]] = ...) -> None: ...

class PauseAnalysisResponse(_message.Message):
    __slots__ = ("paused", "resident_models", "paused_sets")
    PAUSED_FIELD_NUMBER: _ClassVar[int]
    RESIDENT_MODELS_FIELD_NUMBER: _ClassVar[int]
    PAUSED_SETS_FIELD_NUMBER: _ClassVar[int]
    paused: bool
    resident_models: _containers.RepeatedScalarFieldContainer[str]
    paused_sets: _containers.RepeatedScalarFieldContainer[str]
    def __init__(self, paused: _Optional[bool] = ..., resident_models: _Optional[_Iterable[str]] = ..., paused_sets: _Optional[_Iterable[str]] = ...) -> None: ...

class SetModelPrecisionResponse(_message.Message):
    __slots__ = ("job",)
    JOB_FIELD_NUMBER: _ClassVar[int]
    job: ModelInstallJob
    def __init__(self, job: _Optional[_Union[ModelInstallJob, _Mapping]] = ...) -> None: ...

class ClassifyRequest(_message.Message):
    __slots__ = ("model_id", "texts", "priority", "fairness_key", "required_features")
    MODEL_ID_FIELD_NUMBER: _ClassVar[int]
    TEXTS_FIELD_NUMBER: _ClassVar[int]
    PRIORITY_FIELD_NUMBER: _ClassVar[int]
    FAIRNESS_KEY_FIELD_NUMBER: _ClassVar[int]
    REQUIRED_FEATURES_FIELD_NUMBER: _ClassVar[int]
    model_id: str
    texts: _containers.RepeatedScalarFieldContainer[str]
    priority: Priority
    fairness_key: bytes
    required_features: _containers.RepeatedScalarFieldContainer[str]
    def __init__(self, model_id: _Optional[str] = ..., texts: _Optional[_Iterable[str]] = ..., priority: _Optional[_Union[Priority, str]] = ..., fairness_key: _Optional[bytes] = ..., required_features: _Optional[_Iterable[str]] = ...) -> None: ...

class ClassifyResponse(_message.Message):
    __slots__ = ("model_revision", "items")
    MODEL_REVISION_FIELD_NUMBER: _ClassVar[int]
    ITEMS_FIELD_NUMBER: _ClassVar[int]
    model_revision: str
    items: _containers.RepeatedCompositeFieldContainer[LabelScores]
    def __init__(self, model_revision: _Optional[str] = ..., items: _Optional[_Iterable[_Union[LabelScores, _Mapping]]] = ...) -> None: ...

class LabelScores(_message.Message):
    __slots__ = ("scores",)
    class ScoresEntry(_message.Message):
        __slots__ = ("key", "value")
        KEY_FIELD_NUMBER: _ClassVar[int]
        VALUE_FIELD_NUMBER: _ClassVar[int]
        key: str
        value: float
        def __init__(self, key: _Optional[str] = ..., value: _Optional[float] = ...) -> None: ...
    SCORES_FIELD_NUMBER: _ClassVar[int]
    scores: _containers.ScalarMap[str, float]
    def __init__(self, scores: _Optional[_Mapping[str, float]] = ...) -> None: ...

class RerankRequest(_message.Message):
    __slots__ = ("model_id", "query", "passages", "priority", "fairness_key", "required_features")
    MODEL_ID_FIELD_NUMBER: _ClassVar[int]
    QUERY_FIELD_NUMBER: _ClassVar[int]
    PASSAGES_FIELD_NUMBER: _ClassVar[int]
    PRIORITY_FIELD_NUMBER: _ClassVar[int]
    FAIRNESS_KEY_FIELD_NUMBER: _ClassVar[int]
    REQUIRED_FEATURES_FIELD_NUMBER: _ClassVar[int]
    model_id: str
    query: str
    passages: _containers.RepeatedScalarFieldContainer[str]
    priority: Priority
    fairness_key: bytes
    required_features: _containers.RepeatedScalarFieldContainer[str]
    def __init__(self, model_id: _Optional[str] = ..., query: _Optional[str] = ..., passages: _Optional[_Iterable[str]] = ..., priority: _Optional[_Union[Priority, str]] = ..., fairness_key: _Optional[bytes] = ..., required_features: _Optional[_Iterable[str]] = ...) -> None: ...

class RerankResponse(_message.Message):
    __slots__ = ("model_revision", "logits")
    MODEL_REVISION_FIELD_NUMBER: _ClassVar[int]
    LOGITS_FIELD_NUMBER: _ClassVar[int]
    model_revision: str
    logits: _containers.RepeatedScalarFieldContainer[float]
    def __init__(self, model_revision: _Optional[str] = ..., logits: _Optional[_Iterable[float]] = ...) -> None: ...

class EmbedTextRequest(_message.Message):
    __slots__ = ("model_id", "texts", "priority", "fairness_key", "required_features")
    MODEL_ID_FIELD_NUMBER: _ClassVar[int]
    TEXTS_FIELD_NUMBER: _ClassVar[int]
    PRIORITY_FIELD_NUMBER: _ClassVar[int]
    FAIRNESS_KEY_FIELD_NUMBER: _ClassVar[int]
    REQUIRED_FEATURES_FIELD_NUMBER: _ClassVar[int]
    model_id: str
    texts: _containers.RepeatedScalarFieldContainer[str]
    priority: Priority
    fairness_key: bytes
    required_features: _containers.RepeatedScalarFieldContainer[str]
    def __init__(self, model_id: _Optional[str] = ..., texts: _Optional[_Iterable[str]] = ..., priority: _Optional[_Union[Priority, str]] = ..., fairness_key: _Optional[bytes] = ..., required_features: _Optional[_Iterable[str]] = ...) -> None: ...

class EmbedTextResponse(_message.Message):
    __slots__ = ("model_revision", "vectors", "prompt_tokens")
    MODEL_REVISION_FIELD_NUMBER: _ClassVar[int]
    VECTORS_FIELD_NUMBER: _ClassVar[int]
    PROMPT_TOKENS_FIELD_NUMBER: _ClassVar[int]
    model_revision: str
    vectors: _containers.RepeatedCompositeFieldContainer[TextVector]
    prompt_tokens: int
    def __init__(self, model_revision: _Optional[str] = ..., vectors: _Optional[_Iterable[_Union[TextVector, _Mapping]]] = ..., prompt_tokens: _Optional[int] = ...) -> None: ...

class TextVector(_message.Message):
    __slots__ = ("values",)
    VALUES_FIELD_NUMBER: _ClassVar[int]
    values: _containers.RepeatedScalarFieldContainer[float]
    def __init__(self, values: _Optional[_Iterable[float]] = ...) -> None: ...

class NerRequest(_message.Message):
    __slots__ = ("model_id", "texts", "labels", "threshold", "flat_ner", "multi_label", "priority", "fairness_key", "required_features")
    MODEL_ID_FIELD_NUMBER: _ClassVar[int]
    TEXTS_FIELD_NUMBER: _ClassVar[int]
    LABELS_FIELD_NUMBER: _ClassVar[int]
    THRESHOLD_FIELD_NUMBER: _ClassVar[int]
    FLAT_NER_FIELD_NUMBER: _ClassVar[int]
    MULTI_LABEL_FIELD_NUMBER: _ClassVar[int]
    PRIORITY_FIELD_NUMBER: _ClassVar[int]
    FAIRNESS_KEY_FIELD_NUMBER: _ClassVar[int]
    REQUIRED_FEATURES_FIELD_NUMBER: _ClassVar[int]
    model_id: str
    texts: _containers.RepeatedScalarFieldContainer[str]
    labels: _containers.RepeatedScalarFieldContainer[str]
    threshold: float
    flat_ner: bool
    multi_label: bool
    priority: Priority
    fairness_key: bytes
    required_features: _containers.RepeatedScalarFieldContainer[str]
    def __init__(self, model_id: _Optional[str] = ..., texts: _Optional[_Iterable[str]] = ..., labels: _Optional[_Iterable[str]] = ..., threshold: _Optional[float] = ..., flat_ner: _Optional[bool] = ..., multi_label: _Optional[bool] = ..., priority: _Optional[_Union[Priority, str]] = ..., fairness_key: _Optional[bytes] = ..., required_features: _Optional[_Iterable[str]] = ...) -> None: ...

class NerResponse(_message.Message):
    __slots__ = ("model_revision", "items")
    MODEL_REVISION_FIELD_NUMBER: _ClassVar[int]
    ITEMS_FIELD_NUMBER: _ClassVar[int]
    model_revision: str
    items: _containers.RepeatedCompositeFieldContainer[TextSpans]
    def __init__(self, model_revision: _Optional[str] = ..., items: _Optional[_Iterable[_Union[TextSpans, _Mapping]]] = ...) -> None: ...

class DetectPiiRequest(_message.Message):
    __slots__ = ("texts", "language", "use_ner", "ner_model_id", "priority", "fairness_key", "required_features")
    TEXTS_FIELD_NUMBER: _ClassVar[int]
    LANGUAGE_FIELD_NUMBER: _ClassVar[int]
    USE_NER_FIELD_NUMBER: _ClassVar[int]
    NER_MODEL_ID_FIELD_NUMBER: _ClassVar[int]
    PRIORITY_FIELD_NUMBER: _ClassVar[int]
    FAIRNESS_KEY_FIELD_NUMBER: _ClassVar[int]
    REQUIRED_FEATURES_FIELD_NUMBER: _ClassVar[int]
    texts: _containers.RepeatedScalarFieldContainer[str]
    language: str
    use_ner: bool
    ner_model_id: str
    priority: Priority
    fairness_key: bytes
    required_features: _containers.RepeatedScalarFieldContainer[str]
    def __init__(self, texts: _Optional[_Iterable[str]] = ..., language: _Optional[str] = ..., use_ner: _Optional[bool] = ..., ner_model_id: _Optional[str] = ..., priority: _Optional[_Union[Priority, str]] = ..., fairness_key: _Optional[bytes] = ..., required_features: _Optional[_Iterable[str]] = ...) -> None: ...

class DetectPiiResponse(_message.Message):
    __slots__ = ("pii_revision", "items")
    PII_REVISION_FIELD_NUMBER: _ClassVar[int]
    ITEMS_FIELD_NUMBER: _ClassVar[int]
    pii_revision: str
    items: _containers.RepeatedCompositeFieldContainer[TextSpans]
    def __init__(self, pii_revision: _Optional[str] = ..., items: _Optional[_Iterable[_Union[TextSpans, _Mapping]]] = ...) -> None: ...

class TextSpans(_message.Message):
    __slots__ = ("spans",)
    SPANS_FIELD_NUMBER: _ClassVar[int]
    spans: _containers.RepeatedCompositeFieldContainer[TextSpan]
    def __init__(self, spans: _Optional[_Iterable[_Union[TextSpan, _Mapping]]] = ...) -> None: ...

class TextSpan(_message.Message):
    __slots__ = ("start", "end", "entity", "score", "recognizer")
    START_FIELD_NUMBER: _ClassVar[int]
    END_FIELD_NUMBER: _ClassVar[int]
    ENTITY_FIELD_NUMBER: _ClassVar[int]
    SCORE_FIELD_NUMBER: _ClassVar[int]
    RECOGNIZER_FIELD_NUMBER: _ClassVar[int]
    start: int
    end: int
    entity: str
    score: float
    recognizer: str
    def __init__(self, start: _Optional[int] = ..., end: _Optional[int] = ..., entity: _Optional[str] = ..., score: _Optional[float] = ..., recognizer: _Optional[str] = ...) -> None: ...

class SentencesRequest(_message.Message):
    __slots__ = ("texts", "language", "priority", "fairness_key", "required_features")
    TEXTS_FIELD_NUMBER: _ClassVar[int]
    LANGUAGE_FIELD_NUMBER: _ClassVar[int]
    PRIORITY_FIELD_NUMBER: _ClassVar[int]
    FAIRNESS_KEY_FIELD_NUMBER: _ClassVar[int]
    REQUIRED_FEATURES_FIELD_NUMBER: _ClassVar[int]
    texts: _containers.RepeatedScalarFieldContainer[str]
    language: str
    priority: Priority
    fairness_key: bytes
    required_features: _containers.RepeatedScalarFieldContainer[str]
    def __init__(self, texts: _Optional[_Iterable[str]] = ..., language: _Optional[str] = ..., priority: _Optional[_Union[Priority, str]] = ..., fairness_key: _Optional[bytes] = ..., required_features: _Optional[_Iterable[str]] = ...) -> None: ...

class SentencesResponse(_message.Message):
    __slots__ = ("splitter_revision", "items")
    SPLITTER_REVISION_FIELD_NUMBER: _ClassVar[int]
    ITEMS_FIELD_NUMBER: _ClassVar[int]
    splitter_revision: str
    items: _containers.RepeatedCompositeFieldContainer[TextSentences]
    def __init__(self, splitter_revision: _Optional[str] = ..., items: _Optional[_Iterable[_Union[TextSentences, _Mapping]]] = ...) -> None: ...

class TextSentences(_message.Message):
    __slots__ = ("sentences",)
    SENTENCES_FIELD_NUMBER: _ClassVar[int]
    sentences: _containers.RepeatedCompositeFieldContainer[CodePointRange]
    def __init__(self, sentences: _Optional[_Iterable[_Union[CodePointRange, _Mapping]]] = ...) -> None: ...

class StemRequest(_message.Message):
    __slots__ = ("language", "words", "priority", "fairness_key", "required_features")
    LANGUAGE_FIELD_NUMBER: _ClassVar[int]
    WORDS_FIELD_NUMBER: _ClassVar[int]
    PRIORITY_FIELD_NUMBER: _ClassVar[int]
    FAIRNESS_KEY_FIELD_NUMBER: _ClassVar[int]
    REQUIRED_FEATURES_FIELD_NUMBER: _ClassVar[int]
    language: str
    words: _containers.RepeatedScalarFieldContainer[str]
    priority: Priority
    fairness_key: bytes
    required_features: _containers.RepeatedScalarFieldContainer[str]
    def __init__(self, language: _Optional[str] = ..., words: _Optional[_Iterable[str]] = ..., priority: _Optional[_Union[Priority, str]] = ..., fairness_key: _Optional[bytes] = ..., required_features: _Optional[_Iterable[str]] = ...) -> None: ...

class StemResponse(_message.Message):
    __slots__ = ("lexical_revision", "stems")
    LEXICAL_REVISION_FIELD_NUMBER: _ClassVar[int]
    STEMS_FIELD_NUMBER: _ClassVar[int]
    lexical_revision: str
    stems: _containers.RepeatedScalarFieldContainer[str]
    def __init__(self, lexical_revision: _Optional[str] = ..., stems: _Optional[_Iterable[str]] = ...) -> None: ...

class StopwordsRequest(_message.Message):
    __slots__ = ("language", "priority", "fairness_key", "required_features")
    LANGUAGE_FIELD_NUMBER: _ClassVar[int]
    PRIORITY_FIELD_NUMBER: _ClassVar[int]
    FAIRNESS_KEY_FIELD_NUMBER: _ClassVar[int]
    REQUIRED_FEATURES_FIELD_NUMBER: _ClassVar[int]
    language: str
    priority: Priority
    fairness_key: bytes
    required_features: _containers.RepeatedScalarFieldContainer[str]
    def __init__(self, language: _Optional[str] = ..., priority: _Optional[_Union[Priority, str]] = ..., fairness_key: _Optional[bytes] = ..., required_features: _Optional[_Iterable[str]] = ...) -> None: ...

class StopwordsResponse(_message.Message):
    __slots__ = ("lexical_revision", "words")
    LEXICAL_REVISION_FIELD_NUMBER: _ClassVar[int]
    WORDS_FIELD_NUMBER: _ClassVar[int]
    lexical_revision: str
    words: _containers.RepeatedScalarFieldContainer[str]
    def __init__(self, lexical_revision: _Optional[str] = ..., words: _Optional[_Iterable[str]] = ...) -> None: ...

class WordTokensRequest(_message.Message):
    __slots__ = ("texts", "priority", "fairness_key", "required_features")
    TEXTS_FIELD_NUMBER: _ClassVar[int]
    PRIORITY_FIELD_NUMBER: _ClassVar[int]
    FAIRNESS_KEY_FIELD_NUMBER: _ClassVar[int]
    REQUIRED_FEATURES_FIELD_NUMBER: _ClassVar[int]
    texts: _containers.RepeatedScalarFieldContainer[str]
    priority: Priority
    fairness_key: bytes
    required_features: _containers.RepeatedScalarFieldContainer[str]
    def __init__(self, texts: _Optional[_Iterable[str]] = ..., priority: _Optional[_Union[Priority, str]] = ..., fairness_key: _Optional[bytes] = ..., required_features: _Optional[_Iterable[str]] = ...) -> None: ...

class WordTokensResponse(_message.Message):
    __slots__ = ("lexical_revision", "items")
    LEXICAL_REVISION_FIELD_NUMBER: _ClassVar[int]
    ITEMS_FIELD_NUMBER: _ClassVar[int]
    lexical_revision: str
    items: _containers.RepeatedCompositeFieldContainer[TextWords]
    def __init__(self, lexical_revision: _Optional[str] = ..., items: _Optional[_Iterable[_Union[TextWords, _Mapping]]] = ...) -> None: ...

class TextWords(_message.Message):
    __slots__ = ("words",)
    WORDS_FIELD_NUMBER: _ClassVar[int]
    words: _containers.RepeatedScalarFieldContainer[str]
    def __init__(self, words: _Optional[_Iterable[str]] = ...) -> None: ...

class CodePointRange(_message.Message):
    __slots__ = ("start", "end")
    START_FIELD_NUMBER: _ClassVar[int]
    END_FIELD_NUMBER: _ClassVar[int]
    start: int
    end: int
    def __init__(self, start: _Optional[int] = ..., end: _Optional[int] = ...) -> None: ...

class HeartbeatRequest(_message.Message):
    __slots__ = ("session_token", "duration_s")
    SESSION_TOKEN_FIELD_NUMBER: _ClassVar[int]
    DURATION_S_FIELD_NUMBER: _ClassVar[int]
    session_token: str
    duration_s: float
    def __init__(self, session_token: _Optional[str] = ..., duration_s: _Optional[float] = ...) -> None: ...

class HeartbeatResponse(_message.Message):
    __slots__ = ()
    def __init__(self) -> None: ...

class GetProfileCentroidsRequest(_message.Message):
    __slots__ = ("session_token", "profile_uuids")
    SESSION_TOKEN_FIELD_NUMBER: _ClassVar[int]
    PROFILE_UUIDS_FIELD_NUMBER: _ClassVar[int]
    session_token: str
    profile_uuids: _containers.RepeatedScalarFieldContainer[bytes]
    def __init__(self, session_token: _Optional[str] = ..., profile_uuids: _Optional[_Iterable[bytes]] = ...) -> None: ...

class GetProfileCentroidsResponse(_message.Message):
    __slots__ = ("scope_key", "scope_version", "embedding_model", "model_revision", "math", "bands", "rows", "not_visible", "last")
    SCOPE_KEY_FIELD_NUMBER: _ClassVar[int]
    SCOPE_VERSION_FIELD_NUMBER: _ClassVar[int]
    EMBEDDING_MODEL_FIELD_NUMBER: _ClassVar[int]
    MODEL_REVISION_FIELD_NUMBER: _ClassVar[int]
    MATH_FIELD_NUMBER: _ClassVar[int]
    BANDS_FIELD_NUMBER: _ClassVar[int]
    ROWS_FIELD_NUMBER: _ClassVar[int]
    NOT_VISIBLE_FIELD_NUMBER: _ClassVar[int]
    LAST_FIELD_NUMBER: _ClassVar[int]
    scope_key: str
    scope_version: bytes
    embedding_model: str
    model_revision: str
    math: str
    bands: LiveBands
    rows: _containers.RepeatedCompositeFieldContainer[ProfileRow]
    not_visible: _containers.RepeatedScalarFieldContainer[bytes]
    last: bool
    def __init__(self, scope_key: _Optional[str] = ..., scope_version: _Optional[bytes] = ..., embedding_model: _Optional[str] = ..., model_revision: _Optional[str] = ..., math: _Optional[str] = ..., bands: _Optional[_Union[LiveBands, _Mapping]] = ..., rows: _Optional[_Iterable[_Union[ProfileRow, _Mapping]]] = ..., not_visible: _Optional[_Iterable[bytes]] = ..., last: _Optional[bool] = ...) -> None: ...

class ProfileRow(_message.Message):
    __slots__ = ("profile_uuid", "version", "vector_f32le")
    PROFILE_UUID_FIELD_NUMBER: _ClassVar[int]
    VERSION_FIELD_NUMBER: _ClassVar[int]
    VECTOR_F32LE_FIELD_NUMBER: _ClassVar[int]
    profile_uuid: bytes
    version: int
    vector_f32le: bytes
    def __init__(self, profile_uuid: _Optional[bytes] = ..., version: _Optional[int] = ..., vector_f32le: _Optional[bytes] = ...) -> None: ...

class LiveBands(_message.Message):
    __slots__ = ("high", "medium", "margin", "hysteresis", "hold_ticks", "min_evidence_s")
    HIGH_FIELD_NUMBER: _ClassVar[int]
    MEDIUM_FIELD_NUMBER: _ClassVar[int]
    MARGIN_FIELD_NUMBER: _ClassVar[int]
    HYSTERESIS_FIELD_NUMBER: _ClassVar[int]
    HOLD_TICKS_FIELD_NUMBER: _ClassVar[int]
    MIN_EVIDENCE_S_FIELD_NUMBER: _ClassVar[int]
    high: float
    medium: float
    margin: float
    hysteresis: float
    hold_ticks: int
    min_evidence_s: float
    def __init__(self, high: _Optional[float] = ..., medium: _Optional[float] = ..., margin: _Optional[float] = ..., hysteresis: _Optional[float] = ..., hold_ticks: _Optional[int] = ..., min_evidence_s: _Optional[float] = ...) -> None: ...

class ValidateIndexVersionRequest(_message.Message):
    __slots__ = ("session_token", "scope_version")
    SESSION_TOKEN_FIELD_NUMBER: _ClassVar[int]
    SCOPE_VERSION_FIELD_NUMBER: _ClassVar[int]
    session_token: str
    scope_version: bytes
    def __init__(self, session_token: _Optional[str] = ..., scope_version: _Optional[bytes] = ...) -> None: ...

class ValidateIndexVersionResponse(_message.Message):
    __slots__ = ("current", "voiceprints_allowed")
    CURRENT_FIELD_NUMBER: _ClassVar[int]
    VOICEPRINTS_ALLOWED_FIELD_NUMBER: _ClassVar[int]
    current: bool
    voiceprints_allowed: bool
    def __init__(self, current: _Optional[bool] = ..., voiceprints_allowed: _Optional[bool] = ...) -> None: ...

class CheckpointRequest(_message.Message):
    __slots__ = ("session_token", "seq", "duration_s", "live_segments", "archive")
    SESSION_TOKEN_FIELD_NUMBER: _ClassVar[int]
    SEQ_FIELD_NUMBER: _ClassVar[int]
    DURATION_S_FIELD_NUMBER: _ClassVar[int]
    LIVE_SEGMENTS_FIELD_NUMBER: _ClassVar[int]
    ARCHIVE_FIELD_NUMBER: _ClassVar[int]
    session_token: str
    seq: int
    duration_s: float
    live_segments: _containers.RepeatedCompositeFieldContainer[LiveSegment]
    archive: LiveArchive
    def __init__(self, session_token: _Optional[str] = ..., seq: _Optional[int] = ..., duration_s: _Optional[float] = ..., live_segments: _Optional[_Iterable[_Union[LiveSegment, _Mapping]]] = ..., archive: _Optional[_Union[LiveArchive, _Mapping]] = ...) -> None: ...

class CheckpointResponse(_message.Message):
    __slots__ = ()
    def __init__(self) -> None: ...

class LiveSegment(_message.Message):
    __slots__ = ("segment", "speaker")
    SEGMENT_FIELD_NUMBER: _ClassVar[int]
    SPEAKER_FIELD_NUMBER: _ClassVar[int]
    segment: Segment
    speaker: int
    def __init__(self, segment: _Optional[_Union[Segment, _Mapping]] = ..., speaker: _Optional[int] = ...) -> None: ...

class LiveArchive(_message.Message):
    __slots__ = ("object_key", "upload_id", "parts")
    OBJECT_KEY_FIELD_NUMBER: _ClassVar[int]
    UPLOAD_ID_FIELD_NUMBER: _ClassVar[int]
    PARTS_FIELD_NUMBER: _ClassVar[int]
    object_key: str
    upload_id: str
    parts: _containers.RepeatedCompositeFieldContainer[ArchivePart]
    def __init__(self, object_key: _Optional[str] = ..., upload_id: _Optional[str] = ..., parts: _Optional[_Iterable[_Union[ArchivePart, _Mapping]]] = ...) -> None: ...

class ArchivePart(_message.Message):
    __slots__ = ("number", "etag", "bytes")
    NUMBER_FIELD_NUMBER: _ClassVar[int]
    ETAG_FIELD_NUMBER: _ClassVar[int]
    BYTES_FIELD_NUMBER: _ClassVar[int]
    number: int
    etag: str
    bytes: int
    def __init__(self, number: _Optional[int] = ..., etag: _Optional[str] = ..., bytes: _Optional[int] = ...) -> None: ...

class SessionEndedRequest(_message.Message):
    __slots__ = ("session_token", "reason", "duration_s", "object_key", "bytes", "sha256", "archive_complete", "tail_live_segments", "provenance", "pins", "archive_layout", "total_samples", "segments", "pcm_sha256", "holes")
    SESSION_TOKEN_FIELD_NUMBER: _ClassVar[int]
    REASON_FIELD_NUMBER: _ClassVar[int]
    DURATION_S_FIELD_NUMBER: _ClassVar[int]
    OBJECT_KEY_FIELD_NUMBER: _ClassVar[int]
    BYTES_FIELD_NUMBER: _ClassVar[int]
    SHA256_FIELD_NUMBER: _ClassVar[int]
    ARCHIVE_COMPLETE_FIELD_NUMBER: _ClassVar[int]
    TAIL_LIVE_SEGMENTS_FIELD_NUMBER: _ClassVar[int]
    PROVENANCE_FIELD_NUMBER: _ClassVar[int]
    PINS_FIELD_NUMBER: _ClassVar[int]
    ARCHIVE_LAYOUT_FIELD_NUMBER: _ClassVar[int]
    TOTAL_SAMPLES_FIELD_NUMBER: _ClassVar[int]
    SEGMENTS_FIELD_NUMBER: _ClassVar[int]
    PCM_SHA256_FIELD_NUMBER: _ClassVar[int]
    HOLES_FIELD_NUMBER: _ClassVar[int]
    session_token: str
    reason: str
    duration_s: float
    object_key: str
    bytes: int
    sha256: str
    archive_complete: bool
    tail_live_segments: _containers.RepeatedCompositeFieldContainer[LiveSegment]
    provenance: Provenance
    pins: _containers.RepeatedCompositeFieldContainer[LivePin]
    archive_layout: ArchiveLayout
    total_samples: int
    segments: int
    pcm_sha256: str
    holes: _containers.RepeatedCompositeFieldContainer[ArchiveHole]
    def __init__(self, session_token: _Optional[str] = ..., reason: _Optional[str] = ..., duration_s: _Optional[float] = ..., object_key: _Optional[str] = ..., bytes: _Optional[int] = ..., sha256: _Optional[str] = ..., archive_complete: _Optional[bool] = ..., tail_live_segments: _Optional[_Iterable[_Union[LiveSegment, _Mapping]]] = ..., provenance: _Optional[_Union[Provenance, _Mapping]] = ..., pins: _Optional[_Iterable[_Union[LivePin, _Mapping]]] = ..., archive_layout: _Optional[_Union[ArchiveLayout, str]] = ..., total_samples: _Optional[int] = ..., segments: _Optional[int] = ..., pcm_sha256: _Optional[str] = ..., holes: _Optional[_Iterable[_Union[ArchiveHole, _Mapping]]] = ...) -> None: ...

class ArchiveHole(_message.Message):
    __slots__ = ("first_sample", "samples")
    FIRST_SAMPLE_FIELD_NUMBER: _ClassVar[int]
    SAMPLES_FIELD_NUMBER: _ClassVar[int]
    first_sample: int
    samples: int
    def __init__(self, first_sample: _Optional[int] = ..., samples: _Optional[int] = ...) -> None: ...

class SessionEndedResponse(_message.Message):
    __slots__ = ()
    def __init__(self) -> None: ...

class LivePin(_message.Message):
    __slots__ = ("speaker", "profile_uuid")
    SPEAKER_FIELD_NUMBER: _ClassVar[int]
    PROFILE_UUID_FIELD_NUMBER: _ClassVar[int]
    speaker: int
    profile_uuid: bytes
    def __init__(self, speaker: _Optional[int] = ..., profile_uuid: _Optional[bytes] = ...) -> None: ...
