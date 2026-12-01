FROM nginx:alpine
RUN apk add --no-cache python3 iptables util-linux
COPY network_guard.py /opt/km-dev/network_guard.py
COPY ingress/nginx.conf /etc/nginx/nginx.conf
COPY ingress/tls_entrypoint.py /opt/km-dev/tls_entrypoint.py
ARG KM_DEV_INGRESS_SHA
LABEL org.opencontainers.image.revision=$KM_DEV_INGRESS_SHA km.environment=dev_isolated
ENTRYPOINT ["python3", "/opt/km-dev/network_guard.py"]
CMD ["python3", "/opt/km-dev/tls_entrypoint.py"]
