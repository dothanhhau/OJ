FROM gcc:14-bookworm
RUN apt-get update && apt-get install -y --no-install-recommends python3 && rm -rf /var/lib/apt/lists/*
COPY execute.py /opt/execute.py
USER 65534:65534
WORKDIR /tmp
ENTRYPOINT ["python3", "-I", "/opt/execute.py"]
