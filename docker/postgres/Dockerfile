# syntax=docker/dockerfile:1
# OpenAudio's PostgreSQL: the pgvector project's PostgreSQL 18 image plus VectorChord (`vchordrq` indexes on
# the speaker embeddings). VectorChord is the maintained fork https://github.com/pgsty/vchord; its
# docs install the release .deb into your own image and mark TensorChord's images obsolete:
# https://vchord.pgsty.com/docs/vchord/getting-started/installation/
# The method is that of OpenProcessor's docker/postgres/Dockerfile.
#
# The .deb depends on the distribution's postgresql-18-pgvector, which this base does not register (it
# builds pgvector from source), so only the library and extension files are unpacked and copied.
# vchord must be preloaded (`-c shared_preload_libraries=vchord,...`, set by docker-compose.yml); the
# sample configuration is edited too, so a plain `docker run` preloads it.
# It runs as postgres (999:999), never root: the data folder and the named volume made from it already
# belong to that user, and the entrypoint calls gosu only when started as root, so gosu is removed. The
# database password comes from the environment, not from secret files a non-root user could not read.
ARG BASE=pgvector/pgvector:0.8.7-pg18-trixie@sha256:ab49524d18df7200b74ac9a475e1db6297fc1eb57da4c214c63d10ecc4b754fa

FROM ${BASE} AS vchord
SHELL ["/bin/bash", "-o", "pipefail", "-c"]
ADD --checksum=sha256:35f311f4015b82d8f375dbb93bbe6137c75618a69bb08bfcc019226c182ed99d \
    https://github.com/pgsty/vchord/releases/download/1.5.0/postgresql-18-vchord_1.5.0-1_amd64.deb /tmp/vchord.deb
RUN mkdir /out \
    && dpkg-deb -x /tmp/vchord.deb /out \
    && test -f /out/usr/lib/postgresql/18/lib/vchord.so \
    && test -f /out/usr/share/postgresql/18/extension/vchord.control

FROM ${BASE}
SHELL ["/bin/bash", "-o", "pipefail", "-c"]
# Debian security fixes the pinned base predates. Packages from the PostgreSQL apt repository are held, so
# the server VectorChord was built for is not replaced. GnuPG only verified the base's own apt setup and
# nothing runs it, so it goes (with what only it needed) instead of carrying its CVEs.
RUN dpkg-query -W -f='${Package} ${Version}\n' | awk '$2 ~ /pgdg/ {print $1}' | xargs -r apt-mark hold \
    && apt-mark showhold | grep -qx postgresql-18 \
    && apt-get update \
    && apt-get upgrade -y --no-install-recommends \
    && apt-get purge -y --auto-remove gnupg dirmngr gpg gpg-agent gpgsm gpgconf gnupg-l10n \
    && rm -rf /var/lib/apt/lists/* /usr/local/bin/gosu
COPY --from=vchord /out/usr/lib/postgresql/18/lib/ /usr/lib/postgresql/18/lib/
COPY --from=vchord /out/usr/share/postgresql/18/extension/ /usr/share/postgresql/18/extension/
RUN sed -i "s/^#shared_preload_libraries = ''/shared_preload_libraries = 'vchord'/" \
        /usr/share/postgresql/postgresql.conf.sample \
    && grep -q "^shared_preload_libraries = 'vchord'" /usr/share/postgresql/postgresql.conf.sample
LABEL org.opencontainers.image.title="openaudio-postgres" \
      org.opencontainers.image.description="PostgreSQL 18 with pgvector 0.8.7 and VectorChord 1.5.0" \
      org.opencontainers.image.licenses="AGPL-3.0-only"
USER 999:999
