"""Films that are files of their own and have sound: Ultima IX's (MPEG-1) and Ultima Online's
(Bink). PyAV reads them, which brings FFmpeg along.
"""

from __future__ import annotations

__all__ = ["Video", "film_set"]

import shutil
from bisect import bisect_right
from fractions import Fraction
from pathlib import Path
from threading import Lock
from typing import Any, Iterable, Iterator

import av
from PIL import Image

from titan.animations import Animation, AnimationSet, Figure, Move
from titan.audio import SoundFile, wav_file
from titan.errors import InvalidDataError

_USUAL_RATE = 25


def _decoded(container: Any, *streams: Any) -> Iterator[tuple[int, Any]]:
    """What the *streams* hold from here on: the number of its stream and each picture or piece
    of sound. Damaged packets are left out, as players do."""
    damaged = av.error.InvalidDataError
    for packet in container.demux(streams):
        try:
            frames = packet.decode()
        except damaged:
            continue
        for frame in frames:
            yield packet.stream.index, frame


def _pictures(container: Any, stream: Any) -> Iterator[Any]:
    return (f for _, f in _decoded(container, stream) if f.pts is not None)


class Video:
    """The film in the file *path*, which stays open as long as this is used. Any thread may
    ask for a picture."""

    def __init__(self, path: Path) -> None:
        self._container: Any = None
        self.path = path
        self._lock = Lock()
        self._start()
        packets = [
            packet
            for packet in self._container.demux(self._stream)
            if packet.size and packet.pts is not None
        ]
        if not packets:
            raise InvalidDataError(f"{path.name} has no pictures")
        self._moments = sorted({packet.pts for packet in packets})
        keys = sorted((p.pts, p.dts) for p in packets if p.is_keyframe)
        self._keys = [moment for moment, _ in keys] or self._moments[:1]
        """The pictures that don't build on another, by when they are shown ..."""
        self._read_at = [at for _, at in keys]
        """... and when they are read: before others that are shown first."""
        if len(self._keys) > 1:  # else it would take reading the whole film
            self._drop_what_is_cut_off()

        codec, rate = self._stream.codec_context, self._stream.average_rate
        rate = float(rate or _USUAL_RATE)
        unit = float(self._stream.time_base)
        starts = [(moment - self._moments[0]) * unit for moment in self._moments]
        marks = [round(1000 * at) for at in (*starts, starts[-1] + 1 / rate)]
        self.times = tuple(b - a for a, b in zip(marks, marks[1:]))
        """How long each picture is shown, in milliseconds. Rounded so that they add up to
        the film's length: the sound goes with it."""
        self.details = {
            "pictures": len(self.times),
            "pictures_per_second": round(rate, 2),
            "video": codec.codec.long_name,
        }
        self.has_sound = bool(self._container.streams.audio)
        if self.has_sound:
            heard = self._container.streams.audio[0].codec_context
            self.details["sound"] = (
                f"{heard.codec.long_name}, {heard.sample_rate:,} Hz, {heard.layout.name}"
            )
        self._start()

    def __del__(self) -> None:
        """PyAV's objects refer to each other, and would keep the file open for long."""
        if self._container is not None:
            self._container.close()

    def _open(self) -> Any:
        broken = av.error.InvalidDataError, av.error.EOFError
        try:
            container = av.open(str(self.path))
        except broken as error:
            raise InvalidDataError(f"{self.path.name} isn't a film") from error
        if not container.streams.video:
            container.close()
            raise InvalidDataError(f"{self.path.name} has no pictures")
        return container

    def _drop_what_is_cut_off(self) -> None:
        """Most of Ultima IX's films end within a picture, which no player shows. It would
        be the last but one: the last is stored before those that build on it."""
        self._jump(len(self._keys) - 2)
        there = {frame.pts for frame in (self._shown, *self._coming) if frame}
        if not there:
            raise InvalidDataError(f"{self.path.name} is damaged")
        self._moments = [m for m in self._moments if m < min(there) or m in there]

    # -- pictures ------------------------------------------------------------------------

    def _start(self) -> None:
        """Go to the start of the film."""
        if self._container is not None:
            self._container.close()
        self._container = self._open()
        self._stream = self._container.streams.video[0]
        self._coming = _pictures(self._container, self._stream)
        self._shown: Any = None

    def _jump(self, key: int) -> None:
        """Go to key picture *key*, or a little before or after it."""
        if key:
            try:
                self._container.seek(self._read_at[key], stream=self._stream)
            except av.error.FFmpegError:
                pass
            else:
                self._coming = _pictures(self._container, self._stream)
                self._shown = next(self._coming, None)
                # The next key picture has to be among what comes.
                if self._shown and self._shown.pts <= self._keys[key + 1]:
                    return
        self._start()

    def image(self, number: int) -> Image.Image:
        """Picture *number*. The one after the last takes a millisecond, another one some
        more; in a Bink film up to a second, as those can only be read from the start."""
        wanted = self._moments[number]
        with self._lock:
            # From the key picture before the last one: those between two build on both.
            key = max(0, bisect_right(self._keys, wanted) - 2)
            here = self._shown.pts if self._shown else None
            if here is None or not self._keys[key] <= here <= wanted:
                self._jump(key)
            while self._shown is None or self._shown.pts < wanted:
                following = next(self._coming, None)
                if following is None:
                    break
                self._shown = following
            if self._shown is None:
                raise InvalidDataError(f"{self.path.name} is damaged")
            return self._shown.to_image().convert("RGBA")

    # -- the film as files ---------------------------------------------------------------

    def sound(self) -> SoundFile:
        """What is heard, as a WAV file. It starts with the first picture."""
        container = self._open()
        try:
            stream = container.streams.audio[0]
            codec = stream.codec_context
            channels = len(codec.layout.channels)
            resampler = av.AudioResampler("s16", codec.layout.name, codec.sample_rate)
            samples = [
                part.to_ndarray().tobytes()
                for frame in (*(f for _, f in _decoded(container, stream)), None)
                for part in resampler.resample(frame)
            ]
            return wav_file(
                b"".join(samples), codec.sample_rate, channels=channels, width=2
            )
        finally:
            container.close()

    def write(self, path: Path) -> Path:
        """Write the film as a video that today's players know, to *path* and an extension of
        its own: MPEG-1 as it is (``.mpg``), others converted (``.mp4``)."""
        if "mpeg" in self._container.format.name:
            path = path.with_name(path.name + ".mpg")
            shutil.copyfile(self.path, path)
            return path
        path = path.with_name(path.name + ".mp4")
        source = self._open()
        try:
            with av.open(str(path), "w") as target:
                self._convert(source, target)
        finally:
            source.close()
        return path

    @staticmethod
    def _convert(source: Any, target: Any) -> None:
        seen = source.streams.video[0]
        rate = seen.average_rate or _USUAL_RATE
        video = target.add_stream("h264", rate=rate, options={"crf": "16"})
        settings, stored = video.codec_context, seen.codec_context
        settings.width, settings.height = stored.width, stored.height
        settings.pix_fmt = "yuv420p"
        made = {seen.index: video}
        for heard in source.streams.audio[:1]:
            codec = heard.codec_context
            made[heard.index] = target.add_stream(
                "aac", rate=codec.sample_rate, layout=codec.layout.name
            )
        said = 0
        for index, frame in _decoded(source, *(source.streams[n] for n in made)):
            if (
                index != seen.index
            ):  # only some pieces of a Bink film's sound have a time
                frame.pts, said = said, said + frame.samples
                frame.time_base = Fraction(1, frame.sample_rate)
            target.mux(made[index].encode(frame))
        for stream in made.values():
            target.mux(stream.encode(None))


def film_set(films: Iterable[tuple[int, str, Path]]) -> AnimationSet:
    """Films as a set of animations: each one's number, title and file."""
    found = {number: (title, path) for number, title, path in films}

    def read(number: int, _move: int, _side: str) -> Animation:
        video = Video(found[number][1])
        return Animation(
            video.times,
            video.image,
            details=video.details,
            sound=video.sound if video.has_sound else None,
            video=video.write,
        )

    return AnimationSet(
        (Figure(n, title, (Move(0),), path.name) for n, (title, path) in found.items()),
        read,
    )
