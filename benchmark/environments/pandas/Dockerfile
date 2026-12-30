FROM python:3.15-alpine

# Install GNU tools because the BusyBox versions lack common options.
RUN apk add --no-cache bash coreutils findutils gawk grep sed \
    && adduser -D -u 1000 agent \
    && mkdir /workspace \
    && chown agent:agent /workspace

RUN pip install --no-cache-dir --only-binary=:all: pandas openpyxl

USER agent
WORKDIR /workspace

CMD ["sleep", "infinity"]
