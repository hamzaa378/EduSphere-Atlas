FROM python:3.12-slim-bookworm
RUN apt-get update && apt-get install -y --no-install-recommends gcc g++ nodejs default-jdk-headless golang-go ruby php-cli perl node-typescript \
    && rm -rf /var/lib/apt/lists/* \
    && groupadd -g 10001 judge && useradd -u 10001 -g 10001 -r judge
COPY worker.py debug_trace.py languages.json project_bundle.py comparison.py /opt/edusphere/
USER 10001:10001
WORKDIR /tmp
ENTRYPOINT ["python3", "-I", "/opt/edusphere/worker.py"]
