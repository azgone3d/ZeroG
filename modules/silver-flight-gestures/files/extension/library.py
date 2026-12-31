"""Opt-in cosmetic audio gate. Never use this for native safety alerts.

Only RAM is shared; no saved vehicle preferences or master mixer changes.
Packs must call dispatch_optional themselves instead of ZeroG's automatic
sound mapping. Existing third-party packs are unaffected.
"""
import math
import mmap
import os
from pathlib import Path
import stat
import struct
import time
import zlib

PATH = Path('/dev/shm/silver-flight-quiet-v1')
BODY = struct.Struct('<4sB3xdq')
SIZE = BODY.size + 4
LEASE_SECONDS = 2.0


class QuietChannel:
  def __init__(self, path=PATH, *, writer=False):
    self.writer = writer
    flags = os.O_RDWR | os.O_CREAT if writer else os.O_RDONLY
    flags |= getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_CLOEXEC', 0)
    fd = os.open(path, flags, 0o600)
    try:
      info = os.fstat(fd)
      if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or (hasattr(os, 'getuid') and info.st_uid != os.getuid()):
        raise ValueError('Invalid Quiet Mode channel')
      if info.st_size != SIZE:
        if not writer:
          raise ValueError('Invalid Quiet Mode channel size')
        os.ftruncate(fd, SIZE)
      self.memory = mmap.mmap(fd, SIZE, access=mmap.ACCESS_WRITE if writer else mmap.ACCESS_READ)
    finally:
      os.close(fd)

  def publish(self, quiet, drive, now):
    if not self.writer or not math.isfinite(now):
      raise ValueError('Invalid Quiet Mode writer')
    body = BODY.pack(b'SFQ1', int(bool(quiet)), now, int(drive))
    self.memory[:] = body + struct.pack('<I', zlib.crc32(body))

  def active(self, now):
    raw = self.memory[:]
    if raw != self.memory[:] or not math.isfinite(now):
      return False
    body, checksum = raw[:-4], raw[-4:]
    if zlib.crc32(body) != struct.unpack('<I', checksum)[0]:
      return False
    magic, quiet, stamp, drive = BODY.unpack(body)
    return (magic == b'SFQ1' and quiet == 1 and drive > 0 and math.isfinite(stamp)
            and 0 <= now - stamp <= LEASE_SECONDS)

  def close(self):
    self.memory.close()


_reader = None


def optional_audio_allowed():
  """False only while a live gesture UI requests cosmetic audio silence."""
  global _reader
  try:
    if _reader is None:
      _reader = QuietChannel()
    return not _reader.active(time.monotonic())
  except (OSError, ValueError):
    return True


def dispatch_optional(callback, *args, **kwargs):
  """Start a cooperating pack's optional clip, or skip it in Quiet Mode.

  Does not stop a clip already playing. Do not pass native alert callbacks.
  """
  if optional_audio_allowed():
    return callback(*args, **kwargs)
  return None
