import importlib.util,time,unittest
from pathlib import Path
from types import SimpleNamespace as NS
from dataclasses import dataclass
from unittest.mock import patch,Mock

import sys, types
root=Path(__file__).resolve().parents[1]/'modules/silver-flight-gestures/files/extension'
pkg=types.ModuleType('gesture_extension');pkg.__path__=[str(root)];sys.modules['gesture_extension']=pkg
h=importlib.import_module('gesture_extension.hooks')

@dataclass(frozen=True)
class Prefs:
 enabled:bool=False
 driving_brightness:int=101

class InputTests(unittest.TestCase):
 def test_valid_down_and_up(self):
  for y,wanted in [(650,'down'),(100,'up')]:
   g=h.Gesture();g.begin(500,400,1.,1000,1000,8)
   self.assertEqual(g.finish(510,y,1.4,8),wanted)
   self.assertIsNone(g.finish(510,y,1.5,8))
 def test_rejections(self):
  for x,y,at,drive in [(500,410,1.4,8),(500,650,2.6,8),(500,650,.9,8),(500,650,1.4,9),(750,650,1.4,8),(500,650,1.01,8)]:
   with self.subTest(x=x,y=y,at=at,drive=drive):
    g=h.Gesture();g.begin(500,400,1.,1000,1000,8)
    self.assertIsNone(g.finish(x,y,at,drive))
 def test_horizontal_excursion_cannot_recover(self):
  g=h.Gesture();g.begin(500,400,1.,1000,1000,8);g.move(700,450,1.1,8)
  self.assertIsNone(g.finish(500,700,1.4,8))
 def test_nonfinite_rejected(self):
  g=h.Gesture();g.begin(500,400,1.,1000,1000,8)
  self.assertIsNone(g.finish(float('nan'),700,1.4,8))
 def test_deliberate_left_swipe(self):
  g=h.Gesture();g.begin(500,400,1.,1000,1000,8,allow_left=True);g.move(400,405,1.15,8)
  self.assertEqual(g.finish(300,410,1.4,8),'left')
  self.assertIsNone(g.finish(300,410,1.5,8))
 def test_left_swipe_rejects_short_right_diagonal_and_reversal(self):
  for points in [[(460,400,1.2),(430,400,1.4)],[(570,400,1.4)],[(300,600,1.4)],[(350,400,1.2),(450,400,1.3),(250,400,1.4)]]:
   with self.subTest(points=points):
    g=h.Gesture();g.begin(500,400,1.,1000,1000,8,allow_left=True)
    for x,y,t in points[:-1]:g.move(x,y,t,8)
    self.assertIsNone(g.finish(*points[-1],8))
 def test_vertical_still_works_with_horizontal_enabled(self):
  g=h.Gesture();g.begin(500,400,1.,1000,1000,8,allow_left=True)
  self.assertEqual(g.finish(500,700,1.4,8),'down')
 def test_short_thumb_strokes_in_all_directions(self):
  for x,y,wanted in [(410,415,'left'),(590,415,'right'),(515,535,'down'),(515,265,'up')]:
   with self.subTest(wanted=wanted):
    g=h.Gesture();g.begin(500,400,1.,1000,1000,8,allow_left=True)
    self.assertEqual(g.finish(x,y,1.12,8),wanted)
 def test_early_diagonal_jitter_can_settle_into_left_swipe(self):
  g=h.Gesture();g.begin(500,400,1.,1000,1000,8,allow_left=True)
  g.move(460,435,1.05,8)
  self.assertIsNotNone(g.start)
  self.assertEqual(g.finish(390,430,1.2,8),'left')
 def test_slow_deliberate_stroke_within_new_timeout(self):
  g=h.Gesture();g.begin(500,400,1.,1000,1000,8,allow_left=True)
  self.assertEqual(g.finish(500,535,2.3,8),'down')
 def test_taps_tiny_drags_and_diagonal_strokes_still_rejected(self):
  for x,y,at in [(500,400,1.2),(540,405,1.2),(550,455,1.2),(590,490,1.2),(400,400,2.6)]:
   with self.subTest(x=x,y=y,at=at):
    g=h.Gesture();g.begin(500,400,1.,1000,1000,8,allow_left=True)
    self.assertIsNone(g.finish(x,y,at,8))

