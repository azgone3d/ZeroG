"""Temporary dimming and cooperative Quiet Mode. No vehicle publishers."""
import math
import time
from dataclasses import replace
from .library import QuietChannel

DIM_PERCENT = 1
VERSION = '0.4.1'
DOUBLE_LEFT_WINDOW = .65
START_X = (.20, .80)
START_Y = (.18, .78)
MIN_TIME = .04
MAX_TIME = 1.5
DOMINANCE = 1.4
HORIZONTAL_DISTANCE = .08
VERTICAL_DISTANCE = .12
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
        now < at or now - at > MAX_TIME):
      self.start = None
      return
    dx, dy = x - px, y - py
    if not self.allow_left:
      if abs(dx) > width * .15:
        self.start = None
      return
    # Let the first part of a thumb stroke settle instead of cancelling early
    # diagonal jitter. The final stroke must still have a clear direction.
    if self.axis is None and max(abs(dx), abs(dy)) >= min(width, height) * .055:
      if abs(dx) >= DOMINANCE * abs(dy):
        self.axis = 'left' if dx < 0 else 'right'
      elif abs(dy) >= DOMINANCE * abs(dx):
        self.axis = 'vertical'
    if self.axis in ('left', 'right'):
      reversal = x - self.extreme if self.axis == 'left' else self.extreme - x
      if abs(dy) > height * .15 or reversal > width * .06:
        self.start = None
      self.extreme = min(self.extreme, x) if self.axis == 'left' else max(self.extreme, x)
    elif self.axis == 'vertical' and abs(dx) > width * .15:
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
      return self.axis if now - at >= MIN_TIME and distance >= width * HORIZONTAL_DISTANCE and distance >= DOMINANCE * abs(dy) else None
    if self.allow_left and self.axis is None:
      return None
    if now - at < MIN_TIME or abs(dy) < height * VERTICAL_DISTANCE or abs(dy) < DOMINANCE * abs(x - px):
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


def _stationary(state):
  speed = getattr(state, 'speed_mps', None)
  return type(speed) in (int, float) and math.isfinite(speed) and 0 <= speed <= .1


def _notice(device, ui, settings, text, *, state=None, debug=False):
  if not settings.get('feedback_enabled', True):
    return
  if debug and (not settings.get('debug_enabled', False) or not _stationary(state)):
    return
  device._swipe_feedback = (text, time.monotonic() + 1.8, _drive(ui))


def _rejection(session, mode, ui, device, now):
  if str(mode) != 'onroad' or _drive(ui) is None:
    return 'Driving screen only'
  if bool(getattr(getattr(session, 'uniden', None), 'claimed', False)):
    return 'Uniden owns this touch'
  if _blocked(session, mode, ui):
    return 'A native control owns this touch'
  if not device.awake:
    return 'Wake the screen first'
  if not _fresh_unalerted(ui, now):
    return 'Waiting for fresh, alert-free status'
  return None


def _clear_left(session):
  session._silver_flight_pending_left = None


def _quiet(device, ui, settings, active):
  device._silver_flight_quiet = active
  device._silver_flight_quiet_drive = _drive(ui)
  _quiet_write(active, _drive(ui), time.monotonic())
  _notice(device, ui, settings, 'Swipe left: quiet requested' if active else 'Swipe right: theme audio restored')


def _overlay_blocked(state):
  return (not state.camera_available or state.reverse_driver_camera or state.reversing or
          state.quick_select_open or state.slc_prompt_open or getattr(state, 'signal_prompt', None) is not None or
          state.alert.text1 or state.alert.critical or getattr(state.alert, 'user_prompt', False))


def _poll_left(session, mode, device, ui, settings, now):
  pending = getattr(session, '_silver_flight_pending_left', None)
  if pending is None:
    return
  drive, released, second = pending
  if (not settings.get('double_left_enabled', True) or drive != _drive(ui) or now < released or
      _rejection(session, mode, ui, device, now) or _overlay_blocked(session.snapshot(mode).onroad)):
    _clear_left(session)
    return
  deadline = released + DOUBLE_LEFT_WINDOW if second is None else second + MAX_TIME
  if now > deadline:
    _clear_left(session)
    # Once another touch begins, an abandoned/invalid second stroke cancels the
    # sequence rather than producing a delayed Quiet Mode action.
    if second is None and settings.get('quiet_enabled', True):
      _quiet(device, ui, settings, True)


