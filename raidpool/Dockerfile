ARG BUILD_FROM
FROM ${BUILD_FROM}

SHELL ["/bin/bash", "-o", "pipefail", "-c"]
ENV DEBIAN_FRONTEND=noninteractive \
    PYTHONUNBUFFERED=1

# Grundpakete
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        python3 \
        python3-paho-mqtt \
        mergerfs \
        fuse3 \
        ntfs-3g \
        cifs-utils \
        nfs-common \
        samba \
        samba-common-bin \
        samba-vfs-modules \
        procps \
        curl \
        smbclient \
        iproute2 \
        iputils-arping \
        attr \
        smartmontools \
        util-linux \
        e2fsprogs \
        xfsprogs \
        btrfs-progs \
        exfatprogs \
        mdadm \
        hdparm \
        kmod \
    && rm -rf /var/lib/apt/lists/*

# Optional: Windows-Netzwerkumgebung (wsdd)
RUN apt-get update \
    && (apt-get install -y --no-install-recommends wsdd || echo "wsdd nicht verfügbar") \
    && rm -rf /var/lib/apt/lists/*

# Optional: ntfsck (echte NTFS-Prüfung/Reparatur unter Linux, Paket ntfsprogs-plus aus trixie-backports).
# Wird getrennt unter /opt/ntfsplus abgelegt, damit es nicht mit den Werkzeugen von ntfs-3g kollidiert.
RUN echo "deb http://deb.debian.org/debian trixie-backports main" > /etc/apt/sources.list.d/backports.list \
    && apt-get update \
    && mkdir -p /tmp/ntfsplus /opt/ntfsplus \
    && cd /tmp/ntfsplus \
    && (apt-get download -t trixie-backports ntfsprogs-plus \
        && dpkg-deb -x ntfsprogs-plus_*.deb /opt/ntfsplus \
        && LIBDIR="$(dirname "$(find /opt/ntfsplus -name 'lib*.so*' | head -1)" 2>/dev/null || echo /opt/ntfsplus/usr/lib)" \
        && BIN="$(find /opt/ntfsplus -type f -name ntfsck | head -1)" \
        && printf '#!/bin/sh\nLD_LIBRARY_PATH="%s" exec "%s" "$@"\n' "$LIBDIR" "$BIN" > /usr/local/bin/ntfsck \
        && chmod 755 /usr/local/bin/ntfsck \
        && /usr/local/bin/ntfsck --help >/dev/null 2>&1 || /usr/local/bin/ntfsck -h >/dev/null 2>&1 || true \
        || echo "ntfsck nicht verfügbar – es wird ntfsfix verwendet") \
    && rm -rf /tmp/ntfsplus /etc/apt/sources.list.d/backports.list /var/lib/apt/lists/*

# Externe Sicherung (restic, rclone für Cloud-Anbieter, ssh für SFTP), Vorschaubilder, Medienserver, NFS
RUN apt-get update \
    && apt-get install -y --no-install-recommends restic rclone openssh-client python3-pil python3-yaml ca-certificates openssl \
    && (apt-get install -y --no-install-recommends minidlna || echo "minidlna nicht verfügbar") \
    && (apt-get install -y --no-install-recommends unfs3 || echo "unfs3 nicht verfügbar") \
    && (apt-get install -y --no-install-recommends 7zip || apt-get install -y --no-install-recommends p7zip-full || echo "7-Zip nicht verfügbar") \
    && (apt-get install -y --no-install-recommends unar || echo "unar (RAR) nicht verfügbar") \
    && (apt-get install -y --no-install-recommends poppler-utils || echo "pdftotext nicht verfügbar") \
    && (apt-get install -y --no-install-recommends antiword catdoc || echo "antiword/catdoc nicht verfügbar") \
    && rm -rf /var/lib/apt/lists/* \
    && ([ -e /usr/bin/fusermount ] || ln -s /usr/bin/fusermount3 /usr/bin/fusermount) \
    && (grep -q '^user_allow_other' /etc/fuse.conf 2>/dev/null || echo user_allow_other >> /etc/fuse.conf)

# Aktuelles rclone (Cloud-Konten: OneDrive/Google ändern ihre Schnittstellen laufend) – sonst bleibt das aus Debian
RUN ARCH="$(dpkg --print-architecture)" \
    && (curl -fsSL -o /tmp/rclone.deb "https://downloads.rclone.org/rclone-current-linux-${ARCH}.deb" \
        && dpkg -i /tmp/rclone.deb || echo "rclone aus Debian wird verwendet") \
    && rm -f /tmp/rclone.deb

# Freigabe-Links, direkter Weg: Let's-Encrypt-Zertifikat über Cloudflare-DNS
RUN apt-get update \
    && (apt-get install -y --no-install-recommends certbot python3-certbot-dns-cloudflare python3-venv \
        || echo "certbot nicht verfügbar") \
    && rm -rf /var/lib/apt/lists/*

# Freigabe-Links, Peer-to-Peer (WebRTC): aiortc in eigener Umgebung, optional
RUN (python3 -m venv /opt/p2p && /opt/p2p/bin/pip install --no-cache-dir aiortc) \
    || (echo "aiortc nicht verfügbar – Peer-to-Peer bleibt aus" && rm -rf /opt/p2p)

# Terminal im Dateimanager: übliche Werkzeuge wie in der Terminal-&-SSH-App
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        nano vim-tiny less htop curl wget jq git zip unzip tree rsync bash-completion iputils-ping dnsutils ffmpeg \
    && rm -rf /var/lib/apt/lists/*

# Videos per Grafikeinheit umwandeln (VAAPI): die kleinen Intel-Treiber sind dabei; der große AMD-Treiber (Mesa)
# wird erst geladen, wenn RAIDPool eine AMD-Grafik findet (siehe nas/transcode.py)
RUN apt-get update \
    && (apt-get install -y --no-install-recommends intel-media-va-driver i965-va-driver \
        || echo "Intel-VAAPI-Treiber nicht verfügbar – Videos werden mit dem Prozessor umgewandelt") \
    && rm -rf /var/lib/apt/lists/*

COPY rootfs /

# Terminal: xterm.js (Anzeige im Browser) und die Home-Assistant-Kommandozeile „ha“
ARG BUILD_ARCH
RUN mkdir -p /opt/nas/web/vendor/xterm /tmp/xt && cd /tmp/xt \
    && (curl -fsSL https://registry.npmjs.org/@xterm/xterm/-/xterm-5.5.0.tgz | tar xz \
        && cp package/lib/xterm.js package/css/xterm.css /opt/nas/web/vendor/xterm/ && rm -rf package \
        && curl -fsSL https://registry.npmjs.org/@xterm/addon-fit/-/addon-fit-0.10.0.tgz | tar xz \
        && cp package/lib/addon-fit.js /opt/nas/web/vendor/xterm/ \
        || echo "xterm.js nicht verfügbar – Terminal bleibt aus") \
    && rm -rf /tmp/xt \
    && (curl -fsSL -o /usr/local/bin/ha "https://github.com/home-assistant/cli/releases/latest/download/ha_${BUILD_ARCH}" \
        && chmod 755 /usr/local/bin/ha || (rm -f /usr/local/bin/ha; echo "ha-Kommandozeile nicht verfügbar"))
RUN chmod 755 /etc/services.d/nas/run /etc/services.d/nas/finish /opt/nas/nas/dfree.py