class BrightnessTests(unittest.TestCase):
 def setUp(self):
  self.device=NS(_swipe_dim_active=True,_display_preferences=Prefs(),_brightness_filter=NS(x=55.),awake=True)
  self.ui=NS(started=True,started_frame=20,projection_read_only=False)
 def run_frame(self,allow=True):
  original=self.device._display_preferences;seen=[]
  def native(device):seen.append(device._display_preferences);return 'native'
  with patch.object(h,'_native',return_value=(self.device,self.ui)),patch.object(h,'_fresh_unalerted',return_value=allow):
   self.assertEqual(h.brightness(native,{},self.device),'native')
  self.assertIs(self.device._display_preferences,original)
  self.assertEqual(len(seen),1)
  return seen[0]
 def test_dim_and_restore_saved_mode(self):
  self.assertEqual(self.run_frame(),Prefs(True,1));self.assertEqual(self.device._brightness_filter.x,1)
  self.device._swipe_dim_active=False
  self.assertEqual(self.run_frame(),Prefs());self.assertEqual(self.device._brightness_filter.x,55)
 def test_warning_or_stale_input_restores(self):
  self.run_frame();self.assertEqual(self.run_frame(False),Prefs());self.assertFalse(self.device._swipe_dim_active)
  self.assertEqual(self.device._brightness_filter.x,55)
 def test_drive_change_restores(self):
  self.run_frame();self.ui.started_frame=21
  self.assertEqual(self.run_frame(),Prefs());self.assertFalse(self.device._swipe_dim_active)
 def test_native_error_restores_preferences(self):
  original=self.device._display_preferences
  with patch.object(h,'_native',return_value=(self.device,self.ui)),patch.object(h,'_fresh_unalerted',return_value=True):
   with self.assertRaises(ValueError):h.brightness(Mock(side_effect=ValueError('native')),{},self.device)
  self.assertIs(self.device._display_preferences,original)
 def test_screen_sleep_clears_override(self):
  self.run_frame();self.device.awake=False
  self.assertEqual(self.run_frame(),Prefs());self.assertFalse(self.device._swipe_dim_active)

