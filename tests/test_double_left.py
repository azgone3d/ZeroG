import sys
import unittest
from types import ModuleType, SimpleNamespace as NS
from unittest.mock import Mock, patch

import test_gestures as fixtures

h = fixtures.h


class DoubleLeftTests(unittest.TestCase):
  def setUp(self):
    self.fixture = fixtures.OwnershipTests('test_valid_swipe_only_requests_display_flag')
    self.fixture.setUp()
    self.device, self.ui, self.state, self.session = (self.fixture.device, self.fixture.ui,
                                                    self.fixture.state, self.fixture.session)
    self.invoke = Mock(return_value=True)
    self.action = NS(available=True, invoke=self.invoke)
    self.session._native_favorite_actions = Mock(return_value={'bookmark': self.action})
    self.settings = {}
    actions = ModuleType('openpilot.starpilot.favorites.actions')
    actions.BOOKMARK = 'bookmark'
    self.enterContext(patch.dict(sys.modules, {actions.__name__: actions}))
    self.enterContext(patch.object(h, '_native', return_value=(self.device, self.ui)))
    self.fresh = self.enterContext(patch.object(h, '_fresh_unalerted', return_value=True))
    self.write = self.enterContext(patch.object(h, '_quiet_write'))

  def call(self, method, now, *tail):
    native = Mock(return_value='native')
    with patch.object(h.time, 'monotonic', return_value=now):
      result = method(native, self.settings, self.session, *tail)
    self.assertEqual(result, 'native')
    native.assert_called_once_with(self.session, *tail)

  def press(self, now):
    self.call(h.press, now, 'onroad', 500, 400)

  def release(self, now, x=250, y=400):
    self.call(h.release, now, 'onroad', x, y)

  def left(self, at):
    self.press(at)
    self.release(at + .2)

  def tick(self, now, mode='onroad'):
    self.call(h.render_tick, now, mode, NS())

  def test_single_left_waits_then_requests_quiet_once(self):
    self.left(1.)
    self.write.assert_not_called()
    self.tick(1.8)
    self.write.assert_not_called()
    self.tick(1.86)
    self.write.assert_called_once_with(True, 5, 1.86)
    self.assertTrue(self.device._silver_flight_quiet)
    self.tick(3.)
    self.assertEqual(self.write.call_count, 1)
    self.invoke.assert_not_called()

  def test_double_left_bookmarks_once_without_quiet(self):
    self.left(1.)
    self.left(1.5)
    self.invoke.assert_called_once_with()
    self.write.assert_not_called()
    self.tick(3.)
    self.invoke.assert_called_once()
    self.write.assert_not_called()
    self.assertEqual(self.device._swipe_feedback[0], 'Bookmark requested')

  def test_double_left_preserves_existing_quiet_state(self):
    self.device._silver_flight_quiet = True
    self.left(1.); self.left(1.5)
    self.assertTrue(self.device._silver_flight_quiet)
    self.write.assert_not_called()

  def test_second_stroke_can_finish_after_first_window(self):
    self.left(1.); self.press(1.8)
    self.tick(2.)
    self.write.assert_not_called()
    self.release(2.2)
    self.invoke.assert_called_once()

  def test_second_stroke_must_start_within_window(self):
    self.left(1.); self.left(2.)
    self.invoke.assert_not_called()
    self.write.assert_called_once()
    self.tick(2.9)
    self.assertEqual(self.write.call_count, 2)

  def test_bookmark_works_with_quiet_mode_disabled(self):
    self.settings['quiet_enabled'] = False
    self.left(1.); self.left(1.5)
    self.invoke.assert_called_once()
    self.write.assert_not_called()

  def test_single_left_does_nothing_if_quiet_mode_disabled(self):
    self.settings['quiet_enabled'] = False
    self.left(1.); self.tick(3.)
    self.invoke.assert_not_called(); self.write.assert_not_called()

  def test_double_feature_disabled_keeps_immediate_single_left(self):
    self.settings['double_left_enabled'] = False
    self.left(1.)
    self.write.assert_called_once_with(True, 5, 1.2)
    self.invoke.assert_not_called()

  def test_unavailable_or_rejected_bookmark_does_not_report_success(self):
    for available, accepted in ((False, True), (True, False)):
      with self.subTest(available=available):
        self.invoke.reset_mock()
        self.action.available = available
        self.invoke.return_value = accepted
        self.left(1.); self.left(1.5)
        self.assertEqual(self.device._swipe_feedback[0], 'Bookmark unavailable')
        self.assertEqual(self.invoke.call_count, int(available))
        self.write.assert_not_called()

  def test_no_callback_does_not_report_success(self):
    self.session._native_favorite_actions = None
    self.left(1.); self.left(1.5)
    self.assertEqual(self.device._swipe_feedback[0], 'Bookmark unavailable')
    self.write.assert_not_called()

  def test_native_bookmark_error_does_not_break_ui(self):
    self.invoke.side_effect = RuntimeError('bookmark failed')
    self.left(1.); self.left(1.5)
    self.invoke.assert_called_once()
    self.assertEqual(self.device._swipe_feedback[0], 'Bookmark unavailable')

  def test_triple_swipe_only_bookmarks_once(self):
    self.left(1.); self.left(1.5); self.left(2.)
    self.invoke.assert_called_once()
    self.write.assert_not_called()

  def test_invalid_second_stroke_cancels_pending_action(self):
    self.left(1.); self.press(1.5); self.release(1.7, 490, 400)
    self.tick(4.)
    self.invoke.assert_not_called(); self.write.assert_not_called()

  def test_other_direction_cancels_bookmark_sequence(self):
    self.left(1.); self.press(1.5); self.release(1.7, 500, 700)
    self.assertTrue(self.device._swipe_dim_active)
    self.tick(4.)
    self.invoke.assert_not_called(); self.write.assert_not_called()

  def test_abandoned_second_touch_never_mutes(self):
    self.left(1.); self.press(1.5); self.tick(3.1)
    self.invoke.assert_not_called(); self.write.assert_not_called()

  def test_cancel_clears_pending_action(self):
    self.left(1.)
    self.call(h.cancel, 1.4)
    self.tick(3.)
    self.invoke.assert_not_called(); self.write.assert_not_called()

  def test_native_controls_own_second_touch(self):
    self.left(1.)
    self.session.uniden = NS(claimed=True)
    self.left(1.5)
    self.session.uniden.claimed = False
    self.tick(4.)
    self.invoke.assert_not_called(); self.write.assert_not_called()

  def test_pending_is_cancelled_by_warning_stale_sleep_drive_or_page_change(self):
    for reason in ('warning', 'stale', 'sleep', 'drive', 'page', 'reverse', 'projection'):
      with self.subTest(reason=reason):
        self.fresh.return_value = True; self.device.awake = True
        self.ui.started_frame = 5; self.state.reversing = False; self.ui.projection_read_only = False
        self.state.alert.text1 = ''
        self.left(1.)
        if reason == 'warning': self.state.alert.text1 = 'Warning'
        if reason == 'stale': self.fresh.return_value = False
        if reason == 'sleep': self.device.awake = False
        if reason == 'drive': self.ui.started_frame = 6
        if reason == 'reverse': self.state.reversing = True
        if reason == 'projection': self.ui.projection_read_only = True
        self.tick(3., 'offroad' if reason == 'page' else 'onroad')
        self.invoke.assert_not_called(); self.write.assert_not_called()

  def test_compact_does_not_add_double_bookmark(self):
    self.session.profile = 'compact'
    for at in (1., 1.5):
      self.call(h.press, at, 'onroad', 240, 100)
      self.call(h.release, at + .2, 'onroad', 80, 100)
    self.invoke.assert_not_called(); self.write.assert_not_called()

  def test_native_render_error_propagates_without_flushing(self):
    self.left(1.)
    native = Mock(side_effect=ValueError('native error'))
    with self.assertRaisesRegex(ValueError, 'native error'):
      h.render_tick(native, {}, self.session, 'onroad', NS())
    native.assert_called_once()
    self.write.assert_not_called()


if __name__ == '__main__':
  unittest.main()
