"""Temporary dimming and cooperative Quiet Mode. No vehicle publishers."""
import math
import time
from dataclasses import replace
from .library import QuietChannel

DIM_PERCENT = 5
_quiet_channel = None


def _quiet_write(active, drive, now):
  global _quiet_channel
  try:
    if _quiet_channel is None:
      if not active:
        return
      _quiet_channel = QuietChannel(writer=True)
    _quiet_channel.publish(active, drive or 0, now)
  except (OSError, ValueError):
    # A cosmetic integration failure must not interrupt the native UI.
    pass


class Gesture:
  def __init__(self):
    self.start = None
    self.allow_left = False
    self.axis = None
    self.extreme = None

  def begin(self, x, y, now, width, height, drive, *, allow_left=False):
    self.start = (x, y, now, width, height, drive)
    self.allow_left = allow_left
    self.axis = None
    self.extreme = x

  def move(self, x, y, now, drive):
    if self.start is None:
      return
    px, py, at, width, height, previous = self.start
    if (drive != previous or not all(math.isfinite(v) for v in (x, y, now)) or
        now < at or now - at > 1.0):
      self.start = None
      return
    dx, dy = x - px, y - py
    if not self.allow_left:
      if abs(dx) > width * .08:
        self.start = None
      return
    if self.axis is None and (abs(dx) >= width * .03 or abs(dy) >= height * .03):
      if abs(dx) >= 2.5 * abs(dy):
        self.axis = 'left' if dx < 0 else 'right'
      elif abs(dy) >= 2.5 * abs(dx):
        self.axis = 'vertical'
      else:
        self.start = None
        return
    if self.axis in ('left', 'right'):
      reversal = x - self.extreme if self.axis == 'left' else self.extreme - x
      if abs(dy) > height * .08 or reversal > width * .03:
        self.start = None
      self.extreme = min(self.extreme, x) if self.axis == 'left' else max(self.extreme, x)
    elif self.axis == 'vertical' and abs(dx) > width * .08:
      self.start = None

  def finish(self, x, y, now, drive):
    self.move(x, y, now, drive)
    start, self.start = self.start, None
    if start is None:
      return None
    px, py, at, width, height, _ = start
    dx, dy = x - px, y - py
    if self.allow_left and self.axis in ('left', 'right'):
      distance = -dx if self.axis == 'left' else dx
      return self.axis if now - at >= .08 and distance >= width * .18 and distance >= 2.5 * abs(dy) else None
    if now - at < .08 or abs(dy) < height * .20 or abs(dy) < 2.5 * abs(x - px):
      return None
    return 'down' if dy > 0 else 'up'


def _native():
  from openpilot.selfdrive.ui.ui_state import device, ui_state
  return device, ui_state


def _drive(ui):
  return int(ui.started_frame) if ui.started and not ui.projection_read_only else None


def _fresh_unalerted(ui, now):
  if _drive(ui) is None:
    return False
  sm = ui.sm
  topic = 'selfdriveState'
  if not (sm.valid.get(topic, False) and sm.alive.get(topic, False)):
    return False
  stamp = sm.logMonoTime[topic]
  if not 0 <= now * 1e9 - stamp <= 150_000_000:
    return False
  state = sm[topic]
  # Restore native presentation for every warning/prompt, not just critical alerts.
  return str(state.alertStatus) == 'normal' and not str(state.alertType)


def _gesture(session):
  if not hasattr(session, '_swipe_dim_gesture'):
    session._swipe_dim_gesture = Gesture()
  return session._swipe_dim_gesture


def _blocked(session, mode, ui):
  return (str(mode) != 'onroad' or _drive(ui) is None or
          bool(getattr(getattr(session, 'uniden', None), 'claimed', False)) or
          any(getattr(session, key, False) for key in ('_onroad_claimed', '_favorite_claimed', '_navigation_claimed')) or
          session.input.onroad.claimed or session.favorites.is_open)


