#!/usr/bin/env bash
# SYNWAVE - tools/community/setup.sh. Copyright (C) 2026 JuanenRac (Electro Hobby 3D). GPL-3.0-or-later.
# The community programs SYNWAVE is compared with, on Ubuntu 24.04: packages of the distribution, and two built from their
# own repositories at a fixed commit. They are run as programs: none of their code is part of, copied into or shipped with
# SYNWAVE. It installs system packages, so run it on a throwaway machine or in a container.
#   setup.sh DIRECTORY     (run as root or with sudo available)
set -euo pipefail
mkdir -p "$1"
cd "$1"
SUDO=""
[ "$(id -u)" = 0 ] || SUDO=sudo
ETISNOOP=8a5763bbc35cce7de698cfeac13ef3e2d9f63ae2
AUDIOENC=20d3b59de3aa330059139d54a40c368230683a7b

$SUDO apt-get update
$SUDO env DEBIAN_FRONTEND=noninteractive apt-get install --yes --no-install-recommends ca-certificates git build-essential \
  cmake automake autoconf libtool pkg-config python3 python3-numpy odr-dabmux odr-dabmod odr-padenc dablin welle.io \
  twolame ffmpeg fdkaac libfaad2 libfaad-dev libzmq3-dev libcurl4-openssl-dev librtlsdr-dev libfftw3-dev libsndfile1-dev \
  libsamplerate0-dev

fetch() { # url directory commit
  git init -q "$2"
  git -C "$2" fetch -q --depth 1 "$1" "$3"
  git -C "$2" checkout -q FETCH_HEAD
}
fetch https://github.com/Opendigitalradio/etisnoop.git etisnoop "$ETISNOOP"
(cd etisnoop && { ./bootstrap.sh && ./configure && make -j4; } > build.log 2>&1) || { tail -50 etisnoop/build.log; exit 1; }
$SUDO cp etisnoop/etisnoop /usr/local/bin/
fetch https://github.com/Opendigitalradio/ODR-AudioEnc.git audioenc "$AUDIOENC"
(cd audioenc && { ./bootstrap && ./configure && make -j4; } > build.log 2>&1) || { tail -50 audioenc/build.log; exit 1; }
$SUDO cp audioenc/odr-audioenc /usr/local/bin/
dpkg-query -W -f '${Package} ${Version}\n' odr-dabmux odr-dabmod odr-padenc dablin welle.io twolame ffmpeg fdkaac libfaad2 > versions.txt
echo "etisnoop $ETISNOOP" >> versions.txt
echo "ODR-AudioEnc $AUDIOENC" >> versions.txt
cat versions.txt