def _bookmark(session, device, ui, settings):
  # Reuse the native favorite's fresh-state authority and bookmark callback.
  # Do not directly publish messages or call the unguarded raw bookmark field.
  try:
    from openpilot.starpilot.favorites.actions import BOOKMARK
    action = session._native_favorite_actions().get(BOOKMARK)
    accepted = bool(action is not None and action.available and action.invoke is not None and action.invoke())
  except Exception:
    accepted = False
  _notice(device, ui, settings, 'Bookmark requested' if accepted else 'Bookmark unavailable')


def render_tick(next_call, settings, *args, **kwargs):
  result = next_call(*args, **kwargs)
  session, mode = args[:2]
  device, ui = _native()
  _poll_left(session, mode, device, ui, settings, time.monotonic())
  return result


def press(next_call, settings, *args, **kwargs):
  result = next_call(*args, **kwargs)
  session, mode, x, y = args[:4]
  gesture = _gesture(session)
  gesture.start = None
  device, ui = _native()
  now = time.monotonic()
  state = session.snapshot(mode).onroad if str(mode) == 'onroad' else None
  if reason := _rejection(session, mode, ui, device, now):
    _clear_left(session)
    _notice(device, ui, settings, reason, state=state, debug=True)
    return result
  if _overlay_blocked(state):
    _clear_left(session)
    _notice(device, ui, settings, 'Close overlays or prompts first', state=state, debug=True)
    return result
  large = getattr(session.profile, 'value', session.profile) == 'large'
  width, height = (state.viewport_width, 1080.) if large else (536., 240.)
  # Central camera area only; outer edges, speed cards and bottom controls excluded.
  if width * START_X[0] <= x <= width * START_X[1] and height * START_Y[0] <= y <= height * START_Y[1]:
    _poll_left(session, mode, device, ui, settings, now)
    pending = getattr(session, '_silver_flight_pending_left', None)
    if pending is not None:
      drive, released, second = pending
      if large and second is None and 0 <= now - released <= DOUBLE_LEFT_WINDOW:
        session._silver_flight_pending_left = (drive, released, now)
      else:
        _clear_left(session)
    # Compact UI already owns native left-swipe bookmarks. Do not duplicate them.
    gesture.begin(x, y, now, width, height, _drive(ui), allow_left=large and
                  (settings.get('quiet_enabled', True) or settings.get('double_left_enabled', True)))
  else:
    _clear_left(session)
    _notice(device, ui, settings, 'Start in the outlined center area', state=state, debug=True)
  return result


def move(next_call, settings, *args, **kwargs):
  result = next_call(*args, **kwargs)
  session, mode, x, y = args[:4]
  _, ui = _native()
  if _blocked(session, mode, ui):
    _gesture(session).start = None
    _clear_left(session)
  else:
    _gesture(session).move(x, y, time.monotonic(), _drive(ui))
  return result


