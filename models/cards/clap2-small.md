# CLAP2-S (LAION-Audio-XL)

The smaller fallback for CLAP2-L: same `open_clip` calls, 104 M parameters, 512 dimensions. Its vectors are not
comparable with CLAP2-L's, so switching needs a new column size and a re-embedding of every recording.
Fetched only with `--only clap2-small`.
