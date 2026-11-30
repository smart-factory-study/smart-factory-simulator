FROM ubuntu:22.04
ENV DEBIAN_FRONTEND=noninteractive
RUN apt-get update && apt-get install -y --no-install-recommends ca-certificates curl gnupg python3 python3-pil xvfb xauth libgl1-mesa-dri && \
    curl -fsSL https://packages.osrfoundation.org/gazebo.gpg -o /usr/share/keyrings/gazebo.gpg && \
    echo "deb [signed-by=/usr/share/keyrings/gazebo.gpg] https://packages.osrfoundation.org/gazebo/ubuntu-stable jammy main" > /etc/apt/sources.list.d/gazebo.list && \
    apt-get update && apt-get install -y --no-install-recommends gz-harmonic && \
    rm -rf /var/lib/apt/lists/*
ENV LIBGL_ALWAYS_SOFTWARE=1 GZ_PARTITION=sf-vision-capture
WORKDIR /capture
COPY capture.py /capture/capture.py
ENTRYPOINT ["xvfb-run", "-a", "-s", "-screen 0 1024x768x24", "python3", "/capture/capture.py"]
