# LaTeX worker image (ADR-0001, architecture section 7, MT-M3).
# Stage 1 installs a minimal TeX Live from a frozen repository; stage 2 is the runtime:
# Debian slim, python3 (stdlib only), the TeX tree and the worker code. No perl, no
# compilers, no network tools. The sandbox itself (read-only root, tmpfs, limits,
# internal network) is set in infra/compose/compose.yaml.

# --- Stage 1: TeX Live -------------------------------------------------------------
FROM debian:trixie-slim AS texlive

# Frozen TeX Live 2025 (reproducible builds). The fallback is a second TUG historic mirror.
ARG TL_REPO=https://ftp.math.utah.edu/pub/tex/historic/systems/texlive/2025/tlnet-final
ARG TL_REPO_FALLBACK=https://ftp.tu-chemnitz.de/pub/tug/historic/systems/texlive/2025/tlnet-final

RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        ca-certificates gnupg libfontconfig1 perl wget xz-utils \
    && rm -rf /var/lib/apt/lists/*

COPY texlive.profile tl-packages.txt texmf.cnf /tmp/tl/

RUN set -eu; \
    repo=""; \
    for candidate in "$TL_REPO" "$TL_REPO_FALLBACK"; do \
        if wget -q -O /tmp/tl/install-tl.tar.gz "$candidate/install-tl-unx.tar.gz"; then \
            repo="$candidate"; break; \
        fi; \
        echo "TeX Live repository not reachable: $candidate"; \
    done; \
    test -n "$repo"; \
    echo "TeX Live repository used: $repo"; \
    mkdir /tmp/tl/install-tl; \
    tar -xzf /tmp/tl/install-tl.tar.gz --strip-components=1 -C /tmp/tl/install-tl; \
    /tmp/tl/install-tl/install-tl --profile /tmp/tl/texlive.profile --repository "$repo"; \
    ln -s "$(ls /opt/texlive/bin)" /opt/texlive/bin/current; \
    export PATH="/opt/texlive/bin/current:$PATH"; \
    tlmgr install $(cat /tmp/tl/tl-packages.txt); \
    cat /tmp/tl/texmf.cnf >> /opt/texlive/texmf.cnf; \
    mktexlsr; \
    fmtutil-sys --byfmt xelatex; \
    rm -rf /opt/texlive/texmf-dist/doc /opt/texlive/texmf-dist/source \
        /opt/texlive/tlpkg/backups /opt/texlive/install-tl* /tmp/tl

# --- Stage 2: runtime --------------------------------------------------------------
FROM debian:trixie-slim

RUN apt-get update \
    && apt-get install -y --no-install-recommends fontconfig python3 \
    && rm -rf /var/lib/apt/lists/*

COPY --from=texlive /opt/texlive /opt/texlive
COPY fonts.conf /etc/fonts/conf.d/09-texlive.conf
# Build the system font cache now: at run time the root filesystem is read-only.
RUN fc-cache -s && fc-list | grep -q "Libertinus Serif"

COPY latex_worker /app/latex_worker

# Every write goes to the tmpfs at /tmp. The kpathsea variables repeat texmf.cnf.
ENV PATH=/opt/texlive/bin/current:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin \
    HOME=/tmp \
    XDG_CACHE_HOME=/tmp/.cache \
    TEXMFHOME=/tmp/texmf \
    TEXMFVAR=/tmp/texmf-var \
    TEXMFCONFIG=/tmp/texmf-config \
    openin_any=p \
    openout_any=p \
    shell_escape=f \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

USER 10001:10001
WORKDIR /app
EXPOSE 8080
CMD ["python3", "-m", "latex_worker"]
