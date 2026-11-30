FROM debian:bookworm-slim

ARG DEBIAN_FRONTEND=noninteractive
ARG BUILD_PARALLEL=2

RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        build-essential \
        cmake \
        libopenmpi-dev \
        openmpi-bin \
        openssh-server \
        openssh-client \
        procps \
        python3 \
        ca-certificates \
    && rm -rf /var/lib/apt/lists/*

RUN groupadd --gid 10001 hpcuser \
    && useradd --uid 10001 --gid hpcuser --create-home --shell /bin/bash hpcuser \
    && mkdir -p /run/sshd /opt/hpc/private /opt/hpc/public /opt/agrochaco/bin /opt/agrochaco/results \
    && chown -R hpcuser:hpcuser /home/hpcuser /opt/agrochaco/results

COPY motor/ /opt/agrochaco/motor/
COPY hpc/mpi_probe.cpp /opt/agrochaco/hpc/mpi_probe.cpp
COPY hpc/config/ssh_config /etc/agrochaco/ssh_config
COPY hpc/scripts/entrypoint.sh /usr/local/bin/hpc-entrypoint
COPY hpc/scripts/provision-ssh.sh /usr/local/bin/hpc-provision-ssh
COPY hpc/scripts/remote-launch.sh /opt/agrochaco/bin/remote-launch
COPY hpc/scripts/remote-cancel.sh /opt/agrochaco/bin/remote-cancel
COPY hpc/scripts/rank-wrapper.sh /opt/agrochaco/bin/rank-wrapper

RUN printf '\nHostKey /etc/ssh/ssh_host_ed25519_key\nPermitRootLogin no\nPasswordAuthentication no\nKbdInteractiveAuthentication no\nPubkeyAuthentication yes\nAuthorizedKeysFile .ssh/authorized_keys\nAllowUsers hpcuser\nUsePAM no\n' >> /etc/ssh/sshd_config \
    && chmod 755 /usr/local/bin/hpc-entrypoint /usr/local/bin/hpc-provision-ssh /opt/agrochaco/bin/remote-launch /opt/agrochaco/bin/remote-cancel /opt/agrochaco/bin/rank-wrapper \
    && cmake -S /opt/agrochaco/motor -B /opt/agrochaco/motor/build -DCMAKE_BUILD_TYPE=Release \
    && cmake --build /opt/agrochaco/motor/build --parallel "${BUILD_PARALLEL}" \
    && test -x /opt/agrochaco/motor/bin/agrochaco_mpi \
    && test -x /opt/agrochaco/motor/bin/agrochaco_hibrido \
    && test -x /opt/agrochaco/motor/bin/test_motor_mpi \
    && mpicxx -std=c++17 -O2 /opt/agrochaco/hpc/mpi_probe.cpp -o /opt/agrochaco/bin/mpi_probe \
    && chown -R hpcuser:hpcuser /opt/agrochaco

ENV HPC_USER=hpcuser \
    HPC_HOME=/home/hpcuser \
    HPC_ENGINE_DIR=/opt/agrochaco/motor/bin \
    HPC_CONFIG_DIR=/opt/agrochaco/motor/config \
    HPC_HOSTFILE=/opt/agrochaco/config/hostfile \
    HPC_RESULTS_DIR=/opt/agrochaco/results \
    OMPI_MCA_btl_vader_single_copy_mechanism=none \
    OMPI_MCA_plm_rsh_agent=/usr/bin/ssh

WORKDIR /opt/agrochaco

ENTRYPOINT ["/usr/local/bin/hpc-entrypoint"]
CMD ["sleep", "infinity"]