class OwnershipTests(unittest.TestCase):
 def setUp(self):
  self.device=NS(awake=True)
  self.ui=NS(started=True,started_frame=5,projection_read_only=False)
  self.state=NS(camera_available=True,reverse_driver_camera=False,reversing=False,quick_select_open=False,
                slc_prompt_open=False,signal_prompt=None,alert=NS(text1='',critical=False),viewport_width=1000)
  self.session=NS(uniden=None,_onroad_claimed=False,_favorite_claimed=False,_navigation_claimed=False,
                  input=NS(onroad=NS(claimed=False)),favorites=NS(is_open=False),profile='large',snapshot=lambda mode:NS(onroad=self.state))
 def run_press(self,x=500,y=400):
  native=Mock(return_value=17)
  with patch.object(h,'_native',return_value=(self.device,self.ui)),patch.object(h,'_fresh_unalerted',return_value=True),patch.object(h.time,'monotonic',return_value=1.):
   self.assertEqual(h.press(native,{'double_left_enabled':False},self.session,'onroad',x,y),17)
  native.assert_called_once()
 def test_native_owned_controls_and_overlays_excluded(self):
  for owner,key in [(self.session,'_onroad_claimed'),(self.session,'_favorite_claimed'),(self.session,'_navigation_claimed'),
                    (self.session.input.onroad,'claimed'),(self.session.favorites,'is_open'),(self.state,'reversing'),(self.state,'slc_prompt_open')]:
   with self.subTest(key=key):
    setattr(owner,key,True);self.run_press();self.assertIsNone(h._gesture(self.session).start);setattr(owner,key,False)
 def test_edges_and_projection_excluded(self):
  for x,y in [(10,400),(900,400),(500,100),(500,900)]:
   self.run_press(x,y);self.assertIsNone(h._gesture(self.session).start)
  self.ui.projection_read_only=True;self.run_press();self.assertIsNone(h._gesture(self.session).start)
 def test_wider_start_area_accepts_off_center_thumb(self):
  for x,y in [(250,250),(750,250),(250,800),(750,800)]:
   with self.subTest(x=x,y=y):
    self.run_press(x,y);self.assertIsNotNone(h._gesture(self.session).start)
 def test_valid_swipe_only_requests_display_flag(self):
  self.run_press();self.assertIsNotNone(h._gesture(self.session).start)
  native=Mock(return_value=False)
  with patch.object(h,'_native',return_value=(self.device,self.ui)),patch.object(h,'_fresh_unalerted',return_value=True),patch.object(h.time,'monotonic',return_value=1.4):
   self.assertIs(h.release(native,{'double_left_enabled':False},self.session,'onroad',500,700),False)
  native.assert_called_once();self.assertTrue(self.device._swipe_dim_active)
 def test_existing_unclaimed_uniden_allows_all_four_swipes(self):
  self.session.uniden=NS(claimed=False)
  for x,y,attribute,wanted in [(500,700,'_swipe_dim_active',True),(500,100,'_swipe_dim_active',False),
                                (250,400,'_silver_flight_quiet',True),(750,400,'_silver_flight_quiet',False)]:
   with self.subTest(x=x,y=y):
    self.run_press();self.assertIsNotNone(h._gesture(self.session).start)
    native=Mock(return_value=False)
    with patch.object(h,'_native',return_value=(self.device,self.ui)),patch.object(h,'_fresh_unalerted',return_value=True),patch.object(h.time,'monotonic',return_value=1.4),patch.object(h,'_quiet_write'):
     h.release(native,{'double_left_enabled':False},self.session,'onroad',x,y)
    native.assert_called_once();self.assertEqual(getattr(self.device,attribute),wanted)
 def test_uniden_claimed_press_does_not_start_gesture(self):
  self.session.uniden=NS(claimed=False)
  def native(*args):self.session.uniden.claimed=True;return 17
  with patch.object(h,'_native',return_value=(self.device,self.ui)),patch.object(h,'_fresh_unalerted',return_value=True):
   self.assertEqual(h.press(native,{'double_left_enabled':False},self.session,'onroad',500,400),17)
  self.assertIsNone(h._gesture(self.session).start)
 def test_uniden_claimed_move_cancels_gesture(self):
  self.session.uniden=NS(claimed=False);self.run_press();self.session.uniden.claimed=True
  native=Mock()
  with patch.object(h,'_native',return_value=(self.device,self.ui)):
   h.move(native,{'double_left_enabled':False},self.session,'onroad',500,650)
  native.assert_called_once();self.assertIsNone(h._gesture(self.session).start)
 def test_claim_checked_before_native_release_clears_it(self):
  self.session.uniden=NS(claimed=False);self.run_press();self.session.uniden.claimed=True
  def native(*args):self.session.uniden.claimed=False;return True
  with patch.object(h,'_native',return_value=(self.device,self.ui)),patch.object(h,'_fresh_unalerted',return_value=True),patch.object(h.time,'monotonic',return_value=1.4):
   self.assertTrue(h.release(native,{'double_left_enabled':False},self.session,'onroad',500,700))
  self.assertFalse(getattr(self.device,'_swipe_dim_active',False))
 def test_left_requests_quiet_without_bookmark(self):
  self.session._publish_bookmark=Mock();self.run_press()
  native=Mock(return_value=False)
  with patch.object(h,'_native',return_value=(self.device,self.ui)),patch.object(h,'_fresh_unalerted',return_value=True),patch.object(h.time,'monotonic',return_value=1.4),patch.object(h,'_quiet_write') as write:
   h.release(native,{'double_left_enabled':False},self.session,'onroad',250,400)
   h.release(native,{'double_left_enabled':False},self.session,'onroad',250,400)
  self.session._publish_bookmark.assert_not_called();self.assertTrue(self.device._silver_flight_quiet)
  write.assert_called_once_with(True,5,1.4);self.assertEqual(native.call_count,2)
 def test_right_restores_optional_audio(self):
  self.device._silver_flight_quiet=True;self.run_press()
  with patch.object(h,'_native',return_value=(self.device,self.ui)),patch.object(h,'_fresh_unalerted',return_value=True),patch.object(h.time,'monotonic',return_value=1.4),patch.object(h,'_quiet_write') as write:
   h.release(Mock(),{'double_left_enabled':False},self.session,'onroad',750,400)
  self.assertFalse(self.device._silver_flight_quiet);write.assert_called_once_with(False,5,1.4)
 def test_compact_does_not_duplicate_native_left_swipe(self):
  self.session.profile='compact';self.session._publish_bookmark=Mock();self.run_press(240,100)
  with patch.object(h,'_native',return_value=(self.device,self.ui)),patch.object(h,'_fresh_unalerted',return_value=True),patch.object(h.time,'monotonic',return_value=1.4):
   h.release(Mock(),{'double_left_enabled':False},self.session,'onroad',80,100)
  self.session._publish_bookmark.assert_not_called()

if __name__=='__main__':unittest.main()

