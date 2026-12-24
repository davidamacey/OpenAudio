"""The client of the audio engine (gRPC; the contract is engine-contract/engine.proto).

`get_client()`, `get_sound_client()` and `sound_clients()` give the process's clients; every failure is an `EngineError`
(`EngineBusy`, `EngineRefused` or `EngineBroken`). Nothing here connects at import.
"""