def press(next_call, settings, *args, **kwargs):
  result = next_call(*args, **kwargs)
  session, mode, x, y = args[:4]
  gesture = _gesture(session)
  gesture.start = None
  device, ui = _native()
  now = time.monotonic()
  if _blocked(session, mode, ui) or not device.awake or not _fresh_unalerted(ui, now):
    return result
  state = session.snapshot(mode).onroad
  if (not state.camera_available or state.reverse_driver_camera or state.reversing or
      state.quick_select_open or state.slc_prompt_open or getattr(state, 'signal_prompt', None) is not None or
      state.alert.text1 or state.alert.critical):
    return result
  large = getattr(session.profile, 'value', session.profile) == 'large'
  width, height = (state.viewport_width, 1080.) if large else (476., 240.)
  # Central camera area only; outer edges, speed cards and bottom controls excluded.
  if width * .35 <= x <= width * .65 and height * .25 <= y <= height * .65:
    # Compact UI already owns native left-swipe bookmarks. Do not duplicate them.
    gesture.begin(x, y, now, width, height, _drive(ui), allow_left=large and settings.get('quiet_enabled', True))
  return result


def move(next_call, settings, *args, **kwargs):
  result = next_call(*args, **kwargs)
  session, mode, x, y = args[:4]
  _, ui = _native()
  if _blocked(session, mode, ui):
    _gesture(session).start = None
  else:
    _gesture(session).move(x, y, time.monotonic(), _drive(ui))
  return result


def release(next_call, settings, *args, **kwargs):
  session, mode, x, y = args[:4]
  device, ui = _native()
  gesture = _gesture(session)
  # Check ownership before native release resets its claimed flags.
  if _blocked(session, mode, ui):
    gesture.start = None
  direction = gesture.finish(x, y, time.monotonic(), _drive(ui))
  result = next_call(*args, **kwargs)
  if direction and _fresh_unalerted(ui, time.monotonic()) and device.awake:
    if direction in ('left', 'right') and settings.get('quiet_enabled', True):
      device._silver_flight_quiet = direction == 'left'
      device._silver_flight_quiet_drive = _drive(ui)
      _quiet_write(device._silver_flight_quiet, _drive(ui), time.monotonic())
    elif direction == 'down' and settings.get('dim_enabled', True):
      device._swipe_dim_active = True
    elif direction == 'up':
      device._swipe_dim_active = False
  return result


def cancel(next_call, settings, *args, **kwargs):
  _gesture(args[0]).start = None
  return next_call(*args, **kwargs)


def brightness(next_call, settings, *args, **kwargs):
  device = args[0]
  _, ui = _native()
  drive = _drive(ui)
  now = time.monotonic()
  quiet = bool(getattr(device, '_silver_flight_quiet', False))
  if not settings.get('quiet_enabled', True) or drive is None or getattr(device, '_silver_flight_quiet_drive', drive) != drive:
    quiet = device._silver_flight_quiet = False
  _quiet_write(quiet, drive, now)
  dim = bool(getattr(device, '_swipe_dim_active', False))
  if (not settings.get('dim_enabled', True) or not _fresh_unalerted(ui, now) or not device.awake or
      getattr(device, '_swipe_dim_drive', drive) != drive):
    dim = device._swipe_dim_active = False
  if dim and not getattr(device, '_swipe_dim_applied', False):
    device._swipe_dim_restore = float(device._brightness_filter.x)
    device._brightness_filter.x = min(DIM_PERCENT, device._swipe_dim_restore)
  elif not dim and getattr(device, '_swipe_dim_applied', False):
    device._brightness_filter.x = device._swipe_dim_restore
  device._swipe_dim_applied = dim
  device._swipe_dim_drive = drive
  if not dim:
    return next_call(*args, **kwargs)
  original = device._display_preferences
  device._display_preferences = replace(original, enabled=True, driving_brightness=DIM_PERCENT)
  try:
    return next_call(*args, **kwargs)
  finally:
    device._display_preferences = original
