import unittest
import sys
from types import ModuleType
from types import SimpleNamespace as NS
from unittest.mock import Mock, patch

import test_gestures as fixtures

h = fixtures.h


class FeedbackTests(unittest.TestCase):
  def setUp(self):
    self.fixture = fixtures.OwnershipTests('test_valid_swipe_only_requests_display_flag')
    self.fixture.setUp()
    self.device, self.ui, self.state, self.session = (self.fixture.device, self.fixture.ui,
                                                    self.fixture.state, self.fixture.session)
    self.state.speed_mps = 0.
    self.device._swipe_feedback_ready_drive = self.ui.started_frame
    self.view = NS(fonts=NS(profile='large'), projection_viewport=None)

  def test_receipt_for_each_accepted_direction(self):
    for x, y, wanted in [(500, 700, 'Swipe down: dim requested'), (500, 100, 'Swipe up: brightness restored'),
                          (250, 400, 'Swipe left: quiet requested'), (750, 400, 'Swipe right: theme audio restored')]:
      with self.subTest(wanted=wanted):
        self.fixture.run_press()
        native = Mock(return_value=False)
        with patch.object(h, '_native', return_value=(self.device, self.ui)), patch.object(h, '_fresh_unalerted', return_value=True), patch.object(h.time, 'monotonic', return_value=1.4), patch.object(h, '_quiet_write'):
          self.assertFalse(h.release(native, {'double_left_enabled': False}, self.session, 'onroad', x, y))
        native.assert_called_once()
        self.assertEqual(self.device._swipe_feedback, (wanted, 3.2, 5))

  def test_rejected_swipe_does_not_report_success(self):
    self.fixture.run_press()
    with patch.object(h, '_native', return_value=(self.device, self.ui)), patch.object(h.time, 'monotonic', return_value=1.4):
      h.release(Mock(), {}, self.session, 'onroad', 500, 410)
    self.assertIsNone(getattr(self.device, '_swipe_feedback', None))

  def test_test_hint_only_when_stopped_with_known_speed(self):
    for speed, expected in [(0., True), (.1, True), (1., False), (None, False), (float('nan'), False)]:
      with self.subTest(speed=speed):
        self.state.speed_mps = speed
        self.device._swipe_feedback = None
        with patch.object(h, '_native', return_value=(self.device, self.ui)), patch.object(h, '_fresh_unalerted', return_value=True):
          h.press(Mock(), {'debug_enabled': True}, self.session, 'onroad', 20, 400)
        self.assertEqual(bool(self.device._swipe_feedback), expected)

  def render(self, settings=None, fresh=True, now=2.):
    native = Mock(return_value='native result')
    with patch.object(h, '_native', return_value=(self.device, self.ui)), patch.object(h, '_fresh_unalerted', return_value=fresh), patch.object(h.time, 'monotonic', return_value=now), patch.object(h, '_draw_feedback') as draw:
      self.assertEqual(h.render_feedback(native, settings or {}, self.view, self.state), 'native result')
    native.assert_called_once_with(self.view, self.state)
    return draw

  def test_receipt_visible_then_expires(self):
    self.device._swipe_feedback = ('Swipe up: brightness restored', 3.2, 5)
    draw = self.render()
    self.assertEqual(draw.call_args.args[2], 'Swipe up: brightness restored')
    self.render(now=3.3).assert_not_called()
    self.assertIsNone(self.device._swipe_feedback)

  def test_warning_or_stale_status_clears_receipt(self):
    for fresh, critical in [(False, False), (True, True)]:
      self.device._swipe_feedback = ('Dim requested', 3.2, 5)
      self.state.alert.critical = critical
      self.render(fresh=fresh).assert_not_called()
      self.assertIsNone(self.device._swipe_feedback)

  def test_changed_drive_does_not_replay_receipt(self):
    self.device._swipe_feedback = ('Dim requested', 3.2, 4)
    self.render().assert_not_called()
    self.assertIsNone(self.device._swipe_feedback)

  def test_projection_and_disabled_feedback_keep_native_only(self):
    self.device._swipe_feedback = ('Dim requested', 3.2, 5)
    self.render({'feedback_enabled': False}).assert_not_called()
    self.view.projection_viewport = (1280, 720)
    self.device._swipe_feedback = ('Dim requested', 3.2, 5)
    self.render().assert_not_called()

  def test_startup_badge_once_per_drive_when_stationary(self):
    del self.device._swipe_feedback_ready_drive
    self.assertIn('v0.4.1 ready', self.render().call_args.args[2])
    self.render(now=4.).assert_not_called()

  def test_test_outline_suppressed_when_moving(self):
    self.assertTrue(self.render({'debug_enabled': True}).call_args.args[3])
    self.state.speed_mps = 10.
    self.render({'debug_enabled': True}).assert_not_called()

  def test_painter_failure_does_not_interrupt_native(self):
    self.device._swipe_feedback = ('Dim requested', 3.2, 5)
    native = Mock(return_value='native')
    with patch.object(h, '_native', return_value=(self.device, self.ui)), patch.object(h, '_fresh_unalerted', return_value=True), patch.object(h.time, 'monotonic', return_value=2.), patch.object(h, '_draw_feedback', side_effect=RuntimeError('graphics failed')):
      self.assertEqual(h.render_feedback(native, {}, self.view, self.state), 'native')
    native.assert_called_once()

  def test_native_render_error_is_preserved(self):
    native = Mock(side_effect=ValueError('native error'))
    with self.assertRaisesRegex(ValueError, 'native error'):
      h.render_feedback(native, {}, self.view, self.state)
    native.assert_called_once()

  def test_real_status_gate_checks_age_validity_and_alerts(self):
    class Messages(dict):
      pass
    sm = Messages(selfdriveState=NS(alertStatus='normal', alertType=''))
    sm.valid = {'selfdriveState': True}
    sm.alive = {'selfdriveState': True}
    sm.logMonoTime = {'selfdriveState': 1_000_000_000}
    self.ui.sm = sm
    self.assertTrue(h._fresh_unalerted(self.ui, 1.1))
    self.assertFalse(h._fresh_unalerted(self.ui, 1.151))
    sm.valid['selfdriveState'] = False
    self.assertFalse(h._fresh_unalerted(self.ui, 1.1))
    sm.valid['selfdriveState'] = True
    sm['selfdriveState'].alertType = 'driverDistracted/userPrompt'
    self.assertFalse(h._fresh_unalerted(self.ui, 1.1))

  def test_painter_uses_native_fonts_and_draws_receipt(self):
    modules = {name: ModuleType(name) for name in ['openpilot', 'openpilot.starpilot', 'openpilot.starpilot.ui',
               'openpilot.starpilot.ui.raylib', 'openpilot.starpilot.ui.presentation']}
    rl = NS(Rectangle=lambda x,y,w,z: NS(x=x,y=y,width=w,height=z), Color=lambda *v: v,
            draw_rectangle_lines_ex=Mock(), draw_rectangle_rounded=Mock())
    modules['openpilot.starpilot.ui.raylib'].rl = rl
    modules['openpilot.starpilot.ui.presentation'].FontRole = NS(MEDIUM='medium')
    fonts = NS(profile='large', measure=lambda text, role, size: NS(width=len(text)*size*.6,height=size), draw=Mock())
    with patch.dict(sys.modules, modules):
      h._draw_feedback(NS(fonts=fonts), self.state, 'Swipe down: dim requested', True)
    rl.draw_rectangle_rounded.assert_called_once()
    self.assertEqual(rl.draw_rectangle_lines_ex.call_count, 2)
    self.assertEqual(fonts.draw.call_args.args[0], 'Swipe down: dim requested')


if __name__ == '__main__':
  unittest.main()

