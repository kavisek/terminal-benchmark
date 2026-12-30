FROM python:3.15-alpine

# Install GNU tools because the BusyBox versions lack common options.
RUN apk add --no-cache bash coreutils diffutils findutils gawk git grep patch perl sed \
    && adduser -D -u 1000 agent \
    && mkdir /workspace \
    && chown agent:agent /workspace

# Set an identity, and stop git from waiting for an editor.
RUN git config --system user.name "Agent" \
    && git config --system user.email "agent@example.com" \
    && git config --system init.defaultBranch main \
    && git config --system core.editor true

USER agent
WORKDIR /workspace

CMD ["sleep", "infinity"]
