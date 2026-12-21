# Voxtral Mini 3B

The small audio-language model behind captions and questions about a recording (the "listen" engine). Loaded
with `transformers` (`VoxtralForConditionalGeneration`) and `mistral-common`; `tekken.json` is the tokenizer.
The repository's `consolidated.safetensors` repeats the same weights in Mistral's own format and is not
fetched. The card states about 9.5 GB of GPU memory in bf16, audio up to 30 minutes for transcription and
40 for understanding within a 32k token context, and no system prompts. Its answers can be wrong.
