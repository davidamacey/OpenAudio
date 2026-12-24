"""The client of the audio engine (gRPC; the contract is engine-contract/engine.proto).

`get_client()` and `get_sound_client()` give the process's client; every failure is an `EngineError`
(`EngineBusy`, `EngineRefused` or `EngineBroken`). Nothing here connects at import.
"""
