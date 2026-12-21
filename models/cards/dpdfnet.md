# DPDFNet

Removes noise from speech (the "Clean" step). A causal single-channel model that extends DeepFilterNet2
with dual-path RNN blocks, run with ONNX Runtime on the CPU through the `dpdfnet` package (which reads
`DPDFNET_MODEL_DIR`).

Two 48 kHz variants are stored: `dpdfnet8_48khz_hr` (3.63 M parameters, 7.17 G MACs, the higher quality)
and `dpdfnet2_48khz_hr` (2.58 M, 2.42 G MACs, faster). Paper: <https://arxiv.org/abs/2512.16420>.
