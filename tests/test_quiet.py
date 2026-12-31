import importlib
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from test_gestures import h

lib = importlib.import_module('gesture_extension.library')


class QuietTests(unittest.TestCase):
  def setUp(self):
    self.tmp = tempfile.TemporaryDirectory()
    self.path = Path(self.tmp.name) / 'quiet'
    self.writer = lib.QuietChannel(self.path, writer=True)
    self.reader = lib.QuietChannel(self.path)

  def tearDown(self):
    self.reader.close()
    self.writer.close()
    self.tmp.cleanup()

  def test_quiet_restore_and_expiry(self):
    self.writer.publish(True, 4, 10.)
    self.assertTrue(self.reader.active(11.))
    self.assertFalse(self.reader.active(12.01))
    self.writer.publish(False, 4, 12.)
    self.assertFalse(self.reader.active(12.1))

  def test_invalid_or_torn_data_does_not_mute(self):
    self.writer.publish(True, 4, 10.)
    self.writer.memory[4] = 0
    self.assertFalse(self.reader.active(10.1))

  def test_no_drive_future_clock_and_nan_do_not_mute(self):
    self.writer.publish(True, 0, 10.)
    self.assertFalse(self.reader.active(10.1))
    self.writer.publish(True, 4, 10.)
    self.assertFalse(self.reader.active(9.))
    self.assertFalse(self.reader.active(float('nan')))

  def test_optional_dispatch_suppressed_then_restored(self):
    optional = Mock(return_value='clip started')
    self.writer.publish(True, 4, 10.)
    with patch.object(lib, '_reader', self.reader), patch.object(lib.time, 'monotonic', return_value=10.1):
      self.assertIsNone(lib.dispatch_optional(optional, 'lead_acquired'))
      optional.assert_not_called()
      self.writer.publish(False, 4, 10.2)
    with patch.object(lib, '_reader', self.reader), patch.object(lib.time, 'monotonic', return_value=10.3):
      self.assertEqual(lib.dispatch_optional(optional, 'lead_acquired'), 'clip started')
    optional.assert_called_once_with('lead_acquired')

  def test_unavailable_channel_allows_optional_audio(self):
    with patch.object(lib, '_reader', None), patch.object(lib, 'QuietChannel', side_effect=OSError('unavailable')):
      self.assertTrue(lib.optional_audio_allowed())

  def test_quiet_cleared_at_drive_boundary(self):
    from types import SimpleNamespace as NS
    from test_gestures import Prefs
    device = NS(_silver_flight_quiet=True, _silver_flight_quiet_drive=5, awake=True,
                _display_preferences=Prefs(), _brightness_filter=NS(x=50.))
    ui = NS(started=True, started_frame=6, projection_read_only=False)
    native = Mock()
    with patch.object(h, '_native', return_value=(device, ui)), patch.object(h, '_fresh_unalerted', return_value=True), patch.object(h, '_quiet_write') as write:
      h.brightness(native, {}, device)
    self.assertFalse(device._silver_flight_quiet)
    self.assertFalse(write.call_args.args[0])
    native.assert_called_once()

  def test_disabled_settings_restore_native_behavior(self):
    from types import SimpleNamespace as NS
    from test_gestures import Prefs
    device = NS(_swipe_dim_active=True, _silver_flight_quiet=True, awake=True,
                _display_preferences=Prefs(), _brightness_filter=NS(x=50.))
    ui = NS(started=True, started_frame=6, projection_read_only=False)
    seen = []
    with patch.object(h, '_native', return_value=(device, ui)), patch.object(h, '_fresh_unalerted', return_value=True), patch.object(h, '_quiet_write'):
      h.brightness(lambda d: seen.append(d._display_preferences), {'dim_enabled': False, 'quiet_enabled': False}, device)
    self.assertEqual(seen, [Prefs()])
    self.assertFalse(device._silver_flight_quiet)
    self.assertFalse(device._swipe_dim_active)


if __name__ == '__main__':
  unittest.main()
