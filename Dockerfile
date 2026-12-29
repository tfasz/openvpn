# Original credit: https://github.com/jpetazzo/dockvpn
FROM alpine:3.25.1@sha256:deacde40308b959536d03736c06b3d40e090189155a25fe244ec5c606cf9dc2e AS base
LABEL org.opencontainers.image.source="https://github.com/tfasz/openvpn"\
      org.opencontainers.image.title="OpenVPN Docker Container" \
      org.opencontainers.image.description="An OpenVPN server in a Docker container with regular updates and secure defaults." \
      org.opencontainers.image.licenses="MIT"

# Install runtime dependencies from signed Alpine APK repositories (no pip/PyPI).
RUN apk add --no-cache openvpn iptables bash easy-rsa python3 py3-click py3-jinja2 tini && \
    ln -s /usr/share/easy-rsa/easyrsa /usr/local/bin && \
    { getent group openvpn >/dev/null || addgroup -g 1194 openvpn; } && \
    { getent passwd openvpn >/dev/null || adduser -D -H -h /nonexistent -u 1194 -G openvpn -s /sbin/nologin openvpn; } && \
    rm -rf /tmp/* /var/tmp/*

# Set our ENV vars, working directory, exposed port, and scripts
ENV OPENVPN=/etc/openvpn \
    PYTHONDONTWRITEBYTECODE=1
ENV EASYRSA=/usr/share/easy-rsa \
    EASYRSA_PKI=$OPENVPN/pki \
    EASYRSA_VARS_FILE=$OPENVPN/pki/vars
WORKDIR /etc/openvpn
EXPOSE 1194/udp

# Use a multi-stage build to run tests and lint in this same container.
# You can build image with test dependencies + code: docker build -t ovpn-test --target test-base .
# You can build and run tests with: docker build -t ovpn-test --target test .
FROM base AS test-base

# Install test/lint dependencies from signed Alpine APK repositories.
RUN apk add --no-cache py3-pytest py3-pytest-cov py3-pylint
# Copy whole directory and run tests + lint
COPY . /opt/ovpn-test
FROM test-base AS test
RUN cd /opt/ovpn-test && pytest -vv --cov=ovpn/ --cov-fail-under=97 --cov-report term-missing && \
    pylint ovpn/*.py tests/*.py

# If we pass our tests and lint create a container without the tests/lint libs + code.
FROM base AS default
COPY ./ovpn /opt/ovpn
RUN ln -s /opt/ovpn/ovpn_genconfig.py /usr/local/bin/ovpn_genconfig && \
    ln -s /opt/ovpn/ovpn_initpki.py /usr/local/bin/ovpn_initpki && \
    ln -s /opt/ovpn/ovpn_getclient.py /usr/local/bin/ovpn_getclient && \
    ln -s /opt/ovpn/ovpn_notify.py /usr/local/bin/ovpn_notify && \
    ln -s /opt/ovpn/ovpn_revokeclient.py /usr/local/bin/ovpn_revokeclient && \
    ln -s /opt/ovpn/ovpn_run /usr/local/bin/ovpn_run && \
    ln -s /opt/ovpn/ovpn_tlscrypt_verify /usr/local/bin/ovpn_tlscrypt_verify && \
    ln -s /opt/ovpn/ovpn_version /usr/local/bin/ovpn_version && \
    chmod a+x /opt/ovpn/ovpn_run /opt/ovpn/ovpn_tlscrypt_verify /opt/ovpn/ovpn_version /opt/ovpn/*.py
ARG OVPN_VERSION=dev
ENV OVPN_VERSION=${OVPN_VERSION}
ENTRYPOINT ["/sbin/tini", "--"]
CMD ["ovpn_run"]
