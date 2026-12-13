# SpriteSomething (flohgh fork, master branch)
# https://github.com/flohgh/SpriteSomething
FROM python:3.8

WORKDIR /opt/spritesomething

# Clone the source (contains SpriteSomething.py + source/ + resources/).
# No releases are published on this fork, so use the master branch.
RUN apt-get update \
    && apt-get install -y --no-install-recommends git \
    && rm -rf /var/lib/apt/lists/*
RUN git clone --depth 1 https://github.com/flohgh/SpriteSomething.git .

# Third-party dependencies used by the app
# (tkinter ships with the base image)
RUN pip install --no-cache-dir numpy Pillow==6.2.2 setuptools

ENTRYPOINT ["python3", "SpriteSomething.py"]