def release(next_call, settings, *args, **kwargs):
  session, mode, x, y = args[:4]
  device, ui = _native()
  gesture = _gesture(session)
  was_started = gesture.start is not None
  # Check ownership before native release resets its claimed flags.
  if _blocked(session, mode, ui):
    gesture.start = None
    _clear_left(session)
  direction = gesture.finish(x, y, time.monotonic(), _drive(ui))
  result = next_call(*args, **kwargs)
  now = time.monotonic()
  state = session.snapshot(mode).onroad if str(mode) == 'onroad' else None
  if direction and not _rejection(session, mode, ui, device, now) and not _overlay_blocked(state):
    if direction == 'left' and settings.get('double_left_enabled', True):
      pending = getattr(session, '_silver_flight_pending_left', None)
      _clear_left(session)
      if (pending is not None and pending[0] == _drive(ui) and pending[2] is not None and
          0 <= now - pending[2] <= MAX_TIME):
        _bookmark(session, device, ui, settings)
      else:
        session._silver_flight_pending_left = (_drive(ui), now, None)
    else:
      _clear_left(session)
    if direction in ('left', 'right') and settings.get('quiet_enabled', True) and not (
        direction == 'left' and settings.get('double_left_enabled', True)):
      _quiet(device, ui, settings, direction == 'left')
    elif direction == 'down' and settings.get('dim_enabled', True):
      device._swipe_dim_active = True
      _notice(device, ui, settings, 'Swipe down: dim requested')
    elif direction == 'up':
      device._swipe_dim_active = False
      _notice(device, ui, settings, 'Swipe up: brightness restored')
  elif was_started:
    _clear_left(session)
    _notice(device, ui, settings, 'Swipe too short, angled, slow, or cancelled', state=state, debug=True)
  else:
    _clear_left(session)
  return result


def cancel(next_call, settings, *args, **kwargs):
  _gesture(args[0]).start = None
  _clear_left(args[0])
  return next_call(*args, **kwargs)


def _draw_feedback(view, state, text, outline):
  from openpilot.starpilot.ui.raylib import rl
  from openpilot.starpilot.ui.presentation import FontRole
  large = getattr(view.fonts.profile, 'value', view.fonts.profile) == 'large'
  width, height = (state.viewport_width, 1080.) if large else (536., 240.)
  if outline:
    rl.draw_rectangle_lines_ex(rl.Rectangle(width * START_X[0], height * START_Y[0],
                                           width * (START_X[1] - START_X[0]), height * (START_Y[1] - START_Y[0])),
                               2. if large else 1., rl.Color(135, 193, 228, 105))
  if text is None:
    return
  size, pad = (56., 28.) if large else (18., 12.)
  measure = view.fonts.measure(text, FontRole.MEDIUM, size)
  if measure.width + pad * 2 > width - 24:
    size *= (width - 24 - pad * 2) / measure.width
    measure = view.fonts.measure(text, FontRole.MEDIUM, size)
  box = rl.Rectangle((width - measure.width - pad * 2) / 2, height * .18,
                     measure.width + pad * 2, measure.height + pad)
  rl.draw_rectangle_rounded(box, .22, 8, rl.Color(8, 20, 31, 235))
  rl.draw_rectangle_lines_ex(box, 1., rl.Color(153, 211, 242, 220))
  view.fonts.draw(text, FontRole.MEDIUM, size, box.x + pad, box.y + pad / 2,
                  rl.Color(225, 243, 255, 255))


def render_feedback(next_call, settings, *args, **kwargs):
  result = next_call(*args, **kwargs)
  view, state = args[:2]
  device, ui = _native()
  drive, now = _drive(ui), time.monotonic()
  if (not settings.get('feedback_enabled', True) or drive is None or not device.awake or
      getattr(view, 'projection_viewport', None) is not None or not _fresh_unalerted(ui, now) or
      state.alert.text1 or state.alert.critical or getattr(state.alert, 'user_prompt', False) or
      state.quick_select_open or state.slc_prompt_open or state.reverse_driver_camera or state.reversing or
      getattr(state, 'signal_prompt', None) is not None):
    device._swipe_feedback = None
    return result
  if _stationary(state) and getattr(device, '_swipe_feedback_ready_drive', None) != drive:
    device._swipe_feedback_ready_drive = drive
    if not getattr(device, '_swipe_feedback', None):
      _notice(device, ui, settings, 'Gestures v' + VERSION + ' ready - swipe from center')
  notice = getattr(device, '_swipe_feedback', None)
  text = None
  if notice is not None:
    message, until, observed_drive = notice
    if observed_drive == drive and 0 <= until - now <= 1.8:
      text = message
    else:
      device._swipe_feedback = None
  outline = settings.get('debug_enabled', False) and _stationary(state)
  if text is not None or outline:
    try:
      _draw_feedback(view, state, text, outline)
    except Exception:
      # A cosmetic receipt must never interrupt or replace native rendering.
      pass
  return result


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
